"""Default Milestone 2 rendezvous mission used by the GUI, CLI, and tests."""
from __future__ import annotations

from orbit_interceptor.constants import R_EARTH

from .models import EngineSpec, ForceModel, MissionDefinition, OrbitalElements, Scenario, SimulationConfig, Spacecraft


def default_mission() -> MissionDefinition:
    """Return a non-circular, inclined, automatically targeted rendezvous demonstration."""
    target = Spacecraft(
        name="Target",
        orbit=OrbitalElements(
            semi_major_axis_m=R_EARTH + 550_000.0,
            eccentricity=0.010,
            inclination_deg=51.6,
            raan_deg=20.0,
            argument_of_periapsis_deg=30.0,
            true_anomaly_deg=3.0,
        ),
        dry_mass_kg=850.0,
        propellant_mass_kg=20.0,
        area_m2=4.0,
        drag_coefficient=2.2,
        engine=EngineSpec(name="Target RCS", thrust_n=0.0, specific_impulse_s=220.0),
    )
    chaser = Spacecraft(
        name="Chaser",
        orbit=OrbitalElements(
            semi_major_axis_m=R_EARTH + 400_000.0,
            eccentricity=0.015,
            inclination_deg=51.6,
            raan_deg=20.0,
            argument_of_periapsis_deg=30.0,
            true_anomaly_deg=0.0,
        ),
        dry_mass_kg=420.0,
        propellant_mass_kg=80.0,
        area_m2=2.5,
        drag_coefficient=2.2,
        engine=EngineSpec(name="Impulsive rendezvous demonstrator", thrust_n=20_000.0, specific_impulse_s=320.0),
    )
    return MissionDefinition(
        name="Milestone 2 Lambert rendezvous and maneuver-editing demonstration",
        notes=(
            "The target and chaser retain non-circular orbital elements. The native engine supports a predeparture coast, "
            "selectable Lambert branch and direction, perturbation-aware differential correction, editable manual impulses, "
            "and baseline-versus-candidate trajectory comparison."
        ),
        scenario=Scenario(target=target, chaser=chaser, force_model=ForceModel(j2=True, atmospheric_drag=False)),
        simulation=SimulationConfig(
            duration_s=2_700.0,
            samples=450,
            burns=[],
            auto_intercept=True,
            match_target_velocity=True,
            minimum_altitude_m=120_000.0,
            intercept_departure_s=0.0,
            intercept_branch="AUTO",
            intercept_direction="AUTO",
        ),
    )
