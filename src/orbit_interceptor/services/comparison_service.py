"""Backend-neutral trajectory comparison helpers."""
from __future__ import annotations

from dataclasses import dataclass

from orbit_interceptor.core import TrajectorySolution


@dataclass(frozen=True, slots=True)
class TrajectoryMetrics:
    label: str
    duration_s: float
    total_delta_v_m_s: float
    propellant_used_kg: float
    rendezvous_separation_m: float
    rendezvous_relative_speed_m_s: float
    final_separation_m: float
    final_relative_speed_m_s: float

    @classmethod
    def from_solution(cls, label: str, solution: TrajectorySolution) -> TrajectoryMetrics:
        return cls(
            label=label,
            duration_s=solution.duration_s,
            total_delta_v_m_s=solution.total_delta_v_m_s,
            propellant_used_kg=solution.propellant_used_kg,
            rendezvous_separation_m=solution.rendezvous_separation_m,
            rendezvous_relative_speed_m_s=solution.rendezvous_relative_speed_m_s,
            final_separation_m=solution.final_separation_m,
            final_relative_speed_m_s=solution.final_relative_speed_m_s,
        )


@dataclass(frozen=True, slots=True)
class TrajectoryComparison:
    baseline: TrajectoryMetrics
    candidate: TrajectoryMetrics

    def delta(self, field: str) -> float:
        if not hasattr(self.baseline, field) or not hasattr(self.candidate, field):
            raise AttributeError(field)
        baseline_value = getattr(self.baseline, field)
        candidate_value = getattr(self.candidate, field)
        if not isinstance(baseline_value, (int, float)) or not isinstance(candidate_value, (int, float)):
            raise TypeError(f"Comparison field '{field}' is not numeric.")
        return float(candidate_value - baseline_value)


def compare_trajectories(
    baseline: TrajectorySolution,
    candidate: TrajectorySolution,
    *,
    baseline_label: str = "Baseline",
    candidate_label: str = "Current",
) -> TrajectoryComparison:
    return TrajectoryComparison(
        baseline=TrajectoryMetrics.from_solution(baseline_label, baseline),
        candidate=TrajectoryMetrics.from_solution(candidate_label, candidate),
    )
