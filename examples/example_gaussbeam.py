from FreeCAD import Vector, Placement, Rotation
import FreeCAD as App
import FreeCADGui as Gui
import OpticsWorkbench
import os
from PySide.QtCore import QT_TRANSLATE_NOOP
import GaussianBeam
import WaveOptics

_icondir_ = os.path.join(os.path.dirname(__file__), '..')

def make_Gaussbeam():
    App.newDocument("Gaussian Beam Example")
    doc = App.activeDocument()

    Cylinder = doc.addObject('Part::Cylinder', 'Cylinder')
    Cylinder.Placement = Placement(Vector(45.427573013870365, 0.0, -7.944881550342992), Rotation (0.0, 2.7582103268031233e-16, 0.0, -1.0))
    Cylinder.Radius = 20.0
    Cylinder.Visibility = False
    Cylinder.ViewObject.Visibility = False

    Cube = doc.addObject('Part::Box', 'Cube')
    Cube.Height = 20.0
    Cube.Length = 50.0
    Cube.Placement = Placement(Vector(29.0, -20.0, -16.0), Rotation (0.0, 0.0, 0.0, 1.0))
    Cube.Visibility = False
    Cube.Width = 50.0
    Cube.ViewObject.Visibility = False

    Cut = doc.addObject('Part::Cut', 'Cut')
    Cut.Base = Cylinder
    Cut.Placement = Placement(Vector(0.2092694212323759, 0.0, 2.992692150779473), Rotation (0.0, 0.03489949670250097, 0.0, 0.9993908270190958))
    Cut.Tool = Cube
    OpticsWorkbench.makeLens([Cut], material='Quartz')

    Cube001 = doc.addObject('Part::Box', 'Cube001')
    Cube001.Placement = Placement(Vector(214.0, -5.0, -5.0), Rotation (0.0, 0.0, 0.0, 1.0))
    OpticsWorkbench.makeAbsorber([Cube001])

    Quader = doc.addObject('Part::Box', 'Quader')
    Quader.Height = 2.0
    Quader.Length = 2.0
    Quader.Placement = Placement(Vector(70.0, -1.0, -1.0), Rotation (0.0, 0.0, 0.0, 1.0))
    Quader.Width = 2.0
    Quader.ViewObject.Transparency = 90

    gaussBeam = GaussianBeam.makeGaussianBeam()
    
    WaveDetector002 = WaveOptics.makeWaveDetector(gaussBeam)
    WaveDetector002.AutoSize = True
    WaveDetector002.Base = (Quader, ['Face1'])
    WaveDetector002.DisplayScale = 'Linear'
    WaveDetector002.PlacementMode = 'On a face (Base)'
    WaveDetector002.Recalculate = True

    WaveDetector001 = WaveOptics.makeWaveDetector(gaussBeam)
    WaveDetector001.AutoSize = True
    WaveDetector001.Base = (Cube001, ['Face1'])
    WaveDetector001.DisplayScale = 'Linear'
    WaveDetector001.PlacementMode = 'On a face (Base)'
    WaveDetector001.Recalculate = True
    
    doc.recompute()


class ExampleGaussianBeam():
    '''This class will be loaded when the workbench is activated in FreeCAD. You must restart FreeCAD to apply changes in this class'''

    def Activated(self):
        make_Gaussbeam()
        Gui.activeView().setCamera("   OrthographicCamera {   viewportMapping ADJUST_CAMERA   position 134.91183 -14.886963 3.4103432   orientation 0.77994496 -0.17630188 -0.60050255  1.2687358   nearDistance -66.708344   farDistance 68.710388   aspectRatio 1   focalDistance 1   height 184.60423  } ")
        Gui.SendMsgToActiveView("ViewFit")       

    def IsActive(self):
        return(True)

    def GetResources(self):
        '''Return the icon which will appear in the tree view. This method is optional and if not defined a default icon is shown.'''
        return {'Pixmap'  : os.path.join(_icondir_, 'optics_workbench_icon.svg'),
                'Accel' : "", # a default shortcut (optional)
                'MenuText': QT_TRANSLATE_NOOP('ExampleGaussianBeam', 'Example - Gaussian Beam'),
                'ToolTip' : '' }

Gui.addCommand('ExampleGaussianBeam', ExampleGaussianBeam())