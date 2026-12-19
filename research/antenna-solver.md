# Antenna simulation tool

**Use NEC2 via `nec2c` for both antenna tiers.** Run the wire models headlessly on the Pi 500, and use openEMS to cross-check features that the wire model cannot represent faithfully, especially the crossed-dipole feed PCB and bulky or closely spaced metalwork. Cloud smoke tests verified NEC2’s crossed-wire polarization output and exported complex fields from both solvers. R-ANT-1 still requires a measured pattern and VNA results. [Antenna simulation tool](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/6) · [Omni radio stick PRD](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/1) · [NEC modeling guidance](https://www.nec2.org/part_3/secii.html) · [openEMS features](https://github.com/thliebig/openEMS/tree/v0.37.0#features)

| Decision factor | NEC2 / `nec2c` | openEMS |
| --- | --- | --- |
| **Quarter-wave monopole and mast** | First pass. Model the finite radials, conductive mast and any relevant feedline exterior as wires. Resolve electrical contacts and test sensitivity to the representative installation. | Cross-check a wide mast, enclosure or other nearby structure if wire geometry changes a result relevant to the link budget. |
| **Crossed dipole and mesh reflector** | First pass. Model rods and actual reflector mesh as wires. Use complex feed excitation or an external feed-network model and report axial ratio, handedness and gain across azimuth and elevation. | Cross-check when the hub substrate, traces, connector, finite plate, or near-field interactions make the NEC approximation material to the result. |
| **Runtime** | **Cloud smoke test:** 11.1 ms median for a 42-segment, one-frequency, 684-row case. Wire-grid cost grows rapidly with segment count. | **Cloud smoke test:** 11.12 s for a 166,375-cell, two-thread run, followed by 0.05 s for NF2FF. Expect more setup and compute for these predominantly wire antennas. A like-for-like comparison on the target awaits measurement. |
| **Free, unattended execution** | GPL source and noninteractive `nec2c -i input.nec -o output.out`. Debian has an arm64 package for the Pi. macOS is a candidate source build. | GPLv3, headless Python or Octave and command-line solver tools. Debian Bookworm has arm64 packages. MacPorts and upstream macOS ARM CI provide Mac installation routes. |
| **Rust input** | Parse the `RP` table’s gain and complex `Eθ`/`Eφ` into a versioned pattern. | Map the complex NF2FF arrays to the same format, with explicit angular axes and port-power normalization. |

[NEC model construction](https://www.nec2.org/part_3/secii.html) · [NEC radiation output](https://www.nec2.org/part_3/cards/rp.html) · [nec2c maintainer’s README](https://www.qsl.net/5b4az/pkg/nec2/nec2c/README) · [openEMS mesh and time step](https://docs.openems.de/en/latest/concepts/mesh.html) · [openEMS NF2FF](https://docs.openems.de/en/latest/concepts/nf2ff.html)

## Measured smoke test

Generic orthogonal half-wave wires in free space, driven with equal voltage magnitudes in quadrature at 437.4 MHz. The table shows one azimuth cut. The 4 mm separation between the wires introduces a 2.10° relative propagation phase at zenith, which predicts about 0.32 dB axial ratio for equal fields there. Reversing the second drive phase swapped the solver’s handedness while preserving zenith gain and axial ratio.

| Elevation | Total NEC power gain | Axial ratio from complex fields | NEC polarization label |
| ---: | ---: | ---: | --- |
| 90° | +2.18 dBi | 0.32 dB | LEFT |
| 75° | +1.96 dBi | 0.54 dB | LEFT |
| 60° | +1.37 dBi | 1.82 dB | LEFT |
| 45° | +0.59 dBi | 4.13 dB | LEFT |
| 30° | −0.15 dBi | 7.70 dB | LEFT |
| 15° | −0.66 dBi | 13.85 dB | LEFT |
| 0° | −0.84 dBi | linear limit | LINEAR |

This synthetic case isolates the field export and polarization calculation. The installed antennas will have different feed conditions and surroundings. [NEC excitation card](https://www.nec2.org/part_3/cards/ex.html) · [NEC pattern card](https://www.nec2.org/part_3/cards/rp.html)

<details>
<summary>Reproduce the solver and export checks</summary>

Used Debian’s `nec2c_1.3.1-3_amd64.deb`, extracted to scratch with `dpkg-deb -x`, on Debian 13 x86-64 with an AMD EPYC 9V74 CPU. The 20 sequential subprocess runs took 6.0–35.5 ms elapsed (median 11.1 ms), including process launch and writing the text output. Each produced 19 theta × 36 phi samples. No separate timing of the parser was included. [Debian nec2c package and source](https://deb.debian.org/debian/pool/main/n/nec2c/)

Save as `cross.nec` and run `nec2c -i cross.nec -o cross.out`. Coordinates and radii are in meters, and the `FR` frequency is in MHz.

```text
CM Generic free-space crossed-wire polarization smoke test
CE
GW 1 21 -.1714 0 -.002 .1714 0 -.002 .0005
GW 2 21 0 -.1714 .002 0 .1714 .002 .0005
GE 0
FR 0 1 0 0 437.4 0
EX 0 1 11 0 1 0
EX 0 2 11 0 0 1
RP 0 19 36 1000 0 0 5 10 0 0
EN
```

A Python 3 spot check reconstructed each complex component from printed magnitude and phase. At zenith, NEC printed `axial ratio = 0.9640` (minor/major), equivalent to `−20 log10(0.9640) = 0.318 dB`. The complex fields independently gave 0.318 dB. Changing the last `EX` value from `1` to `-1` changed LEFT to RIGHT and swapped the two circular components. Refinement to 41 segments per wire (source segment 21) changed printed gain by at most 0.01 dB and the axial ratio derived from NEC’s printed ratio by at most 0.009 dB at sampled elevations ≥15°. A separate vertical half-wave wire of the same length gave 2.18 dBi broadside and a linear field. [nec2c source archive, `radiation.c`](https://deb.debian.org/debian/pool/main/n/nec2c/nec2c_1.3.1.orig.tar.bz2)

For openEMS, extracted Debian Bookworm’s `0.0.35+git20190103.6a75e98+dfsg.1-3.2` amd64 binaries and shared libraries in scratch on the same cloud host. Ran `openEMS dipole.xml --numThreads=2`, then `nf2ff far.xml`. The XML described a generic z-directed PEC dipole with tips at ±160 mm, a soft z-directed electric excitation in the ±20 mm center gap, 20 mm uniform mesh from −540 to +540 mm on each axis, six 8-cell PML boundaries, a 437.4 MHz Gaussian excitation with 150 MHz cutoff, and frequency-domain E/H dumps on a box with faces at ±320 mm. The 2,000-step cap and `1e-5` decay criterion resulted in 605 steps. Shell wall times were 11.12 s and 0.049 s respectively for the solver and NF2FF runs. The datasets showed the expected zenith null and effectively linear broadside polarization, with 2.177 dBi peak directivity. This was an export and normalized-pattern check. The fixtures differ in geometry, excitation and sampling, so these timings do not establish a solver speed ratio or a product runtime. [Debian openEMS source and binaries](https://deb.debian.org/debian/pool/main/o/openems/) · [openEMS model XML](https://docs.openems.de/en/latest/concepts/model_io.html) · [openEMS NF2FF](https://docs.openems.de/en/latest/concepts/nf2ff.html)

Python’s CSV reader round-tripped all 684 NEC field samples and all 14 openEMS samples through the same frequency, azimuth, elevation and complex-field columns. The openEMS reader used h5py 3.16.0, converted file angles from radians and transposed the legacy `(phi, theta)` datasets to `(theta, phi)`. [openEMS NF2FF reader and legacy format](https://github.com/thliebig/openEMS/blob/v0.37.0/python/openEMS/nf2ff.py)

</details>

<details>
<summary>Accuracy limits and which measurements replace the estimates</summary>

| Simulated quantity | What makes it credible | Measurement that replaces the estimate |
| --- | --- | --- |
| Installed monopole gain / null shape | Use finite radials and a representative conductive mast, box and cable-current boundary. Refine segmentation where feed and mast currents change rapidly. Check gain across azimuth over the PRD’s 10°–70° elevation range. | Calibrated co- and cross-polarized far-field gain cuts of the monopole on the intended mast with the box and cable installed. |
| Installed crossed-dipole gain, handedness and axial ratio | Use frequency-dependent complex excitation at the two branch reference planes. Sweep segmentation, mesh representation and feed imbalance. Check the whole region above 15°, including nulls and the least favorable azimuth. If the wire representation is sensitive or the PCB and nearby structures dominate, use openEMS with mesh, boundary, decay and NF2FF convergence checks on the same geometry and port references. | Calibrated dual-polarized far-field sweeps of the assembled kit on the mast, with phase-coherent orthogonal components or calibrated RHCP/LHCP gain. Compare axial ratio against the 3 dB limit and verify RHCP. |
| Input match and feed amplitude/phase | Use the same port impedances and reference planes throughout. An ideal quadrature source gives an initial sensitivity case. A wire model can incorporate measured feed-network behavior through circuit coupling or drive weights. | VNA `S11` at the antenna connector and calibrated VNA measurements of both feed branches, including relative phase and amplitude under the intended loading. |

NEC’s thin-wire kernel models axial current. The manual gives guidance on segment length relative to wavelength and wire radius, and requires actual coincident endpoints for connected wires. The patch formulation assumes a closed surface of nonzero volume. A wire grid is appropriate to investigate a finite wire-mesh reflector, with convergence checks on wire segmentation and on any equivalent-grid simplification. NEC’s infinite-ground option has different physics from a finite reflector. openEMS can represent dielectric and conductor volumes, with accuracy dependent on resolving the geometry and leaving room for the absorbing boundary and NF2FF surfaces. These are model-selection limits. The PRD places antenna acceptance on measured pattern and VNA tests, and packet decode on sky tests for both tiers. [NEC structure modeling](https://www.nec2.org/part_3/secii.html) · [NEC ground card](https://www.nec2.org/part_3/cards/gn.html) · [openEMS mesh](https://docs.openems.de/en/latest/concepts/mesh.html) · [openEMS NF2FF surfaces](https://docs.openems.de/en/latest/concepts/nf2ff.html) · [PRD requirements](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/1)

</details>

<details>
<summary>Installation routes and target-host runtime checks</summary>

| Host | NEC2 / `nec2c` | openEMS |
| --- | --- | --- |
| **Pi 500 (arm64)** | Use the OS package on a compatible Debian-based image. Confirm `apt-cache policy nec2c` on the installed Pi image, then record `nec2c -v`. | Debian Bookworm has `openems` and `octave-openems` for arm64. Debian Trixie’s package lookup reports that `openems` is unavailable there. On an image without the packages, use the upstream source build or a compatible Bookworm environment. |
| **Mac mini** | Build upstream C source with the native toolchain using its `configure` and `make` instructions. Verify the native build and smoke test before relying on it. | MacPorts offers `openEMS` with Octave. Upstream v0.37.0 also specifies a macOS ARM build in CI. Confirm architecture and dependencies for the selected route. |
| **Cloud x86-64** | `nec2c` 1.3.1 executed both synthetic pattern cases and the phase/refinement checks. | openEMS 0.0.35 executed the vertical-dipole FDTD and NF2FF smoke tests and wrote the complex far-field arrays. |

[Pi 500 specifications](https://www.raspberrypi.com/products/raspberry-pi-500/) · [Debian Bookworm arm64 nec2c](https://packages.debian.org/bookworm/arm64/nec2c) · [Debian Trixie arm64 nec2c](https://packages.debian.org/trixie/arm64/nec2c) · [Debian Bookworm arm64 openEMS](https://packages.debian.org/bookworm/arm64/openems) · [Debian Bookworm arm64 Octave bindings](https://packages.debian.org/bookworm/arm64/octave-openems) · [Debian Trixie openEMS lookup](https://packages.debian.org/trixie/openems) · [MacPorts openEMS](https://ports.macports.org/port/openEMS/) · [openEMS v0.37.0 macOS CI](https://github.com/thliebig/openEMS/blob/v0.37.0/.github/workflows/ci.yml) · [openEMS build instructions](https://github.com/thliebig/openEMS/tree/v0.37.0#building)

The Mac mini and Pi 500 were unavailable for this run. Replace the runtime expectation with wall-clock and peak-RSS measurements on the actual target, first for the synthetic fixture and then for each representative installed-antenna model. Record solver revision, OS/architecture, thread count, segments or mesh cells, frequencies, angular grid, end criteria, and separate solver and export times. Match physical geometry, port reference and requested outputs for a solver comparison. [NEC segmentation and cost](https://www.nec2.org/part_3/secii.html) · [openEMS mesh and time step](https://docs.openems.de/en/latest/concepts/mesh.html)

</details>

<details>
<summary>Suggested pattern format for the Rust model</summary>

Keep one portable CSV plus a versioned JSON manifest. Include `frequency_hz`, `az_deg`, `el_deg`, and the real and imaginary parts of both field components in the declared basis and normalization. Carry total and circular realized gains with explicit dBi units, and a nullable axial ratio with a status for linear or below-floor/null samples. Record the model and solver revisions, geometry and feed assumptions, coordinate frame, phase/sign and handedness conventions, port reference plane and impedance, and any convergence and measurement evidence. Use `el = 90° − theta` and document the zero and direction of `phi` in the station frame. Retain native outputs with the simulation evidence. [NEC pattern output](https://www.nec2.org/part_3/cards/rp.html) · [openEMS v0.37.0 NF2FF reader](https://github.com/thliebig/openEMS/blob/v0.37.0/python/openEMS/nf2ff.py)

- **Gain:** use the same input-power reference for all frequencies, cuts and solvers. NEC power gain is based on accepted input power. openEMS can supply radiated power and directivity, so obtaining realized gain requires the specified feed/port power and losses. For a passive single port at the system reference plane, multiply accepted-power gain by `1 − |S11|²` in linear units. Allocate feed loss and mismatch once across the antenna export and link model. [NEC pattern card](https://www.nec2.org/part_3/cards/rp.html) · [nec2c gain calculation](https://deb.debian.org/debian/pool/main/n/nec2c/nec2c_1.3.1.orig.tar.bz2) · [openEMS normalization example](https://github.com/thliebig/openEMS/blob/v0.37.0/python/Tutorials/Simple_Patch_Antenna.py)
- **Polarization:** form the circular components from `(Eθ ± jEφ)/√2` under the declared convention. For larger and smaller circular amplitudes `A` and `B`, axial ratio is `20 log10((A+B)/(A−B))`. Validate the RHCP sign with a known orientation and reversed quadrature case. Handle the azimuth wrap, the zenith basis and near-null samples explicitly. If interpolating complex fields across directions, first express them in a common basis. [NEC pattern output](https://www.nec2.org/part_3/cards/rp.html) · [openEMS circular field implementation](https://github.com/thliebig/openEMS/blob/v0.37.0/python/openEMS/nf2ff.py)
- **Link integration:** the V0 verifier interpolates elevation-only estimated gains and separately applies a polarization fade. Retain azimuth in the exported data and document any reduction used by the link model. Apply polarization projection or an explicitly calibrated fade once. Label simulated gain/AR as estimates until the installed measurements replace them. [V0 verifier](../verification/verify_omni_stick.py) · [Wayfinder map](https://github.com/Open-Source-Space-Foundation/proves-omni-radio-stick/issues/2)

</details>
