"""Qt worker objects with cooperative cancellation and named threads."""
from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, Signal, Slot

from orbit_interceptor.core import CancellationToken, MissionDefinition, SimulationCancelled
from orbit_interceptor.services import SimulationService


class SimulationWorker(QObject):
    result_ready = Signal(object)
    progress_changed = Signal(int, str)
    failed = Signal(str)
    cancelled = Signal(str)
    finished = Signal()

    def __init__(self, service: SimulationService, mission: MissionDefinition, token: CancellationToken) -> None:
        super().__init__()
        self.service = service
        self.mission = mission
        self.token = token
        self.setObjectName("NativeSimulationWorker")

    @Slot()
    def run(self) -> None:
        try:
            result = self.service.simulate(
                self.mission,
                cancellation=self.token,
                progress=lambda fraction, message: self.progress_changed.emit(
                    int(max(0.0, min(1.0, fraction)) * 100.0), message
                ),
            )
            self.result_ready.emit(result)
        except SimulationCancelled as exc:
            self.cancelled.emit(str(exc))
        except Exception:
            self.failed.emit(traceback.format_exc())
        finally:
            self.finished.emit()
