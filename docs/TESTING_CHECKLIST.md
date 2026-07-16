# Milestone 1.1 Windows Testing Checklist

Record the program version, Python version, Windows version, GPU, and terminal output for failed items.

## Installation

- [ ] `setup_windows.bat` detects Python 3.12 or 3.11.
- [ ] `.venv` is created locally.
- [ ] Installation does not print the VTK/NumPy `result.shape = shape` deprecation warning.
- [ ] Core tests and optional GUI-contract tests pass.
- [ ] `run_app.bat` launches the application.

## Default targeted rendezvous

- [ ] The application starts maximized.
- [ ] **Automatically target an intercept** is checked.
- [ ] The manual burn table is disabled while automatic targeting is enabled.
- [ ] The thick magenta flight path visibly departs from the thin cyan reference orbit.
- [ ] The magenta path reaches the thick amber target path at the final epoch.
- [ ] A translucent green rendezvous marker appears at the endpoint.
- [ ] Results report final separation in meters, near zero.
- [ ] Results report final relative speed near zero.
- [ ] Results report two generated maneuvers, propellant use, and estimated burn durations.

## Parameter behavior

- [ ] Increase chaser dry mass and rerun; propellant use changes.
- [ ] Increase Isp and rerun; propellant use decreases.
- [ ] Halve thrust and rerun; estimated burn durations approximately double.
- [ ] The ideal impulsive arc remains unchanged when only thrust changes. This is expected in Milestone 1.
- [ ] Reduce propellant below the required amount; the application reports an infeasible maneuver rather than silently continuing.

## Manual mode

- [ ] Disable automatic intercept; the burn table becomes editable.
- [ ] Add an RTN impulse and confirm the magenta path changes.
- [ ] Add a second impulse and confirm a second maneuver marker appears.
- [ ] Enter a burn outside the duration and confirm validation rejects it.

## Save/load and animation

- [ ] Save and reload mission JSON.
- [ ] Save and reload trajectory NPZ.
- [ ] The reloaded path matches the original.
- [ ] The slider moves target and chaser through synchronized states.

## Thread shutdown

- [ ] Start a longer propagation and click Cancel.
- [ ] Start another run and close the window.
- [ ] No `QThread: Destroyed while thread ... is still running` warning appears.

## Headless demo

Run `run_headless_demo.bat`.

- [ ] The CLI creates `results\milestone1_demo_result.npz`.
- [ ] Final separation is printed near zero.
- [ ] The GUI loads the result successfully.
