"""The stable output contract between simulation backends and presentation layers."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(slots=True)
class TrajectorySolution:
    """Synchronized target and chaser trajectory histories in ECI coordinates."""

    time_s: np.ndarray
    chaser_position_eci_m: np.ndarray
    chaser_velocity_eci_m_s: np.ndarray
    chaser_mass_kg: np.ndarray
    target_position_eci_m: np.ndarray
    target_velocity_eci_m_s: np.ndarray
    maneuver_times_s: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=float))
    maneuver_delta_v_eci_m_s: np.ndarray = field(default_factory=lambda: np.empty((0, 3), dtype=float))
    status: str = "complete"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in (
            "time_s", "chaser_position_eci_m", "chaser_velocity_eci_m_s", "chaser_mass_kg",
            "target_position_eci_m", "target_velocity_eci_m_s", "maneuver_times_s",
            "maneuver_delta_v_eci_m_s",
        ):
            setattr(self, name, np.asarray(getattr(self, name), dtype=float))
        self.validate()

    def validate(self) -> None:
        count = self.time_s.size
        if count < 2:
            raise ValueError("A trajectory solution requires at least two samples.")
        if self.time_s.ndim != 1 or not np.all(np.isfinite(self.time_s)):
            raise ValueError("time_s must be a finite one-dimensional array.")
        if not np.all(np.diff(self.time_s) > 0):
            raise ValueError("time_s must be strictly increasing.")
        for name in (
            "chaser_position_eci_m", "chaser_velocity_eci_m_s",
            "target_position_eci_m", "target_velocity_eci_m_s",
        ):
            value = getattr(self, name)
            if value.shape != (count, 3) or not np.all(np.isfinite(value)):
                raise ValueError(f"{name} must have shape ({count}, 3) and contain finite values.")
        if self.chaser_mass_kg.shape != (count,) or not np.all(np.isfinite(self.chaser_mass_kg)):
            raise ValueError(f"chaser_mass_kg must have shape ({count},).")
        if self.maneuver_times_s.ndim != 1:
            raise ValueError("maneuver_times_s must be one-dimensional.")
        if self.maneuver_delta_v_eci_m_s.shape != (self.maneuver_times_s.size, 3):
            raise ValueError("Each maneuver time must have one three-component ECI delta-v vector.")

    @property
    def chaser_states_eci(self) -> np.ndarray:
        return np.column_stack((self.chaser_position_eci_m, self.chaser_velocity_eci_m_s))

    @property
    def target_states_eci(self) -> np.ndarray:
        return np.column_stack((self.target_position_eci_m, self.target_velocity_eci_m_s))

    @property
    def duration_s(self) -> float:
        return float(self.time_s[-1] - self.time_s[0])

    @property
    def final_separation_m(self) -> float:
        return float(np.linalg.norm(self.chaser_position_eci_m[-1] - self.target_position_eci_m[-1]))

    @property
    def final_relative_speed_m_s(self) -> float:
        return float(np.linalg.norm(self.chaser_velocity_eci_m_s[-1] - self.target_velocity_eci_m_s[-1]))

    @property
    def total_delta_v_m_s(self) -> float:
        if self.maneuver_delta_v_eci_m_s.size == 0:
            return 0.0
        return float(np.linalg.norm(self.maneuver_delta_v_eci_m_s, axis=1).sum())

    @property
    def propellant_used_kg(self) -> float:
        if "propellant_used_kg" in self.metadata:
            return float(self.metadata["propellant_used_kg"])
        return float(self.chaser_mass_kg[0] - self.chaser_mass_kg[-1])

    @property
    def rendezvous_time_s(self) -> float:
        return float(self.metadata.get("rendezvous_time_s", self.time_s[-1]))

    @property
    def rendezvous_index(self) -> int:
        return self.nearest_index(self.rendezvous_time_s)

    @property
    def rendezvous_separation_m(self) -> float:
        index = self.rendezvous_index
        return float(np.linalg.norm(self.chaser_position_eci_m[index] - self.target_position_eci_m[index]))

    @property
    def rendezvous_relative_speed_m_s(self) -> float:
        index = self.rendezvous_index
        return float(np.linalg.norm(self.chaser_velocity_eci_m_s[index] - self.target_velocity_eci_m_s[index]))

    def nearest_index(self, elapsed_s: float) -> int:
        return int(np.clip(np.searchsorted(self.time_s, elapsed_s), 0, self.time_s.size - 1))

    def save_npz(self, path: str | Path) -> None:
        """Save a portable, compressed result file with JSON metadata."""
        metadata_json = json.dumps(self.metadata, sort_keys=True, default=str)
        np.savez_compressed(
            path,
            time_s=self.time_s,
            chaser_position_eci_m=self.chaser_position_eci_m,
            chaser_velocity_eci_m_s=self.chaser_velocity_eci_m_s,
            chaser_mass_kg=self.chaser_mass_kg,
            target_position_eci_m=self.target_position_eci_m,
            target_velocity_eci_m_s=self.target_velocity_eci_m_s,
            maneuver_times_s=self.maneuver_times_s,
            maneuver_delta_v_eci_m_s=self.maneuver_delta_v_eci_m_s,
            status=np.asarray(self.status),
            metadata_json=np.asarray(metadata_json),
        )

    @classmethod
    def load_npz(cls, path: str | Path) -> TrajectorySolution:
        with np.load(path, allow_pickle=False) as data:
            return cls(
                time_s=data["time_s"],
                chaser_position_eci_m=data["chaser_position_eci_m"],
                chaser_velocity_eci_m_s=data["chaser_velocity_eci_m_s"],
                chaser_mass_kg=data["chaser_mass_kg"],
                target_position_eci_m=data["target_position_eci_m"],
                target_velocity_eci_m_s=data["target_velocity_eci_m_s"],
                maneuver_times_s=data["maneuver_times_s"],
                maneuver_delta_v_eci_m_s=data["maneuver_delta_v_eci_m_s"],
                status=str(data["status"].item()),
                metadata=json.loads(str(data["metadata_json"].item())),
            )
