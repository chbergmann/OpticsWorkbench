# ![WorkbenchIcon](./optics_workbench_icon.svg) Optics Workbench

[ >english< ](README.md)

[ >中文< ](README_zh_TW.md)

Geometrische Optik für FreeCAD.  
Simuliert Lichtstrahlen durch deine FreeCAD Objekte.


![screenshot](./examples/example2D.png)
  
## Installation

### Automatische Installation

Optics workbench kann mit Hilfe des [Addon Manager](https://wiki.freecad.org/AddonManager) installiert werden

### Manuelle Installation

<details>
<summary>Aufklappen für manuelle Intallation</summary>

Finde das Verzeichnis für addons: in der FreeCAD Python console (**Ansicht → Fenster → Python Konsole**) gib Folgendes ein:

```python
App.getUserAppDataDir()
```

`Mod` anhängen. Für FreeCAD 26.3 ist das normalerweise

| System | Addon Verzeichnis |
|---|---|
| Windows | `%APPDATA%\FreeCAD\v26-3\Mod` |
| Linux | `~/.local/share/FreeCAD/v26-3/Mod` |
| macOS | `~/Library/Application Support/FreeCAD/v26-3/Mod` |

Klone das Repository in dieses Verzeichnis:

```bash
cd <addon folder>
git clone https://github.com/chbergmann/OpticsWorkbench.git
```

oderr lade das ZIP von GitHub runter (**Code → Download ZIP**), entpacke es in den <addon folder> und benenne das Verzeichnis um in `OpticsWorkbench`. FreeCAD muss danach neu gestartet werden. Updates für die Workbench können mit `git pull` in `OpticsWorkbench` installiert werden.

Es darf nur ein `OpticsWorkbench` Verzeichnis geben.

</details>

#### Wichtiger Hinweis
Nach der Installation der Optics Workbench muss FreeCAD neu gestartet werden.
"Optics" ist danach auswählbar in der [workbench dropdown list](https://freecad.org/wiki/Std_Workbench).
  
## Einstieg in Optics workbench
- Erstelle FreeCAD Objekte. Für 2D Simulationen können das Sketche sein.
- Wähle ein oder mehrere FreeCAD objekte aus und klicke dann auf Spiegel, Linse, Absorber oder optisches Gitter, um das Objekt als solches zu verwenden.
- Erstelle eine Lichtquelle (Lichtstrahl, Strahlenbündel, Sonnenstrahl)

## Tools
### ![RayIcon](./icons/ray.svg) Lichtstrahl (monochrom)
Ein einzelner Lichtstrahl für die optische Simulation.  
Parameter:
- `Power`: An oder aus  
- `RayBundleType`: `parallel`: alle Lichtstrahlen gehen in die selbe Richtng, `spherical`: Punktförmige Lichtquelle, `focal`: alle Lichtstrahlen schneiden sich in FocalPoint
- `BeamNrColumns`: Anzahl Lichtstrahlen pro Spalte
- `BeamNrRows`: Anzahl Lichtstrahlen pro Reihe
- `BeamDistance`: Abstand zwischen Strahlen
- `Cone Angle`: Lichtkegel Öffnungswinkel
- `HideFirstPart`: Den ersten Teil von jedem Lichtstrahl ausblenden
- `MaxRayLength`: Maximale Länge
- `MaxNrReflections`: Maximale Anzahl von Reflexionen, um Endlosschleifen in geschlossenen Spiegeln zu vermeiden
- `Ignored Optical Elements`: Liste von Ojekten, die ignoriert werden sollen
- `Base`: Falls vorhanden, wird ein Emitter auf Basis dieses Elements generiert
- `FocalPoint`: mit `RayBundleType=focal`: schneiden sich alle Lichtstrahlen in diesem Punkt
- `SourceEnergy`: Energie in Prozent
- `RadiationPattern`: 'Energieverteilung einer kegelförmigen Lichtquelle. Erlaubte Werte: 'isotropic', 'lambertian' oder 'dipole'
- `ScaleLengthByEnergy`: Lichtstrahl Länge nach Energielevel skalieren
- `IntensityThreshold`: Ein Lichtstrahl mit weniger Energie als dieser Schwellwert wird nicht weiter simuliert
- `Order`: Default Diffraction order für ein Optisches Gitter [diffraction grating](#grating)
- `Wavelengths`: optionale Liste mit Wellenlängen in nm. Für jeden wert in der Liste wird ein Lichtstrahl mit der Farbe der entsprechenden Wellenlänge generiert. `Wavelength` wird in diesem Fall ignoriert.
- `WavelengthWeights`: optionale relative Intensität von jedem Eintrag in `Wavelengths`; Die Energie des Lichtstrahls isr `SourceEnergy` × weight (fehlende Einträge = 1)

### ![SunRayIcon](./icons/raysun.svg) Sonnenstrahl
Ein Bündel sich überlappender Lichtstrahlen mit verschiedenen Wellenlängen im sichtbaren Bereich.  
Siehe [Beispiel - Lichtbrechung](#-Beispiel---Lichtbrechung).

![screenshot](./examples/multiwavelength_prism.png)
*Above: one ray source with `Wavelengths` = [420, 470, 520, 570, 620, 670] through an N-SF57 prism.*

### ![2D Beam](./icons/rayarray.svg) 2D Strahlenbündel
Lichtstrahlen in einer Reihe angeordnet.  
Parameter:
- `BeamNrColumns` muss größer als 1 sein, um ein Strahlenbündel zu bekommen
- `Spherical`: Punktförmige Lichtquelle, muss False sein

### ![Radial Beam](./icons/sun.svg) 2D punktförmige Lichtquelle
Punktförmige, radiale Lichtquelle in einer Ebene.  
Parameter:
- `BeamNrColumns` Anzahl Strahlen
- `BeamNrRows` muss 1 sein
- `Spherical`: Punktförmige Lichtquelle, muss True sein
- `Cone Angle`: Lichtkegel Öffnungswinkel

### ![Grid Focal Beam](./icons/raygridfocal.svg) Fokussierte Lichtquelle
Alle Strahlen des Bündels schneiden ich in FocalPoint 
Parameter:  
* Strahl: `BeamNrColumns` und `BeamNrRows` müssen > 1 sein, `RayBundleType=focal`, um ein kugelförmiges Strahlenbündel zu erhalten

### ![Spherical Beam](./icons/sun3D.svg) Optischer Emitter
Punktförmige Lichtquelle im 3D Raum.  
Parameter:
- `BeamNrColumns` Anzahl Strahlen = `BeamNrColumns` * `BeamNrRows`
- `BeamNrRows` muss größer 1 sein
- `Spherical`: Punktförmige Lichtquelle, muss True sein
- `Cone Angle`: Lichtkegel Öffnungswinkel

### ![Optical Emitter](./icons/emitter.svg) Optischer Emitter
Die FreeCAD Objekte im Parameter Base werden optische Emitter.  
Wähle ein FreeCAD Objekt, oder eine Oberfläche aus, dann Optischer Emitter.
![screenshot](./examples/Emitter.png)  
Auch Kanten können als Base ausgewählt werden: 
![screenshot](./examples/example_candle2D.png)

Parameter wie in Lichtstrahl (monochrom):  
- `Power`: An oder Aus  
- `BeamNrColumns`: Anzahl Lichtstrahlen in einer Spalte auf der selektierten Oberfläche
- `BeamNrRows`: Anzahl Lichtstrahlen in einer Reihe auf der selektierten Oberfläche
- `Base`: Basis Objekt für optischen Emitter. Bei Festkörpern werden Lichtstrahlen von allen Oberflächen aus generiert. Es ist auch möglich, einzelene Oberflächen auszuwählen.

### ![Optical Mirror](./icons/mirror.svg) Optischer Spiegel
Die FreeCAD Objekte im Parameter Base werden optische Spiegel.  
* Wähle ein  oder mehrere FreeCAD Objekte aus, dann Optischer Spiegel.  
Parameter:
- `ReflectionRate`: Prozentsatz des Lichts, der an der Oberfläche reflektiert wird (Default=100%)
- `Transparency`: Prozentsatz des Lichts, das den Spiegel passiert nach Abzug durch ReflectionRate
- `collectStatistics` siehe [Statistik](#Statistik)

### ![Optical Absorber](./icons/absorber.svg) Optischer Absorber
Die FreeCAD Objekte im Parameter Base verschlucken alle auftreffenden Lichtstrahlen. 
* Wähle ein  oder mehrere FreeCAD Objekte aus, dann Optischer Absorber.
Parameter:
- `ReflectionRate`: Prozentsatz des Lichts, der an der Oberfläche reflektiert wird (Default=0%)
- `Transparency`: Prozentsatz des Lichts, das den Absorber passiert nach Abzug durch ReflectionRate
- `collectStatistics` siehe [Statistik](#Statistik)

### ![Diffraction grating](./icons/grating.svg) Optisches Gitter
Die FreeCAD Objekte im Parameter Base werden optische Gitter.  
Simulation von einfachen 1D optischen Gittern nach [Ludwig 1973](https://doi.org/10.1364/JOSA.63.001105)  

Für diesen Ansatz haben Strahlen nun das zusätzliche Attribut `order`, das berücksichtigt wird, wenn sie auf ein als optisches Gitter definiertes Objekt treffen. Damit lassen sich mehrere Beugungsordnungen an einem Gitter simulieren, indem Strahlen mit gleicher Wellenlänge, aber unterschiedlicher Ordnung erzeugt werden. 

Gitter werden definiert durch: 
* den Typ: 
	* Reflexion
	* Transmission mit Beugung an der 1. Oberfläche
	* Transmission mit Beugung an der 2. Oberfläche
* den Linienabstand
* die Linienrichtung, vorgegeben durch eine gedachte Schar von Ebenen, die den Körper schneiden und die Linien als Schnittkanten erzeugen
* das Attribut "order"  

Für Transmissionsgitter sollte zusätzlich ein Brechungsindex angegeben werden.  

Für ein Gitterobjekt kann festgelegt werden, ob die Beugung mit der Ordnung des Strahls oder mit der des getroffenen Gitters berechnet wird. So sind mehrfache Beugungen unterschiedlicher Ordnungen an mehreren Gittern im Weg eines einzelnen Strahls möglich.  
**Hinweis:** Durch die besondere Art dieses Ansatzes zur Simulation von Beugungsgittern entsteht schnell eine große Anzahl von Strahlen oder sogar Sonnenstrahlen, was die Rechenzeit stark erhöht.  
**Außerdem zu beachten:** Der Code kann natürlich Fehler enthalten. In meinen Tests wird die Beugung jedoch korrekt simuliert (zumindest für Reflexions- und Transmissionsgitter ohne Berücksichtigung unterschiedlicher Brechungsindizes).  

![screenshot](./examples/simple_reflection_grating_set_of_planes.PNG)
*Oben: ein einfaches Reflexionsgitter mit 500 lpm, getroffen von einem Sonnenstrahl. Ebenen mit der Normalen 010 kennzeichnen die Schar schneidender Ebenen, mit der die Richtung der Gitterlinien definiert wird.*

![screenshot](./examples/simple_transmission_grating.PNG)
*Oben: derselbe Körper, als Transmissionsgitter definiert. Beachte, dass die Beugung entsprechend dem Gittertyp an der 2. Oberfläche stattfindet. Unterschiede in den Brechungsindizes werden berücksichtigt.*

### ![Optical Lens](./icons/lens.svg) Optische Linse
Die FreeCAD Objekte im Parameter Base werden optische Linsen.  
Wähle ein  oder mehrere FreeCAD Objekte aus, dann Optische Linse.  
Parameter:
- `RefractionIndex` Brechungsindex
- `Sellmeier` Brechungsindex in Abhängigkeit der Wellenlänge
- `Material` Die Auswahl eines Material stellt Brechungsindex und Sellmeier Parameter ein
- `ReflectionRate`: Prozentsatz des Lichts, der an der Oberfläche reflektiert wird (Default=0%)
- `Transparency`: Prozentsatz des Lichts, das die Linse passiert nach Abzug durch ReflectionRate
- `collectStatistics` siehe [Statistik](#Statistik)

<a id="dichroic"></a>

### ![Dichroic](./icons/dichroic.svg) Dichroitischer Spiegel / Filter
Ein brechendes Substrat (wie eine Linse) mit einer oder mehreren beschichteten Flächen, die als wellenlängenselektiver Filter wirken. An einer beschichteten Fläche wird jeder Strahl in einen gebrochenen, transmittierten Anteil (Energie × T) und einen reflektierten Anteil (Energie × (1 − T)) aufgeteilt; unbeschichtete Flächen verhalten sich wie Linsenoberflächen.
* Wähle die beschichtete(n) Fläche(n) eines FreeCAD Objekts aus (z. B. eine Fläche einer Platte)
* Erstelle Dichroic mirror / filter. Ist keine Fläche ausgewählt, werden alle Flächen beschichtet.

Parameter:
- `CoatedFaces`: Flächen mit der Beschichtung. Die Flächen werden anhand ihrer Geometrie zugeordnet, daher funktionieren auch Verknüpfungen auf ein Feature innerhalb eines PartDesign Body.
- `FilterType`: `longpass` lässt lange Wellenlängen durch und reflektiert kurze, `shortpass` umgekehrt, `bandpass` lässt `CenterWavelength` ± `Bandwidth`/2 durch, `bandstop` reflektiert dieses Band
- `EdgeWavelength`: longpass / shortpass: Wellenlänge (nm) bei 50 % Transmission
- `CenterWavelength`, `Bandwidth`: bandpass / bandstop, volle Breite zwischen den 50-%-Punkten (nm)
- `TransitionWidth`: Steilheit jeder Kante, von 10 % bis 90 % Transmission (nm). 0 = ideale Stufe
- `PassTransmission`, `BlockTransmission`: Transmission (%) im Durchlassbereich und im Sperrbereich; der Rest wird reflektiert
- `EffectiveIndex`, `DesignAngle`: Die Kanten realer dichroitischer Filter verschieben sich mit zunehmendem Einfallswinkel zu kürzeren Wellenlängen, λ(θ) = λ(0) √(1 − (sin θ / n_eff)²). Die Kantenwellenlängen gelten beim `DesignAngle` (Standard 45°). `EffectiveIndex` = 0 schaltet die Winkelabhängigkeit ab
- `Material`, `Sellmeier`, `RefractionIndex`, `Transparency`: Substrat, wie bei [Optical Lens](#optical-lens)

<a id="materials"></a>

### ![Materials](./icons/materials.svg) Optische Materialien
Öffnet den Materialmanager. Er öffnet sich auch per Doppelklick auf eine Linse, ein Gitter oder einen dichroitischen Spiegel oder über *Edit material…* im jeweiligen Kontextmenü.
- **New / Duplicate / Delete**, Umbenennen durch Bearbeiten des Namens. Eingebaute Materialien (kursiv) sind schreibgeschützt: Mit *Duplicate* erstellst du eine bearbeitbare Kopie. Deine eigenen Materialien werden in `<FreeCAD user data>/OpticsWorkbench/materials.json` gespeichert, getrennt von der Workbench, und erscheinen in der `Material`-Liste jeder Linse.
- **Sellmeier-Tabelle**: eine Zeile pro Term, n²(λ) = 1 + Σ Bᵢ λ² / (λ² − Cᵢ). *Add term*, *Remove term*, *Constant index…* (B₁ = n² − 1, C₁ = 0). Der Schalter **C unit** zeigt C an und akzeptiert Eingaben in nm² (wie gespeichert), in µm² (Glaskataloge, refractiveindex.info Formel 2) oder als Resonanzwellenlänge λᵢ in µm (refractiveindex.info Formel 1); die Werte werden umgerechnet.
- **Hilfetaste**: Erklärung jedes Koeffizienten, Hilfe pro Zelle und Tooltips (z. B. die Resonanzwellenlänge eines C-Terms und ob sie im UV-, sichtbaren oder IR-Bereich liegt).
- **Vorschau**: n bei den F-, d- und C-Linien, Abbe-Zahl, n bei beliebiger Wellenlänge und ein Dispersionsdiagramm. Warnungen bei einer Polstelle im sichtbaren Bereich (meist wurde C in der falschen Einheit eingegeben), bei negativen Koeffizienten und bei Wellenlängen, für die n nicht definiert ist.
- **Apply to …**: weist den ausgewählten Objekten ein Material oder eigene Koeffizienten zu (kann rückgängig gemacht werden). Wird ein Material umbenannt oder werden seine Koeffizienten geändert, werden die Objekte, die es verwenden, aktualisiert; wird es gelöscht, behalten sie ihre Koeffizienten (`Material` = `?`). Berechne die Strahlen neu, um die Auswirkung zu sehen.

![screenshot](./examples/material_manager.png)

<a id="gaussian-beam"></a>

### ![Gaussian beam](./icons/gaussianbeam.svg) Gaußscher Laserstrahl
Ein elliptischer Gaußscher Laserstrahl (TEM00 oder M² > 1). Er breitet sich entlang seiner lokalen X-Achse aus; die lokalen Achsen Y und Z sind die beiden Querachsen der Ellipse. Neben den normalen Strahlparametern gibt es:
- `BeamSpecification`: wie der Strahl für jede Achse vorgegeben wird:
  - *Waist radius and position*: `WaistRadiusY/Z` (1/e²-Intensitätsradius) und `WaistDistanceY/Z` (Abstand von der Quelle zur Strahltaille entlang des Strahls; negativ = hinter der Quelle; darf sich zwischen den Achsen unterscheiden, z. B. bei Laserdioden)
  - *Divergence, waist at the source* (Laserdiode, Faser): `DivergenceY/Z`
  - *Divergence and beam radius at the source* (Laser-Datenblatt, z. B. "0,7 mm Durchmesser, 1,2 mrad"): `DivergenceY/Z` und `SourceRadiusY/Z`; die Strahltaille liegt dann hinter der Quelle
- `DivergenceDefinition`: `1/e² half angle`, `1/e² full angle` oder `FWHM full angle`. FreeCAD hat keine Einheit mrad: Gib z. B. `0.0012 rad` für 1,2 mrad ein, oder `0.5 deg`
- `M2Y`, `M2Z`: Strahlqualitätsfaktor M² (1 = idealer Gaußstrahl)
- `ProbeDistance`: Weglänge von der Quelle, an der die Strahlgröße in `ProbeResult` angegeben wird (0 = aus)
- `EnvelopeScale`: vergrößert die gezeichnete Strahlbreite (nur Darstellung), `ShowEnvelope`

Ergebnisse (schreibgeschützt):
- `SourceBeam`: Strahltaille, Taillenposition, Divergenz (mrad und FWHM in Grad) und Rayleigh-Länge des Quellstrahls pro Achse
- `Waists`: jede Strahltaille (jeder Fokus) entlang des Weges für jede Achse, mit Radius w₀, Rayleigh-Länge z_R (die Schärfentiefe ist ±z_R), Weglänge von der Quelle, Position, dem Element, auf das sie folgt, und der dortigen Fleckellipse. Ein an einem dichroitischen oder halbtransparenten Spiegel geteilter Strahl ergibt Taillen auf jedem Zweig
- `WaistPositions`, `WaistRadii`, `RayleighRanges`: dasselbe als Listen, für Skripte
- `ProbeResult`: Strahlradien entlang Y und Z und die Fleckellipse bei `ProbeDistance`

Der Strahl folgt seinem Hauptstrahl mit dem exakten Raytracer, zusammen mit parabasalen Strahlen für jede Achse. So werden geneigte Flächen, Spiegel, Asphären, (gedrehte) Zylinderlinsen und Strahlteilungen an dichroitischen Elementen behandelt. Die Ergebnisse stimmen in den Testfällen (dicke Linse, elliptische Strahlen mit M², Zylinderlinse, astigmatische Quelle, Umlenkspiegel, Astigmatismus einer geneigten Platte) auf 4–5 signifikante Stellen mit dem exakten ABCD-Gesetz für Gaußstrahlen überein. Grenzen: paraxiale Strahlen (klein gegenüber den Krümmungsradien der Flächen) und keine Beschneidung oder Beugung an Blenden. Für reale (aberrierte, beschnittene, gebeugte) Strahlen verwende einen [wave detector](#wave-optics): Ein stark divergierender Strahl, etwa eine mit einer Linse kollimierte Laserdiode, kann weit entfernt von der paraxialen Strahltaille fokussieren.

Python: `GaussianBeam.makeGaussianBeam(position, direction, wavelength=632.8, waistRadiusY=0.5, waistRadiusZ=0.5, …)` (Längen in mm, Wellenlänge in nm, Divergenzwinkel in rad).

![screenshot](./examples/gaussian_beam_focus.png)
*Ein 1-mm-Strahl, von einer plankonvexen BK7-Linse fokussiert und von einem 45°-Dichroit geteilt. Rechts: gezeichnete Einhüllende (rot, ×15) im Vergleich zur Gaußstrahl-Formel (blau).*

<a id="wave-optics"></a>
### ![Wave detector](./icons/wavedetector.svg) Wellenoptik: Fokus und Beugung
Ein **wave detector** zeigt das Lichtfeld eines [Gaussian beam](#gaussian-beam) als Intensitätsbild: den Brennfleck mit den Aberrationen der realen Optik, einen Schnitt entlang des Strahls durch den Fokus oder das Beugungsmuster von Blenden auf einem Schirm oder Detektor. Wähle den Gaußstrahl (und optional eine Fläche für den Detektor) aus und klicke auf das Werkzeug wave detector: Mit Fläche deckt der Detektor diese Fläche ab, sonst liegt er zunächst quer zum Strahl an dessen engster Taille und kann an die gewünschte Stelle verschoben werden (*Manual placement*). Das Erstellen eines Detektors berechnet noch nichts. Die Berechnung kann von Sekunden bis zu vielen Minuten dauern und läuft deshalb nur auf Anforderung: Verwende das Werkzeug *Calculate wave field*, klicke mit der rechten Maustaste auf den Detektor oder setze `Recalculate` auf true. Ein Fortschrittsfenster zeigt, was gerade passiert, und hat eine Schaltfläche **Abort** (das vorherige Ergebnis bleibt erhalten). Ein Doppelklick auf den Detektor öffnet ein Diagramm mit Querschnitten.

Eigenschaften:
- `Source`: der Gaußstrahl
- `PlacementMode`:
  - *Beam waist: focal plane*: quer zum Strahl an einer vom Gaußstrahl gefundenen Taille (`WaistIndex`; -1 = die kleinste Taille nach der Quelle)
  - *Beam waist: slice along the beam (axis Y / Z)*: eine Ebene, die die Strahlachse und die Y- oder Z-Achse des Strahls enthält, zentriert auf die Taille
  - *On a face (Base)*: auf einer ebenen Fläche, z. B. der empfindlichen Fläche einer Fotodiode; mit `AutoSize` ist der Detektor das Rechteck um die Fläche. Das Objekt dieser Fläche wird beim Raytracing ignoriert (es würde sonst das Licht absorbieren, bevor es den Detektor erreicht)
  - *Manual placement*: die lokale XY-Ebene des `Placement` des Detektors, zentriert auf dessen Ursprung
- `AutoSize`, `Width`, `Height`: Größe des Detektorrechtecks (als transparentes grünes Rechteck dargestellt). Automatische Größe: das Rechteck um die Fläche oder an einer Taille die paraxiale Strahlgröße (±3 Radien, ±3 Rayleigh-Längen). Wenn Aberrationen dominieren, schalte sie aus und gib eine größere Größe vor
- `Resolution`: *Number of pixels* (Standard): `PixelsX` x `PixelsY` (Standard 51 x 51), über das Rechteck verteilt; *Pixel size*: quadratische Pixel der Größe `PixelSize` (Standard 1 µm), höchstens 2001 pro Seite. Die Rechenzeit wächst mit der Anzahl der Pixel
- `PupilRays`: in jeder Richtung über den Strahl verfolgte Strahlen (Standard 41). Das Feld dazwischen wird interpoliert, mehr Strahlen sind daher nur bei starken Aberrationen oder komplexer Beschneidung nötig
- `Apertures`: Festkörper (oder Flächen) zwischen dem letzten optischen Element und dem Detektor, deren Beugung berechnet wird: Spalte, Lochblenden, Irisblenden, Schneiden, Abschattungsstege. Sie sind vom Raytracing ausgenommen. Eine dicke Blende wird entlang des Strahls projiziert (ein Punkt ist offen, wenn er durch die gesamte Dicke offen ist)
- `DisplayScale`: lineare oder logarithmische (40 dB) Bilddarstellung

Ergebnisse (schreibgeschützt): `PowerOnDetector` (Anteil der Quellleistung), `PeakIrradiance` (Anteil der Quellleistung pro mm²), `WidthX/Y` (1/e²-Radius aus den zweiten Momenten), `FWHMX/Y`, `Results` (Zusammenfassung, bei Schnitten die schmalste Strahlposition), `Status` (Zeit, Lichtwege, Warnungen), `Irradiance` (das Bild als Liste) und eine Bildebene in der 3D-Ansicht (ein Unterobjekt des Detektors).

So funktioniert es: Ein Strahlenraster tastet den Gaußstrahl ab (nach Position in der Nähe der Taille oder nach Winkel bei stark divergierenden Strahlen wie von Laserdioden) und wird exakt durch die Optik verfolgt, wobei die optische Weglänge aufgezeichnet wird. Hinter der letzten Fläche liefern die Strahlen Amplitude (aus dem Fluss durch jede Strahlröhre) und Phase (aus dem optischen Weg) des Feldes auf einer Ebene. Dieses wird durch Interpolation verfeinert und mit dem Rayleigh–Sommerfeld-/Huygens–Fresnel-Integral auf die Detektorpixel propagiert. Jeder Feldabtastwert wird über seine Zelle integriert, mit der Phase bis zur zweiten Ordnung entwickelt, sodass die Zellen weit größer als eine Wellenlänge sein dürfen. Blenden maskieren das Feld in ihrer Ebene (mit adaptiver Verfeinerung entlang ihrer Kanten); wird der Strahl vor einer Blende fokussiert (eine Lochblende in einem Fokus), wird das Feld in der Blendenebene zuerst durch einen Huygens-Schritt berechnet. Wege, in die sich der Strahl aufteilt (z. B. wenn ein Teil des Strahls am Linsenrand vorbeiläuft), werden kohärent addiert. Die Beugungssummen nutzen alle Prozessorkerne. Die verfolgten Strahlen bleiben gespeichert, solange FreeCAD läuft, sodass weitere Detektoren am selben Strahl (und Neuberechnungen nach Änderungen nur am Detektor) das Tracing überspringen.

Tests gegen Lehrbuchergebnisse: Breiten und Spitzenbestrahlungsstärke eines Gaußstrahls im freien Raum (< 1 %), Fokus einer Linse gegen das Gaußsche ABCD-Gesetz (w₀ 20,13 µm gegenüber 20,14 µm), erste Nullstelle der Airy-Scheibe 1,22 λz/D (0,3 %), Nullstellen der Spaltbeugung λz/a (0,03 %), Schneide (I₀/4 an der Schattengrenze, 1,37 I₀ im ersten Streifen, innerhalb 1 %), Lochblende im Fokus (transmittierte Leistung 1 − exp(−2a²/w₀²), innerhalb 1 %).

Grenzen: skalar (keine Polarisation), monochromatisch und vollständig kohärent (M² > 1 wird als kohärenter Strahl gleicher Größe und Divergenz behandelt), Fresnel-Verluste an den Flächen folgen den Einstellungen des Raytracers, Beugung nur im letzten Freiraumabschnitt vor dem Detektor (Beschneidung weiter vorne erfolgt geometrisch, mit der Auflösung von `PupilRays`), keine Reflexionen zwischen Blenden.

Python: `WaveOptics.makeWaveDetector(source, mode=None, base=None, waistIndex=-1, pixels=51, pupilRays=41, apertures=(), calculate=False)`, `WaveOptics.plot(detector, path=None)`.

![screenshot](./examples/wave_optics_focus.png)
*Schnitt entlang des Strahls durch den Fokus eines 6-mm-Strahls (632,8 nm) hinter einer plankonvexen BK7-Linse, logarithmische Skala: Die sphärische Aberration verschiebt den besten Fokus von der paraxialen Taille um 0,15 mm in Richtung der Linse und macht den Fokus entlang des Strahls asymmetrisch.*

### ![Off](./icons/Anonymous_Lightbulb_Off.svg) Licht ausschalten
Alle Lichtquellen deaktivieren.

### ![On](./icons/Anonymous_Lightbulb_Lit.svg) Simulation neu starten
Alle Lichtstrahlen neu berechnen.

## Statistik
Die optischen Objekte haben einen Parameter `collectStatistics`. Wenn true, werden Statistiken von auftreffenden Lichtstrahlen gesammelt:  
- `Hits From Ray/Beam...` Anzahl Strahl-Treffer (schreibgeschützt)  
- `Hit coordinates from ... ` Koordination vom Strahl-Treffer (schreibgeschützt)  


### ![plot3D](./icons/scatter3D.svg) 2D/3D Plot
Zeigt eine Graphik mit den Strahl-Treffer Koordinaten von ausgewählten optischen Objekten mit dem Parameter `collectStatistics` = true

![screenshot](./examples/plot3Dexample1.png) ![screenshot](./examples/plot3Dexample2.png)
  
### ![plotEnergy](./icons/scatterEn.svg) Energiedichte Plot
Zeigt eine Graphik der Energieverteilung von ausgewählten optischen Objekten mit dem Parameter `collectStatistics` = true
Diese Graphik berechnet die Energiedichte von allen Strahltreffern in einer Ebene. Funktioniert nur mit vielen Lichtstrahlen.

![screenshot](./examples/example_energy.png)

### ![CSVexport](./icons/ExportCSV.svg) CSV-Export der Strahltreffer
Exportiert die Statistik von ausgewählten optischen Objekten mit dem Parameter `collectStatistics` = true in eine Tabelle.  
Weitere Datenverarbeitung und Speichern in Datei ist dann über die Spreadsheet workbench möglich.

![screenshot](./examples/RayHits.png)

### ![Example](./optics_workbench_icon.svg) Beispiel - 2D
![screenshot](./examples/example2D.png)

### ![Example](./optics_workbench_icon.svg) Beispiel - 3D
![screenshot](./examples/screenshot3D.png)

### ![Example](./optics_workbench_icon.svg) Beispiel - Lichtbrechung
![screenshot](https://pad.ccc-p.org/uploads/upload_210b4dd5466d2837eb76d5e63688a5c1.png)

### ![Example](./optics_workbench_icon.svg) Beispiel - Emitter
![screenshot](./examples/example_candle.png)
-
### ![Example](./optics_workbench_icon.svg) Beispiel - Halb-Transparenz
![screenshot](./examples/example_semi.png)

### ![Example](./optics_workbench_icon.svg) Beispiel - Energie Dichte
![screenshot](./examples/example_energy.png)

### ![Example](./optics_workbench_icon.svg) Example - Gauß Strahl
![screenshot](./examples/example_gaussbeam.png)

## Fehlersuche und Report (englisch)
siehe [issues on Github](https://github.com/chbergmann/OpticsWorkbench/issues)

## Diskussion (englisch)
Gib gerne Feedback oder kontaktiere den Entwickler über den [dedicated FreeCAD forum thread](https://forum.freecad.org/viewtopic.php?f=8&t=59860).

## Lizenz
GNU Lesser General Public License v3.0 ([LICENSE](LICENSE))