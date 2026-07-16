# Milestone 2 Windows Testing Checklist

Record the program version, Python version, Windows version, GPU, and terminal output for failed items.

## Installation

- [ ] `setup_windows.bat` detects Python 3.12 or 3.11.
- [ ] `.venv` is created locally.
- [ ] Core tests pass.
- [ ] Optional injected-renderer GUI tests pass.
- [ ] `run_app.bat` launches the application maximized.

## Automatic Lambert workflow

- [ ] The Maneuvers tab opens with **Automatic Lambert rendezvous** selected.
- [ ] Departure coast, branch, and direction controls are editable.
- [ ] Press **Solve automatic rendezvous**.
- [ ] The read-only automatic table contains the departure burn.
- [ ] With velocity matching enabled, the table contains the arrival burn.
- [ ] The magenta path reaches the target.
- [ ] Results report branch, direction, departure time, transfer time, Δv, and propellant.
- [ ] Selecting `SHORT` forces a short-way result or reports a clear infeasibility.
- [ ] Selecting `LONG` forces a long-way result or reports a clear infeasibility.
- [ ] A nonzero departure coast moves the first maneuver marker away from the initial point.

## Manual maneuver editor

- [ ] Press **Copy solution to manual editor**.
- [ ] The mode switches to **Manual maneuver plan**.
- [ ] Both generated burns appear as editable rows.
- [ ] The Enabled checkbox works.
- [ ] Time spin boxes work with keyboard input and both arrows.
- [ ] Frame dropdown switches between ECI and RTN.
- [ ] X/R, Y/T, and Z/N components are editable.
- [ ] The Δv magnitude updates after a component changes.
- [ ] Labels are editable.
- [ ] **Add maneuver** inserts a row.
- [ ] **Duplicate selected** creates a copied row.
- [ ] **Remove selected** removes selected rows.
- [ ] **Propagate manual maneuver plan** uses the edited rows rather than automatic targeting.
- [ ] Disabling a row prevents that maneuver from being applied.
- [ ] A maneuver outside the simulation duration is rejected clearly.

## Trajectory comparison

- [ ] Run an automatic solution.
- [ ] In Compare, press **Set current trajectory as baseline**.
- [ ] A green baseline arc appears.
- [ ] Copy and modify the manual plan, then rerun.
- [ ] The green baseline remains visible while the new path is magenta.
- [ ] Baseline, Current, and Current-minus-baseline rows populate.
- [ ] Negative Δv/propellant deltas indicate a lower-cost candidate.
- [ ] **Clear baseline** removes the green arc and baseline metrics.
- [ ] **Load baseline result** loads a saved NPZ as the green comparison path.

## Save/load and animation

- [ ] Save and reload an automatic mission JSON.
- [ ] Save and reload a manual mission JSON.
- [ ] Save and reload a trajectory NPZ.
- [ ] Loaded automatic results repopulate the generated-maneuver table.
- [ ] The animation slider moves both spacecraft through synchronized states.

## Thread shutdown

- [ ] Start a longer propagation and click Cancel.
- [ ] Start another run and close the window.
- [ ] No `QThread: Destroyed while thread ... is still running` warning appears.

## Headless examples

- [ ] `run_headless_demo.bat` creates `results\milestone2_lambert_demo_result.npz`.
- [ ] `examples\milestone2_manual_plan.json` runs successfully from the CLI.
- [ ] The automatic and unedited manual replay produce matching paths within numerical tolerance.
