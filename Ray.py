# -*- coding: utf-8 -*-

__title__ = 'Ray'
__author__ = 'Christian Bergmann'
__license__ = 'LGPL 3.0'

import os
import FreeCADGui as Gui
from FreeCAD import Vector, Rotation, Placement, activeDocument
import Part
import math
import traceback
from wavelength_to_rgb.gentable import wavelen2rgb
import OpticalObject
import FreeCAD

translate = FreeCAD.Qt.translate


def QT_TRANSLATE_NOOP(context, text):
    return text


_icondir_ = os.path.join(os.path.dirname(__file__), 'icons')
__doc__ = QT_TRANSLATE_NOOP('Ray (monochrome)', 'A single ray for raytracing')

INFINITY = 1677216
EPSILON = 1 / INFINITY


class RayWorker:

    def __init__(
            self,
            fp,  # an instance of Part::FeaturePython
            power=True,
            spherical=False,
            beamNrColumns=1,
            beamNrRows=1,
            beamDistance=0.1,
            hideFirst=False,
            maxRayLength=1000000,
            maxNrReflections=200,
            wavelength=580,
            order=0,
            coneAngle=360,
            ignoredElements=[],
            baseShape=None,
            focalPoint=Vector(0, 0, 100),
            rayBundleType='',
            sourceEnergy=100.0,
            radiationPattern='isotropic',
            scaleLengthByEnergy=False,
            intensityThreshold=0,
            wavelengths=[],
            wavelength_weights=[]):

        fp.addProperty('App::PropertyBool', 'Power', 'Ray',
                       translate('Ray', 'On or Off')).Power = power
        fp.addProperty(
            'App::PropertyIntegerConstraint', 'BeamNrColumns', 'Ray',
            translate(
                'Ray',
                'number of rays in a beam')).BeamNrColumns = beamNrColumns
        fp.addProperty(
            'App::PropertyIntegerConstraint', 'BeamNrRows', 'Ray',
            translate('Ray',
                      'number of rays in a beam')).BeamNrRows = beamNrRows
        fp.addProperty(
            'App::PropertyFloat', 'BeamDistance', 'Ray',
            translate(
                'Ray',
                'distance between two beams')).BeamDistance = beamDistance
        fp.addProperty(
            'App::PropertyBool', 'HideFirstPart', 'Ray',
            translate(
                'Ray',
                'hide the first part of every ray')).HideFirstPart = hideFirst
        fp.addProperty(
            'App::PropertyFloat', 'MaxRayLength', 'Ray',
            translate('Ray',
                      'maximum length of a ray')).MaxRayLength = maxRayLength
        fp.addProperty('App::PropertyIntegerConstraint', 'MaxNrReflections',
                       'Ray', translate('Ray', 'maximum number of reflections'
                                        )).MaxNrReflections = maxNrReflections
        fp.addProperty(
            'App::PropertyFloat', 'Wavelength', 'Ray',
            translate('Ray',
                      'Wavelength of the ray in nm')).Wavelength = wavelength
        fp.addProperty('App::PropertyIntegerConstraint', 'Order', 'Ray',
                       translate('Ray', 'Order of the ray')).Order = order
        fp.addProperty(
            'App::PropertyFloat', 'ConeAngle', 'Ray',
            translate('Ray', 'Angle of ray in case of Cone in degrees')
        ).ConeAngle = coneAngle
        fp.addProperty(
            'App::PropertyLinkList', 'IgnoredOpticalElements', 'Ray',
            translate('Ray', 'Optical Objects to ignore in raytracing')
        ).IgnoredOpticalElements = ignoredElements

        self.addNewProperties(fp)
        fp.Base = baseShape
        fp.FocalPoint = focalPoint   
        fp.RadiationPattern = radiationPattern
        fp.SourceEnergy = sourceEnergy
        fp.ScaleLengthByEnergy = scaleLengthByEnergy
        fp.IntensityThreshold = intensityThreshold
        fp.Wavelengths = wavelengths
        fp.WavelengthWeights = wavelength_weights

        if rayBundleType == '':
            if spherical:
                fp.RayBundleType = 'spherical'
            else:
                fp.RayBundleType = 'parallel'
        else:
            fp.RayBundleType = rayBundleType

        fp.Proxy = self
        self.resetTraceState()

    def addNewProperties(self, fp):
        # backwards compatiblity
        if not hasattr(fp, 'Base'):
            fp.addProperty(
                'App::PropertyLinkSub', 'Base', 'Ray',
                translate('Ray',
                          'FreeCAD object used as optical emitter'))
            
        if not hasattr(fp, 'FocalPoint'):
            fp.addProperty(
                'App::PropertyVector', 'FocalPoint', 'Ray',
                translate('Ray', 'Optional focal point for directed beams')
            ).FocalPoint = Vector(0, 0, 100)
                    
        if not hasattr(fp, 'RayBundleType'):
            fp.addProperty(
                'App::PropertyEnumeration', 'RayBundleType', 'Ray',
                translate(
                    'Ray',
                    'Shape of ray bundle')
            ).RayBundleType = [ 'parallel', 'spherical', 'focal' ]

            if hasattr(fp, 'Spherical') and fp.Spherical:
                fp.RayBundleType = 'spherical'
                

        if not hasattr(fp, 'SourceEnergy'):
            fp.addProperty('App::PropertyFloat', 'SourceEnergy', 'Ray', translate('Ray', 'Initial energy of the source')).SourceEnergy = 100.0
        if not hasattr(fp, 'RadiationPattern'):
            fp.addProperty('App::PropertyEnumeration', 'RadiationPattern', 'Ray', translate('Ray', 'Radiation pattern of the source')).RadiationPattern = ['isotropic', 'lambertian', 'dipole']
        #Schalter für längenabhängige Energie-Visualisierung
        if not hasattr(fp, 'ScaleLengthByEnergy'):
            fp.addProperty('App::PropertyBool', 'ScaleLengthByEnergy', 'Ray', translate('Ray', 'Scale ray length by energy')).ScaleLengthByEnergy = False

        if not hasattr(fp, 'IntensityThreshold'):
            fp.addProperty(
                'App::PropertyPercent', 'IntensityThreshold', 'Ray',
                translate('Ray', 'Ray with an intensity below this threshold is no longer simulated')
            ).IntensityThreshold = 0

        if not hasattr(fp, 'Wavelengths'):
            fp.addProperty(
                'App::PropertyFloatList', 'Wavelengths', 'Ray',
                translate('Ray', 'Optional list of wavelengths in nm. If not empty, every ray of this source '
                          'is traced once for each wavelength (and Wavelength is not used)'))
            
        if not hasattr(fp, 'WavelengthWeights'):
            fp.addProperty(
                'App::PropertyFloatList', 'WavelengthWeights', 'Ray',
                translate('Ray', 'Optional relative intensity of each entry of Wavelengths: the energy of a ray '
                          'is SourceEnergy x weight. Empty or missing entries: 1'))
            
    def onDocumentRestored(self, fp):
        self.addNewProperties(fp)

    def execute(self, fp):
        '''Do something when doing a recomputation, this method is mandatory'''
        self.addNewProperties(fp)
        # Geometry does not change while a ray is traced, so collect the
        # optical elements (and copies of their shapes) once per recompute
        # instead of once per ray segment.
        self._opticsCache = self.buildOpticsCache(fp)
        try:
            self.redrawRay(fp)
        finally:
            # never keep shapes in the proxy: it gets serialized with the document
            self.__dict__.pop('_opticsCache', None)

    def onChanged(self, fp, prop):
        '''Do something when a property has changed'''
        pass

    # The proxy only holds temporary tracing state (current refractive index stack,
    # reflection counter, last object hit). It must not be written to the document:
    # the last object hit is a FreeCAD object, which cannot be stored as JSON.
    def dumps(self):
        return None

    def loads(self, state):
        self.resetTraceState()
        return None

    def __getstate__(self):   # FreeCAD < 1.0
        return None

    def __setstate__(self, state):
        self.resetTraceState()

    def resetTraceState(self):
        self.lastRefIdx = []
        self.iter = 0
        self.lastObject = None

    def redrawRay(self, fp):
        hitname = 'HitsFrom' + fp.Label
        hitcoordsname = 'HitCoordsFrom' + fp.Label
        energyname = 'EnergyFrom' + fp.Label
        wavelengthname = 'WavelengthsFrom' + fp.Label
        for optobj in activeDocument().Objects:
            if hasattr(optobj, hitname):
                setattr(optobj, hitname, 0)
            if hasattr(optobj, hitcoordsname):
                setattr(optobj, hitcoordsname, [])
            if hasattr(optobj, energyname):
                setattr(optobj, energyname, [])
            if hasattr(optobj, wavelengthname):
                setattr(optobj, wavelengthname, [])

        try:  # check if the beam has the parameter coneAngle, this is a legacy check.
            coneAngle = float(fp.ConeAngle)
            if coneAngle > 360:
                coneAngle = 360  # cone angles larger than 360 are not possible, this is a sphere
        except:
            coneAngle = 360

        pl = fp.Placement
        posdirarray = []
        sunObj = None
        
        posdir_energy_array = []

        if fp.Base:
            fp.Placement = Placement()
            faces = []
            if len(fp.Base[1]) == 0:
                faces += fp.Base[0].Shape.Faces
            else:
                for sub in fp.Base[1]:
                    sobj = fp.Base[0].getSubObject(sub)
                    faces.append(sobj)

            sunObj = Part.makeCompound(faces)
            r2 = Rotation(fp.Placement.Rotation)
            r2.invert()
            sunObj.Placement.Rotation = r2

            posdirarray = self.getPosDirFromFaces(sunObj.Faces, fp.BeamNrRows,
                                                  fp.BeamNrColumns)

        # if a spherical 3d ray is requested create an evenly spaced ray bundle in 3d
        elif fp.RayBundleType == 'spherical':
            # make spherical beam pattern that has equally spaced rays.
            # code based from a paper by Markus Deserno from the Max-Plank_Institut fur PolymerForschung,
            # link https://www.cmu.edu/biolphys/deserno/pdf/sphere_equi.pdf
            Ncount = 0  # create counter to check how many beams actually are generated
            N = int(fp.BeamNrColumns * fp.BeamNrRows)  # N = number of rays
            if N == 0:
                return
            r = 1  # use a unit circle with radius 1 to determine the direction vector of each ray
            # required surface area for each ray for a unit circle, by dividing the surface area of the unit circle by the number of rays
            a = 2 * math.pi * (1 - math.cos(math.radians(coneAngle / 2))) / N
            d = math.sqrt(a)  # dont know but it works :-p
            # Angle step between the circles on which the points are projected
            M_angle1 = math.radians(coneAngle / 2) / d
            # Quote from paper: Regular equidistribution can be achieved by choosing circles of latitude at constant intervals d_angle1 and on these circles points with distance d_angle2, such that d_angle1 roughly equal to d_angle2 and that d_angle1*d_angle2 equals the average area per point. This then gives the following algorithm:

            # calculate the distance between the circles of the latitude
            d_angle1 = math.radians(coneAngle / 2) / M_angle1
            # calculate the distance between the points on the circumference of the circle
            d_angle2 = a / d_angle1
            pos = Vector(0, 0, 0)
            for m in range(0, math.ceil(M_angle1)):
                r = Rotation()
                r.Axis = Vector(0, 0, 1)
                angle1 = math.radians(coneAngle / 2) * (m) / M_angle1
                M_angle2 = round(2 * math.pi * math.sin(angle1) / d_angle2)
                # if the beam is 2d, create only two points on the each projecting circle
                if int(fp.BeamNrRows) == 1:
                    M_angle2 = 2
                if M_angle2 == 0:  # if angle is 0 then set one ray in the vertical position
                    angle2 = 0
                    dir = Vector(
                        math.sin(angle1) * math.cos(angle2),
                        math.sin(angle1) * math.sin(angle2), math.cos(angle1))
                    Ncount = Ncount + 1
                    posdirarray.append((pos, dir))

                for n in range(0, M_angle2):
                    angle2 = 2 * math.pi * n / M_angle2
                    dir = Vector(
                        math.sin(angle1) * math.cos(angle2),
                        math.sin(angle1) * math.sin(angle2), math.cos(angle1))
                    Ncount = Ncount + 1

                    posdirarray.append((pos, dir))
            # print("Number of rays created = ",Ncount)

        else:
            if fp.RayBundleType == 'focal':
                for row in range(fp.BeamNrRows):
                    for col in range(fp.BeamNrColumns):
                        pos = Vector(
                            fp.BeamDistance * (col - (fp.BeamNrColumns - 1) / 2),
                            fp.BeamDistance * (row - (fp.BeamNrRows - 1) / 2),
                            0
                        )
                        # Transform position relative to placement
                        pos = pl.Rotation.multVec(pos)
                        dir = (fp.FocalPoint - pos).normalize()
                        posdirarray.append((pos, dir))
            else:
                for row in range(0, int(fp.BeamNrRows)):
                    for n in range(0, int(fp.BeamNrColumns)):
                        if fp.RayBundleType == 'parallel':
                            pos = pl.Rotation.multVec(
                                Vector(0, fp.BeamDistance * n,
                                       fp.BeamDistance * row))
                            dir = Vector(1, 0, 0)
                        else:
                            r = Rotation()
                            r.Axis = Vector(0, 0, 1)
                            r.Angle = n * 2 * math.pi / fp.BeamNrColumns * coneAngle / 360
                            pos = Vector(0, 0, 0)
                            dir1 = r.multVec(Vector(1, 0, 0))

                            if row % 2 == 0:
                                r.Axis = Vector(0, 1, 0)
                            else:
                                r.Axis = Vector(1, 0, 0)

                            r.Angle = row * math.pi / fp.BeamNrRows
                            dir = r.multVec(dir1)

                        posdirarray.append((pos, dir))
            

        #linearray = self.makeInitialRay(fp, posdirarray)
        posdir_energy_array = []
        
        # Parameter auslesen (mit Fallback)
        E_start = getattr(fp, 'SourceEnergy', 100.0)
        pattern = getattr(fp, 'RadiationPattern', 'isotropic')
        
        main_dir = Vector(1, 0, 0) if pattern == 'dipole' else Vector(0, 0, 1)

        for (pos, d) in posdirarray:
            # Winkel theta zwischen Strahlrichtung und Hauptachse berechnen
            if d.Length > EPSILON:
                theta = d.getAngle(main_dir)
            else:
                theta = 0.0

            # Charakteristik anwenden
            if pattern == 'lambertian':
                # Lambert-Strahler (Cosinus), strahlt primär nach vorne
                energy = E_start * max(0.0, math.cos(theta))
            elif pattern == 'dipole':
                # Antennen-Dipol (z.B. Sinus zum Quadrat), maximal senkrecht zur Hauptachse
                energy = E_start * (math.sin(theta)**2)
            else:
                # Isotrop (gleichmäßige Verteilung)
                energy = E_start
                
            posdir_energy_array.append((pos, d, energy))

        # Array mit Energiewerten übergeben
        # each ray is traced once per wavelength of the source
        wavelengths = self.wavelengthList(fp)
        multi = len(getattr(fp, 'Wavelengths', []) or []) > 0
        linearray = []
        edgecolors = []
        try:
            for wl, weight in wavelengths:
                self._wavelength = wl
                items = posdir_energy_array if weight == 1.0 else \
                    [(p, d, e * weight) for (p, d, e) in posdir_energy_array]
                lines = self.makeInitialRay(fp, items)
                linearray.extend(lines)
                color = wavelengthColor(wl) if fp.Power else (0.5, 0.5, 0.0)
                edgecolors.extend([color] * sum(len(l.Edges) for l in lines))
        finally:
            self._wavelength = None

        for line in linearray:
            self.substractPlacement(fp, line)

        if sunObj:
            linearray.append(sunObj)
            edgecolors.extend([edgecolors[0] if edgecolors else (0.5, 0.5, 0.0)] * len(sunObj.Edges))

        # additional geometry of special ray types (e.g. a Gaussian beam envelope), in global coordinates
        extras = self.extraGeometry(fp) if fp.Power else []
        for shape in extras:
            self.substractPlacement(fp, shape)
            edgecolors.extend([edgecolors[0] if edgecolors else (0.5, 0.5, 0.0)] * len(shape.Edges))
        linearray.extend(extras)

        # transform global ray coordinate to local
        if fp.Parents:
            ray_placement_matrix = fp.getGlobalPlacement().inverse().Matrix
            ray_placement_matrix *= fp.Placement.Matrix
            for line in linearray:
                line.transformShape(ray_placement_matrix)
        placement_before = fp.Placement
        fp.Shape = Part.makeCompound(linearray)
        if fp.Placement != placement_before:
            # Outside a recompute (e.g. a macro calling execute() directly) FreeCAD
            # copies the new shape's placement - identity here - into fp.Placement,
            # which would move and rotate the ray. Put the placement back.
            fp.Placement = placement_before
        if fp.ViewObject is None:
            return
        if fp.Power == False:
            fp.ViewObject.LineColor = (0.5, 0.5, 0.0)
        else:
            fp.ViewObject.LineColor = wavelengthColor(self.wavelength(fp) if not multi else wavelengths[0][0])
        # one colour per wavelength: colour every edge (a single entry colours all edges)
        if hasattr(fp.ViewObject, 'LineColorArray'):
            if multi and fp.Power and len(edgecolors) == len(fp.Shape.Edges):
                fp.ViewObject.LineColorArray = edgecolors
            else:
                fp.ViewObject.LineColorArray = [fp.ViewObject.LineColor]

    def wavelength(self, fp):
        '''wavelength (nm) of the ray currently being traced'''
        wl = getattr(self, '_wavelength', None)
        return fp.Wavelength if wl is None else wl

    def wavelengthList(self, fp):
        '''[(wavelength, weight)] to trace: the Wavelengths list, or just Wavelength'''
        wls = list(getattr(fp, 'Wavelengths', []) or [])
        if not wls:
            return [(fp.Wavelength, 1.0)]
        weights = list(getattr(fp, 'WavelengthWeights', []) or [])
        return [(wl, weights[i] if i < len(weights) else 1.0) for i, wl in enumerate(wls)]

    def extraGeometry(self, fp):
        '''Hook for subclasses: list of shapes in global coordinates added to the ray's shape'''
        return []

    def substractPlacement(self, fp, obj):
        r2 = Rotation(fp.Placement.Rotation)
        r2.invert()
        obj.Placement.Rotation = r2
        obj.Placement.Base = r2.multVec(obj.Placement.Base - fp.Placement.Base)

    def getPosDirFromFaces(self, subShapes, BeamNrRows, BeamNrColumns):
        posdirarray = []
        for face in subShapes:
            for row in range(0, int(BeamNrRows)):
                for col in range(0, int(BeamNrColumns)):
                    if len(face.ParameterRange) == 4:
                        param1 = face.ParameterRange[0] + (
                            face.ParameterRange[1] -
                            face.ParameterRange[0]) * (row + 0.5) / BeamNrRows
                        param2 = face.ParameterRange[2] + (
                            face.ParameterRange[3] - face.ParameterRange[2]
                        ) * (col + 0.5) / BeamNrColumns
                        newdir = face.normalAt(param1, param2)
                        newpos = face.valueAt(param1, param2)
                        v = Part.Vertex(newpos)
                        if face.distToShape(v)[0] < EPSILON:
                            posdirarray.append((newpos, newdir))
                    elif len(face.ParameterRange) == 2:
                        param1 = face.ParameterRange[0] + (
                            face.ParameterRange[1] -
                            face.ParameterRange[0]) * (row + 0.5) / BeamNrRows
                        try:
                            newdir = face.normalAt(param1)
                        except:
                            newdir = Vector(1, 0, 0)

                        newpos = face.valueAt(param1)
                        posdirarray.append((newpos, newdir))

        return posdirarray

    def makeInitialRay(self, fp, posdir_energy_array):
        # initialize ray in global coordinate
        pl = fp.getGlobalPlacement()
        linearray = []
   
        for item in posdir_energy_array:
            if len(item) == 3:
                pos, dir, energy = item
            else:
                pos, dir = item
                energy = 100.0 # Fallback für Kompatibilität

            ppos = pos + pl.Base
            pdir = pl.Rotation.multVec(dir)
            if fp.Power == True:
                self.iter = fp.MaxNrReflections
                
                # Längenskalierung berechnen
                max_energy = getattr(fp, 'SourceEnergy', 100.0)
                scale_factor = 1.0
                
                # Wenn der Schalter aktiv ist, berechnen wir das Verhältnis (0.0 bis 1.0)
                if getattr(fp, 'ScaleLengthByEnergy', False) and max_energy > 0:
                    scale_factor = energy / max_energy
                
                current_length = fp.MaxRayLength * scale_factor
                
                # FreeCAD stürzt ab, bei Linie Länge gleich 0
                if current_length < EPSILON:
                    current_length = EPSILON
                    
                firstLine = Part.makeLine(
                    ppos, ppos + pdir * current_length / pdir.Length)

                # every initial ray starts fresh: no refractive index history and
                # no 'last object hit' (used by semi transparent mirrors)
                self.lastRefIdx = []
                self.lastObject = None

                try:
                    # energy dynamisch übergeben anstatt fest '100'
                    tracedLines = self.traceRay(fp, (firstLine, energy, 0.0))

                    if fp.HideFirstPart:
                        # Remove/hide first line.
                        tracedLines = tracedLines[1:]

                    linearray.extend(tracedLines)

                except Exception as ex:
                    print(ex)
                    traceback.print_exc()
            else:
                linearray.append(Part.makeLine(ppos, ppos + pdir))

        return linearray

    def buildOpticsCache(self, fp, skip=()):
        '''Collect the optical elements relevant for this ray together with their
        placement and pre-extracted geometry (shapes, faces, edges, bounding boxes).'''
        doc = fp.Document if fp.Document else activeDocument()
        cache = []
        for optobj in doc.Objects:
            if not isRelevantOptic(fp, optobj):
                continue
            # objects handled elsewhere (e.g. apertures diffracted by the wave optics module)
            if skip and (optobj.Name in skip or any(b.Name in skip for b in optobj.Base)):
                continue
            matrix = optobj.getGlobalPlacement().Matrix
            coated = getCoatedElements(optobj)
            parts = []
            for obj in optobj.Base:
                # every access to .Shape makes a copy: do it once. Containers (App::Part) have no
                # Shape attribute of their own in some sessions: Part.getShape works for every object
                shape = obj.Shape if hasattr(obj, 'Shape') else Part.getShape(obj)
                wire_only = len(shape.Solids) == 0 and len(shape.Shells) == 0
                # obj.Shape already contains obj.Placement; this adds the containers above it
                to_global = obj.getGlobalPlacement().multiply(obj.Placement.inverse()).Matrix
                edges = [(e, exactBoundBox(e), isCoated(coated, e, to_global))
                         for e in shape.Edges] if wire_only else []
                faces = []
                for f in shape.Faces:
                    surface = f.Surface
                    # planes are intersected analytically (much faster than OpenCASCADE)
                    plane = (surface.Position, surface.Axis) if isinstance(surface, Part.Plane) else None
                    faces.append((f, exactBoundBox(f), surface, isCoated(coated, f, to_global), plane))
                parts.append((exactBoundBox(shape), edges, faces))
            cache.append((optobj, matrix, matrix.inverse(), parts))
        return cache

    def getIntersections(self, fp, line):
        '''returns [(OpticalObject, [(edge/face, intersection point)] )]'''
        cache = getattr(self, '_opticsCache', None)
        if cache is None:
            cache = self.buildOpticsCache(fp)

        isec_struct = []
        for optobj, optobj_placement_matrix, inverse_matrix, parts in cache:
            # transform ray to optobj coordinate to prevent transforming all shapes to global coordinate
            optobj_line = line.transformed(inverse_matrix)
            origin = PointVec(optobj_line.Vertexes[0])
            dir = PointVec(optobj_line.Vertexes[1]) - origin
            isec_parts = []
            for obj_boundbox, edges, faces in parts:
                if not (obj_boundbox.isValid() and obj_boundbox.intersect(origin, dir)):
                    continue

                for edge, edge_bb, edge_coated in edges:
                    # get a normal to the plane where the edge is lying in
                    if (len(edge.Vertexes) == 2):
                        edgedir = PointVec(edge.Vertexes[1]) - PointVec(edge.Vertexes[0])
                    else:
                        # workaround for circles
                        edgedir = edge.valueAt(0) - edge.valueAt(0.5)

                    normal = dir.cross(edgedir)
                    if normal.Length > EPSILON:
                        plane = Part.Plane(origin, normal)
                        isec = optobj_line.Curve.intersect2d(edge.Curve, plane)
                        if isec:
                            for p in isec:
                                p2 = plane.value(p[0], p[1])
                                if not isOnSegment(p2, origin, dir):
                                    continue
                                if not isInBoundBox(p2, edge_bb):
                                    continue
                                vert = Part.Vertex(p2)
                                if vert.distToShape(edge)[0] < EPSILON:
                                    # transform edge and ray back to global coordinate
                                    vert.transformShape(optobj_placement_matrix)
                                    gedge = edge.copy()
                                    gedge.transformShape(optobj_placement_matrix)
                                    isec_parts.append((gedge, PointVec(vert), edge_coated))

                for face, face_bb, surface, face_coated, plane in faces:
                    if not face_bb.intersect(origin, dir):
                        continue
                    if plane is not None:
                        pos, axis = plane
                        dn = dir * axis
                        if abs(dn) < 1e-12 * dir.Length:
                            continue        # parallel to the plane
                        t = ((pos - origin) * axis) / dn
                        if t < 0 or t > 1:
                            continue
                        points = [Part.Point(origin + dir * t)]
                    else:
                        isec = optobj_line.Curve.intersect(surface)
                        if not isec:
                            continue
                        points = isec[0]
                    seen = set()
                    for p in points:
                        pv = PointVec(p)
                        # curve/B-spline intersections often report the same
                        # point several times: test each point only once
                        key = (round(pv.x, 6), round(pv.y, 6), round(pv.z, 6))
                        if key in seen:
                            continue
                        seen.add(key)
                        # cheap exact tests first: the point must lie on the ray
                        # segment and inside the face's bounding box
                        if not isOnSegment(pv, origin, dir):
                            continue
                        if not isInBoundBox(pv, face_bb):
                            continue
                        if not isOnFace(face, surface, pv):
                            continue
                        # transform face and ray back to global coordinate
                        p.transform(optobj_placement_matrix)
                        gface = face.copy()
                        gface.transformShape(optobj_placement_matrix)
                        isec_parts.append((gface, PointVec(p), face_coated))

            if len(isec_parts) > 0:
                isec_struct.append((optobj, isec_parts))

        return isec_struct

    def collectStatistics(self, fp, nearest_obj, neworigin, energy):
        hitname = 'HitsFrom' + fp.Label
        if not hasattr(nearest_obj, hitname):
            nearest_obj.addProperty(
                'App::PropertyQuantity', hitname, 'OpticalObject',
                translate('Ray', 'Counts the hits from') + ' ' +
                fp.Label + ' (' + translate('Ray', 'read only') + ')')
            setattr(nearest_obj, hitname, 1)
        else:
            setattr(nearest_obj, hitname,
                    getattr(nearest_obj, hitname) + 1)

        # print("A RAY coming from", fp.Label, "hits the receiver at", tuple(neworigin))
        hitcoordsname = 'HitCoordsFrom' + fp.Label
        if not hasattr(nearest_obj, hitcoordsname):
            nearest_obj.addProperty(
                'App::PropertyVectorList', hitcoordsname,
                'OpticalObject',
                translate('Ray', 'Hit coordinates from') + ' ' +
                fp.Label + ' (' + translate('Ray', 'read only') + ')')
            setattr(nearest_obj, hitcoordsname, [])
        setattr(nearest_obj, hitcoordsname,
                getattr(nearest_obj, hitcoordsname) + [neworigin])

        energyname = 'EnergyFrom' + fp.Label
        if not hasattr(nearest_obj, energyname):
            nearest_obj.addProperty(
                'App::PropertyFloatList', energyname,
                'OpticalObject',
                translate('Ray', 'Energy from') + ' ' +
                fp.Label + ' (' + translate('Ray', 'read only') + ')')
            setattr(nearest_obj, energyname, [])
        setattr(nearest_obj, energyname,
                getattr(nearest_obj, energyname) + [energy])

        # with a list of Wavelengths, also record the wavelength of each hit
        if getattr(fp, 'Wavelengths', None):
            wavelengthname = 'WavelengthsFrom' + fp.Label
            if not hasattr(nearest_obj, wavelengthname):
                nearest_obj.addProperty(
                    'App::PropertyFloatList', wavelengthname,
                    'OpticalObject',
                    translate('Ray', 'Wavelengths (nm) of the hits from') + ' ' +
                    fp.Label + ' (' + translate('Ray', 'read only') + ')')
                setattr(nearest_obj, wavelengthname, [])
            setattr(nearest_obj, wavelengthname,
                    getattr(nearest_obj, wavelengthname) + [self.wavelength(fp)])

    def traceLens(self, fp, nearest_obj, ray1, normal, isec_struct, origin):
        if len(self.lastRefIdx) == 0:
            oldRefIdx = 1
        else:
            oldRefIdx = self.lastRefIdx[len(self.lastRefIdx) - 1]

        if len(self.lastRefIdx) < 2:
            newRefIdx = 1
        else:
            newRefIdx = self.lastRefIdx[len(self.lastRefIdx) - 2]

        if OpticalObject.hasSellmeier(nearest_obj.Sellmeier):
            n = OpticalObject.refraction_index_from_sellmeier(
                self.wavelength(fp), nearest_obj.Sellmeier)
        else:
            n = nearest_obj.RefractionIndex

        if self.isInsideLens(isec_struct, origin, nearest_obj):
            # print("leave " + nearest_obj.Label)
            oldRefIdx = n
            if len(self.lastRefIdx) > 0:
                self.lastRefIdx.pop(len(self.lastRefIdx) - 1)
            # print()
        else:
            # print("enter " + nearest_obj.Label)
            newRefIdx = n
            self.lastRefIdx.append(n)

        return self.snellsLaw(ray1, oldRefIdx, newRefIdx, normal)

    def traceGrating(self, fp, nearest_obj, ray1, normal, isec_struct, origin):
        g = None
        doLens = False

        if len(self.lastRefIdx) == 0:
            oldRefIdx = 1
        else:
            oldRefIdx = self.lastRefIdx[len(self.lastRefIdx) - 1]

        if len(self.lastRefIdx) < 2:
            newRefIdx = 1
        else:
            newRefIdx = self.lastRefIdx[len(self.lastRefIdx) - 2]

        if OpticalObject.hasSellmeier(nearest_obj.Sellmeier):
            n = OpticalObject.refraction_index_from_sellmeier(
                self.wavelength(fp), nearest_obj.Sellmeier)
        else:
            n = nearest_obj.RefractionIndex

        lpm = nearest_obj.lpm
        grating_lines_plane = nearest_obj.GratingLinesPlane

        if nearest_obj.ray_order_override == True:
            order = nearest_obj.order
        else:
            order = fp.Order

        if nearest_obj.GratingType == "reflection":
            grating_type = 0
        elif nearest_obj.GratingType == "transmission - diffraction at 2nd surface":
            grating_type = 1
        else:
            grating_type = 2

        if grating_type == 0:  # reflection grating
            g = self.grating_calculation(grating_type, order,
                                         self.wavelength(fp), lpm, ray1,
                                         normal, grating_lines_plane,
                                         oldRefIdx, oldRefIdx)

        elif grating_type == 2:  # transmission grating with diffraction at first surface
            if self.isInsideLens(isec_struct, origin, nearest_obj):
                doLens = True
                # print("leave t-grating 1s " + nearest_obj.Label)
                oldRefIdx = n
                # print("old RefIdx: ", oldRefIdx, "new RefIdx: ", newRefIdx)
                if len(self.lastRefIdx) > 0:
                    self.lastRefIdx.pop(len(self.lastRefIdx) - 1)
            else:
                newRefIdx = n
                self.lastRefIdx.append(n)
                # print("enter t-grating 1s " + nearest_obj.Label)
                # print("old RefIdx: ", oldRefIdx, "new RefIdx: ", newRefIdx)
                g = self.grating_calculation(grating_type, order,
                                             self.wavelength(fp), lpm, ray1,
                                             normal,
                                             grating_lines_plane,
                                             oldRefIdx, newRefIdx)

        elif grating_type == 1:  # transmission grating with diffraction at second surface
            if self.isInsideLens(isec_struct, origin, nearest_obj):
                # print("leave t-grating 2s " + nearest_obj.Label)
                oldRefIdx = n
                # print("old RefIdx: ", oldRefIdx, "new RefIdx: ", newRefIdx)
                g = self.grating_calculation(grating_type, order,
                                             self.wavelength(fp), lpm, ray1,
                                             normal,
                                             grating_lines_plane,
                                             oldRefIdx, newRefIdx)
            else:
                doLens = True
                newRefIdx = n
                self.lastRefIdx.append(n)
                # print("enter t-grating 2s " + nearest_obj.Label)
                # print("old RefIdx: ", oldRefIdx, "new RefIdx: ", newRefIdx)

        if doLens:
            return self.snellsLaw(ray1, oldRefIdx, newRefIdx, normal)

        return (g, False)

    def traceRay(self, fp, ray_data):
        # Entpacken von Linie, Energie UND bisher geflogener Distanz
        if isinstance(ray_data, tuple):
            line = ray_data[0]
            energy = ray_data[1]
            if len(ray_data) > 2:
                total_flown = ray_data[2]
            else:
                total_flown = 0.0
        else:
            line = ray_data
            energy = getattr(fp, 'SourceEnergy', 100.0)
            total_flown = 0.0
            
        # Wir merken uns den genauen Startpunkt dieses Teil-Strahls, um später die Distanz zu messen
        old_origin = line.Vertexes[0].Point
        # optional log of every segment (start, end, refractive index, energy, object hit at the end),
        # used by the wave optics module to compute optical path lengths
        seglog = getattr(self, '_seglog', None)
        medium = self.lastRefIdx[-1] if self.lastRefIdx else 1.0
        
        nearest = Vector(INFINITY, INFINITY, INFINITY)
        nearest_parts = []

        isec_struct = self.getIntersections(fp, line)
        origin = PointVec(line.Vertexes[0])

        for isec in isec_struct:
            for ipoints in isec[1]:
                dist = ipoints[1] - origin
                if dist.Length <= nearest.Length + EPSILON:
                    np = (ipoints[1], ipoints[0], isec[0], ipoints[2] if len(ipoints) > 2 else False)
                    if abs(dist.Length - nearest.Length) < EPSILON:
                        if isec[0].OpticalType == 'absorber':
                            nearest_parts = [np]
                        elif len(nearest_parts) == 0 or nearest_parts[0][2].OpticalType == 'absorber':
                            nearest_parts.append(np)
                    else:
                        nearest_parts = [np]

                    nearest = dist

        if len(nearest_parts) == 0:
            if seglog is not None:
                seglog.append((Vector(old_origin), Vector(line.Vertexes[-1].Point), medium, energy, None))
            return [line]

        dNewRays = []  # Collects all new ray directions
        for np in nearest_parts:
            (neworigin, nearest_part, nearest_obj, nearest_coated) = np
            shortline = Part.makeLine(origin, neworigin)
            if seglog is not None:
                seglog.append((Vector(origin), Vector(neworigin), medium, energy, nearest_obj.Label))

            # helper rays (e.g. parabasal rays of a Gaussian beam) are not counted as hits
            if (isRelevantOptic(fp, nearest_obj) and nearest_obj.collectStatistics
                    and not getattr(self, '_helperRays', False)):
                self.collectStatistics(fp, nearest_obj, neworigin, energy)
            hitlog = getattr(self, '_hitlog', None)
            if hitlog is not None:
                hitlog.append((Vector(neworigin), nearest_obj.Label))

            # if fp.HideFirstPart == False or first == False:
            # When it is the first part that shall be hidden, linearray[-1]
            # was already removed at this point
            # linearray[-1] = shortline

            # The current line ends at the surface of the current optical
            # element.
            ret = [shortline]

            self.iter -= 1
            if self.iter == 0:
                return ret
            
            if energy < fp.IntensityThreshold:
                return ret

            # Compute a new ray that follows --depending on the current optical
            # element-- reflection, refraction or diffraction.
            dRay = neworigin - origin
            ray1 = dRay / dRay.Length

            P_pass = energy * (100 - nearest_obj.ReflectionRate) * (nearest_obj.Transparency) / 10000
            P_reflect = energy * (nearest_obj.ReflectionRate) / 100

            normal = self.getNormal(nearest_obj, nearest_part, origin,
                                    neworigin)
            if normal.Length == 0:
                print('Cannot determine the normal on ' + nearest_obj.Label)
                return ret

            if nearest_obj.OpticalType == 'mirror' or nearest_obj.OpticalType == 'absorber':
                if P_pass > EPSILON:
                    if self.lastObject == nearest_obj:
                        P_pass = energy
                        
                    dNewRays.append((-dRay, P_pass))

                if P_reflect > EPSILON:
                    dNewRays.append((self.mirror(dRay, normal), P_reflect))

            elif nearest_obj.OpticalType == 'lens':
                self.isInsideLensFast(isec_struct, origin, nearest_obj, nearest_part, neworigin)
                (newray, totalReflection) = self.traceLens(fp, nearest_obj, ray1, normal, isec_struct, origin)
                if self.isInsideLens(isec_struct, origin, nearest_obj):
                    P_pass = energy
                    P_reflect = 0
                elif P_reflect > EPSILON and not totalReflection:
                    dNewRays.append((self.mirror(dRay, normal), P_reflect))

                dNewRays.append((newray, P_pass))            

            elif nearest_obj.OpticalType == 'dichroic':
                # Each new ray gets its own copy of the refractive index history:
                # the reflected ray stays in the medium it came from.
                stack_before = list(self.lastRefIdx)
                n_incident = stack_before[-1] if stack_before else 1
                inside = self.isInsideLensFast(isec_struct, origin, nearest_obj, nearest_part, neworigin)
                (newray, totalReflection) = self.traceLens(fp, nearest_obj, ray1, normal, isec_struct, origin)
                stack_after = list(self.lastRefIdx)
                self.lastRefIdx = list(stack_before)

                if totalReflection:
                    dNewRays.append((newray, energy, stack_before))
                elif nearest_coated:
                    sin_incidence = n_incident * normal.cross(ray1).Length
                    T = OpticalObject.dichroic_transmission(nearest_obj, self.wavelength(fp), sin_incidence)
                    P_t = energy * T * nearest_obj.Transparency / 100
                    P_r = energy * (1 - T)
                    if P_t > EPSILON:
                        dNewRays.append((newray, P_t, stack_after))
                    if P_r > EPSILON:
                        dNewRays.append((self.mirror(dRay, normal), P_r, stack_before))
                else:
                    # uncoated face: behaves like a lens surface
                    if inside:
                        P_pass = energy
                    elif P_reflect > EPSILON:
                        dNewRays.append((self.mirror(dRay, normal), P_reflect, stack_before))
                    if P_pass > EPSILON:
                        dNewRays.append((newray, P_pass, stack_after))

            elif nearest_obj.OpticalType == 'grating':
                (newray, totalReflection) = self.traceGrating(
                    fp, nearest_obj, ray1, normal, isec_struct, origin)
                dNewRays.append((newray, P_pass))

            else:
                return ret

        newlines = []
        
        # Distanz-Tracking und Längenskalierung
        max_energy = getattr(fp, 'SourceEnergy', 100.0)
        
        # Wie weit ist der Strahl in DIESEM Teilstück geflogen? (Abstand alter Ursprung zu neuem Ursprung)
        step_distance = (neworigin - old_origin).Length
        new_total_flown = total_flown + step_distance
        
        for dNewRay in dNewRays:
            next_energy = dNewRay[1] 
            
            # 1. Wie lang darf der Strahl insgesamt (von der Quelle aus betrachtet) maximal sein?
            allowed_max_length = fp.MaxRayLength
            if getattr(fp, 'ScaleLengthByEnergy', False) and max_energy > 0:
                allowed_max_length = fp.MaxRayLength * (next_energy / max_energy)
                
            # 2. Die neue Zeichenlänge ist die erlaubte Länge minus der bereits geflogenen Strecke!
            current_length = allowed_max_length - new_total_flown
            
            # Wenn der Strahl seine maximale Reichweite aufgebraucht hat, wird er nicht mehr weitergezeichnet
            if current_length < EPSILON:
                continue
                
            nl = Part.makeLine(
                neworigin,
                neworigin - dNewRay[0] * current_length / dNewRay[0].Length)
                
            # Den neuen Strahl samt Energie und der neuen aufsummierten Distanz an die Rekursion übergeben
            newlines.append((nl, next_energy, new_total_flown,
                             dNewRay[2] if len(dNewRay) > 2 else None))

        self.lastObject = nearest_obj

        for line in newlines:
            if line[3] is not None:
                self.lastRefIdx = list(line[3])
            ret.extend(self.traceRay(fp, line[:3]))

        return ret

    def getNormal(self, nearest_obj, nearest_part, origin, neworigin):
        dRay = neworigin - origin
        if hasattr(nearest_part, 'Curve'):
            param = nearest_part.Curve.parameter(neworigin)
            tangent = nearest_part.tangentAt(param)
            normal1 = dRay.cross(tangent)
            normal = tangent.cross(normal1)
            if normal.Length < EPSILON:
                return Vector(0, 0, 0)
            normal = normal / normal.Length

        elif hasattr(nearest_part, 'Surface'):
            uv = nearest_part.Surface.parameter(neworigin)
            normal = nearest_part.normalAt(uv[0], uv[1])
        else:
            return Vector(0, 0, 0)

        cosangle = dRay * normal / (dRay.Length * normal.Length)
        if cosangle < 0:
            normal = -normal

        return normal

    def mirror(self, dRay, normal):
        return 2 * normal * (dRay * normal) - dRay

    def snellsLaw(self, ray, n1, n2, normal):
        root = 1 - n1 / n2 * n1 / n2 * normal.cross(ray) * normal.cross(ray)
        if root < 0:  # total reflection
            return (self.mirror(ray, normal), True)

        refractedRay = -n1 / n2 * normal.cross(
            (-normal).cross(ray)) - normal * math.sqrt(root)

        return (refractedRay, False)

    def grating_calculation(self, grating_type, order, wavelength, lpm, ray,
                            normal, g_g_p_vector, n1, n2):  # from Ludwig 1970
        # get parameters
        wavelength = wavelength / 1000
        ray = ray / ray.Length
        surf_norma = -normal  # the normal seems to be in ray direction so change this
        surf_norma = surf_norma / surf_norma.Length  # normalize the surface normal
        # hypothetical first vector determining the orientation of the grating rules. This vector is normal to a plane that would cause the rules by intersection with the surface of the grating.
        g_g_p_vector = g_g_p_vector / g_g_p_vector.Length

        # print("Grating normal = ", normal)
        # print("ray = ", ray[0], ray[1], ray[2])
        # print("Grating normal = ", surf_norma)
        # print("wavelength= ", wavelength)
        # print("g_g_p_vector = ", g_g_p_vector)

        P = g_g_p_vector.cross(surf_norma)
        P = P / P.Length
        # print("P",P)
        D = surf_norma.cross(P)
        # print("D", D)
        D = D / D.Length
        mu = n1 / n2
        # print("mu", mu)
        d = 1000 / lpm
        # print("d",d)
        T = (order * wavelength) / (n1 * d)
        # print("T", T)
        # print("ray", ray[0], ray[1], ray[2])
        V = (mu * (ray[0] * surf_norma[0] + ray[1] * surf_norma[1] +
                   ray[2] * surf_norma[2])) / surf_norma.dot(surf_norma)
        # print("V", V)
        W = (mu**2 - 1 + T**2 - 2 * mu * T *
             (ray[0] * D[0] + ray[1] * D[1] + ray[2] * D[2])
             ) / surf_norma.dot(surf_norma)
        # print("W", W)
        # print("calc_test ", (ray[0]*D[0]+ray[1]*D[1]+ray[2]*D[2]))
        # print ("W>V**2? ", W>V**2)
        Q = ((-2 * V + ((2 * V)**2 - 4 * W)**0.5) / 2,
             (-2 * V - ((2 * V)**2 - 4 * W)**0.5) / 2)
        # print("Q",Q)

        if grating_type == 0:  # reflection grating
            # S_ = mu*ray_trans-T*D+max(Q)*surf_norma_trans
            S_0 = mu * ray[0] - T * D[0] + max(Q) * surf_norma[0]
            S_1 = mu * ray[1] - T * D[1] + max(Q) * surf_norma[1]
            S_2 = mu * ray[2] - T * D[2] + max(Q) * surf_norma[2]
            S_ = Vector(S_0, S_1, S_2)
        else:  # transmission grating
            # S_ = mu*ray-T*D+min(Q)*surf_norma
            S_0 = mu * ray[0] - T * D[0] + min(Q) * surf_norma[0]
            S_1 = mu * ray[1] - T * D[1] + min(Q) * surf_norma[1]
            S_2 = mu * ray[2] - T * D[2] + min(Q) * surf_norma[2]
            S_ = Vector(S_0, S_1, S_2)

        S_ = -S_
        # print("S_", S_)
        return S_

    def check2D(self, objlist):
        nvec = Vector(1, 1, 1)
        for obj in objlist:
            bbox = obj.BoundBox
            if bbox.XLength > EPSILON:
                nvec.x = 0
            if bbox.YLength > EPSILON:
                nvec.y = 0
            if bbox.ZLength > EPSILON:
                nvec.z = 0

        return nvec
        
    def isInsideLensFast(self, isec_struct, origin, lens, part, hitpoint):
        '''Same answer as isInsideLens, usually without OpenCASCADE's point classifier (the slowest
        step of tracing). Two cheap tests: the number of crossings of the lens surface ahead of origin
        (odd inside a closed solid), and the direction of the ray against the outward normal of the face
        it hits (leaving the solid if they point the same way). If they agree that is the answer,
        otherwise the exact classifier decides. The result is remembered for this ray segment.'''
        result = None
        if hasattr(part, 'Surface'):
            try:
                count = 0
                for isec in isec_struct:
                    if lens == isec[0]:
                        count = len(isec[1])
                        break
                parity = count % 2 == 1
                uv = part.Surface.parameter(hitpoint)
                leaving = (hitpoint - origin) * part.normalAt(uv[0], uv[1]) > 0
                if parity == leaving:
                    result = parity
            except Exception:
                result = None
        if result is None:
            self._insideMemo = None
            result = self.isInsideLens(isec_struct, origin, lens)
        self._insideMemo = (isec_struct, lens, result)
        return result

    def isInsideLens(self, isec_struct, origin, lens):
        memo = getattr(self, '_insideMemo', None)
        if memo is not None and memo[0] is isec_struct and memo[1] is lens:
            return memo[2]
        lens_placement_matrix = lens.getGlobalPlacement().Matrix
        origin = lens_placement_matrix.inverse().multVec(origin)
        nr_solids = 0
        for b in lens.Base:
            for sol in (b.Shape if hasattr(b, 'Shape') else Part.getShape(b)).Solids:
                nr_solids += 1
                if sol.isInside(origin, EPSILON, True):
                    return True

        if nr_solids == 0:
            for isec in isec_struct:
                if lens == isec[0]:                    
                    return len(isec[1]) % 2 == 1

        return False


def wavelengthColor(wavelength):
    '''RGB colour (0..1) of a wavelength in nm; white outside the visible range'''
    try:
        rgb = wavelen2rgb(wavelength)
    except ValueError:
        rgb = (255, 255, 255)
    return (rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)


def PointVec(point):
    '''Converts a Part::Point to a FreeCAD::Vector'''
    return Vector(point.X, point.Y, point.Z)


def isOnSegment(point, origin, dir):
    '''True if point lies on the segment origin..origin+dir, excluding the start point.
    Same test as the former vert.distToShape(line) < EPSILON and dist > EPSILON,
    done with vector arithmetic instead of the OpenCASCADE distance solver.'''
    rel = point - origin
    if rel.Length <= EPSILON:
        return False
    len2 = dir * dir
    if len2 < EPSILON * EPSILON:
        return False
    t = (rel * dir) / len2
    seglen = math.sqrt(len2)
    if t * seglen < -EPSILON or (t - 1) * seglen > EPSILON:
        return False
    return (rel - dir * t).Length < EPSILON


def exactBoundBox(shape):
    '''Bounding box from the exact geometry, slightly enlarged.
    shape.BoundBox can be too small: once a shape has been displayed in the 3D view, OpenCASCADE takes
    the box from the display mesh, whose vertices miss the extremes of curved faces (by up to the mesh
    deflection). A ray through such an extreme (e.g. the apex of a thin cylinder) was then rejected.'''
    try:
        key = (shape.hashCode(), shape.ShapeType)
    except Exception:
        key = None
    if key is not None and key in _exactBoxes:
        return FreeCAD.BoundBox(_exactBoxes[key])
    try:
        bb = shape.optimalBoundingBox(False, False)
    except Exception:
        bb = shape.BoundBox
    if bb.isValid():
        bb.enlarge(1e-6 * max(bb.DiagonalLength, 1.0))
    if key is not None:
        if len(_exactBoxes) > 100000:
            _exactBoxes.clear()
        _exactBoxes[key] = FreeCAD.BoundBox(bb)
    return bb


# exact bounding boxes of the optical elements' shapes, kept between recomputes (the same
# geometry has the same hash code; a changed shape gets a new one)
_exactBoxes = {}


def isInBoundBox(point, bb):
    tol = EPSILON + 1e-7
    return (bb.XMin - tol <= point.x <= bb.XMax + tol and
            bb.YMin - tol <= point.y <= bb.YMax + tol and
            bb.ZMin - tol <= point.z <= bb.ZMax + tol)


def isOnFace(face, surface, point):
    '''True if a point on the (untrimmed) surface lies inside the trimmed face.'''
    try:
        u, v = surface.parameter(point)
        if face.isPartOfDomain(u, v):
            return True
        uper, vper = surface.isUPeriodic(), surface.isVPeriodic()
        if not (uper or vper):
            return False
        # periodic surfaces (cylinders, spheres, revolved B-splines, ...) may report
        # parameters in a different period than the face uses: try shifting them
        u0, u1, v0, v1 = surface.bounds()
        us = [u, u - (u1 - u0), u + (u1 - u0)] if uper else [u]
        vs = [v, v - (v1 - v0), v + (v1 - v0)] if vper else [v]
        for uu in us:
            for vv in vs:
                if (uu, vv) != (u, v) and face.isPartOfDomain(uu, vv):
                    return True
        # still unsure: fall back to the exact (slow) solver
    except Exception:
        pass
    return Part.Vertex(point).distToShape(face)[0] < EPSILON


def getCoatedElements(optobj):
    '''None if optobj has no coating, "all" if every face is coated, otherwise
    a list of signatures (type, global centre of mass, area or length) of the
    coated faces/edges. Matching by geometry instead of by name works no matter
    which object the link points to (e.g. a PartDesign feature inside the Body
    that is the Base).'''
    if getattr(optobj, 'OpticalType', '') != 'dichroic':
        return None
    links = getattr(optobj, 'CoatedFaces', [])
    if not links:
        return 'all'
    signatures = []
    for obj, subs in links:
        if isinstance(subs, str):
            subs = [subs]
        to_global = obj.getGlobalPlacement().Matrix
        for sub in subs:
            try:
                element = Part.getShape(obj, sub, needSubElement=True, transform=False)
            except Exception:
                continue
            if element.isNull():
                continue
            signatures.append(elementSignature(element.transformed(to_global)))
    return signatures


def elementSignature(shape):
    if shape.ShapeType == 'Face':
        return ('Face', shape.CenterOfMass, shape.Area)
    return (shape.ShapeType, shape.CenterOfMass, shape.Length)


def isCoated(coated, element, to_global):
    '''element: face or edge of a Base shape; to_global: matrix to global coordinates'''
    if coated is None:
        return False
    if coated == 'all':
        return True
    kind, centre, size = elementSignature(element.transformed(to_global))
    for kind2, centre2, size2 in coated:
        if (kind == kind2 and (centre - centre2).Length < 1e-5
                and abs(size - size2) <= 1e-6 * max(size, size2) + 1e-9):
            return True
    return False


def isOpticalObject(obj):
    return obj.TypeId == 'Part::FeaturePython' and hasattr(
        obj, 'OpticalType') and hasattr(obj, 'Base')


def isRelevantOptic(fp, obj):
    '''Determine if given object is a workbench optical component and if it should be considered in the ray calculation'''
    if hasattr(fp, "IgnoredOpticalElements"):
        return (isOpticalObject(obj)
                and (obj not in fp.IgnoredOpticalElements))

    # for older documents where rays do not have the IgnoredOpticalElements field we
    # will just return the old function, which checks only if the object is of "OpticalType"
    return isOpticalObject(obj)


class RayViewProvider:

    def __init__(self, vobj):
        '''Set this object to the proxy object of the actual view provider'''
        vobj.Proxy = self
        self.Object = vobj.Object

    def getIcon(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        if self.Object.Base:
            return os.path.join(_icondir_, 'emitter.svg')
        elif self.Object.RayBundleType == 'spherical':
            return os.path.join(_icondir_, 'sun.svg')
        elif self.Object.RayBundleType == 'focal':
            return os.path.join(_icondir_, 'raygridfocal.svg')
        else:
            if self.Object.BeamNrColumns * self.Object.BeamNrRows <= 1:
                if len(self.Object.Wavelengths) > 1:
                    return os.path.join(_icondir_, 'raysun.svg')
                else:
                    return os.path.join(_icondir_, 'ray.svg')
            else:
                return os.path.join(_icondir_, 'rayarray.svg')

    def attach(self, vobj):
        '''Setup the scene sub-graph of the view provider, this method is mandatory'''
        self.Object = vobj.Object
        self.onChanged(vobj, 'Power')

    def updateData(self, fp, prop):
        '''If a property of the handled feature has changed we have the chance to handle this here'''
        pass

    def claimChildren(self):
        '''Return a list of objects that will be modified by this feature'''
        if not self.Object.Base:
            return []

        return self.Object.Base

    def onDelete(self, feature, subelements):
        '''Here we can do something when the feature will be deleted'''
        return True

    def onChanged(self, fp, prop):
        '''Here we can do something when a single property got changed'''
        pass

    def __getstate__(self):
        '''When saving the document this object gets stored using Python's json module.\
                Since we have some un-serializable parts here -- the Coin stuff -- we must define this method\
                to return a tuple of all serializable objects or None.'''
        return None

    def __setstate__(self, state):
        '''When restoring the serialized object from document we have the chance to set some internals here.\
                Since no data were serialized nothing needs to be done here.'''
        return None


class Ray():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        '''Will be called when the feature is executed.'''
        # Generate commands in the FreeCAD python console to create Ray
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('OpticsWorkbench.makeRay()')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if activeDocument():
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {
            'Pixmap': os.path.join(_icondir_, 'ray.svg'),
            'Accel': '',  # a default shortcut (optional)
            'MenuText': QT_TRANSLATE_NOOP('Ray (monochrome)',
                                          'Ray (monochrome)'),
            'ToolTip': __doc__
        }


class RaySun():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        '''Will be called when the feature is executed.'''
        # Generate commands in the FreeCAD python console to create Ray
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('OpticsWorkbench.makeSunRay()')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if activeDocument():
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {
            'Pixmap':
            os.path.join(_icondir_, 'raysun.svg'),
            'Accel':
            '',  # a default shortcut (optional)
            'MenuText':
            QT_TRANSLATE_NOOP('Ray (sun light)', 'Ray (sun light)'),
            'ToolTip':
            QT_TRANSLATE_NOOP(
                'Ray (sun light)',
                'A bunch of rays with different wavelengths of visible light')
        }


class Beam2D():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        '''Will be called when the feature is executed.'''
        # Generate commands in the FreeCAD python console to create Ray
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand(
            'OpticsWorkbench.makeRay(beamNrColumns=50, beamDistance=0.1, rayBundleType="parallel")')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if activeDocument():
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {
            'Pixmap':
            os.path.join(_icondir_, 'rayarray.svg'),
            'Accel':
            '',  # a default shortcut (optional)
            'MenuText':
            QT_TRANSLATE_NOOP('Beam', '2D Beam'),
            'ToolTip':
            QT_TRANSLATE_NOOP('Beam', 'A row of multiple rays for raytracing')
        }


class RadialBeam2D():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        '''Will be called when the feature is executed.'''
        # Generate commands in the FreeCAD python console to create Ray
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand(
            'OpticsWorkbench.makeRay(beamNrColumns=64, rayBundleType="spherical")')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if activeDocument():
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {
            'Pixmap':
            os.path.join(_icondir_, 'sun.svg'),
            'Accel':
            '',  # a default shortcut (optional)
            'MenuText':
            QT_TRANSLATE_NOOP('2D Radial Beam', '2D Radial Beam'),
            'ToolTip':
            QT_TRANSLATE_NOOP(
                '2D Radial Beam',
                'Rays coming from one point going to all directions in a 2D plane'
            )
        }


class SphericalBeam():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        '''Will be called when the feature is executed.'''
        # Generate commands in the FreeCAD python console to create Ray
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand(
            'OpticsWorkbench.makeRay(beamNrColumns=8, beamNrRows=8, rayBundleType="spherical")'
        )

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if activeDocument():
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {
            'Pixmap':
            os.path.join(_icondir_, 'sun3D.svg'),
            'Accel':
            '',  # a default shortcut (optional)
            'MenuText':
            QT_TRANSLATE_NOOP('Spherical Beam', 'Spherical Beam'),
            'ToolTip':
            QT_TRANSLATE_NOOP(
                'Spherical Beam',
                'Rays coming from one point going to all directions')
        }


class RedrawAll():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        '''Will be called when the feature is executed.'''
        # Generate commands in the FreeCAD python console to create Ray
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('OpticsWorkbench.restartAll()')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if activeDocument():
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {
            'Pixmap': os.path.join(_icondir_, 'Anonymous_Lightbulb_Lit.svg'),
            'Accel': '',  # a default shortcut (optional)
            'MenuText': QT_TRANSLATE_NOOP('Start', '(Re)start simulation'),
            'ToolTip': QT_TRANSLATE_NOOP('Start', '(Re)start simulation')
        }


class AllOff():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        '''Will be called when the feature is executed.'''
        # Generate commands in the FreeCAD python console to create Ray
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('OpticsWorkbench.allOff()')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if activeDocument():
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {
            'Pixmap': os.path.join(_icondir_, 'Anonymous_Lightbulb_Off.svg'),
            'Accel': '',  # a default shortcut (optional)
            'MenuText': QT_TRANSLATE_NOOP('Off', 'Switch off lights'),
            'ToolTip': QT_TRANSLATE_NOOP('Off',
                                         'Switch off all rays and beams')
        }

class GridToFocalBeam():
    '''A grid of rays converging toward a focal point'''

    def Activated(self):
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('r = OpticsWorkbench.makeRay(beamNrColumns=10, beamNrRows=3, beamDistance=1.0, rayBundleType="focal", focalPoint=FreeCAD.Vector(0, 0, 100))')

    def IsActive(self):
        return activeDocument() is not None

    def GetResources(self):
        return {
            'Pixmap': os.path.join(_icondir_, 'raygridfocal.svg'),  # You can add your own icon
            'Accel': '',
            'MenuText': QT_TRANSLATE_NOOP('Grid Focal Beam', 'Grid Focal Beam'),
            'ToolTip': QT_TRANSLATE_NOOP('Grid Focal Beam', 'Grid of rays all directed toward a focal point')
        }

Gui.addCommand('Ray (monochrome)', Ray())
Gui.addCommand('Ray (sun light)', RaySun())
Gui.addCommand('Beam', Beam2D())
Gui.addCommand('2D Radial Beam', RadialBeam2D())
Gui.addCommand('Spherical Beam', SphericalBeam())
Gui.addCommand('Start', RedrawAll())
Gui.addCommand('Off', AllOff())
Gui.addCommand('Grid Focal Beam', GridToFocalBeam())
