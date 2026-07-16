# Changelog

## 0.4.0 — Milestone 2

### Added

- Explicit Automatic Lambert and Manual maneuver modes.
- Configurable predeparture coast time.
- Automatic, short-way, and long-way Lambert branch selection.
- Automatic, prograde, and retrograde transfer-direction selection.
- Read-only table populated with generated automatic maneuvers.
- Exact maneuver definitions stored in trajectory metadata.
- One-click copy of automatic burns into the manual editor.
- Editable manual controls for enable state, epoch, frame, components, magnitude, and label.
- Add, duplicate, remove, and manual-propagation actions.
- Backend-neutral trajectory-comparison service.
- Green baseline trajectory overlay.
- Baseline/current/delta comparison table.
- Automatic and manual Milestone 2 example missions.
- Rendezvous-time metrics in `TrajectorySolution`.

### Fixed

- Maneuvers no longer remain invisible after automatic targeting.
- Manual controls no longer appear functional while being silently ignored by automatic mode.
- Remove-selected and propagate-manual actions now have explicit, tested behavior.
- Copied automatic burns can be replayed manually to reproduce the solved trajectory.

### Retained boundaries

- Maneuvers remain ideal impulses.
- Lambert targeting remains zero-revolution.
- Continuous electric thrust, multi-revolution optimization, TudatPy validation, and Basilisk 6-DOF are later milestones.

## 0.3.1 — Milestone 1.1 interception correction

- Replaced the non-intercepting demonstration burn with a genuine automatically targeted rendezvous.
- Added zero-revolution Lambert targeting followed by J2/drag differential correction.
- Added rocket-equation propellant accounting and burn-duration estimates.
- Added Linux EGL/OpenGL CI dependencies and NumPy/VTK compatibility handling.

## 0.3.0 — Milestone 1

- Added backend-neutral mission and trajectory contracts.
- Added native propagation, synchronized histories, flight-path rendering, headless CLI, safe Qt shutdown, tests, and GitHub-ready packaging.
