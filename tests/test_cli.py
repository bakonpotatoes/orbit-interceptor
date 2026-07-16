from __future__ import annotations

import numpy as np

from orbit_interceptor.cli.simulate import main
from orbit_interceptor.core import Burn, TrajectorySolution, default_mission


def test_headless_cli_creates_result(tmp_path):
    mission_path = tmp_path / "mission.json"
    output_path = tmp_path / "result.npz"
    mission = default_mission()
    mission.simulation.auto_intercept = False
    mission.simulation.duration_s = 600.0
    mission.simulation.samples = 60
    mission.simulation.burns = [Burn(120.0, np.array([0.0, 5.0, 0.0]), "RTN", "CLI test burn")]
    mission.save(mission_path)

    exit_code = main([str(mission_path), "--output", str(output_path), "--quiet"])

    assert exit_code == 0
    assert output_path.exists()
    result = TrajectorySolution.load_npz(output_path)
    assert result.time_s.size == 60
