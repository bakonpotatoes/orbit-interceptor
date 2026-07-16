# Changelog

## 0.3.1 — Milestone 1.1 interception correction

### Fixed

- Replaced the non-intercepting demonstration burn with a genuine automatically targeted rendezvous.
- Added zero-revolution Lambert targeting followed by J2/drag differential correction.
- Added an optional final velocity-match impulse, producing near-zero final relative velocity.
- Added minimum-transfer-altitude screening for automatic solutions.
- Added rocket-equation propellant depletion for every ideal impulsive maneuver.
- Added per-burn propellant and full-thrust duration estimates.
- Added a visible rendezvous marker when final separation is below 1 km.
- Constrained NumPy to `<2.5` and filtered the known VTK NumPy-shape deprecation warning.
- Added Linux CI installation of `libegl1`, `libgl1`, and `libxkbcommon-x11-0`.
- Made `pyvistaqt` import lazy so injected-renderer tests do not import it unnecessarily.
- Updated optional import handling for pytest 9.

### Clarified

- Milestone 1 is an ideal impulsive model. Thrust affects the reported burn-duration estimate, while mass and Isp affect propellant use. Continuous thrust will be implemented in a later milestone.

## 0.3.0 — Milestone 1

### Added

- Backend-neutral `MissionDefinition` and `TrajectorySolution` contracts
- Native SciPy DOP853 Cartesian propagation
- Earth central gravity, J2, and optional exponential drag
- Exact-epoch manual impulses in ECI and RTN
- Synchronized target and chaser histories
- NPZ save/load and headless CLI
- Separate reference-orbit and propagated-path rendering
- Maximized startup, scrollable Scenario tab, and reliable spin controls
- Named Qt worker thread, cooperative cancellation, and safe close behavior
- GitHub Actions and Windows local-venv installer
