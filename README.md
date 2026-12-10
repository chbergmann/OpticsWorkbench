# ![WorkbenchIcon](./optics_workbench_icon.svg) Optics Workbench

[ >deutsch< ](README_de.md)

[ >中文< ](README_zh_TW.md)

Geometrical optics for FreeCAD.  
Performs simple raytracing through your FreeCAD objects.

![screenshot](./examples/example2D.png)
  
## Installation

### Auto Installation

Optics workbench is available through the FreeCAD [Addon Manager](https://wiki.freecad.org/AddonManager)

### Manual Installation

<details>
<summary>Expand to view manual installation instructions</summary>

```bash
cd ~/.FreeCAD/Mod/ 
git clone https://github.com/chbergmann/OpticsWorkbench.git
```

</details>

#### Important Note
Once Optics workbench is installed, FreeCAD will need to be restarted. When you restart FreeCAD, "Optics Workbench" workbench should now show up in the [workbench dropdown list](https://freecad.org/wiki/Std_Workbench).
  
## Getting started
- Create some FreeCAD design objects. For 2D simulation Sketches will do the job.
- Select one or more of your design objects and then create Optical Mirror to let your objects act as mirrors
- Select one or more of your design objects and then create Optical Absorber to let your objects act as black walls for the light rays
- Select one or more of your design objects and then create Optical Lenses to let your objects act as lenses. Lenses should be closed shapes. 
Select a material in the Lens properties or provide a refraction index.
- Add some source of light (Ray, Beam). 

## Tools
### ![RayIcon](./icons/ray.svg) Ray (monochrome)
A single ray for raytracing  
Parameters:
- `Power`: On or Off  
- `RayBundleType`: `parallel` line or rectangle of beams into one direction, `spherical` all rays start at the same point, `focal` All rays are passing a focal point
- `BeamNrColumns`: Number of rays in a beam per column
- `BeamNrRows`: Number of rays in a beam per row
- `BeamDistance`: Distance between two beams
- `HideFirstPart`: Hide the first part of every ray that comes from the source and goes to the first point of reflection/refraction/nirvana
- `MaxRayLength`: Maximum length of a ray
- `MaxNrReflections`: Maximum number of reflections. This prevents endless loops if the ray is inside a mirror box.
- `Ignored Optical Elements`: List of optical objects that will be ignored by the ray/beam.
- `Base`: If a shape is selected here, an optical emitter will be created.
- `FocalPoint`: set RayBundleType to `focal` to direct all rays to this point
- `SourceEnergy`: Initial energy in percent
- `RadiationPattern`:'Radiation distribution of a conic light source. Can be 'isotropic', 'lambertian' or 'dipole'
- `ScaleLengthByEnergy`: Scale ray length by energy
- `IntensityThreshold`: Ray with an intensity below this threshold is no longer simulated

### ![SunRayIcon](./icons/raysun.svg) Ray (sun light)
A number of rays with different wavelengths of visible light.  
The rays overlap. If they hit a lens, they will be dispersed. See [Example - Dispersion](#-example---dispersion) below.

### ![2D Beam](./icons/rayarray.svg) 2D Beam
A row of multiple rays for raytracing  
Parameters: 
* Ray. `BeamNrColumns` must be > 1 and `RayBundleType=parallel` to get a beam

### ![Radial Beam](./icons/sun.svg) 2D Radial Beam
Rays coming from one point going to all directions in a 2D plane  
Parameters: 
* Ray. `BeamNrColumns` must be > 1 and `BeamNrRows=1` and `RayBundleType=spherical` to get a radial beam
 - nearest_obj.Absorbation
### ![Spherical Beam](./icons/sun3D.svg) Spherical Beam
Rays coming from one point going to all directions  
Parameters:  
* Ray. `BeamNrColumns` and `BeamNrRows` must be > 1 `RayBundleType=spherical` to get a spherical beam

### ![Grid Focal Beam](./icons/raygridfocal.svg) Grid Focal Beam
Rays coming from a grid going to a focal point  
Parameters:  
* Ray. `BeamNrColumns` and `BeamNrRows` must be > 1 `RayBundleType=focal` to get a spherical beam

### ![Optical Emitter](./icons/emitter.svg) Optical Emitter
The FreeCAD objects in parameter Base will act as emitters  
Select some FreeCAD objects, faces or edges, then create Optical Emitter
![screenshot](./examples/Emitter.png)  
Edges can also be selected as Base: 
![screenshot](./examples/example_candle2D.png)

The parameters are the same as in the Ray tool.
Parameters with different meaning for Emitter:
- `Power`: On or Off  
- `Spherical`: (will be ignored for this feature)
- `BeamNrColumns`: Number of rays per column distributed over every selected surface
- `BeamNrRows`: Number of rays per row distributed over every selected surface
- `BeamDistance`: (will be ignored for this feature)
- `Base`: Base shape for optical emitter. If a solid is selected, rays will be created on every face. You can also select faces or edges separately.

### ![Optical Mirror](./icons/mirror.svg) Optical Mirror
The FreeCAD objects in parameter Base will act as mirrors  
* Select some FreeCAD objects, then create Optical Mirror  
Parameters:  
- `ReflectionRate`: Percentage of light that is reflected at the surface
- `Transparency`: Percentage of light that passes through the semi transparent mirror. This is applied after ReflectionRate has been substracted
- `collectStatistics` see [Statistics](#Statistics) 

### ![Optical Absorber](./icons/absorber.svg) Optical Absorber
The FreeCAD objects in parameter `Base` will swallow the rays of light.  
* Select some FreeCAD objects
* Create Optical Absorber  
Parameters:  
- `ReflectionRate`: Percentage of light that is reflected at the surface
- `Transparency`: Percentage of light that passes through the semi transparent mirror. This is applied after ReflectionRate has been substracted
- `collectStatistics` see [Statistics](#Statistics) 
  

### ![Diffraction grating](./icons/grating.svg) Diffraction grating
The FreeCAD objects in parameter `Base` will do simple 1D grating simulation to the very superb OpticsWorkbench.  
Raytracing of simple 1D gratings is done following [Ludwig 1973](https://doi.org/10.1364/JOSA.63.001105)  

For this approach, rays now have the additional attribute `order`, which is taken into account when hitting an object specified as optical grating. Utilizing this it is possible to simulate multiple orders of diffraction at one grating by generating rays with the same wavelength but in a different order. 

Gratings are defined by their: 
* type: 
	* reflection
	* transmission with diffraction at 1st surface
	* transmission with diffraction at 2nd surface
* line spacing
* line direction as specified by a hypothetical set of planes intersecting the body and generating the lines as intersecion cuts
* attribute "order"  
Additionally, for transmission gratings a refractive index should be provided.  

Diffraction at a grating object can be specified to be calculated using the order defined by the ray, or by the hit grating, allowing for multiple diffractions of different orders at multiple gratings being hit in the path of a single ray.  
**Note** that due to the specific type of this approach to simulate diffraction gratings, one quickly ends up with a large quantity of rays or even sunrays, which consequently heavily increases calculation time.  
**Also note** that bugs in the code might of course be present, however in my testing diffraction (at least for reflection and transmission gratings without taking into account different indices of refactions) is simulated accurately.  

![screenshot](./examples/simple_reflection_grating_set_of_planes.PNG)
*Above: illustrates a simple reflection grating with 500 lpm hit by sunray. Planes with normal 010 indicate the set of intersecting planes used to define the grating lines direction.*

![screenshot](./examples/simple_transmission_grating.PNG)
*Above: shows the same body, defined as transmission grating. Note that the diffraction happens at the 2nd surface as specified by the grating type. Differences in refractive indices are taken into account.*

![screenshot](./examples/echelle_example.PNG)
*Above: an example of a simple echelle spectrometer using a R2 52.91 lpm grating and a set of sunrays from order -47 to -82 (each order comprises ~5-10 nm, sampled by 15 rays around a center wavelength from blue to red) and a flint glass prism. Collimation and camera optics are thorlabs STEP files and a transparent absorber shows the resulting echelle spectrum. Entrance into the spectrometer design is by a 50 mu slit. This is an example with very long calculation time due to the high number of rays. **Note** that the sign of the order is not intuitive. If an error occurs stating that complex numbers are not supported, while diffraction with this order is considered valid by the user, try to change the sign of the order.* 

see also [Statistics](#Statistics) 

<a id="optical-lens"></a>

### ![Optical Lens](./icons/lens.svg) Optical Lens
The FreeCAD objects in parameter Base will act as lenses  
* Select some FreeCAD objects 
* create Optical Lens  
Parameters:  
- `Material`: contains a list with pre defined refraction indexes ans Sellmeier coefficients, plus your own materials. Double click the lens or use [Optical materials](#materials) to create and edit materials.
- `Refration Index`: has to be provided if no material is selected
- `Sellmeier`: wavelength dependent refraction index coefficents [B1, .., Bk, C1, .., Ck] with C in nm² (any number of terms)
- `ReflectionRate`: Percentage of light that is reflected at the surface
- `Transparency`: Percentage of light that passes through the semi transparent mirror. This is applied after ReflectionRate has been substracted
- `collectStatistics` see [Statistics](#Statistics) 

<a id="dichroic"></a>

### ![Dichroic](./icons/dichroic.svg) Dichroic mirror / filter
A refractive substrate (like a lens) with one or more coated faces that act as a wavelength selective filter. At a coated face every ray is split into a refracted, transmitted part (energy × T) and a reflected part (energy × (1 − T)); uncoated faces behave like lens surfaces.
* Select the coated face(s) of a FreeCAD object (e.g. one face of a plate)
* create Dichroic mirror / filter. If no face is selected, all faces are coated.

Parameters:
- `CoatedFaces`: faces with the coating. Faces are matched by their geometry, so links to a feature inside a PartDesign Body work.
- `FilterType`: `longpass` transmits long and reflects short wavelengths, `shortpass` the opposite, `bandpass` transmits `CenterWavelength` ± `Bandwidth`/2, `bandstop` reflects that band
- `EdgeWavelength`: longpass / shortpass: wavelength (nm) at 50 % transmission
- `CenterWavelength`, `Bandwidth`: bandpass / bandstop, full width between the 50 % points (nm)
- `TransitionWidth`: steepness of each edge, from 10 % to 90 % transmission (nm). 0 = ideal step
- `PassTransmission`, `BlockTransmission`: transmission (%) in the pass band and in the blocked band; the rest is reflected
- `EffectiveIndex`, `DesignAngle`: the edges of real dichroics move to shorter wavelengths with increasing angle of incidence, λ(θ) = λ(0) √(1 − (sin θ / n_eff)²). The edge wavelengths are given at `DesignAngle` (default 45°). `EffectiveIndex` = 0 switches the angle dependence off
- `Material`, `Sellmeier`, `RefractionIndex`, `Transparency`: substrate, as for [Optical Lens](#optical-lens)

<a id="materials"></a>

### ![Materials](./icons/materials.svg) Optical materials
Opens the material manager. It also opens with a double click on a lens, grating or dichroic, or with *Edit material…* in its context menu.
- **New / Duplicate / Delete**, rename by editing the name. Built-in materials (italic) are read only: use *Duplicate* to make an editable copy. Your own materials are saved in `<FreeCAD user data>/OpticsWorkbench/materials.json`, separate from the workbench, and appear in the `Material` list of every lens.
- **Sellmeier table**: one row per term, n²(λ) = 1 + Σ Bᵢ λ² / (λ² − Cᵢ). *Add term*, *Remove term*, *Constant index…* (B₁ = n² − 1, C₁ = 0). The **C unit** switch shows and accepts C in nm² (as stored), in µm² (glass catalogs, refractiveindex.info formula 2) or as the resonance wavelength λᵢ in µm (refractiveindex.info formula 1); values are converted.
- **Help key**: explanation of each coefficient, per cell help and tooltips (e.g. the resonance wavelength of a C term and whether it lies in the UV, visible or IR).
- **Preview**: n at the F, d and C lines, Abbe number, n at any wavelength and a dispersion plot. Warnings for a pole inside the visible range (usually C entered in the wrong unit), negative coefficients and wavelengths where n is undefined.
- **Apply to …**: gives the selected objects a material or custom coefficients (can be undone). When a material is renamed or its coefficients are changed, the objects using it are updated; when it is deleted, they keep their coefficients (`Material` = `?`). Recompute the rays to see the effect.

![screenshot](./examples/material_manager.png)

### ![Off](./icons/Anonymous_Lightbulb_Off.svg) Switch off lights
Switches off all Rays and Beams

### ![On](./icons/Anonymous_Lightbulb_Lit.svg) (Re)start simulation
Switches on and recalculates all Rays and Beams

## Statistics
The optical objects have a parameter `collectStatistics`. If true, some statistics will be collected on every start of simulation:
- `Hits From Ray/Beam...`: This is a counter of how many rays have hit this mirror (read only)
- `Hit coordinates from ...`: records the position of each LIGHT RAY when it hits (read only). This way, it is possible to visualize the image on the absorber in a XY diagram.
- `Energy from ...`: records the energy level of evey coordinate. Relevant if you are using semi transparent objects.

### ![plot3D](./icons/scatter3D.svg) 2D/3D Plot
Select one or more optical objects with parameter `collectStatistics` = true and display the location rays hitting them on a scatter graph. It will ignore objects other than absorbers. To only display hits from select beam sources turn off the power for the beams to be ignored. Toggling beams or absorbers visibility in the document tree does not affect the 3D scatter plot output.  
If coordinates in all 3 dimensions are present, a 3D plot will be shown, otherwise you will see a 2D plot only.

![screenshot](./examples/plot3Dexample1.png) ![screenshot](./examples/plot3Dexample2.png)

### ![plotEnergy](./icons/scatterEn.svg) Energy Density Plot
Select one or more optical objects with parameter `collectStatistics` = true and display the location rays hitting them on a energy density graph. It will ignore objects other than absorbers.  
This plot calculates the energy distribution of all rays hitting a surface. 
Make sure to have a lot of rays hit your absorber.

![screenshot](./examples/example_energy.png)

### ![CSVexport](./icons/ExportCSV.svg) CSV Ray Hits Export
Creates a spreadsheet with the coordinates of all hits of all beams in all optical objects with parameter `collectStatistics` = true.  
Go to the Spreadsheet workbench for doing further data processing or export the data to a file.

![screenshot](./examples/RayHits.png)

### ![Example](./optics_workbench_icon.svg) Example - 2D
![screenshot](./examples/example2D.png)

### ![Example](./optics_workbench_icon.svg) Example - 3D
![screenshot](./examples/screenshot3D.png)

### ![Example](./optics_workbench_icon.svg) Example - Dispersion
![screenshot](https://pad.ccc-p.org/uploads/upload_210b4dd5466d2837eb76d5e63688a5c1.png)

### ![Example](./optics_workbench_icon.svg) Example - Candle
![screenshot](./examples/example_candle.png)

### ![Example](./optics_workbench_icon.svg) Example - Semi transparency
![screenshot](./examples/example_semi.png)

### ![Example](./optics_workbench_icon.svg) Example - Energy Density
![screenshot](./examples/example_energy.png)

## Issues and Troubleshooting
see [issues on Github](https://github.com/chbergmann/OpticsWorkbench/issues)

## Discussion
Please offer feedback or connect with the developer via the [dedicated FreeCAD forum thread](https://forum.freecad.org/viewtopic.php?f=8&t=59860).

## License
GNU Lesser General Public License v3.0 ([LICENSE](LICENSE))
