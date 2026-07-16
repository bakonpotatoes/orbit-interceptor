"""Cancellable Cartesian propagation and zero-revolution rendezvous targeting."""
from __future__ import annotations

import math
from collections.abc import Callable, Iterable

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from orbit_interceptor.constants import G0, J2_EARTH, MU_EARTH, OMEGA_EARTH, R_EARTH
from orbit_interceptor.core import Burn, CancellationToken, MissionDefinition, Spacecraft, TrajectorySolution
from orbit_interceptor.core.models import ForceModel
from orbit_interceptor.physics.coordinates import keplerian_to_cartesian, rtn_vector_to_eci
from orbit_interceptor.physics.kepler import sample_kepler_arc
from orbit_interceptor.physics.lambert import LambertError, solve_lambert

from .base import ProgressCallback, PropagationBackend


class PropagationError(RuntimeError):
    """Raised when numerical integration or maneuver planning fails."""


def gravity_acceleration(position_m: np.ndarray, model: ForceModel) -> np.ndarray:
    radius = float(np.linalg.norm(position_m))
    if radius <= 0:
        raise PropagationError("Cannot evaluate gravity at Earth's center.")
    acceleration = -MU_EARTH * position_m / radius**3 if model.central_gravity else np.zeros(3)
    if model.j2:
        x, y, z = position_m
        z2_r2 = (z / radius) ** 2
        factor = 1.5 * J2_EARTH * MU_EARTH * R_EARTH**2 / radius**5
        acceleration += factor * np.array(
            [
                x * (5.0 * z2_r2 - 1.0),
                y * (5.0 * z2_r2 - 1.0),
                z * (5.0 * z2_r2 - 3.0),
            ]
        )
    return acceleration


def atmospheric_density(altitude_m: float, model: ForceModel) -> float:
    exponent = -(altitude_m - model.reference_altitude_m) / model.scale_height_m
    return model.rho0_kg_m3 * math.exp(float(np.clip(exponent, -80.0, 80.0)))


def drag_acceleration(
    position_m: np.ndarray,
    velocity_m_s: np.ndarray,
    mass_kg: float,
    spacecraft: Spacecraft,
    model: ForceModel,
) -> np.ndarray:
    if not model.atmospheric_drag or spacecraft.area_m2 <= 0 or spacecraft.drag_coefficient <= 0:
        return np.zeros(3)
    altitude_m = float(np.linalg.norm(position_m) - R_EARTH)
    density = atmospheric_density(altitude_m, model)
    atmosphere_velocity = (
        np.cross(np.array([0.0, 0.0, OMEGA_EARTH]), position_m)
        if model.rotating_atmosphere
        else np.zeros(3)
    )
    relative_velocity = velocity_m_s - atmosphere_velocity
    speed = float(np.linalg.norm(relative_velocity))
    if speed <= 0:
        return np.zeros(3)
    return (
        -0.5
        * density
        * spacecraft.drag_coefficient
        * spacecraft.area_m2
        / mass_kg
        * speed
        * relative_velocity
    )


def _right_hand_side(spacecraft: Spacecraft, force_model: ForceModel) -> Callable[[float, np.ndarray], np.ndarray]:
    def rhs(_time_s: float, state: np.ndarray) -> np.ndarray:
        position = state[:3]
        velocity = state[3:6]
        mass = max(float(state[6]), spacecraft.dry_mass_kg)
        acceleration = gravity_acceleration(position, force_model)
        acceleration += drag_acceleration(position, velocity, mass, spacecraft, force_model)
        return np.concatenate((velocity, acceleration, [0.0]))

    return rhs


def _integrate_requested_times(
    initial_state: np.ndarray,
    start_time_s: float,
    requested_times_s: np.ndarray,
    spacecraft: Spacecraft,
    force_model: ForceModel,
    cancellation: CancellationToken,
    progress: Callable[[float], None],
    *,
    maximum_chunk_s: float = 1200.0,
    maximum_points_per_chunk: int = 128,
    rtol: float = 2e-10,
    atol: float = 1e-9,
) -> tuple[np.ndarray, np.ndarray]:
    """Integrate to requested absolute epochs while checking cancellation between chunks."""
    if requested_times_s.size == 0:
        return np.empty((0, 7)), initial_state.copy()

    output = np.empty((requested_times_s.size, 7), dtype=float)
    output_index = 0
    current_time = float(start_time_s)
    current_state = np.asarray(initial_state, dtype=float).copy()
    final_time = float(requested_times_s[-1])
    rhs = _right_hand_side(spacecraft, force_model)

    while output_index < requested_times_s.size:
        cancellation.raise_if_cancelled()
        chunk_end = min(current_time + maximum_chunk_s, final_time)
        count_end = min(output_index + maximum_points_per_chunk, requested_times_s.size)
        if count_end > output_index:
            chunk_end = min(chunk_end, float(requested_times_s[count_end - 1]))
        if chunk_end <= current_time + 1e-12:
            chunk_end = float(requested_times_s[output_index])

        last_requested = int(np.searchsorted(requested_times_s, chunk_end + 1e-10, side="right"))
        chunk_requested = requested_times_s[output_index:last_requested]
        if chunk_requested.size == 0:
            solver_times = np.asarray([chunk_end], dtype=float)
        else:
            solver_times = chunk_requested
            if not np.isclose(chunk_requested[-1], chunk_end, rtol=0.0, atol=1e-9):
                solver_times = np.append(chunk_requested, chunk_end)

        solution = solve_ivp(
            rhs,
            (current_time, chunk_end),
            current_state,
            t_eval=solver_times,
            method="DOP853",
            rtol=rtol,
            atol=atol,
        )
        if not solution.success:
            raise PropagationError(f"Propagation failed: {solution.message}")
        states = solution.y.T
        if chunk_requested.size:
            output[output_index:last_requested] = states[: chunk_requested.size]
        current_state = states[-1].copy()
        current_time = chunk_end
        output_index = last_requested
        progress(1.0 if final_time <= start_time_s else (current_time - start_time_s) / (final_time - start_time_s))

        altitude_m = np.linalg.norm(current_state[:3]) - R_EARTH
        if altitude_m < 0:
            raise PropagationError("The propagated trajectory intersected Earth.")

    return output, current_state


def _apply_impulsive_burn(
    state: np.ndarray,
    burn: Burn,
    spacecraft: Spacecraft,
) -> tuple[np.ndarray, float, float | None]:
    """Apply an ideal impulse and debit propellant with the rocket equation."""
    delta_v = burn.vector_m_s if burn.frame == "ECI" else rtn_vector_to_eci(burn.vector_m_s, state[:6])
    delta_v = np.asarray(delta_v, dtype=float)
    magnitude = float(np.linalg.norm(delta_v))
    propellant_used = 0.0
    estimated_duration_s: float | None = 0.0
    if magnitude > 0:
        initial_mass = float(state[6])
        propellant_used = initial_mass * (1.0 - math.exp(-magnitude / (spacecraft.engine.specific_impulse_s * G0)))
        available = max(0.0, initial_mass - spacecraft.dry_mass_kg)
        if propellant_used > available + 1e-9:
            raise PropagationError(
                f"Maneuver '{burn.label}' requires {propellant_used:.3f} kg of propellant, "
                f"but only {available:.3f} kg remains."
            )
        state[6] = initial_mass - propellant_used
        if spacecraft.engine.thrust_n > 0:
            mass_flow_kg_s = spacecraft.engine.thrust_n / (spacecraft.engine.specific_impulse_s * G0)
            estimated_duration_s = propellant_used / mass_flow_kg_s
        else:
            estimated_duration_s = None
    state[3:6] += delta_v
    return delta_v, propellant_used, estimated_duration_s


def propagate_spacecraft(
    initial_state_eci: np.ndarray,
    spacecraft: Spacecraft,
    times_s: np.ndarray,
    force_model: ForceModel,
    *,
    burns: Iterable[Burn] = (),
    cancellation: CancellationToken | None = None,
    progress: Callable[[float], None] | None = None,
) -> tuple[np.ndarray, np.ndarray, list[dict[str, object]]]:
    """Propagate one spacecraft and apply ideal impulsive burns at exact epochs."""
    cancellation = cancellation or CancellationToken()
    progress = progress or (lambda _fraction: None)
    times = np.asarray(times_s, dtype=float)
    if times.ndim != 1 or times.size < 2 or not np.all(np.diff(times) > 0):
        raise ValueError("times_s must be a strictly increasing one-dimensional array.")
    if not np.isclose(times[0], 0.0):
        raise ValueError("Native propagation expects time to begin at zero.")

    ordered_burns = sorted([burn for burn in burns if burn.enabled], key=lambda item: item.epoch_s)
    for burn in ordered_burns:
        burn.validate(float(times[-1]))

    state = np.concatenate((np.asarray(initial_state_eci, dtype=float)[:6], [spacecraft.initial_mass_kg]))
    history = np.empty((times.size, 7), dtype=float)
    applied_delta_v: list[np.ndarray] = []
    burn_performance: list[dict[str, object]] = []
    burn_index = 0

    while burn_index < len(ordered_burns) and np.isclose(ordered_burns[burn_index].epoch_s, 0.0):
        burn = ordered_burns[burn_index]
        delta_v, propellant_used, duration = _apply_impulsive_burn(state, burn, spacecraft)
        applied_delta_v.append(delta_v)
        burn_performance.append(
            {
                "label": burn.label,
                "epoch_s": float(burn.epoch_s),
                "frame": burn.frame,
                "input_vector_m_s": burn.vector_m_s.tolist(),
                "applied_delta_v_eci_m_s": delta_v.tolist(),
                "delta_v_m_s": float(np.linalg.norm(delta_v)),
                "propellant_used_kg": propellant_used,
                "estimated_full_thrust_duration_s": duration,
            }
        )
        burn_index += 1
    history[0] = state

    current_time = 0.0
    event_times = sorted({burn.epoch_s for burn in ordered_burns if burn.epoch_s > 0.0} | {float(times[-1])})

    for event_time in event_times:
        cancellation.raise_if_cancelled()
        requested_mask = (times > current_time + 1e-12) & (times <= event_time + 1e-12)
        requested_indices = np.flatnonzero(requested_mask)
        requested_times = times[requested_indices]
        needs_event_state = requested_times.size == 0 or not np.isclose(requested_times[-1], event_time, atol=1e-9)
        integration_times = np.append(requested_times, event_time) if needs_event_state else requested_times

        if integration_times.size:
            segment_start = current_time
            segment_states, state = _integrate_requested_times(
                state,
                segment_start,
                integration_times,
                spacecraft,
                force_model,
                cancellation,
                lambda fraction, event_time=event_time, segment_start=segment_start: progress(
                    min(1.0, (segment_start + fraction * (event_time - segment_start)) / times[-1])
                ),
            )
            if requested_indices.size:
                history[requested_indices] = segment_states[: requested_indices.size]

        while burn_index < len(ordered_burns) and np.isclose(ordered_burns[burn_index].epoch_s, event_time):
            burn = ordered_burns[burn_index]
            delta_v, propellant_used, duration = _apply_impulsive_burn(state, burn, spacecraft)
            applied_delta_v.append(delta_v)
            burn_performance.append(
                {
                    "label": burn.label,
                    "epoch_s": float(burn.epoch_s),
                    "frame": burn.frame,
                    "input_vector_m_s": burn.vector_m_s.tolist(),
                    "applied_delta_v_eci_m_s": delta_v.tolist(),
                    "delta_v_m_s": float(np.linalg.norm(delta_v)),
                    "propellant_used_kg": propellant_used,
                    "estimated_full_thrust_duration_s": duration,
                }
            )
            burn_index += 1
        exact_index = np.flatnonzero(np.isclose(times, event_time, rtol=0.0, atol=1e-9))
        if exact_index.size:
            history[exact_index[-1]] = state

        current_time = event_time
        if current_time >= times[-1] - 1e-12:
            break

    progress(1.0)
    delta_v_array = np.vstack(applied_delta_v) if applied_delta_v else np.empty((0, 3), dtype=float)
    return history, delta_v_array, burn_performance


def _terminal_state(
    initial_state_eci: np.ndarray,
    spacecraft: Spacecraft,
    duration_s: float,
    force_model: ForceModel,
    cancellation: CancellationToken,
) -> np.ndarray:
    """Propagate one six- or seven-component state for targeting calculations."""
    cancellation.raise_if_cancelled()
    initial = np.asarray(initial_state_eci, dtype=float)
    if initial.shape == (6,):
        state = np.concatenate((initial, [spacecraft.initial_mass_kg]))
    elif initial.shape == (7,):
        state = initial.copy()
    else:
        raise ValueError("Targeting states must have six or seven components.")
    if duration_s <= 0.0:
        return state
    solution = solve_ivp(
        _right_hand_side(spacecraft, force_model),
        (0.0, duration_s),
        state,
        method="DOP853",
        rtol=2e-10,
        atol=1e-9,
    )
    cancellation.raise_if_cancelled()
    if not solution.success:
        raise PropagationError(f"Intercept targeting propagation failed: {solution.message}")
    return solution.y[:, -1]


def _resolve_intercept_directions(mission: MissionDefinition, departure_state: np.ndarray) -> list[bool]:
    requested = mission.simulation.intercept_direction
    if requested == "PROGRADE":
        return [True]
    if requested == "RETROGRADE":
        return [False]
    angular_momentum_z = float(np.cross(departure_state[:3], departure_state[3:6])[2])
    return [angular_momentum_z >= 0.0]


def _resolve_intercept_branches(mission: MissionDefinition) -> list[bool]:
    requested = mission.simulation.intercept_branch
    if requested == "SHORT":
        return [False]
    if requested == "LONG":
        return [True]
    return [False, True]


def _plan_zero_revolution_intercept(
    mission: MissionDefinition,
    chaser_initial: np.ndarray,
    target_final: np.ndarray,
    cancellation: CancellationToken,
) -> tuple[list[Burn], dict[str, float | bool | str]]:
    """Target a moving spacecraft with an optional predeparture coast."""
    arrival_time_s = mission.simulation.duration_s
    departure_time_s = mission.simulation.intercept_departure_s
    transfer_time_s = arrival_time_s - departure_time_s
    chaser = mission.scenario.chaser
    model = mission.scenario.force_model
    departure_state = _terminal_state(
        chaser_initial,
        chaser,
        departure_time_s,
        model,
        cancellation,
    )
    directions = _resolve_intercept_directions(mission, departure_state)
    branches = _resolve_intercept_branches(mission)
    candidates: list[tuple[float, list[Burn], dict[str, float | bool | str]]] = []
    errors: list[str] = []

    for prograde in directions:
        for long_way in branches:
            cancellation.raise_if_cancelled()
            direction_name = "prograde" if prograde else "retrograde"
            branch_name = "long-way" if long_way else "short-way"
            try:
                lambert_departure, _ = solve_lambert(
                    departure_state[:3],
                    target_final[:3],
                    transfer_time_s,
                    prograde=prograde,
                    long_way=long_way,
                )
            except LambertError as exc:
                errors.append(f"{direction_name} {branch_name}: {exc}")
                continue

            def state_after_candidate_burn(candidate_velocity: np.ndarray) -> np.ndarray:
                candidate_state = departure_state.copy()
                candidate_state[3:6] = candidate_velocity
                candidate_delta_v = float(np.linalg.norm(candidate_velocity - departure_state[3:6]))
                candidate_state[6] = max(
                    chaser.dry_mass_kg,
                    float(departure_state[6])
                    * math.exp(-candidate_delta_v / (chaser.engine.specific_impulse_s * G0)),
                )
                return candidate_state

            def position_residual(candidate_velocity: np.ndarray) -> np.ndarray:
                candidate_state = state_after_candidate_burn(candidate_velocity)
                terminal = _terminal_state(
                    candidate_state,
                    chaser,
                    transfer_time_s,
                    model,
                    cancellation,
                )
                return (terminal[:3] - target_final[:3]) / 1000.0

            correction = least_squares(
                position_residual,
                lambert_departure,
                x_scale=100.0,
                max_nfev=40,
                xtol=1e-11,
                ftol=1e-11,
                gtol=1e-11,
            )
            corrected_departure = np.asarray(correction.x, dtype=float)
            corrected_state = state_after_candidate_burn(corrected_departure)
            terminal = _terminal_state(
                corrected_state,
                chaser,
                transfer_time_s,
                model,
                cancellation,
            )
            departure_delta_v = corrected_departure - departure_state[3:6]
            arrival_delta_v = (
                target_final[3:6] - terminal[3:6]
                if mission.simulation.match_target_velocity
                else np.zeros(3)
            )
            burns = [
                Burn(
                    departure_time_s,
                    departure_delta_v,
                    "ECI",
                    f"Lambert departure ({direction_name}, {branch_name})",
                )
            ]
            if mission.simulation.match_target_velocity:
                burns.append(Burn(arrival_time_s, arrival_delta_v, "ECI", "Rendezvous velocity match"))

            sample_times = np.unique(
                np.concatenate(
                    (
                        np.linspace(0.0, arrival_time_s, min(300, max(100, mission.simulation.samples // 2))),
                        np.asarray([departure_time_s, arrival_time_s]),
                    )
                )
            )
            try:
                trial_history, _, _ = propagate_spacecraft(
                    chaser_initial,
                    chaser,
                    sample_times,
                    model,
                    burns=[burns[0]],
                    cancellation=cancellation,
                )
            except PropagationError as exc:
                errors.append(f"{direction_name} {branch_name} was infeasible: {exc}")
                continue
            transfer_mask = sample_times >= departure_time_s - 1e-9
            minimum_altitude_m = float(
                np.min(np.linalg.norm(trial_history[transfer_mask, :3], axis=1) - R_EARTH)
            )
            if minimum_altitude_m < mission.simulation.minimum_altitude_m:
                errors.append(
                    f"{direction_name} {branch_name} fell below the configured minimum altitude."
                )
                continue

            position_error_m = float(np.linalg.norm(terminal[:3] - target_final[:3]))
            pre_match_speed_m_s = float(np.linalg.norm(terminal[3:6] - target_final[3:6]))
            total_delta_v = float(np.linalg.norm(departure_delta_v) + np.linalg.norm(arrival_delta_v))
            candidates.append(
                (
                    total_delta_v,
                    burns,
                    {
                        "intercept_planned": True,
                        "intercept_solver": "Lambert seed + J2/drag differential correction",
                        "intercept_branch": branch_name,
                        "intercept_direction": direction_name,
                        "intercept_departure_time_s": departure_time_s,
                        "rendezvous_time_s": arrival_time_s,
                        "intercept_transfer_time_s": transfer_time_s,
                        "intercept_position_error_before_arrival_burn_m": position_error_m,
                        "intercept_relative_speed_before_arrival_burn_m_s": pre_match_speed_m_s,
                        "intercept_minimum_altitude_m": minimum_altitude_m,
                        "intercept_total_delta_v_m_s": total_delta_v,
                        "intercept_match_target_velocity": mission.simulation.match_target_velocity,
                    },
                )
            )

    if not candidates:
        detail = " ".join(errors) if errors else "No candidate branch converged."
        raise PropagationError(
            "Automatic intercept targeting could not find a safe zero-revolution solution. "
            "Try changing the departure time, flight time, branch, direction, initial phasing, or minimum altitude. "
            + detail
        )
    _, burns, metadata = min(candidates, key=lambda item: item[0])
    return burns, metadata


class NativePropagator(PropagationBackend):
    """SciPy DOP853 backend with J2, optional drag, and targeted ideal impulses."""

    name = "native-scipy"

    def simulate(
        self,
        mission: MissionDefinition,
        *,
        cancellation: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> TrajectorySolution:
        mission.validate()
        cancellation = cancellation or CancellationToken()
        progress = progress or (lambda _fraction, _message: None)
        times = np.linspace(0.0, mission.simulation.duration_s, mission.simulation.samples)
        target_initial = keplerian_to_cartesian(mission.scenario.target.orbit)
        chaser_initial = keplerian_to_cartesian(mission.scenario.chaser.orbit)

        progress(0.0, "Propagating target")
        target_history, _, _ = propagate_spacecraft(
            target_initial,
            mission.scenario.target,
            times,
            mission.scenario.force_model,
            cancellation=cancellation,
            progress=lambda fraction: progress(0.35 * fraction, "Propagating target"),
        )
        cancellation.raise_if_cancelled()

        intercept_metadata: dict[str, float | bool | str] = {
            "intercept_planned": False,
            "rendezvous_time_s": mission.simulation.duration_s,
        }
        burns = list(mission.simulation.burns)
        if mission.simulation.auto_intercept:
            progress(0.36, "Targeting zero-revolution rendezvous")
            burns, intercept_metadata = _plan_zero_revolution_intercept(
                mission,
                chaser_initial,
                target_history[-1, :6],
                cancellation,
            )

        active_burns = [burn for burn in burns if burn.enabled]
        progress(0.55, "Propagating chaser flight path")
        chaser_history, applied_delta_v, burn_performance = propagate_spacecraft(
            chaser_initial,
            mission.scenario.chaser,
            times,
            mission.scenario.force_model,
            burns=active_burns,
            cancellation=cancellation,
            progress=lambda fraction: progress(0.55 + 0.4 * fraction, "Propagating chaser flight path"),
        )
        cancellation.raise_if_cancelled()

        progress(0.98, "Building synchronized trajectory result")
        result = TrajectorySolution(
            time_s=times,
            chaser_position_eci_m=chaser_history[:, :3],
            chaser_velocity_eci_m_s=chaser_history[:, 3:6],
            chaser_mass_kg=chaser_history[:, 6],
            target_position_eci_m=target_history[:, :3],
            target_velocity_eci_m_s=target_history[:, 3:6],
            maneuver_times_s=np.asarray([burn.epoch_s for burn in active_burns], dtype=float),
            maneuver_delta_v_eci_m_s=applied_delta_v,
            status="complete",
            metadata={
                "backend": self.name,
                "mission_name": mission.name,
                "epoch_iso": mission.scenario.epoch_iso,
                "force_model": {
                    "central_gravity": mission.scenario.force_model.central_gravity,
                    "j2": mission.scenario.force_model.j2,
                    "atmospheric_drag": mission.scenario.force_model.atmospheric_drag,
                },
                "burn_labels": [burn.label for burn in active_burns],
                "maneuvers": [burn.to_dict() for burn in active_burns],
                "burn_performance": burn_performance,
                "propellant_used_kg": float(mission.scenario.chaser.initial_mass_kg - chaser_history[-1, 6]),
                "propellant_remaining_kg": float(chaser_history[-1, 6] - mission.scenario.chaser.dry_mass_kg),
                "maneuver_model": "ideal impulsive; thrust only estimates finite burn duration",
                **intercept_metadata,
            },
        )
        progress(1.0, "Complete")
        return result


def sample_reference_path(spacecraft: Spacecraft, fallback_duration_s: float, samples: int = 600) -> np.ndarray:
    """Sample one osculating reference conic for display, without altering the input orbit."""
    initial_state = keplerian_to_cartesian(spacecraft.orbit)
    if spacecraft.orbit.eccentricity < 1.0:
        period_s = 2.0 * math.pi * math.sqrt(spacecraft.orbit.semi_major_axis_m**3 / MU_EARTH)
        duration_s = period_s
    else:
        duration_s = fallback_duration_s
    _, states = sample_kepler_arc(initial_state, duration_s, samples=samples)
    return states[:, :3]
