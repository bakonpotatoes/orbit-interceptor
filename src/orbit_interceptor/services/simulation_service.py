"""Application service used identically by the CLI and GUI."""
from __future__ import annotations

from pathlib import Path

from orbit_interceptor.core import CancellationToken, MissionDefinition, TrajectorySolution
from orbit_interceptor.propagation import NativePropagator, ProgressCallback, PropagationBackend


class SimulationService:
    def __init__(self, backend: PropagationBackend | None = None) -> None:
        self.backend = backend or NativePropagator()

    def simulate(
        self,
        mission: MissionDefinition,
        *,
        cancellation: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> TrajectorySolution:
        return self.backend.simulate(mission, cancellation=cancellation, progress=progress)

    def simulate_file(
        self,
        mission_path: str | Path,
        *,
        output_path: str | Path | None = None,
        cancellation: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> TrajectorySolution:
        mission = MissionDefinition.load(mission_path)
        result = self.simulate(mission, cancellation=cancellation, progress=progress)
        if output_path is not None:
            result.save_npz(output_path)
        return result
