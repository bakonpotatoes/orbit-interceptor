"""PySide6/PyVista interface for the verified Milestone 1 trajectory pipeline."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pyvista as pv
from PySide6.QtCore import Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from orbit_interceptor.constants import R_EARTH
from orbit_interceptor.core import (
    Burn,
    CancellationToken,
    EngineSpec,
    ForceModel,
    MissionDefinition,
    OrbitalElements,
    Scenario,
    SimulationConfig,
    Spacecraft,
    TrajectorySolution,
    default_mission,
)
from orbit_interceptor.physics import FRAME_GLOSSARY, eci_relative_to_rtn
from orbit_interceptor.propagation import sample_reference_path
from orbit_interceptor.services import SimulationService

from .tasks import SimulationWorker

APP_STYLE = """
QMainWindow { background: #10151f; }
QWidget { color: #e8edf7; font-size: 12px; }
QTabWidget::pane, QGroupBox { border: 1px solid #34445f; border-radius: 6px; margin-top: 6px; }
QGroupBox { font-weight: 600; padding-top: 8px; }
QPushButton { background: #245f9e; border: 0; border-radius: 5px; padding: 8px 12px; font-weight: 600; }
QPushButton:hover { background: #3478bf; }
QPushButton:disabled { background: #374151; color: #8d97a8; }
QDoubleSpinBox, QSpinBox {
    background: #17202e;
    border: 1px solid #34445f;
    padding: 4px 28px 4px 4px;
    min-height: 22px;
}
QDoubleSpinBox::up-button, QSpinBox::up-button {
    subcontrol-origin: border; subcontrol-position: top right; width: 24px;
    border-left: 1px solid #34445f; border-bottom: 1px solid #34445f;
}
QDoubleSpinBox::down-button, QSpinBox::down-button {
    subcontrol-origin: border; subcontrol-position: bottom right; width: 24px;
    border-left: 1px solid #34445f;
}
QDoubleSpinBox::up-arrow, QSpinBox::up-arrow,
QDoubleSpinBox::down-arrow, QSpinBox::down-arrow { width: 8px; height: 8px; }
QDoubleSpinBox::up-button:hover, QSpinBox::up-button:hover,
QDoubleSpinBox::down-button:hover, QSpinBox::down-button:hover { background: #245f9e; }
QTableWidget, QTextBrowser { background: #111a27; border: 1px solid #34445f; }
QHeaderView::section { background: #1b293b; padding: 5px; border: 0; }
QProgressBar { border: 1px solid #34445f; border-radius: 4px; text-align: center; background: #111a27; }
QProgressBar::chunk { background: #3478bf; }
"""


class _ReliableSpinButtons:
    """Keep the line editor from covering the upper spin-button hit region."""

    _button_width_px = 28

    def _button_hit(self, event) -> bool:
        return event.button() == Qt.LeftButton and event.position().x() >= self.width() - self._button_width_px

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._button_hit(event):
            self.setFocus(Qt.MouseFocusReason)
            self.stepUp() if event.position().y() < self.height() / 2.0 else self.stepDown()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._button_hit(event):
            event.accept()
            return
        super().mouseReleaseEvent(event)


class ReliableDoubleSpinBox(_ReliableSpinButtons, QDoubleSpinBox):
    pass


class ReliableSpinBox(_ReliableSpinButtons, QSpinBox):
    pass


class OrbitForm(QGroupBox):
    def __init__(self, title: str, values: OrbitalElements) -> None:
        super().__init__(title)
        form = QFormLayout(self)
        self.a_km = self.make_spin(-2_000_000.0, 2_000_000.0, values.semi_major_axis_m / 1000.0, 3)
        self.eccentricity = self.make_spin(0.0, 20.0, values.eccentricity, 7)
        self.inclination_deg = self.make_spin(0.0, 180.0, values.inclination_deg, 4)
        self.raan_deg = self.make_spin(-3600.0, 3600.0, values.raan_deg, 4)
        self.argument_deg = self.make_spin(-3600.0, 3600.0, values.argument_of_periapsis_deg, 4)
        self.anomaly_deg = self.make_spin(-10000.0, 10000.0, values.true_anomaly_deg, 4)
        for label, widget in (
            ("Semi-major axis (km)", self.a_km),
            ("Eccentricity", self.eccentricity),
            ("Inclination (deg)", self.inclination_deg),
            ("RAAN (deg)", self.raan_deg),
            ("Argument of periapsis (deg)", self.argument_deg),
            ("True anomaly (deg)", self.anomaly_deg),
        ):
            form.addRow(label, widget)

    @staticmethod
    def make_spin(low: float, high: float, value: float, decimals: int) -> ReliableDoubleSpinBox:
        box = ReliableDoubleSpinBox()
        box.setRange(low, high)
        box.setDecimals(decimals)
        box.setValue(value)
        box.setSingleStep(0.1 if decimals >= 3 else 1.0)
        return box

    def value(self) -> OrbitalElements:
        return OrbitalElements(
            semi_major_axis_m=self.a_km.value() * 1000.0,
            eccentricity=self.eccentricity.value(),
            inclination_deg=self.inclination_deg.value(),
            raan_deg=self.raan_deg.value(),
            argument_of_periapsis_deg=self.argument_deg.value(),
            true_anomaly_deg=self.anomaly_deg.value(),
        )

    def set_value(self, values: OrbitalElements) -> None:
        self.a_km.setValue(values.semi_major_axis_m / 1000.0)
        self.eccentricity.setValue(values.eccentricity)
        self.inclination_deg.setValue(values.inclination_deg)
        self.raan_deg.setValue(values.raan_deg)
        self.argument_deg.setValue(values.argument_of_periapsis_deg)
        self.anomaly_deg.setValue(values.true_anomaly_deg)


class SpacecraftForm(QGroupBox):
    def __init__(self, title: str, spacecraft: Spacecraft) -> None:
        super().__init__(title)
        form = QFormLayout(self)
        self.dry_mass = OrbitForm.make_spin(0.001, 1e8, spacecraft.dry_mass_kg, 3)
        self.propellant = OrbitForm.make_spin(0.0, 1e8, spacecraft.propellant_mass_kg, 3)
        self.area = OrbitForm.make_spin(0.0, 1e6, spacecraft.area_m2, 3)
        self.drag_coefficient = OrbitForm.make_spin(0.0, 10.0, spacecraft.drag_coefficient, 3)
        self.thrust = OrbitForm.make_spin(0.0, 1e7, spacecraft.engine.thrust_n, 6)
        self.isp = OrbitForm.make_spin(0.001, 1e7, spacecraft.engine.specific_impulse_s, 2)
        for label, widget in (
            ("Dry mass (kg)", self.dry_mass),
            ("Propellant mass (kg)", self.propellant),
            ("Cross-sectional area (m²)", self.area),
            ("Drag coefficient", self.drag_coefficient),
            ("Engine thrust (N)", self.thrust),
            ("Specific impulse (s)", self.isp),
        ):
            form.addRow(label, widget)

    def value(self, name: str, orbit: OrbitalElements) -> Spacecraft:
        return Spacecraft(
            name=name,
            orbit=orbit,
            dry_mass_kg=self.dry_mass.value(),
            propellant_mass_kg=self.propellant.value(),
            area_m2=self.area.value(),
            drag_coefficient=self.drag_coefficient.value(),
            engine=EngineSpec(
                name=f"{name} engine",
                thrust_n=self.thrust.value(),
                specific_impulse_s=self.isp.value(),
            ),
        )

    def set_value(self, spacecraft: Spacecraft) -> None:
        self.dry_mass.setValue(spacecraft.dry_mass_kg)
        self.propellant.setValue(spacecraft.propellant_mass_kg)
        self.area.setValue(spacecraft.area_m2)
        self.drag_coefficient.setValue(spacecraft.drag_coefficient)
        self.thrust.setValue(spacecraft.engine.thrust_n)
        self.isp.setValue(spacecraft.engine.specific_impulse_s)


@dataclass
class ActiveTask:
    thread: QThread
    worker: SimulationWorker
    token: CancellationToken


class MainWindow(QMainWindow):
    request_close_when_idle = Signal()

    def __init__(self, *, plotter_factory=None, auto_run: bool = True) -> None:
        super().__init__()
        self.setWindowTitle("Orbit Interceptor — Milestone 1")
        self.resize(1600, 980)
        self.service = SimulationService()
        self.mission = default_mission()
        self.solution: TrajectorySolution | None = None
        self.active_task: ActiveTask | None = None
        self._close_when_idle = False
        self.target_actor = None
        self.chaser_actor = None
        if plotter_factory is None:
            from pyvistaqt import QtInteractor

            plotter_factory = QtInteractor
        self._plotter_factory = plotter_factory
        self._auto_run = auto_run

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_controls())
        splitter.addWidget(self._build_visualization())
        splitter.setSizes([500, 1100])
        self.setCentralWidget(splitter)
        self._set_mission(self.mission)
        self.statusBar().showMessage("Ready — press Run simulation to generate the chaser flight-path arc")
        self.request_close_when_idle.connect(self.close)
        if self._auto_run:
            QTimer.singleShot(0, self.run_simulation)

    def _build_controls(self) -> QWidget:
        self.tabs = QTabWidget()
        self.tabs.addTab(self._scenario_tab(), "Scenario")
        self.tabs.addTab(self._maneuver_tab(), "Maneuvers")
        self.tabs.addTab(self._learning_tab(), "Learn coordinates")
        self.tabs.addTab(self._results_tab(), "Results")
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.addWidget(self.tabs)
        return wrapper

    def _scenario_tab(self) -> QWidget:
        defaults = default_mission()
        self.target_orbit = OrbitForm("Target orbit", defaults.scenario.target.orbit)
        self.chaser_orbit = OrbitForm("Chaser orbit", defaults.scenario.chaser.orbit)
        self.target_spacecraft = SpacecraftForm("Target properties", defaults.scenario.target)
        self.chaser_spacecraft = SpacecraftForm("Chaser properties", defaults.scenario.chaser)

        physics = QGroupBox("Simulation")
        form = QFormLayout(physics)
        self.j2_checkbox = QCheckBox("Earth J2 oblateness")
        self.drag_checkbox = QCheckBox("Exponential atmospheric drag")
        self.duration_hours = OrbitForm.make_spin(0.01, 24_000.0, 8.0, 3)
        self.auto_intercept_checkbox = QCheckBox("Automatically target an intercept at the final epoch")
        self.match_velocity_checkbox = QCheckBox("Match target velocity at rendezvous")
        self.minimum_altitude_km = OrbitForm.make_spin(0.0, 100_000.0, 120.0, 2)
        self.sample_count = ReliableSpinBox()
        self.sample_count.setRange(50, 20_000)
        self.sample_count.setValue(900)
        form.addRow(self.j2_checkbox)
        form.addRow(self.drag_checkbox)
        form.addRow(self.auto_intercept_checkbox)
        form.addRow(self.match_velocity_checkbox)
        form.addRow("Minimum transfer altitude (km)", self.minimum_altitude_km)
        form.addRow("Duration / intercept time (hours)", self.duration_hours)
        form.addRow("Output samples", self.sample_count)
        self.auto_intercept_checkbox.toggled.connect(self._update_intercept_controls)

        run_button = QPushButton("Run simulation")
        run_button.clicked.connect(self.run_simulation)
        self.cancel_button = QPushButton("Cancel current run")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_simulation)
        load_button = QPushButton("Load mission JSON")
        load_button.clicked.connect(self.load_mission)
        save_button = QPushButton("Save mission JSON")
        save_button.clicked.connect(self.save_mission)
        button_row = QHBoxLayout()
        for button in (run_button, self.cancel_button, load_button, save_button):
            button_row.addWidget(button)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label = QLabel("Idle")

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(self.target_orbit)
        layout.addWidget(self.chaser_orbit)
        layout.addWidget(self.target_spacecraft)
        layout.addWidget(self.chaser_spacecraft)
        layout.addWidget(physics)
        layout.addLayout(button_row)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.progress_label)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        return scroll

    def _maneuver_tab(self) -> QWidget:
        self.burn_table = QTableWidget(0, 6)
        self.burn_table.setHorizontalHeaderLabels(["Time (s)", "Frame", "X / R", "Y / T", "Z / N", "Label"])
        self.burn_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        add_button = QPushButton("Add maneuver")
        add_button.clicked.connect(lambda: self._add_burn_row())
        remove_button = QPushButton("Remove selected maneuver")
        remove_button.clicked.connect(self._remove_selected_burn)
        run_button = QPushButton("Run maneuvered flight path")
        run_button.clicked.connect(self.run_simulation)
        explanation = QLabel(
            "The cyan line is the chaser's unforced osculating reference orbit. The thicker magenta line is the actual "
            "propagated flight path. When automatic intercept is enabled, the engine replaces the table with a targeted "
            "departure impulse and optional arrival velocity-match impulse. RTN means radial, along-track, and normal. "
            "Milestone 1 uses ideal impulses: mass and specific impulse determine propellant use, while thrust determines "
            "the reported full-thrust burn-duration estimate rather than changing the idealized arc."
        )
        explanation.setWordWrap(True)
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(explanation)
        layout.addWidget(self.burn_table)
        row = QHBoxLayout()
        row.addWidget(add_button)
        row.addWidget(remove_button)
        row.addWidget(run_button)
        layout.addLayout(row)
        return tab

    def _learning_tab(self) -> QWidget:
        browser = QTextBrowser()
        html = "<h2>Coordinate frames</h2>"
        for title, text in FRAME_GLOSSARY.items():
            html += f"<h3>{title}</h3><p>{text}</p>"
        html += (
            "<h3>Flight-path arc</h3><p>The reference orbit is the conic implied by the chaser's initial state. "
            "The flight path is the time history returned by the active propagation backend after maneuvers and perturbations. "
            "They should only coincide when no force or maneuver changes the path.</p>"
        )
        browser.setHtml(html)
        self.coordinate_table = QTableWidget(3, 7)
        self.coordinate_table.setHorizontalHeaderLabels(["State", "x / R", "y / T", "z / N", "vx", "vy", "vz"])
        self.coordinate_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.coordinate_table.verticalHeader().setVisible(False)
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(browser, 3)
        layout.addWidget(self.coordinate_table, 2)
        return tab

    def _results_tab(self) -> QWidget:
        self.result_summary = QTextBrowser()
        save_result = QPushButton("Save trajectory result (.npz)")
        save_result.clicked.connect(self.save_result)
        load_result = QPushButton("Load trajectory result (.npz)")
        load_result.clicked.connect(self.load_result)
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(self.result_summary)
        row = QHBoxLayout()
        row.addWidget(save_result)
        row.addWidget(load_result)
        layout.addLayout(row)
        return tab

    def _build_visualization(self) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        self.plotter = self._plotter_factory(wrapper)
        self.plotter.set_background("#080d16", top="#15243a")
        self.plotter.add_axes(line_width=2)
        earth = pv.Sphere(radius=R_EARTH / 1000.0, theta_resolution=96, phi_resolution=64)
        self.plotter.add_mesh(earth, color="#1e5f9f", smooth_shading=True, specular=0.25, name="Earth")
        atmosphere = pv.Sphere(radius=R_EARTH / 1000.0 * 1.012, theta_resolution=64, phi_resolution=48)
        self.plotter.add_mesh(atmosphere, color="#69b8ff", opacity=0.08, name="Atmosphere")
        layout.addWidget(self.plotter.interactor, 1)

        legend = QLabel(
            "Target reference orbit: amber thin  |  Chaser reference orbit: cyan thin  |  "
            "Target traveled path: amber thick  |  Chaser flight path: magenta thick"
        )
        legend.setWordWrap(True)
        layout.addWidget(legend)
        self.time_slider = QSlider(Qt.Horizontal)
        self.time_slider.setRange(0, 1000)
        self.time_slider.valueChanged.connect(self.update_animation)
        layout.addWidget(self.time_slider)
        self.time_label = QLabel("No trajectory loaded")
        layout.addWidget(self.time_label)
        return wrapper

    def _mission_from_ui(self) -> MissionDefinition:
        burns: list[Burn] = []
        for row in range(self.burn_table.rowCount()):
            cells = [self.burn_table.item(row, column) for column in range(6)]
            if any(cell is None for cell in cells):
                raise ValueError(f"Maneuver row {row + 1} is incomplete.")
            frame = cells[1].text().strip().upper()
            burns.append(
                Burn(
                    epoch_s=float(cells[0].text()),
                    frame=frame,
                    vector_m_s=np.array([float(cells[column].text()) for column in range(2, 5)]),
                    label=cells[5].text().strip() or f"Maneuver {row + 1}",
                )
            )
        burns.sort(key=lambda burn: burn.epoch_s)
        mission = MissionDefinition(
            name=self.mission.name,
            notes=self.mission.notes,
            scenario=Scenario(
                target=self.target_spacecraft.value("Target", self.target_orbit.value()),
                chaser=self.chaser_spacecraft.value("Chaser", self.chaser_orbit.value()),
                epoch_iso=self.mission.scenario.epoch_iso,
                force_model=ForceModel(j2=self.j2_checkbox.isChecked(), atmospheric_drag=self.drag_checkbox.isChecked()),
            ),
            simulation=SimulationConfig(
                duration_s=self.duration_hours.value() * 3600.0,
                samples=self.sample_count.value(),
                burns=burns,
                auto_intercept=self.auto_intercept_checkbox.isChecked(),
                match_target_velocity=self.match_velocity_checkbox.isChecked(),
                minimum_altitude_m=self.minimum_altitude_km.value() * 1000.0,
            ),
        )
        mission.validate()
        return mission

    def _set_mission(self, mission: MissionDefinition) -> None:
        self.mission = mission
        self.target_orbit.set_value(mission.scenario.target.orbit)
        self.chaser_orbit.set_value(mission.scenario.chaser.orbit)
        self.target_spacecraft.set_value(mission.scenario.target)
        self.chaser_spacecraft.set_value(mission.scenario.chaser)
        self.j2_checkbox.setChecked(mission.scenario.force_model.j2)
        self.drag_checkbox.setChecked(mission.scenario.force_model.atmospheric_drag)
        self.auto_intercept_checkbox.setChecked(mission.simulation.auto_intercept)
        self.match_velocity_checkbox.setChecked(mission.simulation.match_target_velocity)
        self.minimum_altitude_km.setValue(mission.simulation.minimum_altitude_m / 1000.0)
        self.duration_hours.setValue(mission.simulation.duration_s / 3600.0)
        self.sample_count.setValue(mission.simulation.samples)
        self.burn_table.setRowCount(0)
        for burn in mission.simulation.burns:
            self._add_burn_row(burn)
        self._update_intercept_controls(mission.simulation.auto_intercept)

    @Slot(bool)
    def _update_intercept_controls(self, enabled: bool) -> None:
        self.match_velocity_checkbox.setEnabled(enabled)
        self.minimum_altitude_km.setEnabled(enabled)
        self.burn_table.setEnabled(not enabled)

    def _add_burn_row(self, burn: Burn | None = None) -> None:
        burn = burn or Burn(1800.0, np.array([0.0, 10.0, 0.0]), "RTN", "New maneuver")
        row = self.burn_table.rowCount()
        self.burn_table.insertRow(row)
        values = [
            f"{burn.epoch_s:g}", burn.frame,
            f"{burn.vector_m_s[0]:g}", f"{burn.vector_m_s[1]:g}", f"{burn.vector_m_s[2]:g}", burn.label,
        ]
        for column, value in enumerate(values):
            self.burn_table.setItem(row, column, QTableWidgetItem(value))

    def _remove_selected_burn(self) -> None:
        rows = sorted({index.row() for index in self.burn_table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.burn_table.removeRow(row)

    @Slot()
    def run_simulation(self) -> None:
        if self.active_task is not None:
            QMessageBox.information(self, "Simulation running", "Cancel or wait for the current simulation before starting another.")
            return
        try:
            self.mission = self._mission_from_ui()
        except Exception as exc:
            QMessageBox.critical(self, "Invalid mission", str(exc))
            return

        token = CancellationToken()
        thread = QThread(self)
        thread.setObjectName("NativeTrajectoryPropagationThread")
        worker = SimulationWorker(self.service, self.mission, token)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.result_ready.connect(self._simulation_complete)
        worker.progress_changed.connect(self._update_progress)
        worker.failed.connect(self._simulation_failed)
        worker.cancelled.connect(self._simulation_cancelled)
        worker.finished.connect(thread.quit, Qt.DirectConnection)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._task_finished)
        self.active_task = ActiveTask(thread=thread, worker=worker, token=token)
        self.cancel_button.setEnabled(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Starting native propagation")
        self.statusBar().showMessage("Simulation running")
        thread.start()

    @Slot()
    def cancel_simulation(self) -> None:
        if self.active_task is not None:
            self.active_task.token.cancel()
            self.active_task.thread.requestInterruption()
            self.progress_label.setText("Cancellation requested")
            self.cancel_button.setEnabled(False)

    @Slot(int, str)
    def _update_progress(self, value: int, message: str) -> None:
        self.progress_bar.setValue(value)
        self.progress_label.setText(message)

    @Slot(object)
    def _simulation_complete(self, result: object) -> None:
        self.solution = result
        self._render_solution(result)
        self._update_result_summary()
        self.progress_bar.setValue(100)
        self.progress_label.setText("Complete")
        self.statusBar().showMessage("Trajectory complete — magenta arc is the propagated chaser flight path")

    @Slot(str)
    def _simulation_failed(self, traceback_text: str) -> None:
        self.progress_label.setText("Simulation failed")
        QMessageBox.critical(self, "Simulation failed", traceback_text)

    @Slot(str)
    def _simulation_cancelled(self, message: str) -> None:
        self.progress_label.setText(message)
        self.statusBar().showMessage(message)

    @Slot()
    def _task_finished(self) -> None:
        task = self.active_task
        self.active_task = None
        self.cancel_button.setEnabled(False)
        if task is not None:
            task.thread.deleteLater()
        if self._close_when_idle:
            self.request_close_when_idle.emit()

    def _render_solution(self, solution: TrajectorySolution) -> None:
        for name in (
            "Target reference orbit", "Chaser reference orbit", "Target traveled path", "Chaser flight path",
            "Target spacecraft", "Chaser spacecraft", "Departure marker", "Final target marker", "Final chaser marker",
            "Rendezvous marker",
        ):
            self.plotter.remove_actor(name, reset_camera=False)
        for index in range(100):
            self.plotter.remove_actor(f"Maneuver marker {index}", reset_camera=False)

        target_reference = sample_reference_path(
            self.mission.scenario.target, self.mission.simulation.duration_s, samples=700
        )
        chaser_reference = sample_reference_path(
            self.mission.scenario.chaser, self.mission.simulation.duration_s, samples=700
        )
        self.plotter.add_lines(
            target_reference / 1000.0, color="#9d7b3d", width=2, name="Target reference orbit", connected=True
        )
        self.plotter.add_lines(
            chaser_reference / 1000.0, color="#53d8fb", width=2, name="Chaser reference orbit", connected=True
        )
        self.plotter.add_lines(
            solution.target_position_eci_m / 1000.0,
            color="#ffbf47",
            width=4,
            name="Target traveled path",
            connected=True,
        )
        self.plotter.add_lines(
            solution.chaser_position_eci_m / 1000.0,
            color="#d36bff",
            width=6,
            name="Chaser flight path",
            connected=True,
        )

        self.target_actor = self.plotter.add_mesh(
            pv.Sphere(radius=42.0), color="#ffbf47", name="Target spacecraft"
        )
        self.chaser_actor = self.plotter.add_mesh(
            pv.Sphere(radius=42.0), color="#d36bff", name="Chaser spacecraft"
        )
        departure = solution.chaser_position_eci_m[0] / 1000.0
        self.plotter.add_mesh(pv.Sphere(radius=30.0, center=departure), color="#ffffff", name="Departure marker")
        self.plotter.add_mesh(
            pv.Sphere(radius=32.0, center=solution.target_position_eci_m[-1] / 1000.0),
            color="#ffbf47",
            name="Final target marker",
        )
        self.plotter.add_mesh(
            pv.Sphere(radius=32.0, center=solution.chaser_position_eci_m[-1] / 1000.0),
            color="#d36bff",
            name="Final chaser marker",
        )
        if solution.final_separation_m < 1_000.0:
            rendezvous_position = 0.5 * (solution.chaser_position_eci_m[-1] + solution.target_position_eci_m[-1]) / 1000.0
            self.plotter.add_mesh(
                pv.Sphere(radius=52.0, center=rendezvous_position),
                color="#73e2a7",
                opacity=0.55,
                name="Rendezvous marker",
            )
        for maneuver_index, maneuver_time in enumerate(solution.maneuver_times_s):
            state_index = solution.nearest_index(float(maneuver_time))
            self.plotter.add_mesh(
                pv.Sphere(radius=24.0, center=solution.chaser_position_eci_m[state_index] / 1000.0),
                color="#ffffff",
                name=f"Maneuver marker {maneuver_index}",
            )
        self.time_slider.setValue(0)
        self.update_animation(0)
        self.plotter.reset_camera()
        self.plotter.render()

    @Slot(int)
    def update_animation(self, slider_value: int) -> None:
        if self.solution is None:
            return
        index = min(
            self.solution.time_s.size - 1,
            int(round(slider_value / 1000.0 * (self.solution.time_s.size - 1))),
        )
        if self.target_actor is not None:
            self.target_actor.SetPosition(*(self.solution.target_position_eci_m[index] / 1000.0))
        if self.chaser_actor is not None:
            self.chaser_actor.SetPosition(*(self.solution.chaser_position_eci_m[index] / 1000.0))
        self.time_label.setText(
            f"Elapsed: {self.solution.time_s[index] / 3600.0:,.3f} h   |   "
            f"Separation: {np.linalg.norm(self.solution.chaser_position_eci_m[index] - self.solution.target_position_eci_m[index]) / 1000.0:,.3f} km"
        )
        self._update_coordinate_table(index)
        self.plotter.render()

    def _update_coordinate_table(self, index: int) -> None:
        if self.solution is None:
            return
        target = self.solution.target_states_eci[index]
        chaser = self.solution.chaser_states_eci[index]
        relative = eci_relative_to_rtn(chaser, target)
        rows = (
            ("Target ECI (km, km/s)", target / 1000.0),
            ("Chaser ECI (km, km/s)", chaser / 1000.0),
            ("Relative RTN (km, km/s)", relative / 1000.0),
        )
        for row, (label, values) in enumerate(rows):
            self.coordinate_table.setItem(row, 0, QTableWidgetItem(label))
            for column, value in enumerate(values, start=1):
                self.coordinate_table.setItem(row, column, QTableWidgetItem(f"{value:,.6f}"))

    def _update_result_summary(self) -> None:
        if self.solution is None:
            return
        total_delta_v = float(np.linalg.norm(self.solution.maneuver_delta_v_eci_m_s, axis=1).sum()) if self.solution.maneuver_times_s.size else 0.0
        burn_rows_parts: list[str] = []
        for item in self.solution.metadata.get("burn_performance", []):
            duration = item.get("estimated_full_thrust_duration_s")
            duration_text = "unavailable" if duration is None else f"{float(duration):,.3f} s"
            burn_rows_parts.append(
                f"<li>{item.get('label', 'Maneuver')}: Δv {float(item.get('delta_v_m_s', 0.0)):,.3f} m/s, "
                f"propellant {float(item.get('propellant_used_kg', 0.0)):,.3f} kg, "
                f"estimated full-thrust duration {duration_text}</li>"
            )
        burn_rows = "".join(burn_rows_parts)
        intercept_status = "Automatically targeted rendezvous" if self.solution.metadata.get("intercept_planned") else "Manual maneuver propagation"
        self.result_summary.setHtml(
            f"<h2>{self.mission.name}</h2>"
            f"<p><b>Mode:</b> {intercept_status}</p>"
            f"<p><b>Backend:</b> {self.solution.metadata.get('backend', 'unknown')}</p>"
            f"<p><b>Duration:</b> {self.solution.duration_s / 3600.0:,.3f} h</p>"
            f"<p><b>Output samples:</b> {self.solution.time_s.size:,}</p>"
            f"<p><b>Maneuvers:</b> {self.solution.maneuver_times_s.size}</p>"
            f"<p><b>Total impulsive Δv:</b> {total_delta_v:,.6f} m/s</p>"
            f"<p><b>Propellant used:</b> {self.solution.metadata.get('propellant_used_kg', 0.0):,.6f} kg</p>"
            f"<p><b>Final separation:</b> {self.solution.final_separation_m:,.6f} m</p>"
            f"<p><b>Final relative speed:</b> {self.solution.final_relative_speed_m_s:,.9f} m/s</p>"
            f"<ul>{burn_rows}</ul>"
            "<p><b>Model note:</b> Milestone 1 uses ideal impulsive maneuvers. Thrust changes the estimated burn duration, "
            "while mass and specific impulse change propellant use. A later finite-thrust milestone will make thrust and mass "
            "alter the trajectory itself.</p>"
            "<p>The magenta polyline is built directly from every chaser position in this saved result.</p>"
        )

    @Slot()
    def save_mission(self) -> None:
        try:
            mission = self._mission_from_ui()
        except Exception as exc:
            QMessageBox.critical(self, "Invalid mission", str(exc))
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save mission", "mission.json", "Mission JSON (*.json)")
        if path:
            mission.save(path)

    @Slot()
    def load_mission(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load mission", "", "Mission JSON (*.json)")
        if not path:
            return
        try:
            self._set_mission(MissionDefinition.load(path))
        except Exception as exc:
            QMessageBox.critical(self, "Could not load mission", str(exc))

    @Slot()
    def save_result(self) -> None:
        if self.solution is None:
            QMessageBox.information(self, "No result", "Run a simulation before saving a trajectory result.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save trajectory", "trajectory_result.npz", "Trajectory result (*.npz)")
        if path:
            if not path.lower().endswith(".npz"):
                path += ".npz"
            self.solution.save_npz(path)

    @Slot()
    def load_result(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load trajectory", "", "Trajectory result (*.npz)")
        if not path:
            return
        try:
            self.solution = TrajectorySolution.load_npz(path)
            self._render_solution(self.solution)
            self._update_result_summary()
        except Exception as exc:
            QMessageBox.critical(self, "Could not load result", str(exc))

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self.active_task is not None and self.active_task.thread.isRunning():
            self._close_when_idle = True
            self.active_task.token.cancel()
            self.active_task.thread.requestInterruption()
            self.progress_label.setText("Closing after the active simulation stops safely")
            self.statusBar().showMessage("Cancelling active simulation before closing")
            if not self.active_task.thread.wait(10_000):
                event.ignore()
                return
            self.active_task = None
        try:
            self.plotter.close()
        finally:
            event.accept()


def launch() -> int:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Orbit Interceptor")
    app.setStyleSheet(APP_STYLE)
    window = MainWindow()
    window.showMaximized()
    return app.exec()
