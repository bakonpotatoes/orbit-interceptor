"""Cooperative cancellation primitives usable with or without Qt."""
from __future__ import annotations

from threading import Event


class SimulationCancelled(RuntimeError):
    """Raised when the user cancels a simulation or the application is closing."""


class CancellationToken:
    def __init__(self) -> None:
        self._event = Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self.cancelled:
            raise SimulationCancelled("Simulation cancelled.")
