"""Coordinate systems and conversions used by the simulator.

The primary propagation frame is Earth-centered inertial (ECI). Classical
orbital elements are converted through the perifocal (PQW) frame. Relative
rendezvous displays use the target-centered radial/transverse/normal (RTN),
also commonly called LVLH for this use case.
"""
from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike

from orbit_interceptor.constants import MU_EARTH, OMEGA_EARTH
from orbit_interceptor.models import OrbitalElements


def _rot1(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)


def _rot3(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=float)


def keplerian_to_cartesian(elements: OrbitalElements, mu: float = MU_EARTH) -> np.ndarray:
    """Convert classical orbital elements to an ECI Cartesian state.

    Supports elliptic and hyperbolic conics. Exactly parabolic cases are
    intentionally rejected by ``OrbitalElements.validate``.
    """
    elements.validate()
    a = elements.semi_major_axis_m
    e = elements.eccentricity
    inc = math.radians(elements.inclination_deg)
    raan = math.radians(elements.raan_deg)
    argp = math.radians(elements.argument_of_periapsis_deg)
    nu = math.radians(elements.true_anomaly_deg)

    p = a * (1.0 - e * e)
    if p <= 0:
        # For a hyperbola both a and (1-e^2) are negative, yielding p > 0.
        raise ValueError("Invalid conic: semi-latus rectum must be positive.")
    radius = p / (1.0 + e * math.cos(nu))
    if radius <= 0:
        raise ValueError("True anomaly lies outside the physical hyperbolic branch.")

    r_pqw = np.array([radius * math.cos(nu), radius * math.sin(nu), 0.0])
    v_pqw = math.sqrt(mu / p) * np.array([-math.sin(nu), e + math.cos(nu), 0.0])

    q_pqw_to_eci = _rot3(raan) @ _rot1(inc) @ _rot3(argp)
    return np.concatenate((q_pqw_to_eci @ r_pqw, q_pqw_to_eci @ v_pqw))


def cartesian_to_keplerian(state: ArrayLike, mu: float = MU_EARTH) -> OrbitalElements:
    """Convert an ECI Cartesian state to classical orbital elements.

    For circular/equatorial singularities, undefined angles are set to zero
    and the remaining meaningful longitude is retained in true anomaly.
    """
    y = np.asarray(state, dtype=float)
    r, v = y[:3], y[3:6]
    r_norm, v_norm = np.linalg.norm(r), np.linalg.norm(v)
    if r_norm == 0:
        raise ValueError("Position magnitude cannot be zero.")

    h = np.cross(r, v)
    h_norm = np.linalg.norm(h)
    if h_norm == 0:
        raise ValueError("Angular momentum is zero; orbit is undefined.")
    k = np.array([0.0, 0.0, 1.0])
    n = np.cross(k, h)
    n_norm = np.linalg.norm(n)
    e_vec = np.cross(v, h) / mu - r / r_norm
    e = np.linalg.norm(e_vec)
    energy = 0.5 * v_norm * v_norm - mu / r_norm
    a = -mu / (2.0 * energy) if abs(energy) > 1e-14 else math.inf
    inc = math.acos(np.clip(h[2] / h_norm, -1.0, 1.0))

    eps = 1e-10
    if n_norm > eps:
        raan = math.atan2(n[1], n[0]) % (2 * math.pi)
    else:
        raan = 0.0

    if e > eps and n_norm > eps:
        argp = math.atan2(
            np.dot(np.cross(n, e_vec), h) / (n_norm * e * h_norm),
            np.dot(n, e_vec) / (n_norm * e),
        ) % (2 * math.pi)
    elif e > eps:
        argp = math.atan2(e_vec[1], e_vec[0]) % (2 * math.pi)
    else:
        argp = 0.0

    if e > eps:
        nu = math.atan2(
            np.dot(np.cross(e_vec, r), h) / (e * r_norm * h_norm),
            np.dot(e_vec, r) / (e * r_norm),
        ) % (2 * math.pi)
    elif n_norm > eps:
        nu = math.atan2(
            np.dot(np.cross(n, r), h) / (n_norm * r_norm * h_norm),
            np.dot(n, r) / (n_norm * r_norm),
        ) % (2 * math.pi)
    else:
        nu = math.atan2(r[1], r[0]) % (2 * math.pi)

    return OrbitalElements(
        semi_major_axis_m=float(a),
        eccentricity=float(e),
        inclination_deg=math.degrees(inc),
        raan_deg=math.degrees(raan),
        argument_of_periapsis_deg=math.degrees(argp),
        true_anomaly_deg=math.degrees(nu),
    )


def eci_to_ecef(state_eci: ArrayLike, elapsed_s: float, theta0_rad: float = 0.0) -> np.ndarray:
    """Rotate an ECI state into a simplified Earth-fixed frame."""
    state = np.asarray(state_eci, dtype=float)
    theta = theta0_rad + OMEGA_EARTH * elapsed_s
    q = _rot3(-theta)
    r_ecef = q @ state[:3]
    omega = np.array([0.0, 0.0, OMEGA_EARTH])
    v_ecef = q @ (state[3:6] - np.cross(omega, state[:3]))
    return np.concatenate((r_ecef, v_ecef))


def rtn_basis(reference_state: ArrayLike) -> np.ndarray:
    """Return columns [R, T, N] expressed in ECI coordinates."""
    state = np.asarray(reference_state, dtype=float)
    r, v = state[:3], state[3:6]
    r_hat = r / np.linalg.norm(r)
    h_hat = np.cross(r, v)
    h_hat /= np.linalg.norm(h_hat)
    t_hat = np.cross(h_hat, r_hat)
    return np.column_stack((r_hat, t_hat, h_hat))


def eci_relative_to_rtn(chaser_state: ArrayLike, target_state: ArrayLike) -> np.ndarray:
    """Express chaser relative position/velocity in target RTN coordinates.

    Velocity includes the rotation rate of the target frame, so it represents
    the time derivative observed in RTN rather than a simple vector rotation.
    """
    c = np.asarray(chaser_state, dtype=float)
    t = np.asarray(target_state, dtype=float)
    basis = rtn_basis(t)
    dr = c[:3] - t[:3]
    dv = c[3:6] - t[3:6]
    h = np.cross(t[:3], t[3:6])
    omega_rtn_eci = h / np.dot(t[:3], t[:3])
    dr_rtn = basis.T @ dr
    dv_rtn = basis.T @ (dv - np.cross(omega_rtn_eci, dr))
    return np.concatenate((dr_rtn, dv_rtn))


def rtn_vector_to_eci(vector_rtn: ArrayLike, reference_state: ArrayLike) -> np.ndarray:
    return rtn_basis(reference_state) @ np.asarray(vector_rtn, dtype=float)


FRAME_GLOSSARY = {
    "ECI": (
        "Earth-Centered Inertial: origin at Earth's center; axes do not rotate "
        "with Earth over the short mission interval. This is the propagation frame."
    ),
    "ECEF": (
        "Earth-Centered Earth-Fixed: rotates with Earth. A point on the ground has "
        "approximately constant coordinates in this frame."
    ),
    "PQW / Perifocal": (
        "Orbit-plane frame: P points toward periapsis, Q is 90 degrees ahead in the "
        "direction of motion, and W is normal to the orbital plane."
    ),
    "RTN / LVLH": (
        "Target-centered relative frame: R points radially outward, T is along-track, "
        "and N is normal to the target's instantaneous orbital plane."
    ),
    "Classical elements": (
        "a controls orbit size, e its shape, i its tilt, RAAN rotates the orbital plane "
        "around Earth's axis, argument of periapsis rotates the ellipse within that "
        "plane, and true anomaly locates the spacecraft on the conic."
    ),
}
