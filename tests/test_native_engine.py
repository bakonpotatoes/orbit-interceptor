from __future__ import annotations

import numpy as np
import pytest

from orbit_interceptor.constants import MU_EARTH
from orbit_interceptor.core import Burn, CancellationToken, MissionDefinition, SimulationCancelled, default_mission
from orbit_interceptor.physics import keplerian_to_cartesian, propagate_universal
from orbit_interceptor.services import SimulationService


def specific_energy(state: np.ndarray) -> float:
    return float(np.dot(state[3:6], state[3:6]) / 2.0 - MU_EARTH / np.linalg.norm(state[:3]))


def test_default_headless_engine_targets_rendezvous():
    mission = default_mission()
    mission.simulation.samples = 180
    result = SimulationService().simulate(mission)

    assert result.time_s.shape == (180,)
    assert result.chaser_position_eci_m.shape == (180, 3)
    assert result.target_position_eci_m.shape == (180, 3)
    assert result.chaser_mass_kg.shape == (180,)
    assert result.maneuver_times_s.tolist() == [0.0, mission.simulation.duration_s]
    assert result.metadata["backend"] == "native-scipy"
    assert result.metadata["intercept_planned"] is True
    assert result.final_separation_m < 1.0
    assert result.final_relative_speed_m_s < 1e-3
    assert result.metadata["propellant_used_kg"] > 0.0


def test_manual_maneuvered_flight_path_differs_from_unforced_reference():
    maneuvered = default_mission()
    maneuvered.simulation.auto_intercept = False
    maneuvered.simulation.samples = 240
    maneuvered.simulation.duration_s = 5400.0
    maneuvered.simulation.burns = [Burn(300.0, np.array([0.0, 35.0, 0.0]), "RTN", "Test burn")]

    coast = MissionDefinition.from_json(maneuvered.to_json())
    coast.simulation.burns = []

    service = SimulationService()
    maneuvered_result = service.simulate(maneuvered)
    coast_result = service.simulate(coast)

    final_difference_m = np.linalg.norm(
        maneuvered_result.chaser_position_eci_m[-1] - coast_result.chaser_position_eci_m[-1]
    )
    assert final_difference_m > 10_000.0
    assert not np.allclose(maneuvered_result.chaser_position_eci_m, coast_result.chaser_position_eci_m)


def test_impulsive_performance_uses_mass_isp_and_thrust_without_faking_finite_thrust_path():
    baseline = default_mission()
    baseline.simulation.auto_intercept = False
    baseline.simulation.burns = [Burn(0.0, np.array([0.0, 20.0, 0.0]), "RTN", "Performance test")]
    baseline.simulation.duration_s = 900.0
    baseline.simulation.samples = 50

    low_thrust = MissionDefinition.from_json(baseline.to_json())
    low_thrust.scenario.chaser.engine.thrust_n = baseline.scenario.chaser.engine.thrust_n / 2.0
    high_isp = MissionDefinition.from_json(baseline.to_json())
    high_isp.scenario.chaser.engine.specific_impulse_s *= 2.0

    service = SimulationService()
    reference = service.simulate(baseline)
    lower_thrust = service.simulate(low_thrust)
    higher_isp = service.simulate(high_isp)

    np.testing.assert_allclose(reference.chaser_position_eci_m, lower_thrust.chaser_position_eci_m)
    assert lower_thrust.metadata["burn_performance"][0]["estimated_full_thrust_duration_s"] == pytest.approx(
        2.0 * reference.metadata["burn_performance"][0]["estimated_full_thrust_duration_s"], rel=1e-10
    )
    assert higher_isp.metadata["propellant_used_kg"] < reference.metadata["propellant_used_kg"]


def test_two_body_native_final_state_matches_universal_propagation():
    mission = default_mission()
    mission.scenario.force_model.j2 = False
    mission.scenario.force_model.atmospheric_drag = False
    mission.simulation.auto_intercept = False
    mission.simulation.burns = []
    mission.simulation.duration_s = 2400.0
    mission.simulation.samples = 100

    result = SimulationService().simulate(mission)
    initial = keplerian_to_cartesian(mission.scenario.chaser.orbit)
    expected = propagate_universal(initial, mission.simulation.duration_s)
    actual = result.chaser_states_eci[-1]

    assert np.linalg.norm(actual[:3] - expected[:3]) < 0.05
    assert np.linalg.norm(actual[3:6] - expected[3:6]) < 1e-4
    assert np.isclose(specific_energy(initial), specific_energy(actual), rtol=2e-10)


def test_pre_cancelled_simulation_stops_cooperatively():
    token = CancellationToken()
    token.cancel()
    with pytest.raises(SimulationCancelled):
        SimulationService().simulate(default_mission(), cancellation=token)


def test_sparse_long_timeline_integrates_across_empty_chunks():
    mission = default_mission()
    mission.scenario.force_model.j2 = False
    mission.simulation.auto_intercept = False
    mission.simulation.burns = []
    mission.simulation.duration_s = 12_000.0
    mission.simulation.samples = 3

    result = SimulationService().simulate(mission)

    assert result.time_s.tolist() == [0.0, 6000.0, 12000.0]
    assert np.all(np.isfinite(result.chaser_states_eci))


def test_automatic_intercept_rejects_insufficient_propellant():
    mission = default_mission()
    mission.scenario.chaser.propellant_mass_kg = 0.1
    with pytest.raises(RuntimeError, match="could not find a safe zero-revolution solution"):
        SimulationService().simulate(mission)
