from __future__ import annotations

import json

from orbit_interceptor.core import MissionDefinition, default_mission


def test_mission_json_round_trip(tmp_path):
    mission = default_mission()
    path = tmp_path / "mission.json"
    mission.save(path)
    loaded = MissionDefinition.load(path)

    assert loaded.name == mission.name
    assert loaded.scenario.target.orbit.eccentricity == mission.scenario.target.orbit.eccentricity
    assert loaded.scenario.chaser.orbit.inclination_deg == mission.scenario.chaser.orbit.inclination_deg
    assert loaded.simulation.auto_intercept is True
    assert loaded.simulation.match_target_velocity is True
    assert loaded.simulation.burns == []
    assert loaded.simulation.intercept_departure_s == mission.simulation.intercept_departure_s
    assert loaded.simulation.intercept_branch == mission.simulation.intercept_branch
    assert loaded.simulation.intercept_direction == mission.simulation.intercept_direction


def test_legacy_scenario_only_json_is_accepted():
    mission = default_mission()
    legacy_text = json.dumps(mission.scenario.to_dict())
    loaded = MissionDefinition.from_json(legacy_text)

    assert loaded.scenario.target.name == "Target"
    assert loaded.simulation.duration_s > 0
    assert loaded.simulation.auto_intercept is False
