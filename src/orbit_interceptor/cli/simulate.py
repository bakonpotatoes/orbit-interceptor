"""Headless mission runner."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from orbit_interceptor.core import MissionDefinition
from orbit_interceptor.services import SimulationService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orbit-interceptor-simulate",
        description="Propagate an Orbit Interceptor mission without launching the GUI.",
    )
    parser.add_argument("mission", type=Path, help="Mission JSON file")
    parser.add_argument("--output", "-o", type=Path, default=Path("trajectory_result.npz"))
    parser.add_argument("--quiet", action="store_true", help="Suppress progress messages")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    mission = MissionDefinition.load(args.mission)
    service = SimulationService()

    def progress(fraction: float, message: str) -> None:
        if not args.quiet:
            print(f"[{fraction * 100:6.2f}%] {message}")

    result = service.simulate(mission, progress=progress)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.save_npz(args.output)
    print(f"Saved: {args.output}")
    print(f"Backend: {result.metadata.get('backend', 'unknown')}")
    print(f"Duration: {result.duration_s / 3600.0:.6f} h")
    print(f"Samples: {result.time_s.size}")
    print(f"Maneuvers: {result.maneuver_times_s.size}")
    print(f"Total delta-v: {result.total_delta_v_m_s:.6f} m/s")
    print(f"Rendezvous separation: {result.rendezvous_separation_m:.6f} m")
    print(f"Rendezvous relative speed: {result.rendezvous_relative_speed_m_s:.9f} m/s")
    print(f"Final separation: {result.final_separation_m:.6f} m")
    print(f"Final relative speed: {result.final_relative_speed_m_s:.9f} m/s")
    print(f"Propellant used: {result.propellant_used_kg:.6f} kg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
