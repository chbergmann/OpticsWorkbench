# -*- coding: utf-8 -*-

__title__ = 'WaveOptics'
__author__ = 'Christian Bergmann'
__license__ = 'LGPL 3.0'
__doc__ = 'Scalar wave optics: laser focus, through-focus slices and diffraction patterns of a Gaussian beam'

'''
Method
------
1. Source sampling. The (elliptical) Gaussian beam is sampled by a grid of
   rays, either
   - in the near field: positions across the beam at the source plane, ray
     directions = local wavefront normals, optical path = wavefront phase, or
   - in the far field (when the waist is much smaller than the distance to the
     first optical surface, e.g. a laser diode): rays leave the waist(s) with
     a Gaussian angular distribution.
   Every ray carries its share of the beam power.
2. Exact ray tracing of every grid ray through the system with the normal ray
   tracer, recording the optical path length (sum of n * length) and the energy
   left after splits (dichroics, partial mirrors).
3. Field on a launch plane. In the last homogeneous region before the detector
   the rays are cut by a plane. Positions, directions, optical path and energy
   are interpolated (bicubic) in the source parameter grid, which gives a fine,
   smooth sampling of the field: amplitude from the energy flux through each
   ray tube (Jacobian of the ray mapping), phase from the optical path length.
4. Diffraction. The field at the detector pixels is the Huygens-Fresnel
   (Rayleigh-Sommerfeld) sum over the launch samples
       u(P) = n / (i lambda0) * sum_j u_j dA_j exp(i k0 n r_j) / r_j * (1 + cos chi_j) / 2
   evaluated directly (no FFT), so the detector may have any position and
   orientation, e.g. a slice along the beam through the focus.
5. Apertures (slits, pinholes, irises, obscuration bars) between the last
   optical surface and the detector are diffracted: the field is sampled on the
   aperture plane (geometrically from the rays, or with a Huygens step when the
   aperture is near a focus), masked by the aperture's cross section and
   propagated on to the detector with a second Huygens step.

Limits: scalar (no polarisation), coherent, ideal TEM00 Gaussian source
(M² > 1 is approximated by a coherent beam with the same waist and divergence),
diffraction is computed only in the last homogeneous region before the detector
(clipping further upstream is geometric, resolved to the ray grid).
'''

import os
import math
import time
import zlib
import struct
import tempfile
import numpy as np
import FreeCAD
import FreeCADGui as Gui
import Part
from FreeCAD import Vector
from PySide.QtCore import QT_TRANSLATE_NOOP

translate = FreeCAD.Qt.translate
_icondir_ = os.path.join(os.path.dirname(__file__), 'icons')

MODE_WAIST_FOCAL = 'Beam waist: focal plane'
MODE_WAIST_AXIAL1 = 'Beam waist: slice along the beam (axis Y)'
MODE_WAIST_AXIAL2 = 'Beam waist: slice along the beam (axis Z)'
MODE_FACE = 'On a face (Base)'
MODE_MANUAL = 'Manual placement'
PLACEMENT_MODES = [MODE_WAIST_FOCAL, MODE_WAIST_AXIAL1, MODE_WAIST_AXIAL2, MODE_FACE, MODE_MANUAL]
RES_COUNT = 'Number of pixels'
RES_SIZE = 'Pixel size'
RESOLUTION_MODES = [RES_COUNT, RES_SIZE]
MAX_PIXELS = 2001         # per axis
SCALES = ['Linear', 'Logarithmic']

TRUNCATION = 2.5          # source grid extends to 2.5 x the 1/e² radius / divergence
MAX_SAMPLES = 160000      # field samples on a plane
MAX_GRID = 300            # points per axis of a Huygens grid on an aperture plane
PHASE_STEP = math.pi / 2  # largest phase step between neighbouring samples
TOL = 1e-6                # mm: a ray ending this close to a detector plane still reaches it


class WaveError(Exception):
    pass


class WaveAbort(WaveError):
    '''the user pressed Abort'''
    pass


class CalculationDialog:
    '''Modal progress window with an Abort button, shown while a wave detector calculates (GUI only).
    The calculation calls check() regularly; it lets Qt handle the button and raises WaveAbort.'''

    def __init__(self, title):
        from PySide import QtCore, QtGui
        try:
            from PySide import QtWidgets
        except ImportError:
            QtWidgets = QtGui
        self.QtWidgets = QtWidgets
        parent = Gui.getMainWindow() if FreeCAD.GuiUp else None
        d = QtWidgets.QProgressDialog(title, translate('Wave', 'Abort'), 0, 1000, parent)
        d.setWindowTitle(translate('Wave', 'Wave optics'))
        d.setWindowModality(QtCore.Qt.ApplicationModal)
        d.setMinimumDuration(0)
        d.setAutoClose(False)
        d.setAutoReset(False)
        d.setMinimumWidth(420)
        d.setValue(0)
        d.show()
        self.dialog = d
        self.title = title
        self.last = 0.0
        self.check(force=True)

    def stage(self, text):
        self.dialog.setLabelText('%s\n%s' % (self.title, text))
        self.dialog.setValue(0)
        self.check(force=True)

    def set(self, fraction):
        self.dialog.setValue(int(max(0.0, min(1.0, fraction)) * 1000))
        self.check()

    def check(self, force=False):
        now = time.perf_counter()
        if force or now - self.last > 0.1:
            self.last = now
            self.QtWidgets.QApplication.processEvents()
        if self.dialog.wasCanceled():
            raise WaveAbort(translate('Wave', 'Calculation aborted'))

    def close(self):
        try:
            self.dialog.close()
            self.dialog.deleteLater()
        except Exception:
            pass


_dialog = None      # the CalculationDialog of the calculation that runs now, if any


def stage(text):
    '''show what the calculation does now (in the dialog, if any) and handle the abort button'''
    if _dialog is not None:
        _dialog.stage(text)


def check_abort():
    '''raise WaveAbort if the user pressed Abort (no-op without a dialog)'''
    if _dialog is not None:
        _dialog.check()


# ======================================================================== helpers
def vec(v):
    return np.array([v.x, v.y, v.z], dtype=float)


def unit(a):
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    return a / np.where(n == 0, 1, n)


def plane_basis(normal, hint=None):
    n = unit(np.asarray(normal, float))
    a = np.asarray(hint, float) if hint is not None else (np.array([0, 0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0, 0]))
    e1 = a - n * a.dot(n)
    if np.linalg.norm(e1) < 1e-9:
        a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
        e1 = a - n * a.dot(n)
    e1 = unit(e1)
    return e1, np.cross(n, e1)


def face_rectangle(face, normal, hint=None):
    '''smallest axis-aligned rectangle around a face in its plane: centre, ex, ey, width, height.
    The X axis follows the longest straight edge of the face (pointing along hint where possible);
    faces without straight edges use hint (or any direction) instead.'''
    n = unit(np.asarray(normal, float))
    best = None
    for e in face.Edges:
        try:
            if e.Curve.TypeId not in ('Part::GeomLine', 'Part::GeomLineSegment'):
                continue
        except Exception:
            continue
        d = vec(e.Vertexes[-1].Point) - vec(e.Vertexes[0].Point)
        d = d - n * d.dot(n)
        L = np.linalg.norm(d)
        if L > 1e-9 and (best is None or L > best[0] + 1e-9):
            best = (L, d / L)
    if best is not None:
        ex = best[1]
        if hint is not None and ex.dot(np.asarray(hint, float)) < 0:
            ex = -ex
        ey = np.cross(n, ex)
    else:
        ex, ey = plane_basis(n, hint)
    pts = []
    for e in face.Edges:
        try:
            pts += [vec(p) for p in e.discretize(Deflection=max(e.Length * 1e-3, 1e-7))]
        except Exception:
            pts += [vec(v.Point) for v in e.Vertexes]
    c0 = vec(face.CenterOfMass)
    if not pts:
        return c0, ex, ey, 1.0, 1.0
    rel = np.array(pts) - c0
    x, y = rel @ ex, rel @ ey
    centre = c0 + ex * (x.min() + x.max()) / 2 + ey * (y.min() + y.max()) / 2
    return centre, ex, ey, max(np.ptp(x), 1e-6), max(np.ptp(y), 1e-6)


def fmt_len(mm):
    a = abs(mm)
    if a < 1e-3:
        return '%.3g nm' % (mm * 1e6)
    if a < 1:
        return '%.4g µm' % (mm * 1e3)
    return '%.5g mm' % mm


# ------------------------------------------------------------- interpolation
def _cr(t):
    '''Catmull-Rom weights and derivative weights for the 4 points around t in [0, 1]'''
    t2, t3 = t * t, t * t * t
    w = np.stack([(-t3 + 2 * t2 - t) / 2, (3 * t3 - 5 * t2 + 2) / 2, (-3 * t3 + 4 * t2 + t) / 2, (t3 - t2) / 2], -1)
    d = np.stack([(-3 * t2 + 4 * t - 1) / 2, (9 * t2 - 10 * t) / 2, (-9 * t2 + 8 * t + 1) / 2, (3 * t2 - 2 * t) / 2], -1)
    return w, d


def interpolate(F, valid, fu, fv):
    '''Bicubic (Catmull-Rom) interpolation of F[nu, nv, k] at fractional grid coordinates,
    bilinear where the 4x4 neighbourhood is incomplete. Returns value, d/dfu, d/dfv, ok.'''
    nu, nv = valid.shape
    i0 = np.floor(fu).astype(int)
    j0 = np.floor(fv).astype(int)
    tu, tv = fu - i0, fv - j0
    k = F.shape[-1]
    val = np.zeros((len(fu), k))
    du = np.zeros((len(fu), k))
    dv = np.zeros((len(fu), k))
    ok = np.zeros(len(fu), bool)
    # bicubic
    off = np.arange(-1, 3)
    iu = i0[:, None] + off
    jv = j0[:, None] + off
    inside = (iu.min(1) >= 0) & (iu.max(1) < nu) & (jv.min(1) >= 0) & (jv.max(1) < nv)
    idx = np.where(inside)[0]
    if len(idx):
        iuc, jvc = iu[idx], jv[idx]
        v16 = valid[iuc[:, :, None], jvc[:, None, :]].all(axis=(1, 2))
        sel = idx[v16]
        if len(sel):
            blk = F[iu[sel][:, :, None], jv[sel][:, None, :]]          # (m,4,4,k)
            wu, dwu = _cr(tu[sel])
            wv, dwv = _cr(tv[sel])
            val[sel] = np.einsum('ma,mb,mabk->mk', wu, wv, blk)
            du[sel] = np.einsum('ma,mb,mabk->mk', dwu, wv, blk)
            dv[sel] = np.einsum('ma,mb,mabk->mk', wu, dwv, blk)
            ok[sel] = True
    # bilinear fallback
    rest = np.where(~ok)[0]
    if len(rest):
        i, j = i0[rest], j0[rest]
        inside = (i >= 0) & (i + 1 < nu) & (j >= 0) & (j + 1 < nv)
        rest, i, j = rest[inside], i[inside], j[inside]
        if len(rest):
            v4 = valid[i, j] & valid[i + 1, j] & valid[i, j + 1] & valid[i + 1, j + 1]
            rest, i, j = rest[v4], i[v4], j[v4]
            a, b = tu[rest][:, None], tv[rest][:, None]
            f00, f10, f01, f11 = F[i, j], F[i + 1, j], F[i, j + 1], F[i + 1, j + 1]
            val[rest] = f00 * (1 - a) * (1 - b) + f10 * a * (1 - b) + f01 * (1 - a) * b + f11 * a * b
            du[rest] = (f10 - f00) * (1 - b) + (f11 - f01) * b
            dv[rest] = (f01 - f00) * (1 - a) + (f11 - f10) * a
            ok[rest] = True
    return val, du, dv, ok


# ------------------------------------------------------------- point in polygon
def points_in_polygons(pts, polygons, chunk=4e6):
    """even-odd rule over all polygons (outer contours and holes): True = inside an odd number"""
    inside = np.zeros(len(pts), bool)
    for poly in polygons:
        lo, hi = poly.min(0), poly.max(0)
        cand = np.nonzero((pts[:, 0] >= lo[0]) & (pts[:, 0] <= hi[0]) & (pts[:, 1] >= lo[1]) & (pts[:, 1] <= hi[1]))[0]
        if not len(cand):
            continue
        ax, ay = poly[:, 0], poly[:, 1]
        bx, by = np.roll(ax, -1), np.roll(ay, -1)
        dy = by - ay
        dy = np.where(dy == 0, 1e-300, dy)
        m = max(1, int(chunk / len(ax)))
        for a in range(0, len(cand), m):
            idx = cand[a:a + m]
            x, y = pts[idx, 0][:, None], pts[idx, 1][:, None]
            cond = (ay > y) != (by > y)
            xi = ax + (y - ay) * (bx - ax) / dy
            inside[idx] ^= (np.count_nonzero(cond & (x < xi), axis=1) % 2).astype(bool)
    return inside


# ======================================================================== field samples
class Samples:
    '''Field samples on a surface, each standing for a small parallelogram cell:
    X (N,3) centre, D (N,3) local propagation direction (the phase gradient is k n D),
    A, B (N,3) cell edge vectors, c (N,) = field at the centre * cell area,
    n medium index, lam0 vacuum wavelength (mm).'''

    def __init__(self, X, D, A, B, c, n, lam0, H=None):
        self.X, self.D, self.A, self.B, self.c, self.n, self.lam0 = X, D, A, B, c, n, lam0
        # second derivatives of the field phase across the cell (d²/ds², d²/dsdt, d²/dt², s, t in cell units)
        self.H = np.zeros((len(c), 3)) if H is None else H
        self.plane = None

    def __len__(self):
        return len(self.c)

    @staticmethod
    def concat(items):
        items = [s for s in items if s is not None and len(s)]
        if not items:
            return None
        s0 = items[0]
        X, D, A, B, c, H = (np.concatenate([getattr(s, k) for s in items]) for k in ('X', 'D', 'A', 'B', 'c', 'H'))
        out = Samples(X, D, A, B, c, s0.n, s0.lam0, H)
        out.plane = s0.plane
        return out


def _moments(g):
    """S, n, M with  S = int exp(i g s) ds,  i n = int s exp(i g s) ds,  M = int s² exp(i g s) ds  over s in [-1/2, 1/2]
    (all real, single precision)"""
    f32 = np.float32
    g = g.astype(f32, copy=False)
    small = np.abs(g) < f32(0.05)
    gs = np.where(small, f32(1.0), g)
    inv = f32(1.0) / gs
    h = f32(0.5) * gs
    sn, cs = np.sin(h), np.cos(h)
    S = f32(2) * sn * inv
    n = (S - cs) * inv
    M = f32(0.25) * S + (f32(2) * cs - f32(2) * S) * inv * inv
    if small.any():
        g2 = g[small] ** 2
        S[small] = 1 - g2 / 24
        n[small] = g[small] / 12
        M[small] = f32(1.0 / 12) - g2 / 160
    return S, n, M


def _huygens_chunk(k, q, X, X2, s, XD, XA, XB, DA, DB, AA, BB, AB, H):
    """field at the points q from all samples. Distances and the phase k r are computed in double
    precision; the cell factors (which need ~1e-6 relative accuracy only) in single precision,
    which is about twice as fast."""
    f32 = np.float32
    r = np.sqrt(np.maximum((q * q).sum(1)[:, None] + X2[None, :] - 2 * (q @ X.T), 1e-30))
    ph = np.mod(k * r, 2 * math.pi).astype(f32)
    inv = (1.0 / r).astype(f32)
    del r
    cos = ((q @ s.D.T) - XD[None, :]).astype(f32) * inv               # D . r/|r|
    ra = ((q @ s.A.T) - XA[None, :]).astype(f32) * inv                  # (r/|r|) . A
    rb = ((q @ s.B.T) - XB[None, :]).astype(f32) * inv
    kf = f32(k)
    Sa, na, Ma = _moments(kf * (DA[None, :] - ra))
    Sb, nb, Mb = _moments(kf * (DB[None, :] - rb))
    kr = kf * inv
    # phase curvature across the cell: field + spherical wavelet
    hss = H[:, 0][None, :] + kr * (AA[None, :] - ra * ra)
    htt = H[:, 2][None, :] + kr * (BB[None, :] - rb * rb)
    hst = H[:, 1][None, :] + kr * (AB[None, :] - ra * rb)
    fac = (f32(0.5) * (1 + cos)) * inv
    re = (Sa * Sb - hst * na * nb) * fac
    im = (f32(0.5) * (hss * Ma * Sb + htt * Sa * Mb)) * fac
    c, sn = np.cos(ph), np.sin(ph)
    # (re + i im) * (c + i sn) @ coefficients
    wr = re * c - im * sn
    wi = re * sn + im * c
    return wr @ s.c + 1j * (wi @ s.c)


def huygens(s, P, progress=None, chunk_bytes=16e6):
    """Huygens-Fresnel / Rayleigh-Sommerfeld field at the points P (M,3) from the samples s.
    Each sample stands for a parallelogram cell; across it the total phase (field + spherical wavelet)
    is expanded to second order and integrated analytically (linear part exactly, quadratic part to
    first order), so cells may be much larger than a wavelength where the phase is smooth.
    The work is split over the processor cores."""
    k = 2 * math.pi * s.n / s.lam0
    pref = s.n / (1j * s.lam0)
    E = np.zeros(len(P), complex)
    if not len(s) or not len(P):
        return E
    origin = P.mean(axis=0)
    X = s.X - origin
    Q = P - origin
    f32 = np.float32
    args = (X, (X * X).sum(1), s, (X * s.D).sum(1), (X * s.A).sum(1), (X * s.B).sum(1),
            (s.D * s.A).sum(1).astype(f32), (s.D * s.B).sum(1).astype(f32), (s.A * s.A).sum(1).astype(f32),
            (s.B * s.B).sum(1).astype(f32), (s.A * s.B).sum(1).astype(f32), s.H.astype(f32))
    N = len(s.c)
    m = max(1, int(chunk_bytes / (N * 8)))
    starts = list(range(0, len(P), m))
    done = [0]

    def work(a):
        E[a:a + m] = pref * _huygens_chunk(k, Q[a:a + m], *args)
    workers = min(len(starts), max(1, (os.cpu_count() or 1)))
    if workers > 1:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        ex = ThreadPoolExecutor(workers)
        try:
            futures = [ex.submit(work, a) for a in starts]
            # progress and the abort button are handled in this (the main) thread only
            for f in as_completed(futures):
                f.result()
                done[0] += 1
                if progress:
                    progress(done[0] / len(starts))
                check_abort()
        finally:
            # on abort: drop the chunks not started yet, wait for the running ones (short)
            ex.shutdown(wait=True, cancel_futures=True)
    else:
        for a in starts:
            work(a)
            done[0] += 1
            if progress:
                progress(done[0] / len(starts))
            check_abort()
    return E


class Progress:
    '''FreeCAD's progress bar (status bar) for a long calculation, with a text label'''

    def __init__(self, label, steps=1000):
        self.bar = None
        self.steps = steps
        self.pos = 0
        if _dialog is not None:
            _dialog.stage(label)
            return
        try:
            self.bar = FreeCAD.Base.ProgressIndicator()
            self.bar.start(label, steps)
        except Exception:
            self.bar = None

    def set(self, fraction):
        if _dialog is not None:
            _dialog.set(fraction)
            return
        target = int(max(0.0, min(1.0, fraction)) * self.steps)
        if self.bar is not None:
            try:
                while self.pos < target:
                    self.bar.next()
                    self.pos += 1
            except Exception:
                pass

    def stop(self):
        if self.bar is not None:
            try:
                self.bar.stop()
            except Exception:
                pass
            self.bar = None


def probe_points(P):
    '''a few points that span the set P (its centre and extremes)'''
    if len(P) <= 20:
        return P
    c = P.mean(0)
    idx = {int(np.argmin(((P - c) ** 2).sum(1)))}
    for d in ([1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, -1, 0], [1, 0, 1], [1, 0, -1], [0, 1, 1], [0, 1, -1]):
        proj = P @ np.array(d, float)
        idx.add(int(np.argmin(proj)))
        idx.add(int(np.argmax(proj)))
    return P[sorted(idx)]


def quadtree(evalf, posf, fu, fv, size, mask_fn=None, min_size=0.0, max_levels=12, drop_fn=None):
    """Cells centred at (fu, fv) of side `size` in a 2D parameter space. evalf(fu, fv, su, sv) returns
    (X, D, A, B, c, H, ok) for cells of sides su, sv; posf(fu, fv) returns (X, ok) of points.
    With a mask, cells cut by the aperture edge are split (only along their long sides) until they are
    smaller than min_size on the surface; then they are replaced by their open 4 x 4 sub-cells."""
    out = []
    level = 0
    su = np.full(len(fu), float(size)) if np.ndim(size) == 0 else np.asarray(size, float)
    sv = su.copy()
    final = np.zeros(len(fu), bool)    # last level: keep the open ones, no more splitting
    dmax = None
    while len(fu):
        check_abort()
        X, D, A, B, c, H, ok = evalf(fu, fv, su, sv)
        if drop_fn is not None:
            # cells whose light cannot matter (e.g. it misses the detector by far)
            ok = ok & ~drop_fn(X, D)
        # field strength per area: weak cells need no exact edges
        area = np.linalg.norm(np.cross(A, B), axis=1)
        dens = np.where(ok & (area > 0), np.abs(c) / np.where(area > 0, area, 1), 0)
        if dmax is None:
            dmax = dens.max() if len(dens) else 0
        weak = dens < 1e-3 * dmax
        if mask_fn is None:
            keep = ok
            weight = np.ones(len(fu))
            split = last = np.zeros(len(fu), bool)
        else:
            o0 = mask_fn(X) & ok
            cnt = o0.astype(int)
            for a_, b_ in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                Xc, okc = posf(fu + a_ * su / 2, fv + b_ * sv / 2)
                cnt += np.where(okc, mask_fn(Xc), o0).astype(int)
            needu = np.linalg.norm(A, axis=1) > min_size
            needv = np.linalg.norm(B, axis=1) > min_size
            mixed = (cnt > 0) & (cnt < 5) & ~final
            split = mixed & (needu | needv) & (level < max_levels) & ok & ~weak
            last = mixed & ok & ~split & ~weak  # small enough: replaced by its open 4 x 4 sub-cells
            keep = ok & ~split & ~last & np.where(final, o0, cnt > 0)
            weight = np.where(final, 1.0, cnt / 5.0)
            weight[(cnt == 5) & ~final] = 1.0
        if os.environ.get('WAVE_DEBUG'):
            print('quadtree level %d: %d cells, %d split' % (level, len(fu), split.sum()), flush=True)
        if keep.any():
            out.append(Samples(X[keep], D[keep], A[keep], B[keep], c[keep] * weight[keep], 1.0, 1.0, H[keep]))
        if not (split.any() or last.any()):
            break
        nfu, nfv, nsu, nsv, nfinal = [], [], [], [], []

        def add(sel, offs_u, offs_v, fac_u, fac_v, fin):
            for a_ in offs_u:
                for b_ in offs_v:
                    nfu.append(fu[sel] + a_ * su[sel])
                    nfv.append(fv[sel] + b_ * sv[sel])
                    nsu.append(su[sel] * fac_u)
                    nsv.append(sv[sel] * fac_v)
                    nfinal.append(np.full(sel.sum(), fin))
        both = split & needu & needv
        add(both, (-0.25, 0.25), (-0.25, 0.25), 0.5, 0.5, False)
        add(split & needu & ~needv, (-0.25, 0.25), (0.0,), 0.5, 1.0, False)
        add(split & ~needu & needv, (0.0,), (-0.25, 0.25), 1.0, 0.5, False)
        q = (-0.375, -0.125, 0.125, 0.375)
        add(last, q, q, 0.25, 0.25, True)
        fu, fv, su, sv, final = (np.concatenate(x) for x in (nfu, nfv, nsu, nsv, nfinal))
        level += 1
    return Samples.concat(out)


# ======================================================================== source
class BeamSource:
    '''Gaussian beam parameters in the beam's local frame (x = propagation, y, z transverse)'''

    def __init__(self, beam):
        self.beam = beam
        self.worker = beam.Proxy
        self.lam0 = beam.Wavelength * 1e-6
        self.axes = {}
        for a in ('Y', 'Z'):
            w0, zw, theta = self.worker.sourceWaist(beam, a)
            self.axes[a] = dict(w0=w0, zw=zw, theta=theta, zr=w0 / theta)
        self.m2 = max(beam.M2Y, beam.M2Z)

    def width_at(self, a, z):
        ax = self.axes[a]
        return ax['w0'] * math.sqrt(1 + ((z - ax['zw']) / ax['zr']) ** 2)

    def radius_at(self, a, z):
        ax = self.axes[a]
        dz = z - ax['zw']
        if abs(dz) < 1e-15:
            return math.inf
        return dz * (1 + (ax['zr'] / dz) ** 2)

    def grid(self, n, first_surface_distance, force_near=False):
        '''coarse grid of source rays: positions and directions in the beam's local frame, the optical
        path at the start (wavefront phase), the power density rho per unit grid parameter'''
        far = not force_near and all(abs(first_surface_distance - self.axes[a]['zw']) > 10 * self.axes[a]['zr']
                                     for a in ('Y', 'Z'))
        warn = []
        if not far and not force_near and not all(self.axes[a]['zr'] > 3 * abs(first_surface_distance - self.axes[a]['zw'])
                                                  or abs(first_surface_distance - self.axes[a]['zw']) > 10 * self.axes[a]['zr']
                                                  for a in ('Y', 'Z')):
            warn.append(translate('Wave', 'The first optical surface is a few Rayleigh ranges from the source waist: '
                                  'the source sampling is approximate there.'))
        if far:
            # the beam is sampled by its angular spectrum: rays leave the waist(s) with a Gaussian
            # angular distribution, power per solid angle ~ exp(-2 (theta/theta0)^2)
            ty0 = math.tan(min(TRUNCATION * self.axes['Y']['theta'], 1.4))
            tz0 = math.tan(min(TRUNCATION * self.axes['Z']['theta'], 1.4))
            u = np.linspace(-ty0, ty0, n)
            v = np.linspace(-tz0, tz0, n)

            def rho_fn(U, V):
                return np.exp(-2 * (np.arctan(U) / self.axes['Y']['theta']) ** 2
                              - 2 * (np.arctan(V) / self.axes['Z']['theta']) ** 2) / (1 + U ** 2 + V ** 2) ** 1.5
            U, V = np.meshgrid(u, v, indexing='ij')
            zy, zz = self.axes['Y']['zw'], self.axes['Z']['zw']
            pos = np.stack([np.zeros_like(U), -U * zy, -V * zz], -1)
            dirs = unit(np.stack([np.ones_like(U), U, V], -1))
            opl0 = -zy * (np.sqrt(1 + U ** 2) - 1) - zz * (np.sqrt(1 + V ** 2) - 1)
            mask = (U / ty0) ** 2 + (V / tz0) ** 2 <= 1.0 + 1e-9
            mode = 'far'
        else:
            wy, wz = self.width_at('Y', 0.0), self.width_at('Z', 0.0)
            ry, rz = self.radius_at('Y', 0.0), self.radius_at('Z', 0.0)
            u = np.linspace(-TRUNCATION * wy, TRUNCATION * wy, n)
            v = np.linspace(-TRUNCATION * wz, TRUNCATION * wz, n)

            def rho_fn(U, V):
                return np.exp(-2 * (U / wy) ** 2 - 2 * (V / wz) ** 2)
            U, V = np.meshgrid(u, v, indexing='ij')
            # rays perpendicular to the (astigmatic) wavefront; the wavefront is the reference phase
            sy = 0 if math.isinf(ry) else 1 / ry
            sz = 0 if math.isinf(rz) else 1 / rz
            pos = np.stack([np.zeros_like(U), U, V], -1)
            dirs = unit(np.stack([np.ones_like(U), U * sy, V * sz], -1))
            # a plane point off the axis is ahead of a diverging wavefront by y²/2R
            opl0 = (U ** 2 * sy + V ** 2 * sz) / 2
            mask = (U / (TRUNCATION * wy)) ** 2 + (V / (TRUNCATION * wz)) ** 2 <= 1.0 + 1e-9
            mode = 'near'
        rho = rho_fn(U, V)
        du, dv = u[1] - u[0], v[1] - v[0]
        # normalisation: total power of the (untruncated) beam = 1
        fine = np.linspace(-1, 1, 801)
        FU, FV = np.meshgrid(fine * u[-1] * 1.6, fine * v[-1] * 1.6, indexing='ij')
        norm = rho_fn(FU, FV).sum() * (FU[1, 0] - FU[0, 0]) * (FV[0, 1] - FV[0, 0])
        if self.m2 > 1.0001:
            warn.append(translate('Wave', 'M² > 1: the wave calculation uses a coherent Gaussian beam with the same '
                                  'waist and divergence (a real multimode beam is partially coherent).'))

        def rho_idx(fu, fv):
            return rho_fn(u[0] + fu * du, v[0] + fv * dv)
        return dict(n=n, u=u, v=v, du=du, dv=dv, pos=pos, dirs=dirs, opl0=opl0, rho=rho, mask=mask,
                    rho_fn=rho_idx, norm=norm, mode=mode, warnings=warn)


# ======================================================================== tracing
def trace_ray(worker, beam, pos_local, dir_local, opl0):
    '''trace one ray; returns its segments as dicts: a, b, n, T (energy fraction), label (object hit at b),
    opl (optical path at a), path (labels of the objects hit before a), len, parent'''
    worker._seglog = []
    try:
        worker.traceOne(beam, Vector(*pos_local), Vector(*dir_local))
        log = worker._seglog
    finally:
        worker._seglog = None
    segs = []
    e0 = getattr(beam, 'SourceEnergy', 100.0) or 100.0
    for (a, b, n, energy, label) in log:
        start_opl, path, parent = opl0, (), None
        for k in range(len(segs) - 1, -1, -1):
            if (segs[k]['b'] - a).Length < 1e-9:
                parent = segs[k]
                break
        if parent:
            start_opl = parent['opl'] + parent['n'] * parent['len']
            path = parent['path'] + ((parent['label'] or ''),)
        segs.append(dict(a=a, b=b, n=n, T=energy / e0, label=label, opl=start_opl, path=path, len=(b - a).Length,
                         parent=parent))
    return segs


class RayGrid:
    '''Rays of one path (same sequence of objects) in the detector region, on the coarse source grid'''

    def __init__(self, src, n_medium, lam0):
        nn = src['n']
        self.src = src
        self.S = np.zeros((nn, nn, 3))
        self.D = np.zeros((nn, nn, 3))
        self.opl = np.zeros((nn, nn))
        self.T = np.zeros((nn, nn))
        self.L = np.zeros((nn, nn))
        self.valid = np.zeros((nn, nn), bool)
        self.n = n_medium
        self.lam0 = lam0
        self.k0 = 2 * math.pi / lam0

    def add(self, i, j, seg):
        a, b = vec(seg['a']), vec(seg['b'])
        self.S[i, j] = a
        self.D[i, j] = unit(b - a)
        self.opl[i, j] = seg['opl']
        self.T[i, j] = seg['T']
        self.L[i, j] = seg['len']
        self.valid[i, j] = True

    def power(self):
        return (self.src['rho'] * self.T * self.valid).sum() * self.src['du'] * self.src['dv'] / self.src['norm']

    def at_plane(self, p0, N):
        '''coarse ray crossings of a plane: X, OPL, valid'''
        dn = (self.D * N).sum(-1)
        t = ((p0 - self.S) * N).sum(-1) / np.where(np.abs(dn) < 1e-12, 1e-12, dn)
        ok = self.valid & (t >= -TOL) & (t <= self.L + TOL) & (dn > 1e-6)
        X = self.S + self.D * t[..., None]
        return X, self.opl + self.n * t, ok

    def curvature(self, p0, N, probes):
        """largest second difference of the total phase (beam + wavelet to the probe points) around
        each coarse cell (nn-1, nn-1), in rad"""
        X, opl, ok = self.at_plane(p0, N)
        k = self.k0 * self.n
        nn = self.src['n']
        node = np.zeros((nn, nn))
        for P in probes:
            phi = self.k0 * opl + k * np.linalg.norm(X - P, axis=-1)
            d = np.zeros((nn, nn))
            m = ok[2:, :] & ok[1:-1, :] & ok[:-2, :]
            d[1:-1, :] = np.where(m, np.abs(phi[2:, :] - 2 * phi[1:-1, :] + phi[:-2, :]), 0)
            m = ok[:, 2:] & ok[:, 1:-1] & ok[:, :-2]
            d[:, 1:-1] = np.maximum(d[:, 1:-1], np.where(m, np.abs(phi[:, 2:] - 2 * phi[:, 1:-1] + phi[:, :-2]), 0))
            m = ok[1:, 1:] & ok[1:, :-1] & ok[:-1, 1:] & ok[:-1, :-1]
            dx = np.where(m, np.abs(phi[1:, 1:] - phi[1:, :-1] - phi[:-1, 1:] + phi[:-1, :-1]), 0)
            d[:-1, :-1] = np.maximum(d[:-1, :-1], dx)
            node = np.maximum(node, d)
        cell = np.maximum(np.maximum(node[:-1, :-1], node[1:, :-1]), np.maximum(node[:-1, 1:], node[1:, 1:]))
        # a cell next to the edge of the grid: use the neighbouring value
        return cell

    def refinement(self, p0, N, probes, eps=0.6, rmin=2, rmax=32, budget=None):
        """sub-cells per coarse cell (array) so that the total phase is close to linear inside each sub-cell;
        returns (r per cell, largest remaining phase curvature per sub-cell, weighted by power)"""
        cell = self.curvature(p0, N, probes)
        budget = budget or MAX_SAMPLES
        w = self.src['rho'] * self.T * self.valid
        cw = (w[:-1, :-1] + w[1:, :-1] + w[:-1, 1:] + w[1:, 1:]) / 4
        used = self.valid[:-1, :-1] | self.valid[1:, :-1] | self.valid[:-1, 1:] | self.valid[1:, 1:]
        # cells that carry little power need not be sampled as finely (their aliasing noise is weak)
        cap = np.full(cell.shape, rmax)
        if cw.max() > 0:
            rel = cw / cw.max()
            cap = np.where(rel < 1e-2, max(rmin, min(rmax, 12)), cap)
            cap = np.where(rel < 1e-4, max(rmin, min(rmax, 4)), cap)
        while True:
            r = np.minimum(np.clip(np.ceil(np.sqrt(cell / eps)), rmin, rmax), cap).astype(int)
            if (r[used] ** 2).sum() <= budget or eps > 1e3:
                break
            eps *= 1.3
        rest = cell / r ** 2
        # report the curvature left in the cells that carry noticeable power
        strong = used & (cw > 1e-3 * cw.max()) if cw.max() > 0 else used
        worst = rest[strong].max() if strong.any() else 0.0
        return r, worst

    def cell_size(self, p0, N):
        '''typical size of a coarse cell on the plane'''
        X, _, ok = self.at_plane(p0, N)
        d = []
        for a, b in ((X[1:, :], X[:-1, :]), (X[:, 1:], X[:, :-1])):
            m = (ok[1:, :] & ok[:-1, :]) if a.shape[0] != X.shape[0] else (ok[:, 1:] & ok[:, :-1])
            if m.any():
                d.append(np.median(np.linalg.norm(a - b, axis=-1)[m]))
        return max(d) if d else 0.0

    def jacobian(self, p0, N, e, f):
        '''2 x 2 derivative of the plane coordinates (along e, f) of the rays with respect to the grid
        indices, at every node (nan where the neighbours are missing)'''
        X, _, ok = self.at_plane(p0, N)
        xy = np.stack([X @ e, X @ f], -1)
        nn = self.src['n']
        J = np.full((nn, nn, 2, 2), np.nan)
        for axis in (0, 1):
            # central differences, one sided at the borders of the valid region
            fwd = np.full((nn, nn, 2), np.nan)
            bwd = np.full((nn, nn, 2), np.nan)
            if axis == 0:
                m = ok[1:, :] & ok[:-1, :]
                diff = np.where(m[..., None], xy[1:, :] - xy[:-1, :], np.nan)
                fwd[:-1, :] = diff
                bwd[1:, :] = diff
            else:
                m = ok[:, 1:] & ok[:, :-1]
                diff = np.where(m[..., None], xy[:, 1:] - xy[:, :-1], np.nan)
                fwd[:, :-1] = diff
                bwd[:, 1:] = diff
            d = np.where(np.isnan(fwd), bwd, np.where(np.isnan(bwd), fwd, (fwd + bwd) / 2))
            J[..., :, axis] = d
        J[~ok] = np.nan
        return J

    def samples(self, p0, N, r, cells=None, mask_fn=None, min_size=0.0, extra_opl=None, drop_fn=None):
        '''field samples on the plane (p0, N): each coarse cell split into r x r cells, cells cut by
        the mask edge split further. extra_opl: optical path added per ray (e.g. phase jumps at foci)'''
        X, opl, ok = self.at_plane(p0, N)
        if extra_opl is not None:
            opl = opl + extra_opl
        nn = self.src['n']
        F = np.concatenate([X, self.D, opl[..., None], self.T[..., None]], -1)
        FX = np.ascontiguousarray(X)
        src = self.src
        k0, n = self.k0, self.n

        def evalf(fu, fv, su, sv):
            val, dfu, dfv, good = interpolate(F, ok, fu, fv)
            Xf = val[:, 0:3]
            Df = unit(val[:, 3:6])
            A = dfu[:, 0:3] * su[:, None]
            B = dfv[:, 0:3] * sv[:, None]
            cr = np.cross(dfu[:, 0:3], dfv[:, 0:3])
            perp = np.abs((cr * Df).sum(1))                 # ray tube cross section per unit parameter area
            onplane = np.abs(cr @ N)                       # area on the plane per unit parameter area
            T = np.clip(val[:, 7], 0, None)
            irr = src['rho_fn'](fu, fv) * T / src['norm'] * src['du'] * src['dv'] / np.where(perp > 0, perp, 1)
            c = np.sqrt(irr) * onplane * su * sv * np.exp(1j * np.mod(k0 * val[:, 6], 2 * math.pi))
            good &= (perp > 0) & (irr > 0)
            # phase curvature across the cell from the change of the ray direction
            kn = k0 * n
            dDu = dfu[:, 3:6] * su[:, None]
            dDv = dfv[:, 3:6] * sv[:, None]
            H = np.stack([kn * (dDu * A).sum(1), kn * 0.5 * ((dDu * B).sum(1) + (dDv * A).sum(1)), kn * (dDv * B).sum(1)], -1)
            return Xf, Df, A, B, c, H, good

        def posf(fu, fv):
            val, _, _, good = interpolate(FX, ok, fu, fv)
            return val, good
        if cells is None:
            ci, cj = np.meshgrid(np.arange(nn - 1), np.arange(nn - 1), indexing='ij')
            m = ok[:-1, :-1] | ok[1:, :-1] | ok[:-1, 1:] | ok[1:, 1:]
            ci, cj = ci[m], cj[m]
        else:
            ci, cj = cells
        rc = r[ci, cj] if np.ndim(r) else np.full(len(ci), int(r))
        fus, fvs, sizes = [], [], []
        for rr in np.unique(rc):
            sel = rc == rr
            sub = (np.arange(rr) + 0.5) / rr
            a, b = np.meshgrid(sub, sub, indexing='ij')
            fus.append((ci[sel][:, None] + a.ravel()[None, :]).ravel())
            fvs.append((cj[sel][:, None] + b.ravel()[None, :]).ravel())
            sizes.append(np.full(len(fus[-1]), 1.0 / rr))
        fu, fv, size = np.concatenate(fus), np.concatenate(fvs), np.concatenate(sizes)
        s = quadtree(evalf, posf, fu, fv, size, mask_fn, min_size, drop_fn=drop_fn)
        if s is not None:
            s.n, s.lam0 = self.n, self.lam0
            s.plane = (p0, N)
        return s


# ======================================================================== apertures
class Aperture:
    '''A solid (or face / wire) that blocks the light, projected onto a plane perpendicular to the beam'''

    def __init__(self, obj, p_chief, D_chief):
        self.obj = obj
        shape = obj.Shape.copy()
        try:
            shape.transformShape(obj.getGlobalPlacement().multiply(obj.Placement.inverse()).Matrix)
        except Exception:
            pass
        bb = shape.BoundBox
        self.N = unit(np.asarray(D_chief, float))
        depth = [float((vec(v.Point) - p_chief).dot(self.N)) for v in shape.Vertexes] or \
            [float((vec(bb.Center) - p_chief).dot(self.N))]
        lo, hi = min(depth), max(depth)
        self.p0 = p_chief + self.N * (lo + hi) / 2
        self.thickness = hi - lo
        self.e1, self.e2 = plane_basis(self.N)
        # a thick aperture is projected onto its mid plane: a point is open only if it is open in every
        # cross section through the thickness (tapered slits, knife edges)
        self.sections = []
        if shape.Solids:
            span = hi - lo
            levels = [span * (f - 0.5) for f in (0.02, 0.25, 0.5, 0.75, 0.98)] if span > 1e-9 else [0.0]
            for lev in levels:
                polys = self.polygonsOf(shape.slice(Vector(*self.N), float(self.N.dot(self.p0)) + lev), bb)
                if polys:
                    self.sections.append(polys)
        else:
            polys = self.polygonsOf(shape.Wires, bb)
            if polys:
                self.sections.append(polys)
        if not self.sections:
            raise WaveError(translate('Wave', 'Aperture %s does not cross the beam') % obj.Label)
        self.polygons = [p for sec in self.sections for p in sec]
        # smallest feature: the smallest extent of a contour
        self.feature = max(min(min(np.ptp(p[:, 0]), np.ptp(p[:, 1])) for p in self.polygons), 1e-6)

    def polygonsOf(self, wires, bb):
        out = []
        for w in wires:
            pts = np.array([[p.x, p.y, p.z] for p in w.discretize(Deflection=max(bb.DiagonalLength * 2e-5, 1e-7))])
            if len(pts) >= 3:
                rel = pts - self.p0
                out.append(np.stack([rel @ self.e1, rel @ self.e2], -1))
        return out

    def open(self, X):
        rel = X - self.p0
        pts = np.stack([rel @ self.e1, rel @ self.e2], -1)
        blocked = np.zeros(len(pts), bool)
        for sec in self.sections:
            blocked |= points_in_polygons(pts, sec)
        return ~blocked

    def distance(self, p_chief):
        return float((self.p0 - p_chief).dot(self.N))


# ======================================================================== the calculation
_TRACE_CACHE = {}


def _props(obj):
    out = []
    for name in obj.PropertiesList:
        if name in ('Shape', 'Proxy', 'ExpressionEngine', 'Label2', 'Visibility') or \
                name.startswith(('HitsFrom', 'HitCoordsFrom', 'EnergyFrom', 'WavelengthsFrom')):
            continue
        try:
            if obj.getGroupOfProperty(name) in ('GaussianBeamResults', 'Statistics'):
                continue
            v = getattr(obj, name)
        except Exception:
            continue
        if hasattr(v, 'Name') and hasattr(v, 'Document'):
            v = v.Name
        elif isinstance(v, (list, tuple)):
            v = [x.Name if hasattr(x, 'Name') and hasattr(x, 'Document') else x for x in v]
        v = str(v)
        if ' at 0x' in v:       # objects without a stable text form (e.g. ShapeMaterial)
            continue
        out.append((name, v))
    return tuple(out)


def shape_fingerprint(obj):
    '''stable between sessions: global position, size and amount of the shape'''
    try:
        import Ray
        sh = obj.Shape if hasattr(obj, 'Shape') else Part.getShape(obj)
        # the exact box: shape.BoundBox depends on whether the shape has been displayed
        bb = Ray.exactBoundBox(sh)
        return (str(obj.getGlobalPlacement()), round(bb.XMin, 6), round(bb.YMin, 6), round(bb.ZMin, 6),
                round(bb.XMax, 6), round(bb.YMax, 6), round(bb.ZMax, 6), round(sh.Area, 6),
                round(sh.Volume, 6) if sh.Solids else 0.0, len(sh.Faces), len(sh.Edges))
    except Exception:
        return (obj.Name,)


def optics_signature(cache, beam):
    '''changes whenever the optics or the beam change; the same in every session'''
    import hashlib
    sig = [_props(beam), str(beam.getGlobalPlacement())]
    for optobj, matrix, _inv, parts in cache:
        sig.append((optobj.Name, str(matrix), _props(optobj), tuple(shape_fingerprint(b) for b in optobj.Base)))
    return hashlib.md5(repr(sig).encode('utf-8')).hexdigest()


class WaveCalculation:
    def __init__(self, beam, pupil_rays=41, apertures=(), log=None, skip=()):
        self.beam = beam
        self.skip = set(skip)
        self.worker = beam.Proxy
        self.pupil_rays = int(pupil_rays)
        self.apertures = [a for a in apertures]
        self.warnings = []
        self.info = []
        self.log = log or (lambda msg: FreeCAD.Console.PrintMessage('Wave optics: %s\n' % msg))
        self.src = BeamSource(beam)
        self.lam0 = self.src.lam0
        self.traced = None

    def warn(self, msg):
        if msg not in self.warnings:
            self.warnings.append(msg)
            FreeCAD.Console.PrintWarning('Wave optics: %s\n' % msg)

    # ---------------------------------------------------------------- tracing
    def trace(self, force_near=False):
        w, beam = self.worker, self.beam
        skip = set(self.skip)
        for a in self.apertures:
            skip.add(a.Name)
        w._opticsCache = w.buildOpticsCache(beam, skip)
        key = (beam.Document.Name, beam.Name, self.pupil_rays, frozenset(skip), force_near,
               optics_signature(w._opticsCache, beam))
        if key in _TRACE_CACHE:
            w.__dict__.pop('_opticsCache', None)
            self.traced = _TRACE_CACHE[key]
            for m in self.traced[1]['warnings']:
                self.warn(m)
            self.log(translate('Wave', 'using the rays traced before (the optics did not change)'))
            return self.traced
        w._helperRays = True
        try:
            chief = trace_ray(w, beam, (0, 0, 0), (1, 0, 0), 0.0)
            first = chief[0]['len'] if chief else 0.0
            near = force_near or not chief or chief[0]['label'] is None
            grid = self.src.grid(self.pupil_rays, first, near)
            for m in grid['warnings']:
                self.warn(m)
            nn = grid['n']
            rays = {}
            t0 = time.perf_counter()
            todo = [(i, j) for i in range(nn) for j in range(nn) if grid['mask'][i, j]]
            bar = Progress(translate('Wave', 'Wave optics: tracing %d rays') % len(todo))
            for k, (i, j) in enumerate(todo):
                rays[(i, j)] = trace_ray(w, beam, grid['pos'][i, j], grid['dirs'][i, j], grid['opl0'][i, j])
                bar.set((k + 1) / len(todo))
                if k == 19 and len(todo) > 200:
                    eta = (time.perf_counter() - t0) / 20 * len(todo)
                    self.log(translate('Wave', 'tracing %d rays, about %.0f s') % (len(todo), eta))
            bar.stop()
            self.log(translate('Wave', 'traced %d rays in %.1f s (%s field sampling of the source)')
                     % (len(todo), time.perf_counter() - t0, grid['mode']))
        finally:
            w._helperRays = False
            w.__dict__.pop('_opticsCache', None)
            if 'bar' in locals():
                bar.stop()
        self.traced = (chief, grid, rays)
        while len(_TRACE_CACHE) >= 4:
            _TRACE_CACHE.pop(next(iter(_TRACE_CACHE)))
        _TRACE_CACHE[key] = self.traced
        return self.traced

    # ---------------------------------------------------------------- region
    def region(self, ref_point, ref_normal, reach):
        '''ray grids of all paths that cross the reference plane within `reach` of ref_point,
        and the chief ray segment there'''
        chief, grid, rays = self.traced
        p0, N = np.asarray(ref_point, float), unit(np.asarray(ref_normal, float))

        def crossing(segs):
            out = []
            crossed = set()
            for s in segs:
                if s['parent'] is not None and id(s['parent']) in crossed:
                    crossed.add(id(s))
                    continue
                sa = (vec(s['a']) - p0).dot(N)
                sb = (vec(s['b']) - p0).dot(N)
                if sa <= TOL and sb >= -TOL and sb > sa:
                    out.append(s)
                    crossed.add(id(s))
            return out
        cs = crossing(chief)
        chief_seg = max(cs, key=lambda s: s['T']) if cs else None
        groups = {}
        for (i, j), segs in rays.items():
            for s in crossing(segs):
                key = (s['path'], round(s['n'], 9))
                if key not in groups:
                    groups[key] = RayGrid(grid, s['n'], self.lam0)
                    groups[key].path = s['path']
                groups[key].add(i, j, s)
        out = []
        for g in groups.values():
            if g.valid.sum() < 4:
                continue
            X, _, ok = g.at_plane(p0, N)
            if not ok.any():
                continue
            near = np.linalg.norm(X[ok] - p0, axis=-1).min()
            if near > reach:
                continue
            out.append(g)
        out.sort(key=lambda g: -g.power())
        total = sum(g.power() for g in out) or 1
        out = [g for g in out if g.power() > 1e-6 * total]
        return chief_seg, out

    # ---------------------------------------------------------------- propagation
    def launch_plane(self, g):
        '''plane just after the last surface of the path, perpendicular to the mean ray'''
        w = g.src['rho'] * g.T * g.valid
        S = g.S[g.valid]
        Dm = unit((g.D * w[..., None]).sum((0, 1)))
        depth = ((S - S.mean(0)) @ Dm).max()
        return S.mean(0) + Dm * (depth + 1e-6), Dm

    def sin_spread(self, D, N, q=None):
        '''largest (or q-th percentile) sine of the angle between the directions D and N'''
        t = D - np.outer(D @ N, N)
        if not len(D):
            return 0.0
        n = np.linalg.norm(t, axis=1)
        return float(np.percentile(n, q)) if q else float(n.max())

    def launch_samples(self, g, targets, share=1.0):
        '''share: this path's fraction of the light; weak paths get fewer samples'''
        p0, N = self.launch_plane(g)
        probes = probe_points(targets)
        r, worst = g.refinement(p0, N, probes, budget=int(MAX_SAMPLES * min(1.0, max(0.05, 20 * share))))
        if worst > 2.0:
            self.warn(translate('Wave', 'Field sampling is coarse for this detector (phase curvature up to %.1f rad per '
                                'cell where the beam is strong): increase PupilRays, or reduce the detector size') % worst)
        s = g.samples(p0, N, r)
        if s is None:
            return None
        self.log(translate('Wave', 'launch plane: %d samples (refinement %d to %d per ray cell)')
                 % (len(s), r[g.valid[:-1, :-1]].min() if g.valid[:-1, :-1].any() else 0, r.max()))
        return s

    def foci_between(self, g, plane_a, plane_b):
        '''number of foci (0, 1, 2: line foci of the two principal directions) each ray passes between
        the planes (Maslov index; each one shifts the phase by -pi/2), and the fraction of the power
        that is close to a focus at plane_b (where the ray field is not valid)'''
        ea, fa = plane_basis(plane_a[1])
        eb, fb = plane_basis(plane_b[1], hint=ea)
        Ja = g.jacobian(plane_a[0], plane_a[1], ea, fa)
        Jb = g.jacobian(plane_b[0], plane_b[1], eb, fb)
        nn = g.src['n']
        index = np.zeros((nn, nn), int)
        good = ~(np.isnan(Ja).any((-1, -2)) | np.isnan(Jb).any((-1, -2)))
        detA = Ja[..., 0, 0] * Ja[..., 1, 1] - Ja[..., 0, 1] * Ja[..., 1, 0]
        good &= np.abs(np.nan_to_num(detA)) > 0
        if not good.any():
            return index, 1.0
        A = Ja[good]
        inv = np.stack([np.stack([A[:, 1, 1], -A[:, 0, 1]], -1), np.stack([-A[:, 1, 0], A[:, 0, 0]], -1)], -2) \
            / detA[good][:, None, None]
        M = Jb[good] @ inv
        tr = M[:, 0, 0] + M[:, 1, 1]
        det = M[:, 0, 0] * M[:, 1, 1] - M[:, 0, 1] * M[:, 1, 0]
        disc = tr * tr - 4 * det
        sq = np.sqrt(np.maximum(disc, 0))
        l1, l2 = (tr + sq) / 2, (tr - sq) / 2
        idx = np.where(disc >= 0, (l1 < 0).astype(int) + (l2 < 0).astype(int), np.where(tr > 0, 0, 2))
        index[good] = idx
        # close to a focus: the ray tube is much narrower in one direction than typical
        w = (g.src['rho'] * g.T)[good]
        # (stretch of the ray tube relative to the first plane)
        smin = np.where(disc >= 0, np.minimum(np.abs(l1), np.abs(l2)), np.sqrt(np.abs(det)))
        near = smin < 0.05
        frac = float(w[near].sum() / max(w.sum(), 1e-300))
        return index, frac

    def caustic_between(self, g, plane_a, plane_b):
        '''True if the ray mapping folds (a focus) between two planes'''
        Xa, _, oka = g.at_plane(*plane_a)
        Xb, _, okb = g.at_plane(*plane_b)
        ok = oka & okb
        ea, fa = plane_basis(plane_a[1])
        eb, fb = plane_basis(plane_b[1], hint=ea)

        def areas(X, e, f):
            x, y = X @ e, X @ f
            return (x[1:, :-1] - x[:-1, :-1]) * (y[:-1, 1:] - y[:-1, :-1]) - (y[1:, :-1] - y[:-1, :-1]) * (x[:-1, 1:] - x[:-1, :-1])
        A, B = areas(Xa, ea, fa), areas(Xb, eb, fb)
        cell_ok = ok[1:, :-1] & ok[:-1, :-1] & ok[:-1, 1:]
        if not cell_ok.any():
            return True
        ratio = (B / np.where(A == 0, 1e-300, A))[cell_ok]
        return bool((ratio <= 0).any() or np.abs(ratio).min() < 0.05)

    def edge_size(self, D, ap, targets):
        '''size to which cells cut by an aperture edge are refined'''
        rel = targets - ap.p0
        dist = np.abs(rel @ ap.N).min() if len(targets) else 1.0
        lateral = np.linalg.norm(rel - np.outer(rel @ ap.N, ap.N), axis=1).max() if len(targets) else 0.0
        sin_t = self.sin_spread(D, ap.N, 99) + lateral / math.hypot(lateral, max(dist, 1e-9))
        # the last cells are split 4 x 4, so the edge is placed to a quarter of this
        return max(min(self.lam0 / max(sin_t, 1e-3), ap.feature / 40), ap.feature / 2000)

    def window(self, ap, targets, n):
        '''weight (1 inside, smooth taper to 0) of light at X going along D: where it lands on the plane of
        the targets, relative to their extent plus a margin of several Fresnel zones'''
        if len(targets) < 2:
            return None
        tp0 = targets.mean(0)
        dist = float((tp0 - ap.p0) @ ap.N)
        if dist <= 0:
            return None
        rel = targets - tp0
        tx, ty = rel @ ap.e1, rel @ ap.e2
        margin = 12 * math.sqrt(self.lam0 * dist / n) + 0.05 * max(np.ptp(tx), np.ptp(ty))

        def weight(X, D):
            dn = np.maximum(D @ ap.N, 1e-9)
            t = ((tp0 - X) @ ap.N) / dn
            L = X + D * t[:, None] - tp0
            lx, ly = L @ ap.e1, L @ ap.e2
            # distance outside the targets' box, in units of the margin
            ox = np.maximum(np.maximum(tx.min() - lx, lx - tx.max()), 0) / margin
            oy = np.maximum(np.maximum(ty.min() - ly, ly - ty.max()), 0) / margin
            o = np.hypot(ox, oy)
            return np.where(o <= 0.5, 1.0, np.where(o >= 1, 0.0, np.cos((o - 0.5) * math.pi) ** 2))
        return weight

    def aperture_from_rays(self, g, ap, targets, extra_opl=None):
        '''geometric field on the aperture plane, masked by the aperture'''
        X, _, ok = g.at_plane(ap.p0, ap.N)
        if not ok.any():
            return None
        openc = np.zeros(ok.shape, bool)
        openc[ok] = ap.open(X[ok])
        # classify the coarse ray cells: fully open, fully blocked, or crossed by an edge of the aperture
        rel = X - ap.p0
        xy = np.stack([rel @ ap.e1, rel @ ap.e2], -1)
        quad = np.stack([xy[:-1, :-1], xy[1:, :-1], xy[1:, 1:], xy[:-1, 1:]], 2)          # (n-1, n-1, 4, 2)
        qok = np.stack([ok[:-1, :-1], ok[1:, :-1], ok[1:, 1:], ok[:-1, 1:]], 2)
        qopen = np.stack([openc[:-1, :-1], openc[1:, :-1], openc[1:, 1:], openc[:-1, 1:]], 2)
        anyok = qok.any(2)
        big = np.where(qok[..., None], quad, np.nan)
        lo = np.nanmin(np.where(anyok[..., None, None], big, 0), axis=2)
        hi = np.nanmax(np.where(anyok[..., None, None], big, 0), axis=2)
        segs = []
        for poly in ap.polygons:
            a, b = poly, np.roll(poly, -1, axis=0)
            segs.append(np.concatenate([np.minimum(a, b), np.maximum(a, b)], 1))
        segs = np.concatenate(segs)
        ci, cj = np.nonzero(anyok)
        L, H_ = lo[ci, cj], hi[ci, cj]
        crossed = np.zeros(len(ci), bool)
        for a in range(0, len(segs), 2000):
            sg = segs[a:a + 2000]
            crossed |= ((sg[None, :, 0] <= H_[:, None, 0]) & (sg[None, :, 2] >= L[:, None, 0]) &
                        (sg[None, :, 1] <= H_[:, None, 1]) & (sg[None, :, 3] >= L[:, None, 1])).any(1)
        some_open = (qopen & qok)[ci, cj].any(1)
        partial = ~qok[ci, cj].all(1)
        keep = crossed | some_open | partial
        # only light that can reach the targets matters: the window around the targets (as seen along the
        # rays) plus a margin of several Fresnel zones; light far outside only adds weak diffraction tails
        window = self.window(ap, targets, g.n)
        if window is not None:
            inwin = np.zeros(ok.shape, bool)
            inwin[ok] = window(X[ok], g.D[ok]) > 0
            qwin = np.stack([inwin[:-1, :-1], inwin[1:, :-1], inwin[1:, 1:], inwin[:-1, 1:]], 2)
            keep &= qwin[ci, cj].any(1)
        ci, cj, crossed = ci[keep], cj[keep], crossed[keep]
        if not len(ci):
            return None
        cells = (ci, cj)
        probes = probe_points(targets)
        r, worst = g.refinement(ap.p0, ap.N, probes)
        # cells crossed by an edge: fine enough to resolve the aperture's smallest feature
        csize = np.linalg.norm(H_[keep] - L[keep], axis=1) / math.sqrt(2)
        need = np.clip(np.ceil(csize / (ap.feature / 4)), 2, 64).astype(int)
        r = r.copy()
        r[ci[crossed], cj[crossed]] = np.maximum(r[ci[crossed], cj[crossed]], need[crossed])
        min_size = self.edge_size(g.D[ok & inwin] if window is not None and (ok & inwin).any() else g.D[ok], ap, targets)
        drop = (lambda X_, D_: window(X_, D_) <= 0) if window is not None else None
        s = g.samples(ap.p0, ap.N, r, cells=cells, mask_fn=ap.open, min_size=min_size, extra_opl=extra_opl, drop_fn=drop)
        if s is None:
            return None
        if window is not None:
            w = window(s.X, s.D)
            sel = w > 0
            s = Samples(s.X[sel], s.D[sel], s.A[sel], s.B[sel], s.c[sel] * w[sel], s.n, s.lam0, s.H[sel])
            s.plane = (ap.p0, ap.N)
        self.log(translate('Wave', 'aperture %s: %d samples (ray field, refinement up to %d, edges to %s)')
                 % (ap.obj.Label, len(s), r.max(), fmt_len(min_size)))
        return s

    def aperture_by_huygens(self, s, ap, targets):
        '''field on a grid over the aperture plane by a Huygens step from s, masked by the aperture'''
        k = 2 * math.pi * s.n / self.lam0
        # footprint of the field on the aperture plane: geometric projection + diffraction margin
        dn = np.maximum(s.D @ ap.N, 1e-9)
        t = ((ap.p0 - s.X) @ ap.N) / dn
        proj = s.X + s.D * t[:, None] - ap.p0
        x, y = proj @ ap.e1, proj @ ap.e2
        w = np.abs(s.c)
        sig = w > w.max() * 1e-3
        x, y = x[sig], y[sig]
        sin_t = max(self.sin_spread(s.D[sig], ap.N), 1e-4)
        spot = self.lam0 / (math.pi * s.n * sin_t)
        margin = 4 * spot + 0.05 * max(np.ptp(x), np.ptp(y))
        x0, x1 = x.min() - margin, x.max() + margin
        y0, y1 = y.min() - margin, y.max() + margin
        # nodes resolve the focal spot and the aperture; between nodes the field is interpolated
        h = min(self.lam0 / (4 * s.n * min(sin_t, 1.0)), spot / 3, ap.feature / 8)
        h = max(h, (x1 - x0) / MAX_GRID, (y1 - y0) / MAX_GRID)
        nx = int(math.ceil((x1 - x0) / h)) + 1
        ny = int(math.ceil((y1 - y0) / h)) + 1
        if (x1 - x0) / MAX_GRID >= h * 0.999 or (y1 - y0) / MAX_GRID >= h * 0.999:
            self.warn(translate('Wave', 'Aperture %s: the field on its plane is sampled with the maximum grid; '
                                'diffraction details may be under-resolved') % ap.obj.Label)
        gx = x0 + np.arange(nx) * h
        gy = y0 + np.arange(ny) * h
        GX, GY = np.meshgrid(gx, gy, indexing='ij')
        nodes = ap.p0 + np.outer(GX.ravel(), ap.e1) + np.outer(GY.ravel(), ap.e2)
        Eg = huygens(s, nodes).reshape(nx, ny)
        # local phase gradient (direction of propagation) from neighbouring nodes
        gxp = np.zeros((nx, ny))
        gyp = np.zeros((nx, ny))
        gxp[1:-1, :] = np.angle(Eg[2:, :] * np.conj(Eg[:-2, :])) / (2 * h)
        gyp[:, 1:-1] = np.angle(Eg[:, 2:] * np.conj(Eg[:, :-2])) / (2 * h)
        gxp[0], gxp[-1] = gxp[1], gxp[-2]
        gyp[:, 0], gyp[:, -1] = gyp[:, 1], gyp[:, -2]
        # phase curvature (per h²)
        cxx = np.zeros((nx, ny))
        cyy = np.zeros((nx, ny))
        cxy = np.zeros((nx, ny))
        cxx[1:-1, :] = np.angle(Eg[2:, :] * Eg[:-2, :] * np.conj(Eg[1:-1, :]) ** 2)
        cyy[:, 1:-1] = np.angle(Eg[:, 2:] * Eg[:, :-2] * np.conj(Eg[:, 1:-1]) ** 2)
        cxy[:-1, :-1] = np.angle(Eg[1:, 1:] * Eg[:-1, :-1] * np.conj(Eg[1:, :-1] * Eg[:-1, 1:]))

        def nearest(fu, fv):
            i = np.clip(np.rint((fu - x0) / h).astype(int), 0, nx - 1)
            j = np.clip(np.rint((fv - y0) / h).astype(int), 0, ny - 1)
            return i, j

        def evalf(fu, fv, su, sv):
            i, j = nearest(fu, fv)
            # bilinear interpolation of the field with the local phase gradient taken out
            fi = np.clip((fu - x0) / h, 0, nx - 1.000001)
            fj = np.clip((fv - y0) / h, 0, ny - 1.000001)
            i0, j0 = np.floor(fi).astype(int), np.floor(fj).astype(int)
            i0, j0 = np.minimum(i0, nx - 2), np.minimum(j0, ny - 2)
            ti, tj = fi - i0, fj - j0
            gu, gv = gxp[i, j], gyp[i, j]
            E = 0
            for di, dj, wgt in ((0, 0, (1 - ti) * (1 - tj)), (1, 0, ti * (1 - tj)), (0, 1, (1 - ti) * tj), (1, 1, ti * tj)):
                ii, jj = i0 + di, j0 + dj
                E = E + wgt * Eg[ii, jj] * np.exp(1j * (gu * (fu - gx[ii]) + gv * (fv - gy[jj])))
            tx, ty = gxp[i, j] / k, gyp[i, j] / k
            tn = np.sqrt(np.clip(1 - tx ** 2 - ty ** 2, 0, 1))
            D = np.outer(tx, ap.e1) + np.outer(ty, ap.e2) + np.outer(tn, ap.N)
            X = ap.p0 + np.outer(fu, ap.e1) + np.outer(fv, ap.e2)
            A = np.outer(su, ap.e1)
            B = np.outer(sv, ap.e2)
            H = np.stack([cxx[i, j] * (su / h) ** 2, cxy[i, j] * su * sv / h ** 2, cyy[i, j] * (sv / h) ** 2], -1)
            return X, D, A, B, E * su * sv, H, np.ones(len(fu), bool)

        def posf(fu, fv):
            return ap.p0 + np.outer(fu, ap.e1) + np.outer(fv, ap.e2), np.ones(len(fu), bool)
        out = quadtree(evalf, posf, GX.ravel(), GY.ravel(), h, ap.open, self.edge_size(s.D, ap, targets))
        if out is None:
            return None
        out.n, out.lam0 = s.n, s.lam0
        out.plane = (ap.p0, ap.N)
        self.log(translate('Wave', 'aperture %s: %d x %d grid by a Huygens step, %d samples') % (ap.obj.Label, nx, ny, len(out)))
        return out

    def field(self, pixels, ref_point, ref_normal, progress=None):
        '''complex field at the pixel positions (M,3); ref_point/ref_normal: a plane through the detector
        that the light crosses (the detector plane, or for a slice along the beam the plane across it)'''
        if self.traced is None:
            self.trace()
        reach = 3 * np.linalg.norm(pixels - np.asarray(ref_point, float), axis=1).max() + 0.1
        chief_seg, groups = self.region(ref_point, ref_normal, reach)
        if self.traced[1]['mode'] == 'far' and chief_seg is not None and chief_seg['parent'] is None:
            # the detector looks at the beam before any optical surface: sample it at the source
            self.trace(force_near=True)
            chief_seg, groups = self.region(ref_point, ref_normal, reach)
        if not groups:
            raise WaveError(translate('Wave', 'No light of the beam reaches the detector region'))
        if chief_seg is None:
            self.warn(translate('Wave', 'The central ray of the beam does not reach the detector region'))
        D_c = unit(vec(chief_seg['b']) - vec(chief_seg['a'])) if chief_seg else unit(np.asarray(ref_normal, float))
        p_c = vec(chief_seg['a']) if chief_seg else np.asarray(ref_point, float)
        # apertures between the last surface and the detector, in beam order
        aps = []
        det_near = float(((pixels - p_c) @ D_c).min())
        for obj in self.apertures:
            try:
                ap = Aperture(obj, p_c, D_c)
            except WaveError as ex:
                self.warn(str(ex))
                continue
            d = ap.distance(p_c)
            if 0 < d < det_near:
                aps.append(ap)
            else:
                self.warn(translate('Wave', 'Aperture %s is not between the last optical surface and the detector: '
                                    'ignored') % obj.Label)
        aps.sort(key=lambda a: a.distance(p_c))
        E = np.zeros(len(pixels), complex)
        valid = np.ones(len(pixels), bool)
        total = sum(g.power() for g in groups)
        self.info.append(translate('Wave', 'Light paths to the detector: %d, %.4g of the source power reaches its region')
                         % (len(groups), total))
        for gi, g in enumerate(groups):
            stage(translate('Wave', 'Light path %d of %d: sampling the field') % (gi + 1, len(groups)))
            if len(groups) > 1:
                self.log(translate('Wave', 'path %d/%d via %s: power %.4g')
                         % (gi + 1, len(groups), ' > '.join(p for p in g.path if p) or '-', g.power()))
            s = None
            if aps:
                first = aps[0]
                nxt = np.array([a.p0 for a in aps[1:2]]) if len(aps) > 1 else pixels
                launch = self.launch_plane(g)
                index, near = self.foci_between(g, launch, (first.p0, first.N))
                self.log(translate('Wave', 'aperture %s: %.3g of the light close to a focus on its plane') % (first.obj.Label, near))
                if near > 0.2:
                    # the aperture is near a focus: field on its plane by a Huygens step
                    s0 = self.launch_samples(g, np.array([first.p0]))
                    s = self.aperture_by_huygens(s0, first, nxt) if s0 is not None else None
                else:
                    # ray field on the aperture plane; rays that passed a focus get its phase jump
                    if index.any():
                        self.log(translate('Wave', 'aperture %s: the light passed through a focus before it') % first.obj.Label)
                    s = self.aperture_from_rays(g, first, nxt, extra_opl=-index * self.lam0 / 4)
                    if s is not None and near > 0.001:
                        # some light is close to a focus (caustic) on the aperture plane, where the ray field
                        # overestimates the irradiance: limit it there
                        dA = np.linalg.norm(np.cross(s.A, s.B), axis=1)
                        irr = np.abs(s.c) ** 2 / np.maximum(dA, 1e-300) ** 2
                        pw = np.abs(s.c) ** 2 / np.maximum(dA, 1e-300)
                        order = np.argsort(irr)
                        cum = np.cumsum(pw[order])
                        med = irr[order][np.searchsorted(cum, cum[-1] / 2)] if len(cum) else 0
                        cap = 30 * med
                        over = irr > cap
                        if over.any():
                            s.c[over] *= np.sqrt(cap / irr[over])
                            self.warn(translate('Wave', 'Aperture %s: %.2g of the light is close to a focus on its plane; '
                                                'the ray field there is approximate') % (first.obj.Label, near))
                for i, ap in enumerate(aps[1:]):
                    if s is None:
                        break
                    nxt = np.array([aps[i + 2].p0]) if i + 2 < len(aps) else pixels
                    s = self.aperture_by_huygens(s, ap, nxt)
                if s is None:
                    continue
            else:
                s = self.launch_samples(g, pixels, g.power() / max(total, 1e-300))
            if s is None:
                self.warn(translate('Wave', 'A light path with %.3g of the power has too few neighbouring rays to '
                                    'form a field: ignored (increase PupilRays)') % g.power())
                continue
            p0, N = s.plane
            ahead = (pixels - p0) @ N > 1e-9
            cell = float(np.median(np.sqrt(np.linalg.norm(np.cross(s.A, s.B), axis=1))))
            if ahead.any() and ((pixels[ahead] - p0) @ N).min() < 2 * cell:
                self.warn(translate('Wave', 'Some detector points are closer to the last surface (or aperture) than the '
                                    'field samples are apart (%s): the result there is unreliable; move the detector '
                                    'further away') % fmt_len(cell))
            valid &= ahead
            bar = Progress(translate('Wave', 'Wave optics: diffraction to %d detector points') % ahead.sum())
            try:
                E[ahead] += huygens(s, pixels[ahead], progress or bar.set)
            finally:
                bar.stop()
        if (~valid).any():
            self.warn(translate('Wave', '%d detector points lie before the last optical surface (or aperture) and are '
                                'left empty') % (~valid).sum())
        return E, valid


# ======================================================================== image output
_CMAP = np.array([[0, 0, 4], [40, 11, 84], [101, 21, 110], [159, 42, 99], [212, 72, 66],
                  [245, 125, 21], [250, 193, 39], [252, 255, 164]], float)


def colorize(I, scale='Linear', floor_db=-40):
    a = np.nan_to_num(I, nan=0.0)
    m = a.max() if a.max() > 0 else 1
    if scale == 'Logarithmic':
        a = np.clip((10 * np.log10(np.maximum(a / m, 1e-30)) - floor_db) / -floor_db, 0, 1)
    else:
        a = a / m
    x = a * (len(_CMAP) - 1)
    i = np.clip(np.floor(x).astype(int), 0, len(_CMAP) - 2)
    t = (x - i)[..., None]
    rgb = _CMAP[i] * (1 - t) + _CMAP[i + 1] * t
    rgb[np.isnan(I)] = (128, 128, 128)
    return rgb.astype(np.uint8)


def write_png(path, rgb, width_mm, height_mm):
    '''RGB image rows top to bottom; the pHYs chunk gives the physical size used by FreeCAD image planes'''
    h, w, _ = rgb.shape
    raw = b''.join(b'\x00' + rgb[k].tobytes() for k in range(h))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    ppm_x = max(1, int(round(w / (width_mm / 1000.0))))
    ppm_y = max(1, int(round(h / (height_mm / 1000.0))))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b'pHYs', struct.pack('>IIB', ppm_x, ppm_y, 1)))
        f.write(chunk(b'IDAT', zlib.compress(raw, 6)))
        f.write(chunk(b'IEND', b''))


# ======================================================================== detector object
class WaveDetectorWorker:
    RESULTS = ['Status', 'Results', 'PowerOnDetector', 'PeakIrradiance', 'WidthX', 'WidthY', 'FWHMX', 'FWHMY',
               'Irradiance', 'ImageSize', 'ImagePlane']

    def __init__(self, fp, source=None, mode=MODE_WAIST_FOCAL):
        self.addProperties(fp)
        fp.Source = source
        fp.PlacementMode = mode
        fp.Proxy = self
        self.requested = True

    def addProperties(self, fp):
        def add(ptype, name, group, doc, value=None):
            if not hasattr(fp, name):
                fp.addProperty(ptype, name, group, doc)
                if value is not None:
                    setattr(fp, name, value)
        g = 'WaveDetector'
        add('App::PropertyLink', 'Source', g, translate('Wave', 'Gaussian beam whose field is calculated'))
        add('App::PropertyEnumeration', 'PlacementMode', g,
            translate('Wave', 'Where the detector is: at a waist of the beam (focal plane, or a slice along the beam '
                      'through the focus), on a face (Base), or where you place it (local XY plane, centred)'),
            PLACEMENT_MODES)
        add('App::PropertyInteger', 'WaistIndex', g,
            translate('Wave', 'Waist of the beam (index in its Waists list, from 0). -1: the smallest waist after the source'), -1)
        add('App::PropertyLinkSubGlobal', 'Base', g, translate('Wave', 'Face for PlacementMode "On a face"'))
        add('App::PropertyBool', 'AutoSize', g,
            translate('Wave', 'Choose the detector size automatically: on a face, the rectangle around the face; at a waist, '
                      'about +/- 3 beam radii (+/- 3 Rayleigh ranges along the beam)'), True)
        add('App::PropertyLength', 'Width', g, translate('Wave', 'Detector size along its local X axis'), 1.0)
        add('App::PropertyLength', 'Height', g, translate('Wave', 'Detector size along its local Y axis'), 1.0)
        add('App::PropertyEnumeration', 'Resolution', g,
            translate('Wave', 'Number of pixels: PixelsX x PixelsY spread over the rectangle. '
                      'Pixel size: square pixels of PixelSize (at most %d per side)') % MAX_PIXELS, RESOLUTION_MODES)
        add('App::PropertyIntegerConstraint', 'PixelsX', g, translate('Wave', 'Pixels along X'), (51, 3, MAX_PIXELS, 2))
        add('App::PropertyIntegerConstraint', 'PixelsY', g, translate('Wave', 'Pixels along Y'), (51, 3, MAX_PIXELS, 2))
        add('App::PropertyLength', 'PixelSize', g,
            translate('Wave', 'Pixel spacing for Resolution "Pixel size" (the calculation time grows with the number of pixels)'), 0.001)
        add('App::PropertyIntegerConstraint', 'PupilRays', g,
            translate('Wave', 'Rays across the beam that are traced (the field is interpolated between them). '
                      'More rays: more accurate aberrations and clipping, longer calculation'), (41, 9, 201, 2))
        add('App::PropertyLinkListGlobal', 'Apertures', g,
            translate('Wave', 'Solids or faces (slits, pinholes, irises, obscuration bars) between the last optical surface '
                      'and the detector whose diffraction is calculated. They are ignored by the ray tracing'))
        add('App::PropertyEnumeration', 'DisplayScale', g, translate('Wave', 'Image: linear or logarithmic (40 dB) intensity'), SCALES)
        add('App::PropertyBool', 'Recalculate', g,
            translate('Wave', 'Set to true to calculate the field (the calculation can take minutes); resets itself'), False)
        add('App::PropertyBool', 'AutoCalculate', g,
            translate('Wave', 'Recalculate whenever the document is recomputed (slow)'), False)
        r = 'WaveResults'
        add('App::PropertyStringList', 'Status', r, translate('Wave', 'State of the calculation and warnings'))
        add('App::PropertyStringList', 'Results', r, translate('Wave', 'Summary of the intensity pattern'))
        add('App::PropertyFloat', 'PowerOnDetector', r, translate('Wave', 'Fraction of the source power on the detector'))
        add('App::PropertyFloat', 'PeakIrradiance', r, translate('Wave', 'Peak irradiance, fraction of the source power per mm²'))
        add('App::PropertyLength', 'WidthX', r, translate('Wave', '1/e² radius along X (2 x the second moment width)'))
        add('App::PropertyLength', 'WidthY', r, translate('Wave', '1/e² radius along Y (2 x the second moment width)'))
        add('App::PropertyLength', 'FWHMX', r, translate('Wave', 'Full width at half maximum along X through the peak'))
        add('App::PropertyLength', 'FWHMY', r, translate('Wave', 'Full width at half maximum along Y through the peak'))
        add('App::PropertyFloatList', 'Irradiance', r, translate('Wave', 'Irradiance per pixel, row by row from +Y to -Y'))
        add('App::PropertyIntegerList', 'ImageSize', r, translate('Wave', 'Pixels X, Y of Irradiance'))
        add('App::PropertyLink', 'ImagePlane', r, translate('Wave', 'Image plane showing the pattern in the 3D view'))
        add('App::PropertyString', 'InputSignature', r, translate('Wave', 'Fingerprint of the optics and detector at the last calculation'))
        fp.setEditorMode('InputSignature', 2)
        for name in self.RESULTS:
            fp.setEditorMode(name, 1)
        fp.setEditorMode('Irradiance', 2)
        self.resolutionEditors(fp)

    def resolutionEditors(self, fp):
        size = getattr(fp, 'Resolution', RES_COUNT) == RES_SIZE
        fp.setEditorMode('PixelsX', 1 if size else 0)
        fp.setEditorMode('PixelsY', 1 if size else 0)
        fp.setEditorMode('PixelSize', 0 if size else 1)

    def pixelCounts(self, fp, W, H):
        '''pixels along X and Y; in pixel size mode they are computed (and shown in PixelsX/Y)'''
        if fp.Resolution != RES_SIZE:
            return int(fp.PixelsX), int(fp.PixelsY), None
        ps = max(fp.PixelSize.Value, 1e-9)
        nx, ny = int(round(W / ps)) + 1, int(round(H / ps)) + 1
        note = None
        if nx > MAX_PIXELS or ny > MAX_PIXELS:
            f = max(nx, ny) / MAX_PIXELS
            nx, ny = int(round((nx - 1) / f)) + 1, int(round((ny - 1) / f)) + 1
            note = translate('Wave', 'Pixel size %s gives more than %d pixels per side: limited to %d x %d pixels of %s')\
                % (fmt_len(ps), MAX_PIXELS, nx, ny, fmt_len(max(W / max(nx - 1, 1), H / max(ny - 1, 1))))
        nx, ny = max(3, nx), max(3, ny)
        if fp.PixelsX != nx:
            fp.PixelsX = nx
        if fp.PixelsY != ny:
            fp.PixelsY = ny
        return nx, ny, note

    # the proxy keeps no state in the document
    def dumps(self):
        return None

    def loads(self, state):
        self.requested = False
        return None

    def onDocumentRestored(self, fp):
        self.addProperties(fp)
        self.requested = False

    def onChanged(self, fp, prop):
        if prop == 'Recalculate' and getattr(fp, 'Recalculate', False):
            self.requested = True
            fp.touch()
        elif prop == 'Resolution':
            self.resolutionEditors(fp)

    # ------------------------------------------------------------ placement
    def autoPlace(self, fp, beam):
        mode = fp.PlacementMode
        if mode == MODE_MANUAL:
            return None
        if mode == MODE_FACE:
            if not fp.Base:
                raise WaveError(translate('Wave', 'Select a face in Base for PlacementMode "On a face"'))
            obj, subs = fp.Base
            face = obj.getSubObject(subs[0]) if subs else obj.Shape.Faces[0]
            face = face.copy()
            try:
                # getSubObject includes the object's own placement but not that of its containers
                face.transformShape(obj.getGlobalPlacement().multiply(obj.Placement.inverse()).Matrix)
            except Exception:
                pass
            return ('face', face)
        segments, _ = beam.Proxy.beamAnalysis(beam)
        waists = []
        for seg in segments:
            for axis in (0, 1):
                w = seg.waist(axis)
                if w:
                    waists.append((seg, axis, w))
        if not waists:
            raise WaveError(translate('Wave', 'The beam has no waist along its path'))
        idx = fp.WaistIndex
        if idx < 0 or idx >= len(waists):
            later = [x for x in waists if x[0].start + x[2][0] > 1e-6]
            pick = min(later or waists, key=lambda x: x[2][1])
        else:
            pick = waists[idx]
        return ('waist', pick)

    def setup(self, fp, beam):
        '''detector centre, axes (ex, ey, normal) and size; updates Placement, Width, Height'''
        place = self.autoPlace(fp, beam)
        W, H = fp.Width.Value, fp.Height.Value
        if place is None:
            pl = fp.Placement
            c = vec(pl.Base)
            ex = vec(pl.Rotation.multVec(Vector(1, 0, 0)))
            ey = vec(pl.Rotation.multVec(Vector(0, 1, 0)))
            return c, ex, ey, W, H, None
        kind, data = place
        if kind == 'waist':
            seg, axis, (t, w0, zr) = data
            c = vec(seg.point(t))
            d = vec(seg.dir)
            e1 = unit(vec(seg.to3d(seg.u1)))
            e2 = unit(vec(seg.to3d(seg.u2)))
            wy, wz = seg.axisWidth(0, t), seg.axisWidth(1, t)
            if fp.PlacementMode == MODE_WAIST_FOCAL:
                ex, ey = e1, e2
                if fp.AutoSize:
                    W, H = 6 * wy, 6 * wz
            else:
                trans = e1 if fp.PlacementMode == MODE_WAIST_AXIAL1 else e2
                ax = 0 if fp.PlacementMode == MODE_WAIST_AXIAL1 else 1
                ex, ey = d, trans
                if fp.AutoSize:
                    # +/- 3 Rayleigh ranges, but not beyond the surfaces before and after the waist
                    half = min(3 * zr, 0.98 * t, 0.98 * (seg.length - t))
                    if half < 0.5 * zr:
                        half = 3 * zr
                    W = 2 * half
                    H = 2.6 * max(seg.axisWidth(ax, max(0.0, t - half)), seg.axisWidth(ax, min(seg.length, t + half)),
                                  seg.axisWidth(ax, t))
            info = (seg, axis, t, w0, zr)
        else:
            face = data
            uv = face.Surface.parameter(face.CenterOfMass)
            normal = vec(face.normalAt(*uv))
            # orientation hint: the beam's first transverse axis where it meets the face
            c0 = vec(face.CenterOfMass)
            hint = None
            try:
                segments, _ = beam.Proxy.beamAnalysis(beam)
                for seg in segments:
                    a, d = vec(seg.a), vec(seg.dir)
                    dn = d.dot(normal)
                    if abs(dn) > 1e-9:
                        t = (c0 - a).dot(normal) / dn
                        if 0 <= t <= seg.length:
                            hint = vec(seg.to3d(seg.u1))
                            break
            except Exception:
                pass
            c, ex, ey, fw, fh = face_rectangle(face, normal, hint)
            if fp.AutoSize:
                W, H = fw, fh
            info = None
        pl = FreeCAD.Placement()
        m = FreeCAD.Matrix()
        ez = np.cross(ex, ey)
        m.A11, m.A21, m.A31 = ex
        m.A12, m.A22, m.A32 = ey
        m.A13, m.A23, m.A33 = ez
        pl = FreeCAD.Placement(m)
        pl.Base = Vector(*c)
        fp.Placement = pl
        if fp.AutoSize or kind == 'waist':
            fp.Width = W
            fp.Height = H
        return c, ex, ey, W, H, info

    # ------------------------------------------------------------ execute
    def execute(self, fp):
        W, H = max(fp.Width.Value, 1e-9), max(fp.Height.Value, 1e-9)
        beam = fp.Source
        status = []
        run = getattr(self, 'requested', False) or fp.AutoCalculate
        if beam is None or type(getattr(beam, 'Proxy', None)).__name__ != 'GaussianBeamWorker':
            fp.Status = [translate('Wave', 'Source must be a Gaussian beam')]
            self.drawFrame(fp, W, H)
            return
        try:
            c, ex, ey, W, H, info = self.setup(fp, beam)
        except WaveError as ex_:
            fp.Status = [str(ex_)]
            self.drawFrame(fp, W, H)
            return
        self.drawFrame(fp, W, H)
        if not run:
            outdated = translate('Wave', 'Outdated: the optics or the detector changed. Set Recalculate to true to update')
            if not fp.Irradiance:
                fp.Status = [translate('Wave', 'Not calculated yet: set Recalculate to true')]
            else:
                try:
                    changed = self.signature(fp, beam, c, ex, ey, W, H) != fp.InputSignature
                except Exception as ex_:
                    FreeCAD.Console.PrintLog('Wave detector signature: %s\n' % ex_)
                    changed = True
                status = [m for m in fp.Status if m != outdated]
                fp.Status = ([outdated] if changed else []) + status
            return
        self.requested = False
        if fp.Recalculate:
            fp.Recalculate = False
        try:
            self.calculate(fp, beam, c, ex, ey, W, H, info)
        except WaveAbort:
            old = [m for m in fp.Status if not m.startswith(translate('Wave', 'Aborted'))]
            fp.Status = [translate('Wave', 'Aborted: the image shows the previous result (if any)')] + old
            FreeCAD.Console.PrintMessage('Wave detector %s: calculation aborted\n' % fp.Label)
        except WaveError as ex_:
            fp.Status = [translate('Wave', 'Error: %s') % ex_]
        except Exception as ex_:
            import traceback
            traceback.print_exc()
            fp.Status = [translate('Wave', 'Error: %s') % ex_]

    def drawFrame(self, fp, W, H):
        '''the detector: a (transparent) rectangle with a small cross at its centre'''
        pts = [Vector(-W / 2, -H / 2, 0), Vector(W / 2, -H / 2, 0), Vector(W / 2, H / 2, 0), Vector(-W / 2, H / 2, 0)]
        frame = Part.makePolygon(pts + [pts[0]])
        cross = [Part.makeLine(Vector(-W / 10, 0, 0), Vector(W / 10, 0, 0)), Part.makeLine(Vector(0, -H / 10, 0), Vector(0, H / 10, 0))]
        placement = fp.Placement
        try:
            fp.Shape = Part.makeCompound([Part.Face(frame)] + cross)
        except Exception:
            fp.Shape = Part.makeCompound([frame] + cross)
        if fp.Placement != placement:
            fp.Placement = placement

    def skipSet(self, fp):
        if fp.PlacementMode == MODE_FACE and fp.Base:
            # the detector replaces the object it sits on: rays pass through that object
            obj = fp.Base[0]
            return {obj.Name} | {o.Name for o in obj.InListRecursive}
        return set()

    def signature(self, fp, beam, c, ex, ey, W, H):
        '''fingerprint of everything the result depends on'''
        skip = self.skipSet(fp) | {a.Name for a in fp.Apertures}
        w = beam.Proxy
        cache = w.buildOpticsCache(beam, skip)
        aps = tuple((a.Name, shape_fingerprint(a)) for a in fp.Apertures)
        def rnd(v):
            return tuple(float(x) + 0.0 for x in np.round(np.asarray(v, float), 9))
        det = (rnd(c), rnd(ex), rnd(ey), round(W, 9), round(H, 9),
               fp.PixelsX, fp.PixelsY, fp.PupilRays, aps)
        import hashlib
        return hashlib.md5(repr((optics_signature(cache, beam), det)).encode('utf-8')).hexdigest()

    def calculate(self, fp, beam, c, ex, ey, W, H, info):
        global _dialog
        nx, ny, note = self.pixelCounts(fp, W, H)
        dialog = None
        if FreeCAD.GuiUp:
            try:
                dialog = CalculationDialog(translate('Wave', 'Calculating %s (%d x %d pixels)') % (fp.Label, nx, ny))
            except Exception as ex_:
                FreeCAD.Console.PrintLog('Wave detector: no progress dialog (%s)\n' % ex_)
        _dialog = dialog
        try:
            self.calculateField(fp, beam, c, ex, ey, W, H, info, nx, ny, note)
        finally:
            _dialog = None
            if dialog is not None:
                dialog.close()

    def calculateField(self, fp, beam, c, ex, ey, W, H, info, nx, ny, note):
        t0 = time.perf_counter()
        xs = np.linspace(-W / 2, W / 2, nx)
        ys = np.linspace(-H / 2, H / 2, ny)
        GX, GY = np.meshgrid(xs, ys[::-1])                # rows from +Y to -Y
        pixels = c + np.outer(GX.ravel(), ex) + np.outer(GY.ravel(), ey)
        normal = np.cross(ex, ey)
        calc = WaveCalculation(beam, fp.PupilRays, fp.Apertures, skip=self.skipSet(fp))
        calc.trace()
        chief = calc.traced[0]
        # reference plane that selects the region of the detector: the detector plane, or for a
        # slice along the beam the plane through its centre perpendicular to the beam
        ref_n = normal
        best = None
        for seg in chief:
            a, b = vec(seg['a']), vec(seg['b'])
            L = np.linalg.norm(b - a)
            if L < 1e-12:
                continue
            d = (b - a) / L
            t = min(max((c - a).dot(d), 0.0), L)
            dist = np.linalg.norm(a + d * t - c)
            if abs(d.dot(normal)) > 1e-6:
                # crossing of the detector plane by the segment
                tp = (c - a).dot(normal) / d.dot(normal)
                if -TOL <= tp <= L + TOL:
                    dist = min(dist, np.linalg.norm(a + d * tp - c))
            if best is None or dist < best[0] - 1e-9:
                best = (dist, d)
        self.axial = False
        self.lightDir = None
        if best is not None:
            d = best[1]
            self.lightDir = Vector(*d)
            if abs(d.dot(normal)) < 0.3:
                ref_n = d
                self.axial = True
            elif d.dot(normal) < 0:
                ref_n = -normal
        E, valid = calc.field(pixels, c, ref_n)
        I = np.abs(E) ** 2
        I[~valid] = np.nan
        img = I.reshape(ny, nx)
        if note:
            calc.warn(note)
        self.storeResults(fp, img, xs, ys, W, H, calc, info, time.perf_counter() - t0)
        # after the calculation: tracing may update properties of the optical objects
        fp.InputSignature = self.signature(fp, beam, c, ex, ey, W, H)
        self.showImage(fp, img, W, H)

    def storeResults(self, fp, img, xs, ys, W, H, calc, info, seconds):
        dx = xs[1] - xs[0] if len(xs) > 1 else W
        dy = ys[1] - ys[0] if len(ys) > 1 else H
        a = np.nan_to_num(img)
        power = a.sum() * dx * dy
        peak = a.max()
        iy, ix = np.unravel_index(np.argmax(a), a.shape)
        Y = ys[::-1]
        res = []
        axial = getattr(self, 'axial', False)
        if not axial:
            res.append(translate('Wave', 'Power on detector: %.4g of the source power') % power)
        res.append(translate('Wave', 'Peak irradiance: %.4g of the source power per mm², at x = %s, y = %s')
                   % (peak, fmt_len(xs[ix]), fmt_len(Y[iy])))
        if power > 0 and not axial:
            px = a.sum(0) * dy
            py = a.sum(1) * dx
            cx = (px * xs).sum() * dx / power
            cy = (py * Y).sum() * dy / power
            sx = math.sqrt(max((px * (xs - cx) ** 2).sum() * dx / power, 0))
            sy = math.sqrt(max((py * (Y - cy) ** 2).sum() * dy / power, 0))
            fx = fwhm(xs, a[iy, :])
            fy = fwhm(Y[::-1], a[::-1, ix])
            fp.WidthX, fp.WidthY = 2 * sx, 2 * sy
            fp.FWHMX, fp.FWHMY = fx or 0, fy or 0
            res.append(translate('Wave', 'Centroid: x = %s, y = %s') % (fmt_len(cx), fmt_len(cy)))
            res.append(translate('Wave', '1/e² radius (2 x second moment width): X %s, Y %s') % (fmt_len(2 * sx), fmt_len(2 * sy)))
            res.append(translate('Wave', 'FWHM through the peak: X %s, Y %s')
                       % (fmt_len(fx) if fx else '-', fmt_len(fy) if fy else '-'))
        if power > 0 and axial:
            if True:
                # best focus along the beam (local X): smallest second moment width across the beam
                widths = []
                for k in range(len(xs)):
                    col = a[:, k]
                    p = col.sum()
                    if p <= 0:
                        widths.append(np.inf)
                        continue
                    m1 = (col * Y).sum() / p
                    widths.append(2 * math.sqrt(max((col * (Y - m1) ** 2).sum() / p, 0)))
                k = int(np.argmin(widths))
                kp = int(np.argmax(a.max(0)))
                res.append(translate('Wave', 'Narrowest beam (across the slice) at x = %s from the detector centre: '
                                     '1/e² radius %s (2 x second moment width)') % (fmt_len(xs[k]), fmt_len(widths[k])))
                res.append(translate('Wave', 'Brightest point along the beam at x = %s') % fmt_len(xs[kp]))
                if widths[k] > 0.4 * H:
                    res.append(translate('Wave', 'The beam is wider than the slice: increase Height for meaningful widths'))
        if info:
            seg, axis, t, w0, zr = info
            res.append(translate('Wave', 'Gaussian beam (paraxial) waist here: axis %s, w0 = %s, zR = %s')
                       % ('YZ'[axis], fmt_len(w0), fmt_len(zr)))
            if power > 0 and not axial:
                measured = 2 * (sy if axis == 1 else sx)
                if measured > 2 * w0:
                    res.append(translate('Wave', 'The spot is %.1f times wider than the paraxial waist: aberrations '
                                         '(or clipping) of the real rays dominate, the real focus may lie elsewhere') % (measured / w0))
        fp.PowerOnDetector = float(power)
        fp.PeakIrradiance = float(peak)
        fp.Irradiance = [float(v) for v in np.nan_to_num(img, nan=-1.0).ravel()]
        fp.ImageSize = [len(xs), len(ys)]
        fp.Results = res
        fp.Status = [translate('Wave', 'Calculated in %.1f s: %d x %d pixels, %d x %d pupil rays')
                     % (seconds, len(xs), len(ys), fp.PupilRays, fp.PupilRays)] \
            + calc.info + calc.warnings
        FreeCAD.Console.PrintMessage('Wave detector %s: %s\n' % (fp.Label, '; '.join(res[:3])))

    def showImage(self, fp, img, W, H):
        doc = fp.Document
        folder = os.path.join(tempfile.gettempdir(), 'OpticsWaveImages')
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, '%s_%s_%d.png' % (doc.Name, fp.Name, int(time.time() * 1000)))
        write_png(path, colorize(img, fp.DisplayScale), W, H)
        self.lastImage = path
        plane = fp.ImagePlane
        if plane is None or plane.Document is not doc:
            try:
                plane = doc.addObject('Image::ImagePlane', fp.Name + '_Image')
                plane.Label = fp.Label + ' image'
                fp.ImagePlane = plane
            except Exception as ex:
                FreeCAD.Console.PrintWarning('Wave detector: no image plane (%s)\n' % ex)
                return
        plane.ImageFile = path
        plane.XSize = W
        plane.YSize = H
        # slightly in front of the detector plane (towards the light), so that a face the detector
        # sits on does not hide the image
        pl = FreeCAD.Placement(fp.Placement)
        normal = pl.Rotation.multVec(Vector(0, 0, 1))
        light = getattr(self, 'lightDir', None)
        if light is None and fp.Source is not None:
            light = pl.Base - fp.Source.getGlobalPlacement().Base
        if light is not None and light.Length > 0:
            side = -1.0 if light.dot(normal) > 0 else 1.0
            if abs(light.normalize().dot(normal)) > 0.3:
                pl.Base = pl.Base + normal * (side * 1e-3 * max(W, H))
        plane.Placement = pl


def fwhm(x, y):
    if len(y) < 3 or y.max() <= 0:
        return None
    half = y.max() / 2
    i = int(np.argmax(y))
    lo = i
    while lo > 0 and y[lo] > half:
        lo -= 1
    hi = i
    while hi < len(y) - 1 and y[hi] > half:
        hi += 1
    if y[lo] > half or y[hi] > half:
        return None

    def cross(a, b):
        return x[a] + (half - y[a]) * (x[b] - x[a]) / (y[b] - y[a])
    return abs(cross(hi - 1, hi) - cross(lo, lo + 1))


class WaveDetectorViewProvider:
    def __init__(self, vobj):
        vobj.Proxy = self
        self.Object = vobj.Object

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return os.path.join(_icondir_, 'wavedetector.svg')

    def claimChildren(self):
        return [self.Object.ImagePlane] if getattr(self.Object, 'ImagePlane', None) else []

    def doubleClicked(self, vobj):
        plot(vobj.Object)
        return True

    def setupContextMenu(self, vobj, menu):
        from PySide import QtGui
        a1 = QtGui.QAction(translate('Wave', 'Calculate wave field'), menu)
        a1.triggered.connect(lambda: calculateNow([vobj.Object]))
        a2 = QtGui.QAction(translate('Wave', 'Plot'), menu)
        a2.triggered.connect(lambda: plot(vobj.Object))
        menu.addAction(a1)
        menu.addAction(a2)

    def updateData(self, fp, prop):
        pass

    def onChanged(self, vobj, prop):
        pass

    def dumps(self):
        return None

    def loads(self, state):
        return None


def irradiance(fp):
    nx, ny = fp.ImageSize
    a = np.array(fp.Irradiance, float).reshape(ny, nx)
    a[a < 0] = np.nan
    return a


def plot(fp, show=True, path=None):
    '''matplotlib figure: image and cross sections through the peak'''
    if not fp.Irradiance:
        FreeCAD.Console.PrintWarning('Wave detector %s: nothing calculated yet\n' % fp.Label)
        return None
    import matplotlib
    if not show:
        matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    img = irradiance(fp)
    ny, nx = img.shape
    W, H = fp.Width.Value, fp.Height.Value
    unit_, f = ('µm', 1e3) if max(W, H) < 2 else ('mm', 1.0)
    xs = np.linspace(-W / 2, W / 2, nx) * f
    ys = np.linspace(H / 2, -H / 2, ny) * f
    a = np.nan_to_num(img)
    iy, ix = np.unravel_index(np.argmax(a), a.shape)
    fig = plt.figure(figsize=(11, 7))
    gs = fig.add_gridspec(2, 2, width_ratios=[3, 2], height_ratios=[1, 1])
    ax = fig.add_subplot(gs[:, 0])
    data = a / a.max() if a.max() > 0 else a
    if fp.DisplayScale == 'Logarithmic':
        data = 10 * np.log10(np.maximum(data, 1e-4))
    im = ax.imshow(data, extent=[xs[0], xs[-1], ys[-1], ys[0]], origin='upper', cmap='inferno',
                   aspect='auto' if max(W, H) / max(min(W, H), 1e-12) > 4 else 'equal')
    fig.colorbar(im, ax=ax, label='relative irradiance' + (' (dB)' if fp.DisplayScale == 'Logarithmic' else ''))
    ax.set_xlabel('detector X (%s)' % unit_)
    ax.set_ylabel('detector Y (%s)' % unit_)
    ax.set_title(fp.Label, fontsize=10)
    b1 = fig.add_subplot(gs[0, 1])
    b1.plot(xs, a[iy, :] / max(a.max(), 1e-300))
    b1.set_xlabel('X (%s) at Y = %.4g' % (unit_, ys[iy]))
    b1.set_ylabel('relative irradiance')
    b2 = fig.add_subplot(gs[1, 1])
    b2.plot(ys, a[:, ix] / max(a.max(), 1e-300))
    b2.set_xlabel('Y (%s) at X = %.4g' % (unit_, xs[ix]))
    b2.set_ylabel('relative irradiance')
    fig.text(0.01, 0.01, '\n'.join(fp.Results[:5]), fontsize=8, va='bottom')
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    if path:
        fig.savefig(path, dpi=110)
    if show:
        plt.show()
    return fig


def calculateNow(objs):
    for o in objs:
        o.Recalculate = True
    if objs:
        objs[0].Document.recompute()


def makeWaveDetector(source=None, mode=None, base=None, waistIndex=-1, pixels=51, pupilRays=41,
                     apertures=(), calculate=False):
    """Python command to create a wave optics detector for a Gaussian beam.
    mode None: on the face `base` if one is given (the rectangle around the face), otherwise a manually
    placed detector, put at first across the beam at its narrowest waist. Nothing is calculated unless
    calculate is True (set Recalculate to true later)."""
    doc = FreeCAD.ActiveDocument
    if source is None:
        beams = [o for o in doc.Objects if type(getattr(o, 'Proxy', None)).__name__ == 'GaussianBeamWorker']
        if not beams:
            raise WaveError(translate('Wave', 'Create a Gaussian beam first'))
        source = beams[0]
    if mode is None:
        mode = MODE_FACE if base is not None else MODE_MANUAL
    fp = doc.addObject('Part::FeaturePython', 'WaveDetector')
    WaveDetectorWorker(fp, source, mode)
    fp.Proxy.requested = False
    fp.WaistIndex = waistIndex
    fp.PixelsX = pixels
    fp.PixelsY = pixels
    fp.PupilRays = pupilRays
    fp.Apertures = list(apertures)
    if base is not None:
        fp.Base = base
    if mode == MODE_MANUAL:
        # start across the beam at its narrowest waist, sized to the beam; then move it where you want
        try:
            fp.PlacementMode = MODE_WAIST_FOCAL
            fp.Proxy.setup(fp, source)
        except Exception as ex:
            FreeCAD.Console.PrintWarning('Wave detector: no beam waist to start from (%s)\n' % ex)
        finally:
            fp.PlacementMode = MODE_MANUAL
    if FreeCAD.GuiUp:
        WaveDetectorViewProvider(fp.ViewObject)
        styleView(fp.ViewObject)
    doc.recompute()
    if calculate:
        calculateNow([fp])
    return fp


def styleView(vobj):
    """green outline and a mostly transparent green rectangle"""
    try:
        vobj.LineColor = (0.1, 0.75, 0.1)
        vobj.PointColor = (0.1, 0.75, 0.1)
        vobj.ShapeColor = (0.2, 0.9, 0.2)
        vobj.LineWidth = 2
        vobj.Transparency = 75
    except Exception:
        pass


class WaveDetectorCommand:
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        sel = Gui.Selection.getSelectionEx()
        beam = None
        face = None
        for s in sel:
            if type(getattr(s.Object, 'Proxy', None)).__name__ == 'GaussianBeamWorker':
                beam = s.Object
            else:
                for sub in s.SubElementNames:
                    if sub.startswith('Face'):
                        face = (s.Object, sub)
        Gui.doCommand('import WaveOptics')
        src = 'FreeCAD.ActiveDocument.getObject("%s")' % beam.Name if beam else 'None'
        if face:
            Gui.doCommand('WaveOptics.makeWaveDetector(%s, base=(FreeCAD.ActiveDocument.getObject("%s"), "%s"))'
                          % (src, face[0].Name, face[1]))
        else:
            Gui.doCommand('WaveOptics.makeWaveDetector(%s)' % src)
        FreeCAD.Console.PrintMessage(translate('Wave', 'Wave detector created. Adjust it, then calculate it with '
                                               '"Calculate wave field" (or set Recalculate to true)\n'))

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def GetResources(self):
        return {'Pixmap': os.path.join(_icondir_, 'wavedetector.svg'),
                'MenuText': QT_TRANSLATE_NOOP('Wave', 'Wave detector (focus / diffraction)'),
                'ToolTip': QT_TRANSLATE_NOOP('Wave', 'Creates a detector for the light field of a Gaussian beam (scalar wave '
                                             'optics: focus spots, slices through the focus, diffraction patterns). '
                                             'Select the Gaussian beam and optionally a face: the detector then covers '
                                             'the face, otherwise it starts across the beam at its waist. '
                                             'Nothing is calculated until you click "Calculate wave field"')}


class WaveCalculateCommand:
    def Activated(self):
        objs = [s.Object for s in Gui.Selection.getSelectionEx() if type(getattr(s.Object, 'Proxy', None)).__name__ == 'WaveDetectorWorker']
        if not objs:
            objs = [o for o in FreeCAD.ActiveDocument.Objects if type(getattr(o, 'Proxy', None)).__name__ == 'WaveDetectorWorker']
        Gui.doCommand('import WaveOptics')
        Gui.doCommand('WaveOptics.calculateNow([%s])' % ', '.join('FreeCAD.ActiveDocument.getObject("%s")' % o.Name for o in objs))

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def GetResources(self):
        return {'Pixmap': os.path.join(_icondir_, 'wavecalculate.svg'),
                'MenuText': QT_TRANSLATE_NOOP('Wave', 'Calculate wave field'),
                'ToolTip': QT_TRANSLATE_NOOP('Wave', 'Calculate the selected wave detectors (all, if none is selected)')}


if FreeCAD.GuiUp:
    Gui.addCommand('WaveDetector', WaveDetectorCommand())
    Gui.addCommand('WaveCalculate', WaveCalculateCommand())
