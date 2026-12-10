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
- `Wavelengths`: optional list of wavelengths in nm. If not empty, every ray of the source is traced once for each wavelength and drawn in that wavelength's colour; `Wavelength` is then not used. One source can show dispersion, a dichroic splitting colours, or several laser lines
- `WavelengthWeights`: optional relative intensity of each entry of `Wavelengths`; the energy of a ray is `SourceEnergy` × weight (missing entries: 1)
- `Order`: diffraction order used when the ray hits a [diffraction grating](#grating), unless the grating overrides it. New rays have order 0, which is plain reflection / transmission without any wavelength separation: set 1, -1, 2, … to see diffraction

![screenshot](./examples/multiwavelength_prism.png)
*Above: one ray source with `Wavelengths` = [420, 470, 520, 570, 620, 670] through an N-SF57 prism.*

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
  

<a id="grating"></a>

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
**Order and wavelengths:** the grating uses the ray's `Order`, or its own `order` if `ray_order_override` is true. Order 0 is the specular order: every wavelength leaves in the same direction, so a grating hit in order 0 seems to ignore the wavelengths. New rays start with `Order` = 0, so set the ray's `Order` (e.g. 1 or -1) or switch on `ray_order_override` of the grating. A ray with a list of `Wavelengths` is then diffracted per wavelength, exactly like separate rays. Each ray follows one order; to show several orders at once, use one source per order.  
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

<a id="gaussian-beam"></a>

### ![Gaussian beam](./icons/gaussianbeam.svg) Gaussian laser beam
An elliptical Gaussian (TEM00 or M² > 1) laser beam. It travels along its local X axis; local Y and Z are the two transverse axes of the ellipse. Besides the normal ray parameters:
- `BeamSpecification`: how the beam is given for each axis:
  - *Waist radius and position*: `WaistRadiusY/Z` (1/e² intensity radius) and `WaistDistanceY/Z` (distance from the source to the waist along the beam; negative = behind the source; may differ between the axes, e.g. for laser diodes)
  - *Divergence, waist at the source* (laser diode, fibre): `DivergenceY/Z`
  - *Divergence and beam radius at the source* (laser data sheet, e.g. "0.7 mm diameter, 1.2 mrad"): `DivergenceY/Z` and `SourceRadiusY/Z`; the waist is then behind the source
- `DivergenceDefinition`: `1/e² half angle`, `1/e² full angle` or `FWHM full angle`. FreeCAD has no mrad unit: type e.g. `0.0012 rad` for 1.2 mrad, or `0.5 deg`
- `M2Y`, `M2Z`: beam quality factor M² (1 = ideal Gaussian beam)
- `ProbeDistance`: path length from the source at which the beam size is reported in `ProbeResult` (0 = off)
- `EnvelopeScale`: magnifies the drawn beam width (display only), `ShowEnvelope`

Results (read only):
- `SourceBeam`: waist, waist position, divergence (mrad and FWHM degrees) and Rayleigh range of the source beam per axis
- `Waists`: every waist (focus) along the path for each axis, with its radius w₀, Rayleigh range z_R (the depth of focus is ±z_R), path length from the source, position, the element it follows and the spot ellipse there. A beam split by a dichroic or semi transparent mirror gives waists on every branch
- `WaistPositions`, `WaistRadii`, `RayleighRanges`: the same as lists, for scripts
- `ProbeResult`: beam radii along Y and Z and the spot ellipse at `ProbeDistance`

The beam follows its chief ray with the exact ray tracer, together with parabasal rays for each axis, so it handles tilted surfaces, mirrors, aspheres, (rotated) cylindrical lenses and splits at dichroics. The results agree with the exact Gaussian beam ABCD law to 4–5 significant digits for the test cases (thick lens, elliptical beams with M², cylindrical lens, astigmatic source, fold mirror, astigmatism of a tilted plate). Limits: paraxial beams (small compared to the radii of curvature of the surfaces) and no clipping or diffraction at apertures.

Python: `GaussianBeam.makeGaussianBeam(position, direction, wavelength=632.8, waistRadiusY=0.5, waistRadiusZ=0.5, …)` (lengths in mm, wavelength in nm, divergence angles in rad).

![screenshot](./examples/gaussian_beam_focus.png)
*A 1 mm beam focused by a BK7 plano-convex lens and split by a 45° dichroic. Right: drawn envelope (red, ×15) against the Gaussian beam formula (blue).*

### ![Off](./icons/Anonymous_Lightbulb_Off.svg) Switch off lights
Switches off all Rays and Beams

### ![On](./icons/Anonymous_Lightbulb_Lit.svg) (Re)start simulation
Switches on and recalculates all Rays and Beams

## Statistics
The optical objects have a parameter `collectStatistics`. If true, some statistics will be collected on every start of simulation:
- `Hits From Ray/Beam...`: This is a counter of how many rays have hit this mirror (read only)
- `Hit coordinates from ...`: records the position of each LIGHT RAY when it hits (read only). This way, it is possible to visualize the image on the absorber in a XY diagram.
- `Energy from ...`: records the energy level of evey coordinate. Relevant if you are using semi transparent objects.
- `Wavelengths from ...`: the wavelength of every hit, for sources with a list of `Wavelengths` (read only). The CSV export has a column for it.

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
