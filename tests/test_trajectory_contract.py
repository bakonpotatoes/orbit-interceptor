from __future__ import annotations

import numpy as np

from orbit_interceptor.core import TrajectorySolution


def make_solution() -> TrajectorySolution:
    time = np.array([0.0, 10.0, 20.0])
    target_position = np.array([[7e6, 0, 0], [7e6, 75e3, 0], [7e6, 150e3, 0]], dtype=float)
    chaser_position = target_position + np.array([[-1000, 0, 0], [-500, 0, 0], [0, 0, 0]], dtype=float)
    velocity = np.tile(np.array([0.0, 7500.0, 0.0]), (3, 1))
    return TrajectorySolution(
        time_s=time,
        chaser_position_eci_m=chaser_position,
        chaser_velocity_eci_m_s=velocity,
        chaser_mass_kg=np.array([500.0, 500.0, 500.0]),
        target_position_eci_m=target_position,
        target_velocity_eci_m_s=velocity,
        maneuver_times_s=np.array([10.0]),
        maneuver_delta_v_eci_m_s=np.array([[0.0, 1.0, 0.0]]),
        metadata={"backend": "test"},
    )


def test_solution_npz_round_trip(tmp_path):
    original = make_solution()
    path = tmp_path / "trajectory.npz"
    original.save_npz(path)
    loaded = TrajectorySolution.load_npz(path)

    np.testing.assert_allclose(loaded.time_s, original.time_s)
    np.testing.assert_allclose(loaded.chaser_position_eci_m, original.chaser_position_eci_m)
    np.testing.assert_allclose(loaded.target_position_eci_m, original.target_position_eci_m)
    np.testing.assert_allclose(loaded.maneuver_delta_v_eci_m_s, original.maneuver_delta_v_eci_m_s)
    assert loaded.metadata == original.metadata
    assert loaded.final_separation_m == 0.0


def test_solution_rejects_unsynchronized_arrays():
    try:
        TrajectorySolution(
            time_s=np.array([0.0, 1.0]),
            chaser_position_eci_m=np.zeros((3, 3)),
            chaser_velocity_eci_m_s=np.zeros((2, 3)),
            chaser_mass_kg=np.ones(2),
            target_position_eci_m=np.zeros((2, 3)),
            target_velocity_eci_m_s=np.zeros((2, 3)),
        )
    except ValueError as exc:
        assert "chaser_position_eci_m" in str(exc)
    else:
        raise AssertionError("Expected a shape validation error")
