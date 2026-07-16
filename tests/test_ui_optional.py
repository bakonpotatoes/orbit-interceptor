from __future__ import annotations

import os

import numpy as np
import pytest

if os.environ.get("ORBIT_INTERCEPTOR_UI_TEST") != "1":
    pytest.skip("Set ORBIT_INTERCEPTOR_UI_TEST=1 to run optional GUI tests.", allow_module_level=True)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    import PySide6  # noqa: F401
    import pyvista  # noqa: F401
except ImportError as exc:
    pytest.skip(f"Optional GUI dependencies are unavailable: {exc}", allow_module_level=True)

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget  # noqa: E402

from orbit_interceptor.core import default_mission  # noqa: E402
from orbit_interceptor.gui.main_window import MainWindow, ReliableDoubleSpinBox  # noqa: E402
from orbit_interceptor.services import SimulationService  # noqa: E402


class FakeActor:
    def __init__(self) -> None:
        self.position = (0.0, 0.0, 0.0)

    def SetPosition(self, *position) -> None:  # noqa: N802 - VTK-compatible test double
        self.position = tuple(position)


class FakePlotter:
    def __init__(self, parent=None) -> None:
        self.interactor = QWidget(parent)
        self.lines: dict[str, np.ndarray] = {}
        self.meshes: dict[str, object] = {}
        self.closed = False

    def set_background(self, *_args, **_kwargs) -> None:
        pass

    def add_axes(self, *_args, **_kwargs) -> None:
        pass

    def add_mesh(self, mesh, *, name: str, **_kwargs):
        self.meshes[name] = mesh
        return FakeActor()

    def add_lines(self, points, *, name: str, **_kwargs):
        self.lines[name] = np.asarray(points, dtype=float).copy()
        return FakeActor()

    def remove_actor(self, name: str, **_kwargs) -> None:
        self.lines.pop(name, None)
        self.meshes.pop(name, None)

    def reset_camera(self) -> None:
        pass

    def render(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


@pytest.fixture

def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.ui
def test_scenario_tab_is_scrollable_and_thread_is_initially_absent(app):
    window = MainWindow(plotter_factory=FakePlotter, auto_run=False)
    try:
        assert isinstance(window.tabs.widget(0), QScrollArea)
        assert window.auto_intercept_checkbox.isChecked()
        assert not window.burn_table.isEnabled()
        assert window.active_task is None
    finally:
        window.close()
        app.processEvents()


@pytest.mark.ui
def test_flight_path_actor_uses_exact_engine_positions(app):
    window = MainWindow(plotter_factory=FakePlotter, auto_run=False)
    mission = default_mission()
    mission.simulation.samples = 75
    result = SimulationService().simulate(mission)
    try:
        window._set_mission(mission)
        window.solution = result
        window._render_solution(result)
        np.testing.assert_allclose(
            window.plotter.lines["Chaser flight path"],
            result.chaser_position_eci_m / 1000.0,
        )
        np.testing.assert_allclose(
            window.plotter.lines["Target traveled path"],
            result.target_position_eci_m / 1000.0,
        )
    finally:
        window.close()
        app.processEvents()


@pytest.mark.ui
def test_upper_and_lower_spin_buttons_both_step(app):
    box = ReliableDoubleSpinBox()
    box.setRange(-100.0, 100.0)
    box.setSingleStep(1.0)
    box.setValue(0.0)
    box.resize(140, 32)
    box.show()
    app.processEvents()

    QTest.mouseClick(box, Qt.LeftButton, pos=QPoint(box.width() - 4, 4))
    assert box.value() == 1.0
    QTest.mouseClick(box, Qt.LeftButton, pos=QPoint(box.width() - 4, box.height() - 4))
    assert box.value() == 0.0
    box.close()


@pytest.mark.ui
def test_close_cancels_and_joins_active_worker_thread(app):
    import time

    from orbit_interceptor.core import SimulationCancelled
    from orbit_interceptor.propagation.base import PropagationBackend

    class SlowBackend(PropagationBackend):
        name = "slow-test"

        def simulate(self, mission, *, cancellation=None, progress=None):
            del mission
            progress = progress or (lambda _fraction, _message: None)
            for index in range(500):
                if cancellation is not None and cancellation.cancelled:
                    raise SimulationCancelled("Simulation cancelled by close test.")
                progress(index / 500.0, "Slow test")
                time.sleep(0.002)
            raise AssertionError("The slow backend should have been cancelled by closeEvent.")

    window = MainWindow(plotter_factory=FakePlotter, auto_run=False)
    window.service = SimulationService(backend=SlowBackend())
    window.run_simulation()
    app.processEvents()
    time.sleep(0.03)
    app.processEvents()
    assert window.active_task is not None
    thread = window.active_task.thread

    window.close()
    app.processEvents()

    assert not thread.isRunning()
    assert window.plotter.closed


@pytest.mark.ui
def test_threaded_gui_run_reaches_flight_path_renderer(app):
    import time

    window = MainWindow(plotter_factory=FakePlotter, auto_run=False)
    window.sample_count.setValue(65)
    try:
        window.run_simulation()
        deadline = time.monotonic() + 10.0
        while window.active_task is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.005)
        app.processEvents()

        assert window.active_task is None
        assert window.solution is not None
        assert window.solution.final_separation_m < 1.0
        assert window.solution.final_relative_speed_m_s < 1e-3
        assert "Chaser flight path" in window.plotter.lines
        assert "Rendezvous marker" in window.plotter.meshes
        assert window.progress_bar.value() == 100
        np.testing.assert_allclose(
            window.plotter.lines["Chaser flight path"],
            window.solution.chaser_position_eci_m / 1000.0,
        )
    finally:
        window.close()
        app.processEvents()
