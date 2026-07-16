"""Robust zero-revolution Lambert targeting for Milestone 1 rendezvous demos."""
from __future__ import annotations

import math

import numpy as np
from scipy.optimize import root_scalar

from orbit_interceptor.constants import MU_EARTH

from .kepler import stumpff_c, stumpff_s


class LambertError(RuntimeError):
    """Raised when a zero-revolution Lambert branch cannot be found."""


def solve_lambert(
    departure_position_m: np.ndarray,
    arrival_position_m: np.ndarray,
    time_of_flight_s: float,
    *,
    mu: float = MU_EARTH,
    prograde: bool = True,
    long_way: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Return departure and arrival velocities for a zero-revolution transfer."""
    r1 = np.asarray(departure_position_m, dtype=float)
    r2 = np.asarray(arrival_position_m, dtype=float)
    if r1.shape != (3,) or r2.shape != (3,):
        raise ValueError("Lambert endpoint positions must each have three components.")
    if time_of_flight_s <= 0 or not np.isfinite(time_of_flight_s):
        raise ValueError("Lambert time of flight must be finite and positive.")

    r1_norm = float(np.linalg.norm(r1))
    r2_norm = float(np.linalg.norm(r2))
    if r1_norm <= 0 or r2_norm <= 0:
        raise ValueError("Lambert endpoints cannot be at the central-body origin.")

    cosine = float(np.clip(np.dot(r1, r2) / (r1_norm * r2_norm), -1.0, 1.0))
    base_angle = math.acos(cosine)
    cross_z = float(np.cross(r1, r2)[2])
    if prograde:
        transfer_angle = base_angle if cross_z >= 0 else 2.0 * math.pi - base_angle
    else:
        transfer_angle = 2.0 * math.pi - base_angle if cross_z >= 0 else base_angle
    if long_way:
        transfer_angle = 2.0 * math.pi - transfer_angle

    denominator = 1.0 - math.cos(transfer_angle)
    if abs(denominator) < 1e-14:
        raise LambertError("The Lambert geometry is nearly collinear and singular.")
    parameter_a = math.sin(transfer_angle) * math.sqrt(r1_norm * r2_norm / denominator)
    if abs(parameter_a) < 1e-12:
        raise LambertError("The Lambert geometry produced an unstable A parameter.")

    sqrt_mu = math.sqrt(mu)

    def y_of_z(z: float) -> float:
        c = stumpff_c(z)
        if c <= 0:
            return float("nan")
        return r1_norm + r2_norm + parameter_a * (z * stumpff_s(z) - 1.0) / math.sqrt(c)

    def residual(z: float) -> float:
        c = stumpff_c(z)
        s = stumpff_s(z)
        y = y_of_z(z)
        if c <= 0 or not math.isfinite(y) or y < 0:
            return float("nan")
        x = math.sqrt(y / c)
        return (x**3 * s + parameter_a * math.sqrt(y)) / sqrt_mu - time_of_flight_s

    grid = np.concatenate(
        (
            np.linspace(-4.0 * math.pi**2 + 1e-6, -1e-3, 400),
            np.linspace(-1e-3, 4.0 * math.pi**2 - 1e-6, 1200),
        )
    )
    previous_z: float | None = None
    previous_value: float | None = None
    bracket: tuple[float, float] | None = None
    for z in grid:
        value = residual(float(z))
        if not math.isfinite(value):
            continue
        if previous_value is not None and value * previous_value <= 0:
            bracket = (float(previous_z), float(z))
            break
        previous_z = float(z)
        previous_value = value

    if bracket is None:
        raise LambertError("No zero-revolution Lambert solution exists for this geometry and flight time.")

    solution = root_scalar(residual, bracket=bracket, method="brentq", xtol=1e-11, rtol=1e-11)
    z = float(solution.root)
    y = y_of_z(z)
    f = 1.0 - y / r1_norm
    g = parameter_a * math.sqrt(y / mu)
    g_dot = 1.0 - y / r2_norm
    if abs(g) < 1e-12:
        raise LambertError("The Lambert solution produced a singular Lagrange g coefficient.")
    departure_velocity = (r2 - f * r1) / g
    arrival_velocity = (g_dot * r2 - r1) / g
    return departure_velocity, arrival_velocity
