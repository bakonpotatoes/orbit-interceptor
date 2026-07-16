# Architecture

## Vertical slice

```text
Mission JSON or GUI controls
        ↓
MissionDefinition
        ↓
SimulationService
        ↓
NativePropagator
        ├── target propagation
        ├── optional Lambert intercept planning
        ├── force-model differential correction
        ├── ideal impulse + rocket-equation accounting
        └── chaser propagation
        ↓
TrajectorySolution
        ├── headless NPZ output
        └── GUI rendering
```

The simulation engine has no desktop dependency. The GUI renders the returned contract and does not recalculate the flight path.

## Input contract

`SimulationConfig` contains:

- duration / intercept time
- synchronized output sample count
- manual ordered impulses
- automatic-intercept enable flag
- final velocity-match enable flag
- minimum transfer altitude

Classical orbital elements are converted to ECI Cartesian states without circularizing or forcing coplanarity.

## Automatic rendezvous targeting

For the current zero-revolution planner:

1. Propagate the target to the requested final epoch using the selected native force model.
2. Solve Lambert's boundary-value problem from the chaser departure position to the propagated target position.
3. Use the Lambert departure velocity as the initial guess for a three-variable numerical differential correction.
4. Repropagate the chaser with J2 and optional drag until terminal position error is driven toward zero.
5. Screen the candidate trajectory against the configured minimum altitude.
6. Optionally apply an arrival impulse to match the target velocity.
7. Propagate the complete synchronized histories and return them through `TrajectorySolution`.

Both short-way and long-way zero-revolution branches are attempted. The feasible branch with lower total ideal impulse is selected.

## Propulsion accounting

The native state is:

```text
[x, y, z, vx, vy, vz, mass]
```

At each ideal impulse, propellant is debited using:

```text
m_prop = m_before × (1 - exp(-Δv / (Isp × g0)))
```

The reported full-thrust duration estimate uses:

```text
mass flow = thrust / (Isp × g0)
burn time = propellant used / mass flow
```

The trajectory remains impulsive. Finite-thrust integration is intentionally separate so the application does not falsely imply that a 0.35 N electric thruster can deliver an instantaneous rendezvous impulse.

## Output contract

Every future backend returns synchronized ECI arrays through `TrajectorySolution`. The metadata now also records:

- intercept-planning status and branch
- terminal correction residual
- pre-arrival relative speed
- minimum transfer altitude
- total ideal Δv
- per-burn propellant use
- per-burn estimated full-thrust duration
- remaining propellant

## Reference orbit versus flight path

The reference orbit is the unforced osculating conic implied by the initial state. The magenta flight path is the complete engine-returned chaser position history. The default targeted path deviates from the coast path by hundreds of kilometers and ends at the target.

## Cancellation and Qt lifecycle

The worker thread is named `NativeTrajectoryPropagationThread`. Numerical propagation checks a backend-neutral cancellation token between bounded integration chunks. Window close requests cancellation and waits for the worker before destroying the QThread or PyVista interactor.

## Roadmap boundaries

- **Finite thrust:** continuous acceleration, mass flow, throttle, and pointing history
- **TudatPy:** independent high-fidelity validation backend
- **Optimization:** transfer-time search, multi-revolution Lambert branches, direct shooting, and collocation
- **Basilisk:** 6-DOF attitude, sensors, actuators, navigation, and closed-loop guidance
