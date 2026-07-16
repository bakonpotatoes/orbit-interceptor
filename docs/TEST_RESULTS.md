# Milestone 2 Test Results

## Environment available for this release build

- Linux container
- Python 3.13 used only to execute source tests with the package's Python-version guard bypassed for wheel smoke installation
- Project runtime declaration remains Python `>=3.11,<3.13`
- PySide6/PyVista available for injected-renderer Qt tests
- No Windows desktop or hardware OpenGL scene was available

## Automated source tests

Core, physics, serialization, CLI, repository, Lambert-control, comparison, and manual-plan tests:

```text
21 passed, 1 optional UI module skipped
```

The skip is intentional when `ORBIT_INTERCEPTOR_UI_TEST` is not set.

Injected-renderer Qt tests:

```text
8 passed
```

The GUI-contract suite verifies:

- scrollable Scenario and Maneuvers tabs;
- reliable upper and lower spin buttons;
- exact engine states supplied to the flight-path actors;
- generated automatic maneuvers displayed in the table;
- automatic burns copied into editable manual controls;
- editing, duplicating, and removing maneuver rows;
- disabled-row persistence and exclusion from propagation;
- manual-plan propagation through the worker thread;
- green comparison-baseline rendering;
- baseline/current/delta metric population;
- cancellation and deterministic QThread shutdown.

Static checks:

```text
Ruff: All checks passed
Python compileall: Passed
```

## Numerical verification

Default automatic Lambert rendezvous with J2 enabled:

```text
Final separation:       0.000094208 m
Final relative speed:   0.000000105 m/s
Total ideal delta-v:   93.038761912 m/s
Propellant used:       14.606334056 kg
Generated maneuvers:    2
```

Automatic-to-manual replay:

```text
Maximum position difference: 0.0 m
Maximum velocity difference: 0.0 m/s
```

This confirms that the copied manual plan reproduces the exact automatic trajectory when no controls are changed.

Delayed-departure test:

```text
Departure time:       300 s
Branch:               short-way
Direction:            prograde
Final separation:     0.000041439 m
Total ideal delta-v: 115.351665147 m/s
```

Compared with the default immediate-departure baseline, the delayed case required:

```text
+22.312903235 m/s delta-v
```

## Wheel verification

A `0.4.0` wheel was built successfully. It was installed into a clean target directory and completed a headless delayed-departure rendezvous, confirming:

- package imports;
- version metadata;
- mission creation;
- native propagation;
- Lambert targeting;
- trajectory metadata generation.

## Not verified in this environment

The following require the user's Windows system:

- real PyVista/VTK hardware rendering;
- visual appearance and camera interaction;
- Windows batch-file execution under Python 3.11 or 3.12;
- keyboard/mouse behavior with the user's display scaling and GPU driver.

Use `docs/TESTING_CHECKLIST.md` to record those results.
