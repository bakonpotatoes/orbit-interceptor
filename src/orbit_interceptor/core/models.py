"""Serializable mission models shared by the engine, CLI, and GUI.

The core layer deliberately keeps these models independent of Qt, PyVista, TudatPy,
and Basilisk. Future backends can consume the same :class:`MissionDefinition` and
return the same :class:`~orbit_interceptor.core.trajectory.TrajectorySolution`.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np


@dataclass(slots=True)
class OrbitalElements:
    """Classical orbital elements referenced to the Earth-centered inertial frame."""

    semi_major_axis_m: float
    eccentricity: float
    inclination_deg: float
    raan_deg: float
    argument_of_periapsis_deg: float
    true_anomaly_deg: float

    def validate(self) -> None:
        if not np.isfinite(self.semi_major_axis_m) or self.semi_major_axis_m == 0:
            raise ValueError("Semi-major axis must be finite and non-zero.")
        if not np.isfinite(self.eccentricity) or self.eccentricity < 0:
            raise ValueError("Eccentricity must be finite and non-negative.")
        if np.isclose(self.eccentricity, 1.0, atol=1e-12):
            raise ValueError("Exactly parabolic orbits require a non-singular state representation.")
        if self.eccentricity < 1.0 and self.semi_major_axis_m <= 0:
            raise ValueError("Elliptic orbits require a positive semi-major axis.")
        if self.eccentricity > 1.0 and self.semi_major_axis_m >= 0:
            raise ValueError("Hyperbolic orbits require a negative semi-major axis.")
        if not 0.0 <= self.inclination_deg <= 180.0:
            raise ValueError("Inclination must be between 0 and 180 degrees.")
        for name, value in (
            ("RAAN", self.raan_deg),
            ("argument of periapsis", self.argument_of_periapsis_deg),
            ("true anomaly", self.true_anomaly_deg),
        ):
            if not np.isfinite(value):
                raise ValueError(f"{name} must be finite.")


@dataclass(slots=True)
class EngineSpec:
    name: str = "Electric thruster"
    thrust_n: float = 0.25
    specific_impulse_s: float = 1800.0
    minimum_throttle: float = 0.0
    maximum_throttle: float = 1.0

    def validate(self) -> None:
        if self.thrust_n < 0 or not np.isfinite(self.thrust_n):
            raise ValueError("Thrust must be finite and non-negative.")
        if self.specific_impulse_s <= 0 or not np.isfinite(self.specific_impulse_s):
            raise ValueError("Specific impulse must be finite and positive.")
        if not 0.0 <= self.minimum_throttle <= self.maximum_throttle <= 1.0:
            raise ValueError("Throttle limits must satisfy 0 <= minimum <= maximum <= 1.")


@dataclass(slots=True)
class Spacecraft:
    name: str
    orbit: OrbitalElements
    dry_mass_kg: float
    propellant_mass_kg: float
    area_m2: float = 1.0
    drag_coefficient: float = 2.2
    engine: EngineSpec = field(default_factory=EngineSpec)

    @property
    def initial_mass_kg(self) -> float:
        return self.dry_mass_kg + self.propellant_mass_kg

    def validate(self) -> None:
        self.orbit.validate()
        self.engine.validate()
        if self.dry_mass_kg <= 0 or not np.isfinite(self.dry_mass_kg):
            raise ValueError("Dry mass must be finite and positive.")
        if self.propellant_mass_kg < 0 or not np.isfinite(self.propellant_mass_kg):
            raise ValueError("Propellant mass must be finite and non-negative.")
        if self.area_m2 < 0 or self.drag_coefficient < 0:
            raise ValueError("Area and drag coefficient must be non-negative.")


@dataclass(slots=True)
class ForceModel:
    central_gravity: bool = True
    j2: bool = True
    atmospheric_drag: bool = False
    rotating_atmosphere: bool = True
    rho0_kg_m3: float = 3.614e-13
    reference_altitude_m: float = 700_000.0
    scale_height_m: float = 88_667.0


@dataclass(slots=True)
class Scenario:
    target: Spacecraft
    chaser: Spacecraft
    epoch_iso: str = "2026-01-01T00:00:00Z"
    force_model: ForceModel = field(default_factory=ForceModel)

    def validate(self) -> None:
        self.target.validate()
        self.chaser.validate()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Scenario:
        def spacecraft_from_dict(data: dict[str, Any]) -> Spacecraft:
            values = dict(data)
            values["orbit"] = OrbitalElements(**values["orbit"])
            engine_raw = values.get("engine", {})
            # Read earlier prototype field names when present.
            if "min_throttle" in engine_raw and "minimum_throttle" not in engine_raw:
                engine_raw = dict(engine_raw)
                engine_raw["minimum_throttle"] = engine_raw.pop("min_throttle")
            if "max_throttle" in engine_raw and "maximum_throttle" not in engine_raw:
                engine_raw = dict(engine_raw)
                engine_raw["maximum_throttle"] = engine_raw.pop("max_throttle")
            supported = {
                "name", "thrust_n", "specific_impulse_s", "minimum_throttle", "maximum_throttle"
            }
            values["engine"] = EngineSpec(**{key: value for key, value in engine_raw.items() if key in supported})
            return Spacecraft(**values)

        return cls(
            target=spacecraft_from_dict(raw["target"]),
            chaser=spacecraft_from_dict(raw["chaser"]),
            epoch_iso=raw.get("epoch_iso", "2026-01-01T00:00:00Z"),
            force_model=ForceModel(**raw.get("force_model", {})),
        )


@dataclass(slots=True)
class Burn:
    """An instantaneous velocity change applied to the chaser."""

    epoch_s: float
    vector_m_s: np.ndarray
    frame: Literal["ECI", "RTN"] = "RTN"
    label: str = "Maneuver"
    enabled: bool = True

    def __post_init__(self) -> None:
        self.vector_m_s = np.asarray(self.vector_m_s, dtype=float)

    def validate(self, duration_s: float) -> None:
        if not 0.0 <= self.epoch_s <= duration_s:
            raise ValueError(f"Burn '{self.label}' occurs outside the simulation interval.")
        if self.vector_m_s.shape != (3,) or not np.all(np.isfinite(self.vector_m_s)):
            raise ValueError(f"Burn '{self.label}' must have three finite components.")
        if self.frame not in {"ECI", "RTN"}:
            raise ValueError(f"Burn '{self.label}' frame must be ECI or RTN.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "epoch_s": float(self.epoch_s),
            "vector_m_s": self.vector_m_s.tolist(),
            "frame": self.frame,
            "label": self.label,
            "enabled": bool(self.enabled),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Burn:
        return cls(
            epoch_s=float(raw["epoch_s"]),
            vector_m_s=np.asarray(raw["vector_m_s"], dtype=float),
            frame=str(raw.get("frame", "RTN")).upper(),
            label=str(raw.get("label", "Maneuver")),
            enabled=bool(raw.get("enabled", True)),
        )


@dataclass(slots=True)
class SimulationConfig:
    duration_s: float = 8.0 * 3600.0
    samples: int = 900
    burns: list[Burn] = field(default_factory=list)
    auto_intercept: bool = False
    match_target_velocity: bool = True
    minimum_altitude_m: float = 120_000.0
    intercept_departure_s: float = 0.0
    intercept_branch: Literal["AUTO", "SHORT", "LONG"] = "AUTO"
    intercept_direction: Literal["AUTO", "PROGRADE", "RETROGRADE"] = "AUTO"

    def validate(self) -> None:
        if self.duration_s <= 0 or not np.isfinite(self.duration_s):
            raise ValueError("Simulation duration must be finite and positive.")
        if self.samples < 2:
            raise ValueError("At least two output samples are required.")
        if self.minimum_altitude_m < 0 or not np.isfinite(self.minimum_altitude_m):
            raise ValueError("Minimum altitude must be finite and non-negative.")
        if not np.isfinite(self.intercept_departure_s) or not 0.0 <= self.intercept_departure_s < self.duration_s:
            raise ValueError("Intercept departure time must be finite and occur before the final rendezvous epoch.")
        if self.intercept_branch not in {"AUTO", "SHORT", "LONG"}:
            raise ValueError("Intercept branch must be AUTO, SHORT, or LONG.")
        if self.intercept_direction not in {"AUTO", "PROGRADE", "RETROGRADE"}:
            raise ValueError("Intercept direction must be AUTO, PROGRADE, or RETROGRADE.")
        for burn in self.burns:
            if burn.enabled:
                burn.validate(self.duration_s)
        epochs = [burn.epoch_s for burn in self.burns if burn.enabled]
        if epochs != sorted(epochs):
            raise ValueError("Burns must be sorted by epoch.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "duration_s": float(self.duration_s),
            "samples": int(self.samples),
            "burns": [burn.to_dict() for burn in self.burns],
            "auto_intercept": bool(self.auto_intercept),
            "match_target_velocity": bool(self.match_target_velocity),
            "minimum_altitude_m": float(self.minimum_altitude_m),
            "intercept_departure_s": float(self.intercept_departure_s),
            "intercept_branch": self.intercept_branch,
            "intercept_direction": self.intercept_direction,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SimulationConfig:
        return cls(
            duration_s=float(raw.get("duration_s", 8.0 * 3600.0)),
            samples=int(raw.get("samples", 900)),
            burns=[Burn.from_dict(item) for item in raw.get("burns", [])],
            auto_intercept=bool(raw.get("auto_intercept", False)),
            match_target_velocity=bool(raw.get("match_target_velocity", True)),
            minimum_altitude_m=float(raw.get("minimum_altitude_m", 120_000.0)),
            intercept_departure_s=float(raw.get("intercept_departure_s", 0.0)),
            intercept_branch=str(raw.get("intercept_branch", "AUTO")).upper(),
            intercept_direction=str(raw.get("intercept_direction", "AUTO")).upper(),
        )


@dataclass(slots=True)
class MissionDefinition:
    scenario: Scenario
    simulation: SimulationConfig = field(default_factory=SimulationConfig)
    name: str = "Orbit Interceptor mission"
    notes: str = ""

    def validate(self) -> None:
        self.scenario.validate()
        self.simulation.validate()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "notes": self.notes,
            "scenario": self.scenario.to_dict(),
            "simulation": self.simulation.to_dict(),
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> MissionDefinition:
        # Compatibility: an older scenario-only JSON file can still be opened.
        if "scenario" not in raw and "target" in raw and "chaser" in raw:
            raw = {"scenario": raw, "simulation": {}}
        mission = cls(
            name=str(raw.get("name", "Orbit Interceptor mission")),
            notes=str(raw.get("notes", "")),
            scenario=Scenario.from_dict(raw["scenario"]),
            simulation=SimulationConfig.from_dict(raw.get("simulation", {})),
        )
        mission.validate()
        return mission

    @classmethod
    def from_json(cls, text: str) -> MissionDefinition:
        return cls.from_dict(json.loads(text))

    @classmethod
    def load(cls, path: str | Path) -> MissionDefinition:
        return cls.from_json(Path(path).read_text(encoding="utf-8"))
