"""Fast two-body universal-variable propagation."""
from __future__ import annotations

import math

import numpy as np
from scipy.optimize import root_scalar

from orbit_interceptor.constants import MU_EARTH


def stumpff_c(z: float) -> float:
    if z > 1e-8:
        s = math.sqrt(z)
        return (1.0 - math.cos(s)) / z
    if z < -1e-8:
        s = math.sqrt(-z)
        return (math.cosh(s) - 1.0) / (-z)
    return 0.5 - z / 24.0 + z * z / 720.0 - z**3 / 40320.0


def stumpff_s(z: float) -> float:
    if z > 1e-8:
        s = math.sqrt(z)
        return (s - math.sin(s)) / (s**3)
    if z < -1e-8:
        s = math.sqrt(-z)
        return (math.sinh(s) - s) / (s**3)
    return 1.0 / 6.0 - z / 120.0 + z * z / 5040.0 - z**3 / 362880.0


def propagate_universal(state0: np.ndarray, dt_s: float, mu: float = MU_EARTH) -> np.ndarray:
    """Propagate a Cartesian state under two-body gravity without orbit simplification."""
    state0 = np.asarray(state0, dtype=float)
    r0 = state0[:3]
    v0 = state0[3:6]
    r0n = np.linalg.norm(r0)
    vr0 = np.dot(r0, v0) / r0n
    alpha = 2.0 / r0n - np.dot(v0, v0) / mu
    sqrt_mu = math.sqrt(mu)

    if abs(dt_s) < 1e-14:
        return state0.copy()

    if abs(alpha) > 1e-10:
        chi0 = sqrt_mu * abs(alpha) * dt_s
    else:
        chi0 = sqrt_mu * dt_s / r0n

    def tof_residual(chi: float) -> float:
        z = alpha * chi * chi
        c = stumpff_c(z)
        s = stumpff_s(z)
        return (
            r0n * vr0 / sqrt_mu * chi * chi * c
            + (1.0 - alpha * r0n) * chi**3 * s
            + r0n * chi
            - sqrt_mu * dt_s
        )

    # Newton first, then a broad bracketing fallback.
    chi = chi0
    converged = False
    for _ in range(60):
        z = alpha * chi * chi
        c = stumpff_c(z)
        s = stumpff_s(z)
        f = tof_residual(chi)
        fp = (
            r0n * vr0 / sqrt_mu * chi * (1.0 - z * s)
            + (1.0 - alpha * r0n) * chi * chi * c
            + r0n
        )
        if fp == 0:
            break
        step = f / fp
        chi -= step
        if abs(step) < 1e-10:
            converged = True
            break
    if not converged and abs(tof_residual(chi)) > 1e-5:
        span = max(1.0, abs(chi0))
        left, right = chi0 - span, chi0 + span
        fl, fr = tof_residual(left), tof_residual(right)
        for _ in range(80):
            if fl * fr <= 0:
                break
            span *= 2.0
            left, right = chi0 - span, chi0 + span
            fl, fr = tof_residual(left), tof_residual(right)
        sol = root_scalar(tof_residual, bracket=(left, right), method="brentq")
        chi = sol.root

    z = alpha * chi * chi
    c = stumpff_c(z)
    s = stumpff_s(z)
    f = 1.0 - chi * chi / r0n * c
    g = dt_s - chi**3 / sqrt_mu * s
    r = f * r0 + g * v0
    rn = np.linalg.norm(r)
    fdot = sqrt_mu / (rn * r0n) * (alpha * chi**3 * s - chi)
    gdot = 1.0 - chi * chi / rn * c
    v = fdot * r0 + gdot * v0
    return np.concatenate((r, v))


def sample_kepler_arc(state0: np.ndarray, duration_s: float, samples: int = 300) -> tuple[np.ndarray, np.ndarray]:
    times = np.linspace(0.0, duration_s, samples)
    states = np.vstack([propagate_universal(state0, float(t)) for t in times])
    return times, states
