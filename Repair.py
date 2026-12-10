# -*- coding: utf-8 -*-

__title__ = 'Repair'
__author__ = 'Christian Bergmann'
__license__ = 'LGPL 3.0'
__doc__ = 'Reconnects objects of this workbench that lost their code when a document was saved elsewhere'

'''
A document saved by a FreeCAD whose Optics workbench lacks some object types (e.g. the original
workbench, which has no Gaussian beam, dichroic or wave detector) keeps those objects with all their
properties and results, but without the link to their Python code ("Proxy"). They no longer
recompute. When a document is opened, this module recognises such objects by their properties and
reattaches the code, keeping every property value (nothing is reset to defaults).
'''

import FreeCAD

translate = FreeCAD.Qt.translate


def _kind(obj):
    '''which of our object types a proxy-less FeaturePython is, from its properties'''
    if obj.TypeId != 'Part::FeaturePython' or getattr(obj, 'Proxy', None) is not None:
        return None
    props = set(obj.PropertiesList)
    if {'PlacementMode', 'Irradiance', 'PupilRays', 'Source'} <= props:
        return 'wavedetector'
    if {'BeamSpecification', 'WaistRadiusY', 'WaistRadiusZ', 'Waists'} <= props:
        return 'gaussianbeam'
    if getattr(obj, 'OpticalType', None) == 'dichroic' and 'FilterType' in props:
        return 'dichroic'
    if 'OpticalType' in props and 'Base' in props:
        return 'optical'          # any other optical element (lens, mirror, absorber, grating)
    if {'Power', 'Wavelength', 'MaxRayLength', 'MaxNrReflections'} <= props:
        return 'ray'
    return None


def _attach(obj, cls):
    '''set obj.Proxy to an instance of cls without running its constructor (which would reset
    the properties to their defaults)'''
    proxy = cls.__new__(cls)
    # instance state that the constructors set (optical elements: whether property changes update the shape)
    proxy.update = True
    obj.Proxy = proxy
    if hasattr(proxy, 'resetTraceState'):
        proxy.resetTraceState()
    restored = getattr(proxy, 'onDocumentRestored', None)
    if restored:
        try:
            restored(obj)
        except Exception as ex:
            FreeCAD.Console.PrintWarning('Optics repair: %s: %s\n' % (obj.Label, ex))
    return proxy


def _attachView(obj, cls):
    vobj = getattr(obj, 'ViewObject', None)
    if vobj is None:
        return
    current = getattr(vobj, 'Proxy', None)
    # a view provider whose code could not be loaded is restored as None or as a plain number
    if current is not None and not isinstance(current, (int, float, str)):
        return
    vp = cls.__new__(cls)
    vp.Object = obj
    vobj.Proxy = vp          # FreeCAD calls vp.attach(vobj)


def repairDocument(doc):
    '''reconnect proxy-less objects of this workbench; returns the repaired objects'''
    import Ray
    import OpticalObject
    import GaussianBeam
    import WaveOptics
    workers = {
        'wavedetector': (WaveOptics.WaveDetectorWorker, WaveOptics.WaveDetectorViewProvider),
        'gaussianbeam': (GaussianBeam.GaussianBeamWorker, GaussianBeam.GaussianBeamViewProvider),
        'dichroic': (OpticalObject.DichroicWorker, OpticalObject.OpticalObjectViewProvider),
        'ray': (Ray.RayWorker, Ray.RayViewProvider),
    }
    optical = {'lens': OpticalObject.LensWorker, 'mirror': OpticalObject.OpticalObjectWorker,
               'absorber': OpticalObject.OpticalObjectWorker, 'grating': getattr(OpticalObject, 'GratingWorker', None)}
    repaired = []
    for obj in doc.Objects:
        kind = _kind(obj)
        if kind is None:
            continue
        if kind == 'optical':
            cls = optical.get(getattr(obj, 'OpticalType', ''))
            if cls is None:
                continue
            vpcls = OpticalObject.OpticalObjectViewProvider
        else:
            cls, vpcls = workers[kind]
        try:
            _attach(obj, cls)
            _attachView(obj, vpcls)
            repaired.append(obj)
        except Exception as ex:
            FreeCAD.Console.PrintWarning('Optics repair: could not reconnect %s: %s\n' % (obj.Label, ex))
    if repaired:
        FreeCAD.Console.PrintMessage(translate('Optics', 'Optics workbench: reconnected %d object(s) that had lost their '
                                               'code (the document was saved where they were unknown): %s\n')
                                     % (len(repaired), ', '.join(o.Label for o in repaired)))
        for obj in repaired:
            # wave detectors keep their stored results; everything else is recalculated
            if _kind_after(obj) != 'wavedetector':
                obj.touch()
    return repaired


def _kind_after(obj):
    return 'wavedetector' if type(getattr(obj, 'Proxy', None)).__name__ == 'WaveDetectorWorker' else 'other'


class _Observer:
    '''runs the repair after a document has been opened. Python observers get no "restore finished"
    event, so the repair is queued when a document is created or activated and runs once the
    loading (including the view providers) is complete. It only looks at proxy-less objects, so
    running it again is cheap and harmless.'''

    def _queue(self, doc):
        if not FreeCAD.GuiUp:
            return
        name = doc.Name
        try:
            from PySide import QtCore
            QtCore.QTimer.singleShot(200, lambda: _repairByName(name))
        except Exception:
            pass

    def slotCreatedDocument(self, doc):
        self._queue(doc)

    def slotActivateDocument(self, doc):
        self._queue(doc)


def _repairByName(name, tries=0):
    doc = FreeCAD.getDocument(name) if name in FreeCAD.listDocuments() else None
    if doc is None:
        return
    if getattr(doc, 'Restoring', False) or getattr(doc, 'Importing', False):
        # still loading (FreeCAD processes events while it reads a large file): try again later
        if tries < 600:
            try:
                from PySide import QtCore
                QtCore.QTimer.singleShot(500, lambda: _repairByName(name, tries + 1))
            except Exception:
                pass
        return
    try:
        if repairDocument(doc):
            doc.recompute()
    except Exception as ex:
        FreeCAD.Console.PrintWarning('Optics repair: %s\n' % ex)


_observer = None


def install():
    '''register the observer once; also repair documents that are already open'''
    global _observer
    if _observer is None:
        _observer = _Observer()
        FreeCAD.addDocumentObserver(_observer)
    for name in list(FreeCAD.listDocuments()):
        _repairByName(name)
