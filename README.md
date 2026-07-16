# Orbit Interceptor

**Milestone 1.1: headless propagation engine, automatically targeted rendezvous demo, and flight-path visualizer**

Orbit Interceptor is an educational orbital-rendezvous application built around a reusable simulation engine and a separate PySide6/PyVista GUI.

The GUI displays four distinct paths:

- **Target reference orbit:** the target's initial osculating conic.
- **Chaser reference orbit:** the chaser's initial osculating conic.
- **Target traveled path:** the target's propagated path during the mission.
- **Chaser flight path:** every propagated chaser position returned by the engine.

The default demonstration now performs a real rendezvous. It uses non-circular, inclined orbits, generates a zero-revolution Lambert transfer, differentially corrects the departure velocity under the selected J2/drag model, and applies an arrival velocity-match impulse.

## What changed in 0.3.1

- The default mission intercepts the target instead of merely applying an arbitrary 35 m/s burn.
- Typical default result: final separation below 1 mm and final relative speed below 0.001 mm/s.
- Automatic-intercept controls were added to the Scenario tab.
- Impulsive maneuvers now debit propellant using the rocket equation.
- Specific impulse and spacecraft mass affect reported propellant use.
- Thrust affects the reported ideal full-thrust burn-duration estimate.
- The GUI marks a successful rendezvous with a translucent green marker.
- NumPy is constrained below 2.5 to avoid the current VTK `numpy_support` deprecation warning.
- Linux CI installs `libEGL.so.1` and related Qt/OpenGL runtime libraries before the UI-contract test.

## Important propulsion-model boundary

Milestone 1 uses **ideal impulsive maneuvers**. The burn is applied instantaneously to generate and verify the rendezvous trajectory.

Therefore:

- mass and specific impulse change propellant consumption;
- thrust changes the estimated duration needed to realize the impulse at full thrust;
- thrust does not yet change the idealized trajectory arc itself.

A finite-thrust milestone will integrate thrust acceleration and mass flow continuously. That is the stage where low electric thrust, wet mass, throttle, and pointing history will directly alter the path and interception accuracy.

## Capabilities

- Arbitrary elliptic and hyperbolic classical orbital elements
- No automatic circularization or coplanarization
- ECI Cartesian propagation using SciPy DOP853
- Earth central gravity
- Earth J2 perturbation
- Optional exponential atmospheric drag and rotating atmosphere
- Manual ideal impulses in ECI or RTN
- Automatic zero-revolution rendezvous targeting
- Lambert initial guess plus numerical differential correction
- Optional final velocity matching
- Minimum-transfer-altitude constraint
- Rocket-equation propellant accounting
- Full-thrust burn-duration estimates
- Synchronized target and chaser histories
- Portable compressed trajectory results (`.npz`)
- Headless CLI simulation
- PySide6/PyVista visualization
- Maximized startup and scrollable Scenario tab
- Reliable spin-box arrow hit regions
- Named worker thread, cooperative cancellation, and safe shutdown
- Python 3.11 and 3.12 support

## Windows installation

Run:

```text
setup_windows.bat
```

The installer creates a repository-local `.venv`, installs the full Milestone 1 dependency set, and runs the automated core and GUI-contract tests. It does not change the system-wide Python selection.

Start the GUI with:

```text
run_app.bat
```

Run the demonstration headlessly with:

```text
run_headless_demo.bat
```

## Manual installation

```bash
python -m venv .venv
```

Windows:

```bash
.venv\Scripts\activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e ".[full]"
pytest
orbit-interceptor
```

Linux/macOS:

```bash
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e ".[full]"
pytest
orbit-interceptor
```

On Linux CI or a minimal desktop installation, Qt may also require system EGL/OpenGL libraries. The included GitHub Actions workflow installs:

```text
libegl1 libgl1 libxkbcommon-x11-0
```

## Automatic intercept configuration

The `simulation` section supports:

```json
{
  "duration_s": 2700.0,
  "samples": 450,
  "burns": [],
  "auto_intercept": true,
  "match_target_velocity": true,
  "minimum_altitude_m": 120000.0
}
```

When `auto_intercept` is enabled, manual table burns are ignored for that run and the engine generates:

1. an automatically targeted departure impulse at the mission epoch;
2. an optional arrival impulse at the final epoch to match the target velocity.

The current planner solves a zero-revolution branch. If no safe branch exists for the selected geometry and flight time, it reports a clear targeting error instead of displaying a false interception.

## Headless simulation

```bash
orbit-interceptor-simulate examples/milestone1_demo.json \
  --output results/milestone1_demo_result.npz
```

Python usage:

```python
from orbit_interceptor.core import MissionDefinition
from orbit_interceptor.services import SimulationService

mission = MissionDefinition.load("examples/milestone1_demo.json")
result = SimulationService().simulate(mission)

print(result.final_separation_m)
print(result.final_relative_speed_m_s)
print(result.metadata["propellant_used_kg"])
```

## Repository layout

```text
src/orbit_interceptor/
├── core/              # Backend-neutral mission and trajectory contracts
├── physics/           # Frames, Kepler propagation, and Lambert targeting
├── propagation/       # Native propagation and intercept correction
├── services/          # Headless application service used by GUI and CLI
├── gui/               # PySide6/PyVista presentation and Qt workers
├── cli/               # Headless entry point
└── backends/          # Reserved for TudatPy and Basilisk adapters
```

The `core`, `physics`, `propagation`, and `services` packages do not import Qt or PyVista.

## GitHub upload

```bash
git init
git add .
git commit -m "Implement Orbit Interceptor Milestone 1.1"
git branch -M main
git remote add origin YOUR_REPOSITORY_URL
git push -u origin main
```

See `docs/ARCHITECTURE.md`, `docs/TEST_RESULTS.md`, and `docs/TESTING_CHECKLIST.md` for design boundaries and verification steps.
