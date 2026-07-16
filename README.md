# Orbit Interceptor

**Milestone 2: configurable Lambert rendezvous, editable maneuver plans, and trajectory comparison**

Orbit Interceptor is an educational orbital-rendezvous application built around a reusable headless simulation engine and a separate PySide6/PyVista desktop interface.

The program preserves arbitrary non-circular and inclined orbits. It does not silently circularize, coplanarize, or otherwise simplify the entered classical orbital elements.

## Milestone 2 highlights

- Automatic zero-revolution Lambert rendezvous with a configurable predeparture coast
- Automatic lowest-Δv branch selection or explicit short-way/long-way selection
- Automatic orbital-direction selection or explicit prograde/retrograde selection
- J2/optional-drag differential correction after the Lambert seed
- Read-only table containing the exact generated automatic maneuvers
- One-click copy from the automatic solution into an editable manual plan
- Manual maneuver rows with:
  - enabled/disabled state;
  - maneuver epoch;
  - ECI or RTN frame;
  - three editable vector components;
  - live Δv magnitude;
  - editable label;
  - duplicate and remove actions
- Separate buttons for automatic targeting and manual-plan propagation
- Baseline-versus-candidate trajectory comparison
- Green baseline arc overlaid with the current magenta flight path
- Comparison metrics for duration, Δv, propellant, separation, and relative speed

## Visualization

The scene distinguishes:

- **Target reference orbit:** thin amber
- **Chaser reference orbit:** thin cyan
- **Target traveled path:** thick amber
- **Current chaser flight path:** thick magenta
- **Comparison baseline:** green
- **Maneuver locations:** white markers
- **Successful rendezvous:** translucent green marker

The magenta path is built from every chaser position returned by the propagation engine. It is not decorative geometry or a straight line between endpoints.

## Recommended workflow

1. Open the **Maneuvers** tab.
2. Select **Automatic Lambert rendezvous**.
3. Choose a departure coast, branch, and direction.
4. Press **Solve automatic rendezvous**.
5. Inspect the generated departure and arrival burns.
6. Open **Compare** and set the automatic result as the baseline.
7. Press **Copy solution to manual editor**.
8. Modify, disable, duplicate, add, or remove maneuvers.
9. Press **Propagate manual maneuver plan**.
10. Compare the green baseline and magenta candidate arcs and metrics.

## Physics currently implemented

- Arbitrary elliptic and hyperbolic classical orbital elements
- ECI Cartesian propagation using SciPy DOP853
- Earth central gravity
- Earth J2 perturbation
- Optional exponential atmospheric drag and atmospheric co-rotation
- Ideal impulsive maneuvers in ECI or RTN
- Zero-revolution Lambert targeting
- Perturbation-aware numerical differential correction
- Optional arrival velocity match
- Minimum-transfer-altitude screening
- Rocket-equation propellant accounting
- Full-thrust burn-duration estimates
- Synchronized target and chaser histories

## Important propulsion-model boundary

Milestone 2 still uses **ideal instantaneous impulses**.

Therefore:

- spacecraft mass and specific impulse affect propellant use;
- thrust affects the estimated burn duration needed to realize an impulse;
- thrust does not yet alter the idealized trajectory arc.

Continuous electric-thrust acceleration, throttle history, mass flow, pointing constraints, and many-revolution spirals belong to the finite-thrust and advanced-optimization milestones.

## Windows installation

Run:

```text
setup_windows.bat
```

The installer:

- uses Python 3.12 when available, otherwise Python 3.11;
- creates a repository-local `.venv`;
- installs the complete Milestone 2 dependency set;
- runs the core test suite;
- runs the injected-renderer Qt GUI-contract suite;
- leaves your system-wide Python selection unchanged.

Start the desktop application with:

```text
run_app.bat
```

Run the default Lambert scenario headlessly with:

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

A minimal Linux desktop or CI runner may also need:

```text
libegl1 libgl1 libxkbcommon-x11-0
```

## Mission JSON

The automatic-intercept fields are:

```json
{
  "duration_s": 2700.0,
  "samples": 450,
  "burns": [],
  "auto_intercept": true,
  "match_target_velocity": true,
  "minimum_altitude_m": 120000.0,
  "intercept_departure_s": 0.0,
  "intercept_branch": "AUTO",
  "intercept_direction": "AUTO"
}
```

Allowed values:

```text
intercept_branch: AUTO, SHORT, LONG
intercept_direction: AUTO, PROGRADE, RETROGRADE
```

The final simulation epoch is the automatic rendezvous epoch. `intercept_departure_s` adds an unforced coast before the Lambert transfer begins.

## Examples

Automatic Lambert solution:

```bash
orbit-interceptor-simulate examples/milestone2_lambert_demo.json \
  --output results/milestone2_lambert_demo_result.npz
```

Editable manual replay:

```bash
orbit-interceptor-simulate examples/milestone2_manual_plan.json \
  --output results/milestone2_manual_plan_result.npz
```

Python usage:

```python
from orbit_interceptor.core import MissionDefinition
from orbit_interceptor.services import SimulationService, compare_trajectories

service = SimulationService()
automatic_mission = MissionDefinition.load("examples/milestone2_lambert_demo.json")
manual_mission = MissionDefinition.load("examples/milestone2_manual_plan.json")

automatic = service.simulate(automatic_mission)
manual = service.simulate(manual_mission)
comparison = compare_trajectories(automatic, manual)

print(automatic.total_delta_v_m_s)
print(automatic.rendezvous_separation_m)
print(comparison.delta("propellant_used_kg"))
```

## Repository layout

```text
src/orbit_interceptor/
├── core/              # Backend-neutral mission and trajectory contracts
├── physics/           # Frames, Kepler propagation, and Lambert targeting
├── propagation/       # Native propagation and intercept correction
├── services/          # Simulation and trajectory-comparison services
├── gui/               # PySide6/PyVista presentation and Qt workers
├── cli/               # Headless entry point
└── backends/          # Reserved for TudatPy and Basilisk adapters
```

The `core`, `physics`, `propagation`, and `services` packages do not import Qt or PyVista.

## GitHub upload

```bash
git init
git add .
git commit -m "Implement Orbit Interceptor Milestone 2"
git branch -M main
git remote add origin YOUR_REPOSITORY_URL
git push -u origin main
```

See `docs/ARCHITECTURE.md`, `docs/TEST_RESULTS.md`, and `docs/TESTING_CHECKLIST.md` for design details and verification steps.
