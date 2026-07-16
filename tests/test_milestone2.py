from __future__ import annotations

import numpy as np

from orbit_interceptor.core import Burn, MissionDefinition, default_mission
from orbit_interceptor.services import SimulationService, compare_trajectories


def test_delayed_lambert_departure_reaches_target_and_records_controls():
    mission = default_mission()
    mission.simulation.samples = 160
    mission.simulation.intercept_departure_s = 300.0
    mission.simulation.intercept_branch = "SHORT"
    mission.simulation.intercept_direction = "PROGRADE"

    result = SimulationService().simulate(mission)

    assert result.maneuver_times_s.tolist() == [300.0, mission.simulation.duration_s]
    assert result.rendezvous_separation_m < 1.0
    assert result.rendezvous_relative_speed_m_s < 1e-3
    assert result.metadata["intercept_departure_time_s"] == 300.0
    assert result.metadata["intercept_branch"] == "short-way"
    assert result.metadata["intercept_direction"] == "prograde"
    assert len(result.metadata["maneuvers"]) == 2


def test_generated_automatic_burns_can_be_replayed_as_manual_plan():
    automatic_mission = default_mission()
    automatic_mission.simulation.samples = 180
    automatic = SimulationService().simulate(automatic_mission)

    manual_mission = MissionDefinition.from_json(automatic_mission.to_json())
    manual_mission.simulation.auto_intercept = False
    manual_mission.simulation.burns = [Burn.from_dict(raw) for raw in automatic.metadata["maneuvers"]]
    manual = SimulationService().simulate(manual_mission)

    np.testing.assert_allclose(manual.chaser_position_eci_m, automatic.chaser_position_eci_m, atol=1e-4)
    np.testing.assert_allclose(manual.chaser_velocity_eci_m_s, automatic.chaser_velocity_eci_m_s, atol=1e-7)
    assert manual.final_separation_m < 1.0


def test_trajectory_comparison_reports_candidate_minus_baseline():
    baseline_mission = default_mission()
    baseline_mission.simulation.samples = 120
    baseline = SimulationService().simulate(baseline_mission)

    candidate_mission = MissionDefinition.from_json(baseline_mission.to_json())
    candidate_mission.simulation.intercept_departure_s = 300.0
    candidate = SimulationService().simulate(candidate_mission)

    comparison = compare_trajectories(baseline, candidate)

    assert comparison.baseline.total_delta_v_m_s == baseline.total_delta_v_m_s
    assert comparison.candidate.total_delta_v_m_s == candidate.total_delta_v_m_s
    assert comparison.delta("total_delta_v_m_s") == (
        candidate.total_delta_v_m_s - baseline.total_delta_v_m_s
    )


def test_disabled_manual_burn_is_serialized_but_not_applied():
    mission = default_mission()
    mission.simulation.auto_intercept = False
    mission.simulation.duration_s = 900.0
    mission.simulation.samples = 60
    mission.simulation.burns = [
        Burn(120.0, np.array([0.0, 25.0, 0.0]), "RTN", "Disabled burn", enabled=False)
    ]
    loaded = MissionDefinition.from_json(mission.to_json())
    result = SimulationService().simulate(loaded)

    assert loaded.simulation.burns[0].enabled is False
    assert result.maneuver_times_s.size == 0
    assert result.total_delta_v_m_s == 0.0
