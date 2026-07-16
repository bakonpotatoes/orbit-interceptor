"""Abstract propagation interface for native, TudatPy, and Basilisk backends."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable

from orbit_interceptor.core import CancellationToken, MissionDefinition, TrajectorySolution

ProgressCallback = Callable[[float, str], None]


class PropagationBackend(ABC):
    name: str

    @abstractmethod
    def simulate(
        self,
        mission: MissionDefinition,
        *,
        cancellation: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> TrajectorySolution:
        """Propagate a mission and return the common trajectory contract."""
