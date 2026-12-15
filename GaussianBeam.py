# -*- coding: utf-8 -*-

__title__ = 'GaussianBeam'
__author__ = 'Christian Bergmann'
__license__ = 'LGPL 3.0'
__doc__ = 'Elliptical Gaussian laser beam: waist positions, waist radii and beam envelope'

'''
Method
------
The beam follows its chief ray through the optical system with the normal
(exact) ray tracer. For each of the two transverse axes of the source two
parabasal rays are traced as well, each as a symmetric pair (+/- a tiny
offset) to cancel second order (aberration) terms:

  waist ray       starts at the waist, offset by the waist radius w0, parallel
  divergence ray  starts through the waist centre, tilted by the far field
                  half angle  theta = M² λ / (π w0)

Their transverse displacements from the chief ray, scaled from the tiny
offsets to w0 and theta, are R_k. Because propagation through any (paraxial)
system is linear, the beam's second moment matrix in the plane perpendicular
to the chief ray is

  W(t) = Σ_k R_k(t) R_k(t)ᵀ          (2x2, units mm²)

and its 1/e² intensity ellipse is { x : xᵀ W⁻¹ x = 1 }. Along a straight
segment R_k(t) = R_k0 + t G_k, so W(t) is quadratic in t and each axis width
w(t)² = uᵀ W(t) u has its waist where d/dt = 0, with
w(t)² = w0² (1 + ((t - t0) / zR)²).

This handles tilted surfaces, mirrors, aspheres, cylindrical lenses (also
rotated ones), splits at dichroics and different media without any surface
curvature formulas: whatever the exact tracer does, the beam does too.
Limits: paraxial (the beam must be small compared with the surface curvature
radii), no diffraction at apertures (the beam is never clipped).
'''

import os
import math
import FreeCAD
import FreeCADGui as Gui
import Part
from FreeCAD import Vector
from PySide.QtCore import QT_TRANSLATE_NOOP
import Ray

translate = FreeCAD.Qt.translate
_icondir_ = os.path.join(os.path.dirname(__file__), 'icons')

SPEC_WAIST = 'Waist radius and position'
SPEC_DIVERGENCE = 'Divergence, waist at the source'
SPEC_DIVERGENCE_RADIUS = 'Divergence and beam radius at the source'
SPECIFICATIONS = [SPEC_WAIST, SPEC_DIVERGENCE, SPEC_DIVERGENCE_RADIUS]
DIV_HALF = '1/e² half angle'
DIV_FULL = '1/e² full angle'
DIV_FWHM = 'FWHM full angle'
DIVERGENCE_DEFINITIONS = [DIV_HALF, DIV_FULL, DIV_FWHM]
FWHM_PER_HALF_ANGLE = math.sqrt(2 * math.log(2))   # FWHM full angle of the intensity = 1.1774 x 1/e² half angle

POS_STEP = 1e-3     # mm, offset of the parabasal waist rays
ANGLE_STEP = 1e-4   # rad, tilt of the parabasal divergence rays
ELLIPSE_POINTS = 24
STATIONS = 24       # envelope cross sections per ray segment


def fmt_len(mm):
    a = abs(mm)
    if a < 1e-3:
        return '%.3g nm' % (mm * 1e6)
    if a < 1:
        return '%.4g µm' % (mm * 1e3)
    return '%.5g mm' % mm


# ---------------------------------------------------------------- 2x2 helpers
def outer(a, b):
    return [[a[0] * b[0], a[0] * b[1]], [a[1] * b[0], a[1] * b[1]]]


def madd(*ms):
    return [[sum(m[i][j] for m in ms) for j in range(2)] for i in range(2)]


def mscale(m, s):
    return [[m[i][j] * s for j in range(2)] for i in range(2)]


def quad(u, m):
    return (u[0] * (m[0][0] * u[0] + m[0][1] * u[1]) + u[1] * (m[1][0] * u[0] + m[1][1] * u[1]))


def eig2(m):
    '''eigenvalues (ascending) and unit eigenvectors of a symmetric 2x2 matrix'''
    a, b, d = m[0][0], (m[0][1] + m[1][0]) / 2, m[1][1]
    tr, det = a + d, a * d - b * b
    disc = math.sqrt(max(tr * tr / 4 - det, 0.0))
    l1, l2 = tr / 2 - disc, tr / 2 + disc
    # if abs(b) > 1e-30:
    #     v1 = (l1 - d, b)
    # elif a <= d:
    #     v1 = (1.0, 0.0)
    # else:
    #     v1 = (0.0, 1.0)
    # n = math.hypot(*v1)
    # v1 = (v1[0] / n, v1[1] / n)

    # eigenvector of l1 from whichever of the two equations is better conditioned
    c1, c2 = (b, l1 - a), (l1 - d, b)
    v1 = c1 if math.hypot(*c1) >= math.hypot(*c2) else c2
    n = math.hypot(*v1)
    if n < 1e-300:  # circular beam: any direction is an eigenvector
        v1 = (1.0, 0.0)
    else:
        v1 = (v1[0] / n, v1[1] / n)


    v2 = (-v1[1], v1[0])
    return (l1, l2), (v1, v2)


def sqrtm2(m):
    (l1, l2), (v1, v2) = eig2(m)
    s1, s2 = math.sqrt(max(l1, 0.0)), math.sqrt(max(l2, 0.0))
    return [[s1 * v1[0] * v1[0] + s2 * v2[0] * v2[0], s1 * v1[0] * v1[1] + s2 * v2[0] * v2[1]],
            [s1 * v1[1] * v1[0] + s2 * v2[1] * v2[0], s1 * v1[1] * v1[1] + s2 * v2[1] * v2[1]]]


class Segment:
    '''One straight piece of the chief ray with the beam's moment matrix W(t) = M0 + t M1 + t² M2'''

    def __init__(self, a, b, e1, e2, m0, m1, m2, u1, u2, start_dist, after):
        self.a, self.b = a, b
        self.length = (b - a).Length
        self.dir = (b - a) / self.length
        self.e1, self.e2 = e1, e2           # 3D basis of the transverse plane
        self.m0, self.m1, self.m2 = m0, m1, m2
        self.u1, self.u2 = u1, u2           # beam axes 1 (source Y) and 2 (source Z) in that basis
        self.start = start_dist             # path length from the source to a
        self.after = after                  # label of the object the segment starts at

    def W(self, t):
        return madd(self.m0, mscale(self.m1, t), mscale(self.m2, t * t))

    def point(self, t):
        return self.a + self.dir * t

    def axisWidth(self, axis, t):
        u = self.u1 if axis == 0 else self.u2
        return math.sqrt(max(quad(u, self.W(t)), 0.0))

    def waist(self, axis):
        '''(t, w0, zR) of the waist of beam axis 0/1 inside this segment, or None'''
        u = self.u1 if axis == 0 else self.u2
        a, b, c = quad(u, self.m0), quad(u, self.m1), quad(u, self.m2)
        if c <= 0:
            return None
        t = -b / (2 * c)
        tol = 1e-9 * max(1.0, self.length)
        if t < -tol or t > self.length + tol:
            return None
        w0 = math.sqrt(max(a - b * b / (4 * c), 0.0))
        return max(0.0, min(t, self.length)), w0, w0 / math.sqrt(c)

    def to3d(self, v2):
        return self.e1 * v2[0] + self.e2 * v2[1]


class GaussianBeamWorker(Ray.RayWorker):
    '''A Ray whose source is an elliptical Gaussian laser beam'''

    HIDDEN = ['BeamNrColumns', 'BeamNrRows', 'BeamDistance', 'RayBundleType', 'ConeAngle', 'FocalPoint',
              'Base', 'RadiationPattern', 'ScaleLengthByEnergy', 'HideFirstPart',
              'Wavelengths', 'WavelengthWeights']
    RESULTS = ['SourceBeam', 'Waists', 'WaistPositions', 'WaistRadii', 'RayleighRanges', 'ProbeResult']
    BY_SPEC = {SPEC_WAIST: ['WaistRadiusY', 'WaistRadiusZ', 'WaistDistanceY', 'WaistDistanceZ'],
               SPEC_DIVERGENCE: ['DivergenceY', 'DivergenceZ', 'DivergenceDefinition'],
               SPEC_DIVERGENCE_RADIUS: ['DivergenceY', 'DivergenceZ', 'DivergenceDefinition', 'SourceRadiusY', 'SourceRadiusZ']}

    def __init__(self, fp, wavelength=632.8, waistRadiusY=0.5, waistRadiusZ=0.5,
                 waistDistanceY=0.0, waistDistanceZ=0.0, m2Y=1.0, m2Z=1.0,
                 maxRayLength=1000.0, maxNrReflections=200, envelopeScale=1.0, probeDistance=0.0,
                 ignoredElements=[], power=True):
        super().__init__(fp, power=power, beamNrColumns=1, beamNrRows=1, wavelength=wavelength,
                         maxRayLength=maxRayLength, maxNrReflections=maxNrReflections,
                         ignoredElements=ignoredElements, rayBundleType='parallel')
        fp.WaistRadiusY = waistRadiusY
        fp.WaistRadiusZ = waistRadiusZ
        fp.WaistDistanceY = waistDistanceY
        fp.WaistDistanceZ = waistDistanceZ
        fp.M2Y = m2Y
        fp.M2Z = m2Z
        fp.EnvelopeScale = envelopeScale
        fp.ProbeDistance = probeDistance

    def addNewProperties(self, fp):
        super().addNewProperties(fp)

        def add(ptype, name, group, doc):
            if not hasattr(fp, name):
                fp.addProperty(ptype, name, group, doc)
                return True
            return False

        g = 'GaussianBeam'
        if add('App::PropertyEnumeration', 'BeamSpecification', g,
               translate('GaussianBeam', 'How the beam is given for each axis:\n'
                         '- waist radius and the distance from the source to the waist\n'
                         '- divergence angle, waist at the source (diode laser, fibre)\n'
                         '- divergence angle and beam radius at the source (laser data sheet); '
                         'the waist is then behind the source')):
            fp.BeamSpecification = SPECIFICATIONS
            fp.BeamSpecification = SPEC_WAIST
        add('App::PropertyLength', 'WaistRadiusY', g,
            translate('GaussianBeam', '1/e² intensity radius of the waist along the local Y axis of the beam'))
        add('App::PropertyLength', 'WaistRadiusZ', g,
            translate('GaussianBeam', '1/e² intensity radius of the waist along the local Z axis of the beam'))
        add('App::PropertyDistance', 'WaistDistanceY', g,
            translate('GaussianBeam', 'Distance from the source to the Y waist along the beam (negative: waist behind the source)'))
        add('App::PropertyDistance', 'WaistDistanceZ', g,
            translate('GaussianBeam', 'Distance from the source to the Z waist along the beam (negative: waist behind the source)'))
        if add('App::PropertyFloatConstraint', 'M2Y', g, translate('GaussianBeam', 'Beam quality factor M² along Y (1 = ideal TEM00)')):
            fp.M2Y = (1.0, 1.0, 1000.0, 0.1)
        if add('App::PropertyFloatConstraint', 'M2Z', g, translate('GaussianBeam', 'Beam quality factor M² along Z (1 = ideal TEM00)')):
            fp.M2Z = (1.0, 1.0, 1000.0, 0.1)
        angle_doc = translate('GaussianBeam', 'Far field divergence along the local %s axis, as defined by '
                              'DivergenceDefinition. Type e.g. 0.5 deg, or 0.0012 rad for 1.2 mrad')
        if add('App::PropertyAngle', 'DivergenceY', g, angle_doc % 'Y'):
            fp.DivergenceY = '0.001 rad'
        if add('App::PropertyAngle', 'DivergenceZ', g, angle_doc % 'Z'):
            fp.DivergenceZ = '0.001 rad'
        if add('App::PropertyEnumeration', 'DivergenceDefinition', g,
               translate('GaussianBeam', 'Meaning of DivergenceY/Z: half or full angle of the 1/e² intensity cone, or '
                         'full angle at half maximum intensity (FWHM, common for laser diodes)')):
            fp.DivergenceDefinition = DIVERGENCE_DEFINITIONS
            fp.DivergenceDefinition = DIV_HALF
        radius_doc = translate('GaussianBeam', '1/e² beam radius at the source along the local %s axis (half the beam diameter)')
        if add('App::PropertyLength', 'SourceRadiusY', g, radius_doc % 'Y'):
            fp.SourceRadiusY = 0.5
        if add('App::PropertyLength', 'SourceRadiusZ', g, radius_doc % 'Z'):
            fp.SourceRadiusZ = 0.5
        if add('App::PropertyFloat', 'EnvelopeScale', g,
               translate('GaussianBeam', 'Display only: magnifies the drawn beam width (true sizes are in the results)')):
            fp.EnvelopeScale = 1.0
        if add('App::PropertyBool', 'ShowEnvelope', g, translate('GaussianBeam', 'Draw the 1/e² beam envelope')):
            fp.ShowEnvelope = True
        add('App::PropertyDistance', 'ProbeDistance', g,
            translate('GaussianBeam', 'Path length from the source at which the beam size is reported in ProbeResult (0 = off)'))

        r = 'GaussianBeamResults'
        add('App::PropertyStringList', 'SourceBeam', r, translate('GaussianBeam', 'Waist, divergence and Rayleigh range of the source beam per axis'))
        add('App::PropertyStringList', 'Waists', r, translate('GaussianBeam', 'Waists found along the beam path'))
        add('App::PropertyVectorList', 'WaistPositions', r, translate('GaussianBeam', 'Global positions of the waists'))
        add('App::PropertyFloatList', 'WaistRadii', r, translate('GaussianBeam', '1/e² waist radii (mm)'))
        add('App::PropertyFloatList', 'RayleighRanges', r, translate('GaussianBeam', 'Rayleigh ranges of the waists (mm)'))
        add('App::PropertyStringList', 'ProbeResult', r, translate('GaussianBeam', 'Beam size at ProbeDistance'))
        for name in self.RESULTS:
            fp.setEditorMode(name, 1)
        for name in self.HIDDEN:
            if hasattr(fp, name):
                fp.setEditorMode(name, 2)
        self.updateEditorModes(fp)

    def updateEditorModes(self, fp):
        '''show only the inputs used by the selected BeamSpecification'''
        if not hasattr(fp, 'BeamSpecification'):
            return
        used = self.BY_SPEC.get(fp.BeamSpecification, [])
        for name in set(sum(self.BY_SPEC.values(), [])):
            if hasattr(fp, name):
                fp.setEditorMode(name, 0 if name in used else 2)

    def onChanged(self, fp, prop):
        if prop == 'BeamSpecification':
            self.updateEditorModes(fp)

    def sourceWaist(self, fp, axis):
        '''(w0, distance from the source to the waist, 1/e² half angle divergence) of axis 'Y' or 'Z' in mm / rad'''
        lam = fp.Wavelength * 1e-6
        m2 = getattr(fp, 'M2' + axis)
        spec = getattr(fp, 'BeamSpecification', SPEC_WAIST)
        if spec == SPEC_WAIST:
            w0 = getattr(fp, 'WaistRadius' + axis).Value
            if w0 <= 0:
                raise ValueError(translate('GaussianBeam', 'WaistRadius%s must be > 0') % axis)
            return w0, getattr(fp, 'WaistDistance' + axis).Value, m2 * lam / (math.pi * w0)
        angle = float(getattr(fp, 'Divergence' + axis).getValueAs('rad'))
        theta = {DIV_HALF: angle, DIV_FULL: angle / 2, DIV_FWHM: angle / FWHM_PER_HALF_ANGLE}[fp.DivergenceDefinition]
        if theta <= 0:
            raise ValueError(translate('GaussianBeam', 'Divergence%s must be > 0') % axis)
        w0 = m2 * lam / (math.pi * theta)
        if spec == SPEC_DIVERGENCE:
            return w0, 0.0, theta
        radius = getattr(fp, 'SourceRadius' + axis).Value
        if radius < w0 * (1 - 1e-9):
            raise ValueError(translate('GaussianBeam', 'SourceRadius%s = %s is smaller than the waist %s that the divergence '
                                       'and M² allow (w0 = M² λ / (π θ)): check the divergence definition and units')
                             % (axis, fmt_len(radius), fmt_len(w0)))
        zr = w0 / theta
        return w0, -zr * math.sqrt(max((radius / w0) ** 2 - 1, 0.0)), theta

    def wavelengthList(self, fp):
        '''a Gaussian beam has one wavelength'''
        return [(fp.Wavelength, 1.0)]

    # ------------------------------------------------------------ tracing
    def traceOne(self, fp, pos_local, dir_local):
        '''Trace one helper ray given in the beam's local frame; returns its global line segments'''
        pl = fp.getGlobalPlacement()
        ppos = pl.Base + pl.Rotation.multVec(pos_local)
        pdir = pl.Rotation.multVec(dir_local)
        pdir.normalize()
        self.iter = fp.MaxNrReflections
        self.lastRefIdx = []
        self.lastObject = None
        first = Part.makeLine(ppos, ppos + pdir * fp.MaxRayLength)
        return self.traceRay(fp, (first, getattr(fp, 'SourceEnergy', 100.0), 0.0))

    def traceBundle(self, fp):
        '''chief ray + 8 parabasal rays; returns (chief lines, hit log, {key: (plus, minus)}, scales)'''
        lam = fp.Wavelength * 1e-6   # nm -> mm
        x = Vector(1, 0, 0)
        axes = {'Y': Vector(0, 1, 0), 'Z': Vector(0, 0, 1)}
        self._helperRays = True
        self._hitlog = []
        try:
            chief = self.traceOne(fp, Vector(0, 0, 0), x)
            hits = self._hitlog
            self._hitlog = None
            rays, scales = {}, {}
            for name, e in axes.items():
                w0, zw, theta = self.sourceWaist(fp, name)
                rays['w' + name] = tuple(self.traceOne(fp, e * (s * POS_STEP), x) for s in (1, -1))
                rays['d' + name] = tuple(self.traceOne(fp, e * (-s * ANGLE_STEP * zw), x + e * (s * ANGLE_STEP)) for s in (1, -1))
                scales['w' + name] = w0 / POS_STEP
                scales['d' + name] = theta / ANGLE_STEP
        finally:
            self._helperRays = False
            self._hitlog = None
        return chief, hits, rays, scales

    # ------------------------------------------------------------ analysis
    def analyse(self, fp):
        chief, hits, rays, scales = self.traceBundle(fp)
        n = len(chief)
        usable = n
        for key, pair in rays.items():
            for lines in pair:
                if len(lines) != n:
                    usable = 0
                    continue
                for i in range(n):
                    if (lines[i].Vertexes[0].Point - chief[i].Vertexes[0].Point).Length > 1.0:
                        usable = min(usable, i)
                        break
        warnings = []
        if usable < n:
            warnings.append(translate('GaussianBeam', 'The beam leaves the paraxial region after %d segment(s) '
                                      '(e.g. it grazes an edge or hits a surface at a steep angle): '
                                      'results stop there.') % usable)

        segments = []
        ends = []          # (end point, path length at end) of processed segments
        prev_e1 = None
        for i in range(usable):
            a = chief[i].Vertexes[0].Point
            b = chief[i].Vertexes[-1].Point
            L = (b - a).Length
            if L < 1e-12:
                continue
            D = (b - a) / L
            # transverse displacement vectors (3D) of each helper ray at t=0 and t=L
            def disp(line, t):
                p0 = line.Vertexes[0].Point
                d = line.Vertexes[-1].Point - p0
                d.normalize()
                c = a + D * t
                s = (c - p0).dot(D) / d.dot(D)
                q = p0 + d * s
                return q - c
            R0, R1 = {}, {}
            for key, (plus, minus) in rays.items():
                R0[key] = (disp(plus[i], 0) - disp(minus[i], 0)) * (scales[key] / 2)
                R1[key] = (disp(plus[i], L) - disp(minus[i], L)) * (scales[key] / 2)
            # basis of the transverse plane: follow the image of the source Y axis
            ref = R0['wY'] if R0['wY'].Length > 1e-12 else R0['dY']
            e1 = ref - D * ref.dot(D)
            if e1.Length < 1e-15 and prev_e1 is not None:
                e1 = prev_e1 - D * prev_e1.dot(D)
            if e1.Length < 1e-15:
                e1 = D.cross(Vector(0, 0, 1)) if abs(D.z) < 0.9 else D.cross(Vector(1, 0, 0))
            e1.normalize()
            e2 = D.cross(e1)
            prev_e1 = e1
            m0 = m1 = m2 = [[0.0, 0.0], [0.0, 0.0]]
            for key in rays:
                r0 = (R0[key].dot(e1), R0[key].dot(e2))
                g = ((R1[key].dot(e1) - r0[0]) / L, (R1[key].dot(e2) - r0[1]) / L)
                m0 = madd(m0, outer(r0, r0))
                m1 = madd(m1, outer(r0, g), outer(g, r0))
                m2 = madd(m2, outer(g, g))
            # beam axis 2 (source Z) direction in this plane, made exactly perpendicular to axis 1
            refz = R0['wZ'] if R0['wZ'].Length > 1e-12 else R0['dZ']
            sign = 1.0 if refz.dot(e2) >= 0 else -1.0
            u1, u2 = (1.0, 0.0), (0.0, sign)
            # path length from the source: continue from the segment that ends where this one starts
            start = 0.0
            for p, dist in reversed(ends):
                if (p - a).Length < 1e-6:
                    start = dist
                    break
            after = ''
            for p, label in hits:
                if (p - a).Length < 1e-6:
                    after = label
                    break
            seg = Segment(a, b, e1, e2, m0, m1, m2, u1, u2, start, after)
            segments.append(seg)
            ends.append((b, start + L))
        return segments, warnings

    def results(self, fp, segments, warnings):
        source = []
        for axis in ('Y', 'Z'):
            w0, zw, theta = self.sourceWaist(fp, axis)
            if abs(zw) < 1e-12:
                where = translate('GaussianBeam', 'at the source')
            elif zw > 0:
                where = translate('GaussianBeam', '%.4f mm after the source') % zw
            else:
                where = translate('GaussianBeam', '%.4f mm behind the source') % -zw
            source.append(translate('GaussianBeam', 'Axis %s: waist w0 = %s %s, divergence %.4g mrad (1/e² half angle) = '
                                    '%.4g° FWHM full angle, zR = %s, M² = %g')
                          % (axis, fmt_len(w0), where, theta * 1e3, math.degrees(theta * FWHM_PER_HALF_ANGLE),
                             fmt_len(w0 / theta), getattr(fp, 'M2' + axis)))
        fp.SourceBeam = source
        lines, positions, radii, ranges = [], [], [], []
        for seg in segments:
            for axis, axname in ((0, 'Y'), (1, 'Z')):
                w = seg.waist(axis)
                if not w:
                    continue
                t, w0, zr = w
                p = seg.point(t)
                (l1, l2), _ = eig2(seg.W(t))
                where = translate('GaussianBeam', 'after %s') % seg.after if seg.after else translate('GaussianBeam', 'from the source')
                lines.append(translate('GaussianBeam', 'Axis %s waist: w0 = %s, zR = %s, at %s along the beam %s, '
                                       'position (%.4f, %.4f, %.4f) mm, spot %s x %s')
                             % (axname, fmt_len(w0), fmt_len(zr), '%.4f mm' % (seg.start + t), where, p.x, p.y, p.z,
                                fmt_len(math.sqrt(max(l2, 0))), fmt_len(math.sqrt(max(l1, 0)))))
                positions.append(p)
                radii.append(w0)
                ranges.append(zr)
        probe = []
        d = fp.ProbeDistance.Value
        if d > 0:
            for seg in segments:
                if seg.start - 1e-9 <= d <= seg.start + seg.length + 1e-9:
                    t = d - seg.start
                    (l1, l2), _ = eig2(seg.W(t))
                    p = seg.point(t)
                    probe.append(translate('GaussianBeam', 'At %s (%.4f, %.4f, %.4f): axis Y %s, axis Z %s, '
                                           'ellipse %s x %s (1/e² radii)')
                                 % ('%.4f mm' % d, p.x, p.y, p.z, fmt_len(seg.axisWidth(0, t)), fmt_len(seg.axisWidth(1, t)),
                                    fmt_len(math.sqrt(max(l2, 0))), fmt_len(math.sqrt(max(l1, 0)))))
            if not probe:
                probe.append(translate('GaussianBeam', 'ProbeDistance is beyond the traced beam'))
        if not lines:
            lines.append(translate('GaussianBeam', 'No waist along the traced path'))
        fp.Waists = warnings + lines
        fp.WaistPositions = positions
        fp.WaistRadii = radii
        fp.RayleighRanges = ranges
        fp.ProbeResult = probe

    # ------------------------------------------------------------ drawing
    def ellipseWire(self, seg, t, scale, minimum):
        S = sqrtm2(seg.W(t))
        c = seg.point(t)
        pts = []
        for k in range(ELLIPSE_POINTS):
            phi = 2 * math.pi * k / ELLIPSE_POINTS
            u = (math.cos(phi), math.sin(phi))
            v = (S[0][0] * u[0] + S[0][1] * u[1], S[1][0] * u[0] + S[1][1] * u[1])
            r = math.hypot(*v)
            f = scale if r * scale >= minimum else minimum / max(r, 1e-30)
            pts.append(c + seg.to3d((v[0] * f, v[1] * f)))
        pts.append(pts[0])
        return Part.makePolygon(pts)

    def beamAnalysis(self, fp):
        '''(segments, warnings) of the last recompute of the beam; analysed now if there is none.
        Used by other objects (wave detectors) so that they need not trace the beam again.'''
        cached = getattr(self, '_analysis', None)
        if cached is not None:
            return cached
        own = getattr(self, '_opticsCache', None) is None
        if own:
            self._opticsCache = self.buildOpticsCache(fp)
        try:
            self._analysis = self.analyse(fp)
        finally:
            if own:
                self.__dict__.pop('_opticsCache', None)
        return self._analysis

    def extraGeometry(self, fp):
        try:
            segments, warnings = self.analyse(fp)
            self._analysis = (segments, warnings)
            self.results(fp, segments, warnings)
        except Exception as ex:
            fp.Waists = [translate('GaussianBeam', 'Error: %s') % ex]
            FreeCAD.Console.PrintError('GaussianBeam %s: %s\n' % (fp.Label, ex))
            return []
        if not getattr(fp, 'ShowEnvelope', True):
            return []
        scale = max(fp.EnvelopeScale, 1e-6)
        shapes = []
        for seg in segments:
            minimum = 1e-6 * max(seg.length, 1.0)
            stations = [seg.length * k / STATIONS for k in range(STATIONS + 1)]
            found = [w for w in (seg.waist(0), seg.waist(1)) if w]
            waists = [w[0] for w in found]
            # dense cross sections around each waist (the focus region is ~ +/- a few Rayleigh ranges)
            for t0, w0, zr in found:
                for f in (0.15, 0.3, 0.5, 0.75, 1, 1.4, 2, 3, 4.5, 7, 11, 17):
                    for t in (t0 - f * zr, t0 + f * zr):
                        if 0 < t < seg.length:
                            stations.append(t)
            merged = []
            for t in sorted(stations + waists):     # drop cross sections that (almost) coincide
                if not merged or t - merged[-1] > 1e-4 * max(seg.length, 1e-3):
                    merged.append(t)
            stations = merged
            wires = [self.ellipseWire(seg, t, scale, minimum) for t in stations]
            try:
                shapes.append(Part.makeLoft(wires, False, True))
            except Exception:
                shapes.extend(wires)
            for t in waists:
                shapes.append(self.ellipseWire(seg, t, scale, minimum))
        return shapes

    def redrawRay(self, fp):
        self._analysis = None
        super().redrawRay(fp)
        if fp.ViewObject and fp.Power:
            try:
                fp.ViewObject.ShapeColor = tuple(fp.ViewObject.LineColor)[:3]
                fp.ViewObject.Transparency = 70
            except Exception:
                pass


class GaussianBeamViewProvider(Ray.RayViewProvider):
    def getIcon(self):
        return os.path.join(_icondir_, 'gaussianbeam.svg')


def makeGaussianBeam(position=Vector(0, 0, 0), direction=Vector(1, 0, 0), wavelength=632.8,
                     waistRadiusY=0.5, waistRadiusZ=0.5, waistDistanceY=0.0, waistDistanceZ=0.0,
                     m2Y=1.0, m2Z=1.0, maxRayLength=1000.0, envelopeScale=1.0, probeDistance=0.0,
                     divergenceY=None, divergenceZ=None, divergenceDefinition=DIV_HALF,
                     sourceRadiusY=None, sourceRadiusZ=None):
    '''Python command to create an elliptical Gaussian laser beam.
    Lengths in mm, wavelength in nm, divergence angles in radians.
    Y and Z are the beam's local transverse axes. The beam is given either by
    waist radii and positions, or (if divergenceY/Z are given) by divergence angles
    with the waist at the source, or (if also sourceRadiusY/Z are given) by divergence
    angles and the 1/e² beam radii at the source.'''
    doc = FreeCAD.ActiveDocument
    fp = doc.addObject('Part::FeaturePython', 'GaussianBeam')
    fp.Placement.Base = position
    fp.Placement.Rotation = FreeCAD.Rotation(Vector(1, 0, 0), direction)
    GaussianBeamWorker(fp, wavelength, waistRadiusY, waistRadiusZ, waistDistanceY, waistDistanceZ,
                       m2Y, m2Z, maxRayLength, envelopeScale=envelopeScale, probeDistance=probeDistance)
    if divergenceY is not None or divergenceZ is not None:
        fp.DivergenceY = '%r rad' % float(divergenceY if divergenceY is not None else divergenceZ)
        fp.DivergenceZ = '%r rad' % float(divergenceZ if divergenceZ is not None else divergenceY)
        fp.DivergenceDefinition = divergenceDefinition
        if sourceRadiusY is not None or sourceRadiusZ is not None:
            fp.SourceRadiusY = sourceRadiusY if sourceRadiusY is not None else sourceRadiusZ
            fp.SourceRadiusZ = sourceRadiusZ if sourceRadiusZ is not None else sourceRadiusY
            fp.BeamSpecification = SPEC_DIVERGENCE_RADIUS
        else:
            fp.BeamSpecification = SPEC_DIVERGENCE
    if FreeCAD.GuiUp:
        GaussianBeamViewProvider(fp.ViewObject)
    doc.recompute()
    return fp


class GaussianBeamCommand:
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        Gui.doCommand('import GaussianBeam')
        Gui.doCommand('GaussianBeam.makeGaussianBeam()')

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def GetResources(self):
        return {'Pixmap': os.path.join(_icondir_, 'gaussianbeam.svg'),
                'MenuText': QT_TRANSLATE_NOOP('GaussianBeam', 'Gaussian laser beam'),
                'ToolTip': QT_TRANSLATE_NOOP('GaussianBeam', 'Elliptical Gaussian laser beam: for each axis set the waist '
                                             'radius and position, or the divergence angle (with the waist at the source, '
                                             'or with the beam radius at the source), and M². Reports the waists (focus) '
                                             'along the path and draws the beam envelope')}


Gui.addCommand('GaussianBeam', GaussianBeamCommand())
