# -*- coding: utf-8 -*-

from PySide.QtCore import QT_TRANSLATE_NOOP
__title__ = 'OpticalObject'
__author__ = 'Christian Bergmann'
__license__ = 'LGPL 3.0'
__doc__ = 'Declare your FreeCAD objects to be optical mirrors, lenses or absorbers'

import os
import json
import FreeCADGui as Gui
import FreeCAD
import math
translate = FreeCAD.Qt.translate


_icondir_ = os.path.join(os.path.dirname(__file__), 'icons')

INFINITY = 1677216
EPSILON = 1/INFINITY


class OpticalObjectWorker:
    def __init__(self,
                 fp,    # an instance of Part::FeaturePython
                 base=[],
                 type='mirror',
                 collectStatistics=False,
                 transparency=0,
                 reflectionRate=0):
        self.update = False

        fp.addProperty('App::PropertyEnumeration', 'OpticalType',
                       'OpticalObject', '').OpticalType = ['mirror', 'absorber', 'lens', 'grating']
        fp.addProperty('App::PropertyLinkList',  'Base',   'OpticalObject',
                       translate('Mirror', 'FreeCAD objects to be mirrors or absorbers')).Base = base

        fp.OpticalType = type
        self.addNewPoperties(fp)
        fp.Transparency = transparency
        fp.ReflectionRate = reflectionRate
        fp.collectStatistics = collectStatistics
        fp.Proxy = self
        self.update = True

    def execute(self, fp):
        self.addNewPoperties(fp)

    def onChanged(self, fp, prop):
        pass

    def onDocumentRestored(self, fp):
        # backwards compatiblity
        self.addNewPoperties(fp)

    def addNewPoperties(self, fp):
        if not hasattr(fp, 'Transparency'):
            fp.addProperty('App::PropertyPercent',  'Transparency',   'OpticalObject',
                           translate('Mirror', 'Percentage of light that passes through the semi transparent object')).Transparency = 0
            
        if not hasattr(fp, 'ReflectionRate'):
            fp.addProperty('App::PropertyPercent',  'ReflectionRate',   'OpticalObject',
                           translate('Mirror', 'Percentage of light that will be reflected at the surface')).ReflectionRate = 0
            if fp.OpticalType == 'mirror':
                fp.ReflectionRate = 100 - fp.Transparency
            
        if not hasattr(fp, 'collectStatistics'):
            fp.addProperty('App::PropertyBool',  'collectStatistics',   'OpticalObject',
                       translate('Mirror', 'Count number and coordinates of ray hits')).collectStatistics = False

class LensWorker(OpticalObjectWorker):
    def __init__(self,
                 fp,    # an instance of Part::FeaturePython
                 base=[],
                 RefractionIndex=1,
                 material='',
                 collectStatistics=False,
                 transparency=100,
                 reflectionRate=0):
        super().__init__(fp, base, 'lens', collectStatistics, transparency, reflectionRate) 
        self.update = False
        fp.addProperty('App::PropertyFloat',  'RefractionIndex',   'Lens',
                       translate('Lens', 'Refractive Index at 580nm (depends on material)')).RefractionIndex = RefractionIndex
        fp.addProperty(
            'App::PropertyFloatList',
            'Sellmeier',
            'Lens',
            'Sellmeier coefficients. [B1, B2, B3, C1, C2, C3]\n C1, C2, C3 in (nm)².\n' +
            'Any number of terms: [B1, .., Bk, C1, .., Ck].\n' +
            translate('Lens', 'Usually noted in (µm)² in literature,') + '\n (µm)²=10⁶(nm)².')

        material_names = list(getMaterials())

        fp.addProperty('App::PropertyEnumeration', 'Material',
                       'Lens', '').Material = material_names

        self.update = True
        fp.Proxy = self

        if material in material_names:
            fp.Material = material
        else:
            fp.Material = '?'

    def execute(self, fp):
        pass

    def onDocumentRestored(self, fp):   
        # backwards compatiblity
        self.addNewPoperties(fp)
        updateMaterialList(self, fp)

    def onChanged(self, fp, prop):
        if not self.update:
            return
        self.update = False

        if not hasattr(fp, 'Sellmeier'):
            return

        if prop == 'Material':
            # sellmeier = self.getMaterials()[fp.Material]
            sellmeier = getMaterials()[fp.Material]
            fp.Sellmeier = sellmeier
            fp.RefractionIndex = refraction_index_from_sellmeier(
                wavelength=580, sellmeier=fp.Sellmeier)

        if prop == 'Sellmeier':
            fp.RefractionIndex = refraction_index_from_sellmeier(
                wavelength=580, sellmeier=fp.Sellmeier)

        if prop == 'RefractionIndex':
            fp.Material = '?'
            fp.Sellmeier = []

        self.update = True


class GratingWorker(LensWorker):
    def __init__(self,
                 fp,    # an instance of Part::FeaturePython
                 base=[],
                 RefractionIndex=1,
                 material='',
                 lpm=500,
                 GratingType="reflection",
                 GratingLinesPlane=FreeCAD.Vector(0, 1, 0),
                 order=1,
                 ray_order_override=False,
                 collectStatistics=False,
                 transparency=100,
                 reflectionRate=0):
        super().__init__(fp, base, RefractionIndex, material, collectStatistics, transparency, reflectionRate) 
        
        self.update = False
        fp.addProperty('App::PropertyFloat', 'lpm', 'Grating',
                       translate('Grating', 'lines per millimeter')).lpm = lpm
        fp.addProperty('App::PropertyEnumeration', 'GratingType', 'Grating',
                       translate('Grating', 'reflection or transmission')).GratingType = ["reflection", "transmission - diffraction at 2nd surface", "transmission - diffraction at 1st surface"]
        fp.addProperty('App::PropertyVector', 'GratingLinesPlane', 'Grating',
                       translate('Grating', 'Normal of a hypothetical set of planes that intersect the grating surface, to define the rulings of the grating as these intersection lines')).GratingLinesPlane = GratingLinesPlane
        fp.addProperty('App::PropertyFloat', 'order', 'Grating',
                       translate('Grating', 'order of diffraction, set by grating')).order = order
        fp.addProperty('App::PropertyBool', 'ray_order_override', 'Grating',
                       translate('Grating', 'if true, order of grating overrides order of ray, if false, ray order is used')).ray_order_override = ray_order_override
        fp.OpticalType = 'grating'
        fp.GratingType = GratingType

        self.update = True
        fp.Proxy = self

    def execute(self, fp):
        pass

    def onDocumentRestored(self, fp):
        # backwards compatiblity
        self.addNewPoperties(fp)
        updateMaterialList(self, fp)

    def onChanged(self, fp, prop):
        if not self.update:
            return
        self.update = False

        if not hasattr(fp, 'Sellmeier'):
            return

        if prop == 'Material':
            sellmeier = getMaterials()[fp.Material]
            fp.Sellmeier = sellmeier
            fp.RefractionIndex = refraction_index_from_sellmeier(
                wavelength=580, sellmeier=fp.Sellmeier)

        if prop == 'Sellmeier':
            fp.RefractionIndex = refraction_index_from_sellmeier(
                wavelength=580, sellmeier=fp.Sellmeier)

        if prop == 'RefractionIndex':
            fp.Material = '?'
            fp.Sellmeier = []

        self.update = True


class DichroicWorker(LensWorker):
    '''A refractive substrate (like a lens) with one or more coated faces that act
    as a wavelength-selective (dichroic) filter: at a coated face every ray is split
    into a transmitted (refracted) part and a reflected part.'''

    FILTER_TYPES = ['longpass', 'shortpass', 'bandpass', 'bandstop']

    def __init__(self,
                 fp,    # an instance of Part::FeaturePython
                 base=[],
                 coatedFaces=[],
                 filterType='longpass',
                 edgeWavelength=500,
                 centerWavelength=550,
                 bandwidth=50,
                 transitionWidth=0,
                 passTransmission=100,
                 blockTransmission=0,
                 effectiveIndex=0,
                 designAngle=45,
                 RefractionIndex=1,
                 material='NBK7/Window glass',
                 collectStatistics=False,
                 transparency=100,
                 reflectionRate=0):
        super().__init__(fp, base, RefractionIndex, material, collectStatistics, transparency, reflectionRate)
        self.update = False
        fp.OpticalType = ['mirror', 'absorber', 'lens', 'grating', 'dichroic']
        fp.OpticalType = 'dichroic'
        self.addDichroicProperties(fp)
        fp.CoatedFaces = coatedFaces
        fp.FilterType = filterType
        fp.EdgeWavelength = edgeWavelength
        fp.CenterWavelength = centerWavelength
        fp.Bandwidth = bandwidth
        fp.TransitionWidth = transitionWidth
        fp.PassTransmission = passTransmission
        fp.BlockTransmission = blockTransmission
        fp.EffectiveIndex = effectiveIndex
        fp.DesignAngle = designAngle
        self.update = True
        fp.Proxy = self

    def addDichroicProperties(self, fp):
        def add(ptype, name, doc):
            if not hasattr(fp, name):
                fp.addProperty(ptype, name, 'Dichroic', doc)
                return True
            return False

        # Global link: the coated face may belong to a feature inside a PartDesign
        # Body or App::Part, which a normal (local scope) link reports as out of scope.
        if hasattr(fp, 'CoatedFaces') and fp.getTypeIdOfProperty('CoatedFaces') != 'App::PropertyLinkSubListGlobal':
            value = fp.CoatedFaces
            fp.removeProperty('CoatedFaces')
            add('App::PropertyLinkSubListGlobal', 'CoatedFaces',
                translate('Dichroic', 'Faces that carry the dichroic coating. Empty: every face is coated'))
            fp.CoatedFaces = value
        add('App::PropertyLinkSubListGlobal', 'CoatedFaces',
            translate('Dichroic', 'Faces that carry the dichroic coating. Empty: every face is coated'))
        if add('App::PropertyEnumeration', 'FilterType',
               translate('Dichroic', 'longpass: transmits long wavelengths, reflects short ones.\n'
                         'shortpass: transmits short wavelengths, reflects long ones.\n'
                         'bandpass: transmits CenterWavelength +/- Bandwidth/2, reflects the rest.\n'
                         'bandstop: reflects CenterWavelength +/- Bandwidth/2, transmits the rest.')):
            fp.FilterType = self.FILTER_TYPES
        add('App::PropertyFloat', 'EdgeWavelength',
            translate('Dichroic', 'Longpass / shortpass: wavelength (nm) at 50% transmission'))
        add('App::PropertyFloat', 'CenterWavelength',
            translate('Dichroic', 'Bandpass / bandstop: center wavelength (nm)'))
        add('App::PropertyFloat', 'Bandwidth',
            translate('Dichroic', 'Bandpass / bandstop: full width (nm) between the two 50% points'))
        add('App::PropertyFloat', 'TransitionWidth',
            translate('Dichroic', 'Steepness of each edge: wavelength span (nm) from 10% to 90% of the transmission step. 0 = ideal step'))
        add('App::PropertyPercent', 'PassTransmission',
            translate('Dichroic', 'Transmission (%) in the pass band. The rest is reflected'))
        add('App::PropertyPercent', 'BlockTransmission',
            translate('Dichroic', 'Transmission (%) in the reflection (blocked) band. The rest is reflected'))
        add('App::PropertyFloat', 'EffectiveIndex',
            translate('Dichroic', 'Effective index of the coating for the angle-of-incidence shift of the edges '
                      '(typically 1.5 - 2.1). 0 = no angle dependence'))
        add('App::PropertyFloat', 'DesignAngle',
            translate('Dichroic', 'Angle of incidence (degrees) at which the edge wavelengths are specified'))

    def onDocumentRestored(self, fp):
        self.addNewPoperties(fp)
        self.addDichroicProperties(fp)
        updateMaterialList(self, fp)


def dichroic_transmission(fp, wavelength, sin_incidence=None):
    '''Transmission (0..1) of the coating of dichroic object fp for a ray of the
    given wavelength (nm). sin_incidence is n*sin(angle of incidence) of the ray in
    the medium it comes from (an invariant across the coating).'''
    lam = float(wavelength)

    # Thin-film edges shift to shorter wavelengths with increasing angle of incidence:
    # lambda(theta) = lambda(0) * sqrt(1 - (sin(theta) / n_eff)^2)
    neff = getattr(fp, 'EffectiveIndex', 0)
    if neff and neff > 0 and sin_incidence is not None:
        def cosfac(s):
            r = 1 - (s / neff) ** 2
            return math.sqrt(r) if r > 0 else 0.0
        design = cosfac(math.sin(math.radians(fp.DesignAngle)))
        actual = cosfac(min(abs(sin_incidence), neff))
        if design > 0 and actual > 0:
            # equivalent to shifting every edge by actual/design
            lam = lam * design / actual

    width = max(fp.TransitionWidth, 0.0)
    scale = width / (2 * math.log(9)) if width > 0 else 0.0  # 10%-90% span of a logistic step

    def step(x):
        '''0 below the edge, 1 above it, 0.5 at the edge'''
        if scale == 0:
            return 1.0 if x > 0 else (0.5 if x == 0 else 0.0)
        z = -x / scale
        if z > 700:
            return 0.0
        return 1.0 / (1.0 + math.exp(z))

    ftype = fp.FilterType
    if ftype == 'longpass':
        f = step(lam - fp.EdgeWavelength)
    elif ftype == 'shortpass':
        f = step(fp.EdgeWavelength - lam)
    else:
        lo = fp.CenterWavelength - fp.Bandwidth / 2
        hi = fp.CenterWavelength + fp.Bandwidth / 2
        f = step(lam - lo) * step(hi - lam)
        if ftype == 'bandstop':
            f = 1 - f

    tpass = fp.PassTransmission / 100
    tblock = fp.BlockTransmission / 100
    return tblock + (tpass - tblock) * f


class OpticalObjectViewProvider:
    def __init__(self, vobj):
        '''Set this object to the proxy object of the actual view provider'''
        vobj.Proxy = self
        self.Object = vobj.Object

    def getIcon(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        if self.Object.OpticalType == 'mirror':
            return os.path.join(_icondir_, 'mirror.svg')

        if self.Object.OpticalType == 'absorber':
            return os.path.join(_icondir_, 'absorber.svg')

        if self.Object.OpticalType == 'grating':  # this paragraph was provided by OpenAI chatgpt at feb.01.2023
            return os.path.join(_icondir_, 'grating.svg')

        if self.Object.OpticalType == 'emitter':
            return os.path.join(_icondir_, 'emitter.svg')

        if self.Object.OpticalType == 'dichroic':
            return os.path.join(_icondir_, 'dichroic.svg')

        return os.path.join(_icondir_, 'lens.svg')

    def attach(self, vobj):
        '''Setup the scene sub-graph of the view provider, this method is mandatory'''
        self.Object = vobj.Object
        self.onChanged(vobj, '')

    def updateData(self, fp, prop):
        '''If a property of the handled feature has changed we have the chance to handle this here'''
        pass

    def claimChildren(self):
        '''Return a list of objects that will be modified by this feature'''
        return self.Object.Base

    def doubleClicked(self, vobj):
        '''Double click on a lens, grating or dichroic opens the material editor'''
        if not isMaterialObject(vobj.Object):
            return False
        import MaterialEditor
        MaterialEditor.openMaterialManager([vobj.Object])
        return True

    def setupContextMenu(self, vobj, menu):
        if not isMaterialObject(vobj.Object):
            return
        from PySide import QtGui
        action = QtGui.QAction(translate('Material', 'Edit material…'), menu)
        action.triggered.connect(lambda: __import__('MaterialEditor').openMaterialManager([vobj.Object]))
        menu.addAction(action)

    def onDelete(self, feature, subelements):
        '''Here we can do something when the feature will be deleted'''
        return True

    def onChanged(self, fp, prop):
        '''Here we can do something when a single property got changed'''
        pass

    def __getstate__(self):
        '''When saving the document this object gets stored using Python's json module.\
                Since we have some un-serializable parts here we must define this method\
                to return a tuple of all serializable objects or None.'''
        return None

    def __setstate__(self, state):
        '''When restoring the serialized object from document we have the chance to set some internals here.\
                Since no data were serialized nothing needs to be done here.'''
        return None


def updateMaterialList(worker, fp, select=None):
    '''Objects saved with an older material list only offer those materials in
    their Material drop-down: refresh the list, keeping the selection and the
    Sellmeier / RefractionIndex values unchanged. A material that no longer
    exists becomes '?' (custom), keeping its coefficients.'''
    if not hasattr(fp, 'Material'):
        return
    names = list(getMaterials())
    current = select if select is not None else fp.Material
    if list(fp.getEnumerationsOfProperty('Material') or []) == names and current == fp.Material:
        return
    old_update = getattr(worker, 'update', True)
    worker.update = False
    try:
        fp.Material = names
        fp.Material = current if current in names else '?'
    finally:
        worker.update = old_update


def getMaterials():
    '''All materials: name -> Sellmeier coefficients [B1, .., Bk, C1, .., Ck] (C in nm²).
    Built-in materials first, then the user's own materials (see the Material manager).'''
    materials = dict(getBuiltinMaterials())
    for name, data in getUserMaterials().items():
        if name not in materials:
            materials[name] = tuple(data['sellmeier'])
    return materials


def userMaterialsPath():
    '''User materials live in the FreeCAD user data folder, outside the workbench,
    so they survive updates of the workbench.'''
    return os.path.join(FreeCAD.getUserAppDataDir(), 'OpticsWorkbench', 'materials.json')


def getUserMaterials():
    '''name -> {'sellmeier': [...], 'source': str} for the user's own materials'''
    path = userMaterialsPath()
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except Exception as ex:
        FreeCAD.Console.PrintWarning('Optics: cannot read %s: %s\n' % (path, ex))
        return {}
    result = {}
    for name, entry in data.get('materials', {}).items():
        coeffs = entry.get('sellmeier', [])
        if hasSellmeier(coeffs):
            result[name] = {'sellmeier': [float(c) for c in coeffs], 'source': str(entry.get('source', ''))}
    return result


def saveUserMaterials(materials):
    '''materials: name -> {'sellmeier': [...], 'source': str}'''
    path = userMaterialsPath()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'version': 1, 'materials': materials}, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def isMaterialObject(obj):
    return (hasattr(obj, 'Material') and hasattr(obj, 'Sellmeier')
            and isinstance(getattr(obj, 'Proxy', None), LensWorker))


def applyMaterial(obj, name, sellmeier):
    '''Give a lens / grating / dichroic the material `name` (or '?' for custom
    coefficients) with the given Sellmeier coefficients.'''
    worker = obj.Proxy
    old_update = getattr(worker, 'update', True)
    worker.update = False
    try:
        updateMaterialList(worker, obj)
        obj.Material = name if name in obj.getEnumerationsOfProperty('Material') else '?'
        obj.Sellmeier = list(sellmeier)
        obj.RefractionIndex = refraction_index_from_sellmeier(580, sellmeier)
    finally:
        worker.update = old_update
    obj.touch()


def refreshMaterialObjects(renamed=None, updated=None):
    '''After materials were added, renamed, changed or deleted: refresh the Material
    drop-down of every lens / grating / dichroic in the open documents.
    renamed: {old name: new name}; updated: names whose coefficients changed and
    should be copied into the objects using them. Returns the objects changed.'''
    renamed = renamed or {}
    updated = set(updated or [])
    materials = getMaterials()
    changed = []
    for doc in FreeCAD.listDocuments().values():
        for obj in doc.Objects:
            if not isMaterialObject(obj):
                continue
            name = renamed.get(obj.Material, obj.Material)
            updateMaterialList(obj.Proxy, obj, select=name)
            if name in updated and name in materials:
                applyMaterial(obj, name, materials[name])
                changed.append(obj)
            elif name != obj.Material:
                changed.append(obj)
    return changed


def getBuiltinMaterials():
    # https://refractiveindex.info/, from glass-spec-sheets directly or fitted with lambda-n data
    return {
        '?':                 (0, 0, 0, 0, 0, 0),
        'Vacuum':            (0, 0, 0, 0, 0, 0),
        # https://physics.stackexchange.com/questions/138584/sellmeier-refractive-index-of-standard-air/138617
        'Air':               (4.334446e-4, 3.470339e-5, 1.118728e-4, 1.118728e4, 0, 0),
        # 'Water':             (0, 0, 0, 0, 0, 0),  # 20°C
        # 'Ethanol':           (0, 0, 0, 0, 0, 0),
        # 'Olive oil':         (0, 0, 0, 0, 0, 0),
        # 'Ice':               (0, 0, 0, 0, 0, 0),
        'Quartz':            (0.6961663, 0.4079426, 0.8974794, 4.67914826e+03, 1.35120631e+04, 9.79340025e+07),
        'PMMA (plexiglass)': (1.1819, 0, 0, 11313, 0,  0),
        'NBK7/Window glass':      (1.03961212, 0.231792344, 1.01046945, 6000.69867, 20017.9144,  103560653),
        'NSF2':      (1.47343127, 0.163681849, 1.36920899, 10901.9098, 58568.3687,  127404933),
        'NBKA4':      (1.28834642, 0.132817724, 0.945395373, 7799.80626, 31563.1177,  105965875),
        'SF5':      (1.46141885, 0.247713019, 0.949995832, 11182.6126, 50859.4669,  112041888),
        'DLAK6':      (1.79674556, 0.00384614025, 1.6647332, 10953.7412, 78018.5022,  131153263),
        'B270':      (1.05963142, 0.229442956, 1.10647397, 3520.36549, 32098.963,  95281358),
        'NBAF10':      (1.5851495, 0.143559385, 1.08521269, 9266.81282, 42448.9805,  105613573),
        'NSF10':      (1.62153902, 0.256287842, 1.64447552, 12224.1457, 59573.6775,  147468793),
        'NSF11':      (1.73759695, 0.313747346, 1.89878101, 13188.707, 62306.8142,  155236290),
        'silica glass':      (1.0007668, 0.102419414, 3.0344236, 8391.82477, 8277.39389,  312601508),
        'NSF6HT':      (1.77931763, 0.338149866, 2.08734474, 13371.4182, 61753.3621,  174017590),
        'Polycarbonate':     (1.4182, 0, 0, 21304, 0, 0),
        # 'Flint glass':       (0, 0, 0, 0, 0, 0),
        # 'Sapphire':          (0, 0, 0, 0, 0, 0),
        # 'Cubic zirconia':    (0, 0, 0, 0, 0, 0),
        # 'Diamond':           (0, 0, 0, 0, 0, 0),
        # --- added: coefficients from the refractiveindex.info database, C converted to nm^2 ---
        # CDGM Zemax catalog 2022-06
        'H-K9L (CDGM, "K9")':                          (0.614555251, 0.656775017, 1.02699346, 14598.7884, 2877.69588, 107653051),
        # SCHOTT Zemax catalog 2017-01-20b
        'NBAK4':                                       (1.28834642, 0.132817724, 0.945395373, 7799.80626, 31563.1177, 105965875),
        # SCHOTT Zemax catalog 2017-01-20b
        'NK5':                                         (1.08511833, 0.199562005, 0.930511663, 6610.99503, 24110.866, 111982777),
        # SCHOTT Zemax catalog 2017-01-20b
        'NF2':                                         (1.39757037, 0.159201403, 1.2686543, 9959.06143, 54693.1752, 119248346),
        # SCHOTT Zemax catalog 2017-01-20b
        'NLAK22':                                      (1.14229781, 0.535138441, 1.04088385, 5857.78594, 19854.6147, 100834017),
        # SCHOTT Zemax catalog 2017-01-20b
        'NSF5':                                        (1.52481889, 0.187085527, 1.42729015, 11254.756, 58899.5392, 129141675),
        # SCHOTT Zemax catalog 2017-01-20b
        'NSF57':                                       (1.87543831, 0.37375749, 2.30001797, 14174.9518, 64050.9927, 177389795),
        # Sellmeier fit (400-700 nm) to NIKON/Hikari Zemax catalog 2017-11
        'E-BAF11 (Hikari)':                            (1.63560652743, 0.083303309255, 1.0139340571, 10056.4286896, 47453.935981, 106081046.765),
        # Malitson 1965 (same as "Quartz")
        'UV fused silica':                             (0.6961663, 0.4079426, 0.8974794, 4679.14825849, 13512.063074, 97934002.5379),
        # Malitson 1963
        'CaF2':                                        (0.5675888, 0.4710914, 3.8484723, 2526.4299876, 10078.3328028, 1200555972.92),
        # Malitson & Dodge 1972
        'Sapphire (ordinary ray)':                     (1.4313493, 0.65054713, 5.3414021, 5279.92610161, 14238.2647056, 325017834.119),
        # Dodge 1984
        'MgF2 (ordinary ray)':                         (0.48755108, 0.39875031, 2.3120353, 1882.17839745, 8951.88847194, 566135591.309),
        # Connolly 1979 / Tatian 1984
        'ZnSe (> 540 nm)':                             (4.45813734, 0.467216334, 2.8956629, 40344.6805472, 153171.389576, 2221822368.58),
        # Daimon & Masumura 2007
        'Water (20 C)':                                (0.5684027565, 0.1726177391, 0.02086189578, 0.1130748688, 5101.829712, 18211.53936, 26207.22293, 10697927.21),
        # Sultanova et al. 2009
        'Polystyrene':                                 (1.4435, 20216),
        # Sigma-Aldrich 182389: n20/D 1.49 (isotactic)
        'Polypropylene (n=1.49, no dispersion data)':  (1.2201, 0),
    }


def hasSellmeier(sellmeier):
    '''True if sellmeier holds [B1..Bk, C1..Ck] coefficients (any number k of terms)'''
    return len(sellmeier) >= 2 and len(sellmeier) % 2 == 0


def refraction_index_from_sellmeier(wavelength, sellmeier):
    '''n at wavelength (nm) from Sellmeier coefficients [B1, .., Bk, C1, .., Ck], C in nm^2'''
    k = len(sellmeier) // 2
    l2 = wavelength ** 2
    return math.sqrt(1 + sum(b * l2 / (l2 - c) for b, c in zip(sellmeier[:k], sellmeier[k:])))


class OpticalMirror():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        selection = Gui.Selection.getSelectionEx()
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('objects = []')
        for sel in selection:
            Gui.doCommand(
                'objects.append(FreeCAD.ActiveDocument.getObject("%s"))' % (sel.ObjectName))

        Gui.doCommand('OpticsWorkbench.makeMirror(objects)')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if FreeCAD.ActiveDocument:
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {'Pixmap': os.path.join(_icondir_, 'mirror.svg'),
                'Accel': '',  # a default shortcut (optional)
                'MenuText': QT_TRANSLATE_NOOP('Mirror', 'Optical Mirror'),
                'ToolTip': QT_TRANSLATE_NOOP('Mirror', 'Declare your FreeCAD objects to be optical mirrors')}


class OpticalAbsorber():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        selection = Gui.Selection.getSelectionEx()
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('objects = []')
        for sel in selection:
            Gui.doCommand(
                'objects.append(FreeCAD.ActiveDocument.getObject("%s"))' % (sel.ObjectName))

        Gui.doCommand('OpticsWorkbench.makeAbsorber(objects)')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if FreeCAD.ActiveDocument:
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {'Pixmap': os.path.join(_icondir_, 'absorber.svg'),
                'Accel': '',  # a default shortcut (optional)
                'MenuText': QT_TRANSLATE_NOOP('Absorber', 'Optical Absorber'),
                'ToolTip': QT_TRANSLATE_NOOP('Absorber', 'Declare your FreeCAD objects to be optical absorbers')}


class OpticalLens():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        selection = Gui.Selection.getSelectionEx()
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('objects = []')
        for sel in selection:
            Gui.doCommand(
                'objects.append(FreeCAD.ActiveDocument.getObject("%s"))' % (sel.ObjectName))

        Gui.doCommand('OpticsWorkbench.makeLens(objects, material="Quartz")')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if FreeCAD.ActiveDocument:
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {'Pixmap': os.path.join(_icondir_, 'lens.svg'),
                'Accel': '',  # a default shortcut (optional)
                'MenuText': QT_TRANSLATE_NOOP('Lens', 'Optical Lens'),
                'ToolTip': QT_TRANSLATE_NOOP('Lens', 'Declare your FreeCAD objects to be optical lenses')}


class OpticalGrating():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        selection = Gui.Selection.getSelectionEx()
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('objects = []')
        for sel in selection:
            Gui.doCommand(
                'objects.append(FreeCAD.ActiveDocument.getObject("%s"))' % (sel.ObjectName))

        Gui.doCommand('OpticsWorkbench.makeGrating(objects)')

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if FreeCAD.ActiveDocument:
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {'Pixmap': os.path.join(_icondir_, 'grating.svg'),
                'Accel': '',  # a default shortcut (optional)
                'MenuText': QT_TRANSLATE_NOOP('Grating', 'Diffraction grating'),
                'ToolTip': QT_TRANSLATE_NOOP('Grating', 'Declare your FreeCAD objects to be diffraction gratings')}


class OpticalDichroic():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        selection = Gui.Selection.getSelectionEx()
        Gui.doCommand('import OpticsWorkbench')
        Gui.doCommand('objects = []')
        Gui.doCommand('coated = []')
        for sel in selection:
            Gui.doCommand(
                'objects.append(FreeCAD.ActiveDocument.getObject("%s"))' % (sel.ObjectName))
            for sub in sel.SubElementNames:
                if sub.startswith('Face') or sub.startswith('Edge'):
                    Gui.doCommand(
                        'coated.append((FreeCAD.ActiveDocument.getObject("%s"), "%s"))' % (sel.ObjectName, sub))

        Gui.doCommand('OpticsWorkbench.makeDichroic(objects, coatedFaces=coated)')

    def IsActive(self):
        if FreeCAD.ActiveDocument:
            return (True)
        else:
            return (False)

    def GetResources(self):
        return {'Pixmap': os.path.join(_icondir_, 'dichroic.svg'),
                'Accel': '',  # a default shortcut (optional)
                'MenuText': QT_TRANSLATE_NOOP('Dichroic', 'Dichroic mirror / filter'),
                'ToolTip': QT_TRANSLATE_NOOP('Dichroic', 'Declare a FreeCAD object to be a dichroic mirror or filter: '
                                             'a refractive substrate with a wavelength selective coating. '
                                             'Select the coated face(s) of the object before clicking.')}


class OpticalEmitter():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        selection = Gui.Selection.getSelectionEx()
        Gui.doCommand('import OpticsWorkbench')
        if len(selection) > 0:
            Gui.doCommand('obj = FreeCAD.ActiveDocument.getObject("%s")' % (
                selection[0].ObjectName))
            faces = []
            for sub in selection[0].SubElementNames:
                faces.append(sub)

            Gui.doCommand(
                'OpticsWorkbench.makeRay(baseShape=[obj, %s])' % faces)

    def IsActive(self):
        '''Here you can define if the command must be active or not (greyed) if certain conditions
        are met or not. This function is optional.'''
        if FreeCAD.ActiveDocument:
            return (True)
        else:
            return (False)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {'Pixmap': os.path.join(_icondir_, 'emitter.svg'),
                'Accel': '',  # a default shortcut (optional)
                'MenuText': QT_TRANSLATE_NOOP('Emitter', 'Optical Emitter'),
                'ToolTip': QT_TRANSLATE_NOOP('Emitter', 'Declare your FreeCAD objects to be optical emitters')}


Gui.addCommand('Emitter', OpticalEmitter())
Gui.addCommand('Mirror', OpticalMirror())
Gui.addCommand('Absorber', OpticalAbsorber())
Gui.addCommand('Lens', OpticalLens())
Gui.addCommand('Grating', OpticalGrating())
Gui.addCommand('Dichroic', OpticalDichroic())
