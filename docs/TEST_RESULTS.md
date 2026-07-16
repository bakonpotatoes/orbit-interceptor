# Milestone 1.1 Test Results

## Automated checks

### Core, physics, CLI, packaging-contract, and repository suite

```text
17 passed, 1 optional GUI module skipped
```

The optional module is skipped during the ordinary core run and executed separately with `ORBIT_INTERCEPTOR_UI_TEST=1`.

### Optional GUI-contract suite

```text
5 passed
```

The GUI tests use the real `MainWindow` and QThread workflow with an injected non-rendering plotter. They verify:

- Scenario tab scroll behavior
- automatic-intercept controls and manual-table disabling
- exact chaser and target arrays sent to the rendered path actors
- upper and lower spin-button hit regions
- safe cancellation and thread joining during close
- complete button-triggered propagation through QThread
- successful rendezvous result and rendezvous-marker creation

### Static and package checks

- `ruff check src tests`: passed
- `python -m compileall src tests`: passed
- source wheel build: passed
- wheel contents imported from a fresh extraction directory: passed
- headless CLI demonstration: passed
- mission JSON and trajectory NPZ round trips: passed

## Default rendezvous numerical result

For `examples/milestone1_demo.json` with J2 enabled:

```text
Duration:                 2700 s
Samples:                  450
Generated maneuvers:      2
Total ideal delta-v:      93.038762 m/s
Propellant used:          14.606334 kg
Final separation:         0.000094 m
Final relative speed:     0.000000105 m/s
Minimum transfer altitude: above configured 120 km limit
```

The automatic planner begins with a zero-revolution Lambert solution and differentially corrects the departure velocity under the same native J2/drag model used for final propagation.

## Flight-path visibility check

The default targeted chaser path was compared against an unforced coast from the same initial chaser state:

```text
Maximum targeted-versus-coast position difference: 352.664 km
Unforced final target separation:                   352.664 km
Targeted final separation:                          0.000094 m
```

This confirms that the magenta flight path is not merely overlapping the cyan reference orbit and that the endpoint is a real numerical intercept.

## Propulsion-accounting checks

Automated tests verify that:

- lowering thrust increases the reported full-thrust burn duration;
- increasing specific impulse decreases propellant consumption;
- insufficient propellant rejects an automatic intercept;
- changing thrust alone does not alter an ideal impulsive path.

The last behavior is intentional. Continuous finite-thrust acceleration is not represented by the Milestone 1 impulsive model.

## Reported installation issues addressed

### VTK/NumPy warning

The project now requires:

```text
numpy>=1.26,<2.5
```

and filters the known `vtkmodules.util.numpy_support` shape-assignment deprecation during tests.

### Linux GitHub Actions `libEGL.so.1`

The UI workflow now installs:

```text
libegl1
libgl1
libxkbcommon-x11-0
```

before installing and importing the Qt/PyVista dependencies. The `pyvistaqt` import is also lazy in production code so injected-renderer tests do not import it unnecessarily.

## Environment limitation

The source was exercised in the available container using Python 3.13 through direct source paths because the project intentionally declares Python 3.11–3.12 support. Python 3.11 syntax compatibility was checked with Ruff's `py311` target. The actual Windows installer and hardware-rendered VTK scene still require user verification on Windows.
