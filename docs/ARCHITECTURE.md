# Architecture

## End-to-end pipeline

```text
Mission JSON or GUI controls
        ↓
MissionDefinition
        ↓
SimulationService
        ↓
NativePropagator
        ├── target propagation
        ├── optional chaser predeparture coast
        ├── configurable zero-revolution Lambert targeting
        ├── J2/drag differential correction
        ├── ideal impulse and rocket-equation accounting
        └── synchronized chaser propagation
        ↓
TrajectorySolution
        ├── headless NPZ output
        ├── automatic maneuver table
        ├── editable manual maneuver plan
        ├── PyVista rendering
        └── trajectory comparison
```

The simulation engine has no desktop dependency. The GUI renders engine output and does not recalculate the flight path.

## Mission input contract

`SimulationConfig` contains:

- total duration and rendezvous epoch;
- synchronized output sample count;
- ordered manual impulses;
- automatic/manual mode;
- final velocity-match option;
- minimum transfer altitude;
- automatic departure time;
- Lambert branch selection;
- transfer-direction selection.

Classical orbital elements are converted to ECI Cartesian states without circularizing or forcing coplanarity.

## Automatic rendezvous planning

For a selected final rendezvous epoch:

1. Propagate the target from the mission epoch to the final epoch.
2. Coast the chaser to `intercept_departure_s` under the selected force model.
3. Solve the selected zero-revolution Lambert branch from the chaser departure position to the target arrival position.
4. Use the Lambert departure velocity as the seed for a three-variable differential correction.
5. Repropagate under J2 and optional drag until terminal position error is minimized.
6. Screen the transfer segment against the minimum-altitude constraint.
7. Optionally add an arrival impulse to match the target velocity.
8. Propagate the complete target and chaser histories on one synchronized time grid.

### Branch and direction controls

`intercept_branch`:

- `AUTO`: evaluate short-way and long-way candidates and select the feasible lower-Δv solution;
- `SHORT`: evaluate only the short-way branch;
- `LONG`: evaluate only the long-way branch.

`intercept_direction`:

- `AUTO`: infer prograde/retrograde from the chaser departure angular momentum;
- `PROGRADE`: force prograde Lambert geometry;
- `RETROGRADE`: force retrograde Lambert geometry.

The current solver remains zero-revolution. Multi-revolution Lambert search is a later extension.

## Maneuver-editor data flow

Automatic results store the exact active maneuvers in `TrajectorySolution.metadata["maneuvers"]`.

The GUI:

1. renders those maneuvers in a read-only automatic table;
2. converts them back into `Burn` objects when copied;
3. populates editable manual controls;
4. serializes enabled rows back into `SimulationConfig.burns`;
5. runs the same propagation engine with `auto_intercept=False`.

Copying an automatic solution and immediately replaying it manually should reproduce the same trajectory to numerical tolerance.

## Propulsion accounting

The propagated state is:

```text
[x, y, z, vx, vy, vz, mass]
```

Each ideal impulse debits propellant using:

```text
m_prop = m_before × (1 - exp(-Δv / (Isp × g0)))
```

The full-thrust duration estimate uses:

```text
mass flow = thrust / (Isp × g0)
burn time = propellant used / mass flow
```

This is still an impulsive model. Finite-thrust integration remains separate so the application does not imply that a low-thrust electric engine can instantaneously deliver a large Δv.

## Trajectory comparison

`compare_trajectories` is a backend-neutral service. It compares:

- duration;
- total Δv;
- propellant used;
- rendezvous separation;
- rendezvous relative speed;
- final separation;
- final relative speed.

The GUI retains one `baseline_solution` independently of the current solution. The baseline path is rendered in green; the current path remains magenta. The table reports current minus baseline.

## Output contract

Every future backend returns synchronized ECI arrays through `TrajectorySolution`. Important metadata includes:

- intercept-planning status;
- branch and direction;
- departure, transfer, and rendezvous times;
- differential-correction residual;
- pre-arrival relative speed;
- minimum transfer altitude;
- total ideal Δv;
- exact maneuver definitions;
- per-burn propellant use;
- per-burn estimated full-thrust duration;
- remaining propellant.

## Reference orbit versus flight path

The reference orbit is the unforced osculating conic implied by the initial state. The flight path is the complete engine-returned position history after maneuvers and perturbations.

## Cancellation and Qt lifecycle

The worker thread is named `NativeTrajectoryPropagationThread`. Numerical propagation checks a backend-neutral cancellation token between bounded integration chunks. Window close requests cancellation and waits for the worker before destroying the QThread or PyVista interactor.

## Next milestone boundaries

- broader transfer-time and departure-time search;
- multiple candidate Lambert solutions in one run;
- finite-duration thrust integration;
- low-thrust direct shooting;
- TudatPy independent validation;
- CasADi/IPOPT direct collocation;
- Basilisk 6-DOF sensors, actuators, navigation, and closed-loop guidance.
