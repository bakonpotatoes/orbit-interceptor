"""PySide6/PyVista interface for Milestone 2 rendezvous design and comparison."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyvista as pv
from PySide6.QtCore import QEvent, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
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
from orbit_interceptor.services import SimulationService, compare_trajectories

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
        self.setWindowTitle("Orbit Interceptor — Milestone 2")
        self.resize(1600, 980)
        self.service = SimulationService()
        self.mission = default_mission()
        self.solution: TrajectorySolution | None = None
        self.baseline_solution: TrajectorySolution | None = None
        self.baseline_label = "Baseline"
        self.active_task: ActiveTask | None = None
        self._close_when_idle = False
        self._syncing_maneuver_mode = False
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
        self.tabs.addTab(self._comparison_tab(), "Compare")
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
        tab = QWidget()
        layout = QVBoxLayout(tab)

        mode_group = QGroupBox("Maneuver mode")
        mode_form = QFormLayout(mode_group)
        self.maneuver_mode_combo = QComboBox()
        self.maneuver_mode_combo.addItem("Automatic Lambert rendezvous", True)
        self.maneuver_mode_combo.addItem("Manual maneuver plan", False)
        self.maneuver_mode_combo.currentIndexChanged.connect(self._maneuver_mode_changed)
        mode_form.addRow("Active mode", self.maneuver_mode_combo)
        layout.addWidget(mode_group)

        self.automatic_group = QGroupBox("Automatic Lambert solution")
        automatic_layout = QVBoxLayout(self.automatic_group)
        automatic_form = QFormLayout()
        self.intercept_departure_hours = OrbitForm.make_spin(0.0, 24_000.0, 0.0, 4)
        self.intercept_branch_combo = QComboBox()
        self.intercept_branch_combo.addItem("Automatic: lowest Δv", "AUTO")
        self.intercept_branch_combo.addItem("Short-way branch", "SHORT")
        self.intercept_branch_combo.addItem("Long-way branch", "LONG")
        self.intercept_direction_combo = QComboBox()
        self.intercept_direction_combo.addItem("Automatic from initial motion", "AUTO")
        self.intercept_direction_combo.addItem("Prograde", "PROGRADE")
        self.intercept_direction_combo.addItem("Retrograde", "RETROGRADE")
        automatic_form.addRow("Departure coast time (hours)", self.intercept_departure_hours)
        automatic_form.addRow("Lambert branch", self.intercept_branch_combo)
        automatic_form.addRow("Transfer direction", self.intercept_direction_combo)
        automatic_layout.addLayout(automatic_form)
        self.auto_solution_table = QTableWidget(0, 9)
        self.auto_solution_table.setHorizontalHeaderLabels(
            ["Time (s)", "Frame", "X", "Y", "Z", "Δv (m/s)", "Propellant (kg)", "Burn time (s)", "Label"]
        )
        self.auto_solution_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.auto_solution_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.auto_solution_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.auto_solution_table.horizontalHeader().setStretchLastSection(True)
        automatic_layout.addWidget(self.auto_solution_table)
        auto_buttons = QHBoxLayout()
        solve_button = QPushButton("Solve automatic rendezvous")
        solve_button.clicked.connect(self.run_automatic_intercept)
        self.copy_auto_button = QPushButton("Copy solution to manual editor")
        self.copy_auto_button.setEnabled(False)
        self.copy_auto_button.clicked.connect(self.copy_automatic_solution_to_manual)
        auto_buttons.addWidget(solve_button)
        auto_buttons.addWidget(self.copy_auto_button)
        automatic_layout.addLayout(auto_buttons)
        layout.addWidget(self.automatic_group)

        self.manual_group = QGroupBox("Manual impulsive maneuver plan")
        manual_layout = QVBoxLayout(self.manual_group)
        self.burn_table = QTableWidget(0, 8)
        self.burn_table.setHorizontalHeaderLabels(
            ["Enabled", "Time (s)", "Frame", "X / R", "Y / T", "Z / N", "Δv (m/s)", "Label"]
        )
        self.burn_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.burn_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.burn_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.burn_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.burn_table.horizontalHeader().setStretchLastSection(True)
        manual_layout.addWidget(self.burn_table)
        manual_buttons = QHBoxLayout()
        self.add_burn_button = QPushButton("Add maneuver")
        self.add_burn_button.clicked.connect(self.add_manual_maneuver)
        self.duplicate_burn_button = QPushButton("Duplicate selected")
        self.duplicate_burn_button.clicked.connect(self._duplicate_selected_burn)
        self.remove_burn_button = QPushButton("Remove selected")
        self.remove_burn_button.clicked.connect(self._remove_selected_burn)
        self.run_manual_button = QPushButton("Propagate manual maneuver plan")
        self.run_manual_button.clicked.connect(self.run_manual_plan)
        for button in (
            self.add_burn_button,
            self.duplicate_burn_button,
            self.remove_burn_button,
            self.run_manual_button,
        ):
            manual_buttons.addWidget(button)
        manual_layout.addLayout(manual_buttons)
        layout.addWidget(self.manual_group)

        explanation = QLabel(
            "Automatic mode calculates a departure burn and optional arrival velocity match, then displays them in the "
            "read-only solution table. Copying the solution switches to manual mode, where every maneuver can be enabled, "
            "timed, expressed in ECI or RTN, edited, duplicated, removed, and re-propagated. Milestone 2 still uses ideal "
            "impulses; finite-duration electric thrust is reserved for the low-thrust milestone."
        )
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(tab)
        return scroll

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

    def _comparison_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        explanation = QLabel(
            "Save any completed trajectory as the baseline, then run another automatic or manual plan. The baseline arc "
            "appears in green while the active trajectory remains magenta. The table reports candidate-minus-baseline "
            "differences, so negative Δv or propellant values indicate an improvement."
        )
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        self.comparison_table = QTableWidget(3, 8)
        self.comparison_table.setVerticalHeaderLabels(["Baseline", "Current", "Current − baseline"])
        self.comparison_table.setHorizontalHeaderLabels(
            [
                "Duration (h)",
                "Total Δv (m/s)",
                "Propellant (kg)",
                "Rendezvous separation (m)",
                "Rendezvous speed (m/s)",
                "Final separation (m)",
                "Final speed (m/s)",
                "Label",
            ]
        )
        self.comparison_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.comparison_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.comparison_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.comparison_table)
        buttons = QHBoxLayout()
        set_baseline = QPushButton("Set current trajectory as baseline")
        set_baseline.clicked.connect(self.set_current_as_baseline)
        load_baseline = QPushButton("Load baseline result")
        load_baseline.clicked.connect(self.load_baseline_result)
        clear_baseline = QPushButton("Clear baseline")
        clear_baseline.clicked.connect(self.clear_baseline)
        buttons.addWidget(set_baseline)
        buttons.addWidget(load_baseline)
        buttons.addWidget(clear_baseline)
        layout.addLayout(buttons)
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
            "Target traveled path: amber thick  |  Chaser flight path: magenta thick  |  "
            "Comparison baseline: green"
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

    def _manual_burns_from_table(self) -> list[Burn]:
        burns: list[Burn] = []
        for row in range(self.burn_table.rowCount()):
            enabled = self.burn_table.cellWidget(row, 0)
            time_box = self.burn_table.cellWidget(row, 1)
            frame_box = self.burn_table.cellWidget(row, 2)
            component_boxes = [self.burn_table.cellWidget(row, column) for column in range(3, 6)]
            label_box = self.burn_table.cellWidget(row, 7)
            if any(widget is None for widget in [time_box, frame_box, *component_boxes, label_box]):
                raise ValueError(f"Maneuver row {row + 1} is incomplete.")
            burns.append(
                Burn(
                    epoch_s=float(time_box.value()),
                    frame=str(frame_box.currentData()),
                    vector_m_s=np.asarray([box.value() for box in component_boxes], dtype=float),
                    label=label_box.text().strip() or f"Maneuver {row + 1}",
                    enabled=enabled.isChecked() if enabled is not None else True,
                )
            )
        burns.sort(key=lambda burn: burn.epoch_s)
        return burns

    def _mission_from_ui(self) -> MissionDefinition:
        duration_s = self.duration_hours.value() * 3600.0
        departure_s = self.intercept_departure_hours.value() * 3600.0
        if self.auto_intercept_checkbox.isChecked() and departure_s >= duration_s:
            raise ValueError("Automatic departure time must occur before the final intercept time.")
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
                duration_s=duration_s,
                samples=self.sample_count.value(),
                burns=self._manual_burns_from_table(),
                auto_intercept=self.auto_intercept_checkbox.isChecked(),
                match_target_velocity=self.match_velocity_checkbox.isChecked(),
                minimum_altitude_m=self.minimum_altitude_km.value() * 1000.0,
                intercept_departure_s=departure_s,
                intercept_branch=str(self.intercept_branch_combo.currentData()),
                intercept_direction=str(self.intercept_direction_combo.currentData()),
            ),
        )
        mission.validate()
        return mission

    @staticmethod
    def _set_combo_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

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
        self.intercept_departure_hours.setValue(mission.simulation.intercept_departure_s / 3600.0)
        self._set_combo_data(self.intercept_branch_combo, mission.simulation.intercept_branch)
        self._set_combo_data(self.intercept_direction_combo, mission.simulation.intercept_direction)
        self.sample_count.setValue(mission.simulation.samples)
        self.burn_table.setRowCount(0)
        for burn in mission.simulation.burns:
            self._add_burn_row(burn)
        self.auto_solution_table.setRowCount(0)
        self.copy_auto_button.setEnabled(False)
        self._update_intercept_controls(mission.simulation.auto_intercept)

    @Slot(int)
    def _maneuver_mode_changed(self, _index: int) -> None:
        if self._syncing_maneuver_mode:
            return
        self.auto_intercept_checkbox.setChecked(bool(self.maneuver_mode_combo.currentData()))

    @Slot(bool)
    def _update_intercept_controls(self, enabled: bool) -> None:
        self._syncing_maneuver_mode = True
        try:
            desired_index = self.maneuver_mode_combo.findData(enabled)
            if desired_index >= 0 and desired_index != self.maneuver_mode_combo.currentIndex():
                self.maneuver_mode_combo.setCurrentIndex(desired_index)
        finally:
            self._syncing_maneuver_mode = False
        self.match_velocity_checkbox.setEnabled(enabled)
        self.minimum_altitude_km.setEnabled(enabled)
        self.intercept_departure_hours.setEnabled(enabled)
        self.intercept_branch_combo.setEnabled(enabled)
        self.intercept_direction_combo.setEnabled(enabled)
        self.manual_group.setEnabled(not enabled)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        row = watched.property("maneuver_row") if hasattr(watched, "property") else None
        if row is not None and event.type() in {QEvent.MouseButtonPress, QEvent.FocusIn}:
            row = int(row)
            if 0 <= row < self.burn_table.rowCount():
                self.burn_table.setCurrentCell(row, 6)
                self.burn_table.selectRow(row)
        return super().eventFilter(watched, event)

    def _make_maneuver_spin(self, low: float, high: float, value: float, decimals: int = 6) -> ReliableDoubleSpinBox:
        box = ReliableDoubleSpinBox()
        box.setRange(low, high)
        box.setDecimals(decimals)
        box.setSingleStep(1.0 if decimals <= 3 else 0.1)
        box.setValue(value)
        box.valueChanged.connect(lambda _value: self._refresh_manual_magnitudes())
        box.installEventFilter(self)
        return box

    def _refresh_manual_row_properties(self) -> None:
        for row in range(self.burn_table.rowCount()):
            for column in (0, 1, 2, 3, 4, 5, 7):
                widget = self.burn_table.cellWidget(row, column)
                if widget is not None:
                    widget.setProperty("maneuver_row", row)

    @Slot()
    def _refresh_manual_magnitudes(self) -> None:
        for row in range(self.burn_table.rowCount()):
            components = [self.burn_table.cellWidget(row, column) for column in range(3, 6)]
            if any(component is None for component in components):
                continue
            magnitude = float(np.linalg.norm([component.value() for component in components]))
            item = self.burn_table.item(row, 6)
            if item is None:
                item = QTableWidgetItem()
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.burn_table.setItem(row, 6, item)
            item.setText(f"{magnitude:,.6f}")

    def _add_burn_row(self, burn: Burn | None = None, *, enabled: bool | None = None) -> None:
        default_time = min(1800.0, max(0.0, self.duration_hours.value() * 1800.0))
        burn = burn or Burn(default_time, np.array([0.0, 10.0, 0.0]), "RTN", "New maneuver")
        enabled = burn.enabled if enabled is None else enabled
        row = self.burn_table.rowCount()
        self.burn_table.insertRow(row)

        enabled_box = QCheckBox()
        enabled_box.setChecked(enabled)
        enabled_box.installEventFilter(self)
        self.burn_table.setCellWidget(row, 0, enabled_box)

        time_box = self._make_maneuver_spin(0.0, 100_000_000.0, burn.epoch_s, 3)
        self.burn_table.setCellWidget(row, 1, time_box)

        frame_box = QComboBox()
        frame_box.addItem("RTN", "RTN")
        frame_box.addItem("ECI", "ECI")
        self._set_combo_data(frame_box, burn.frame)
        frame_box.installEventFilter(self)
        self.burn_table.setCellWidget(row, 2, frame_box)

        for column, component in enumerate(burn.vector_m_s, start=3):
            self.burn_table.setCellWidget(row, column, self._make_maneuver_spin(-1_000_000.0, 1_000_000.0, float(component)))

        magnitude_item = QTableWidgetItem()
        magnitude_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        self.burn_table.setItem(row, 6, magnitude_item)

        label_box = QLineEdit(burn.label)
        label_box.installEventFilter(self)
        self.burn_table.setCellWidget(row, 7, label_box)
        self._refresh_manual_row_properties()
        self._refresh_manual_magnitudes()
        self.burn_table.setCurrentCell(row, 6)
        self.burn_table.selectRow(row)

    @Slot()
    def add_manual_maneuver(self) -> None:
        self.maneuver_mode_combo.setCurrentIndex(self.maneuver_mode_combo.findData(False))
        self._add_burn_row()

    def _selected_manual_rows(self) -> list[int]:
        rows = {index.row() for index in self.burn_table.selectionModel().selectedRows()}
        if not rows and self.burn_table.currentRow() >= 0:
            rows.add(self.burn_table.currentRow())
        return sorted(rows)

    @Slot()
    def _duplicate_selected_burn(self) -> None:
        rows = self._selected_manual_rows()
        if not rows:
            QMessageBox.information(self, "No maneuver selected", "Select a maneuver row before duplicating it.")
            return
        copies = []
        all_burns = []
        for row in range(self.burn_table.rowCount()):
            enabled_widget = self.burn_table.cellWidget(row, 0)
            burn = self._manual_burn_from_row(row)
            all_burns.append((burn, enabled_widget.isChecked() if enabled_widget is not None else True))
        for row in rows:
            burn, enabled = all_burns[row]
            copies.append(
                (
                    Burn(
                        burn.epoch_s,
                        burn.vector_m_s.copy(),
                        burn.frame,
                        f"{burn.label} copy",
                        enabled=enabled,
                    ),
                    enabled,
                )
            )
        for burn, enabled in copies:
            self._add_burn_row(burn, enabled=enabled)

    def _manual_burn_from_row(self, row: int) -> Burn:
        time_box = self.burn_table.cellWidget(row, 1)
        frame_box = self.burn_table.cellWidget(row, 2)
        component_boxes = [self.burn_table.cellWidget(row, column) for column in range(3, 6)]
        label_box = self.burn_table.cellWidget(row, 7)
        if any(widget is None for widget in [time_box, frame_box, *component_boxes, label_box]):
            raise ValueError(f"Maneuver row {row + 1} is incomplete.")
        return Burn(
            epoch_s=float(time_box.value()),
            frame=str(frame_box.currentData()),
            vector_m_s=np.asarray([box.value() for box in component_boxes], dtype=float),
            label=label_box.text().strip() or f"Maneuver {row + 1}",
            enabled=(self.burn_table.cellWidget(row, 0).isChecked() if self.burn_table.cellWidget(row, 0) else True),
        )

    @Slot()
    def _remove_selected_burn(self) -> None:
        rows = self._selected_manual_rows()
        if not rows:
            QMessageBox.information(self, "No maneuver selected", "Select one or more maneuver rows before removing them.")
            return
        for row in reversed(rows):
            self.burn_table.removeRow(row)
        self._refresh_manual_row_properties()
        self._refresh_manual_magnitudes()

    def _burns_from_solution(self, solution: TrajectorySolution) -> list[Burn]:
        maneuvers = solution.metadata.get("maneuvers", [])
        if maneuvers:
            return [Burn.from_dict(item) for item in maneuvers]
        labels = list(solution.metadata.get("burn_labels", []))
        return [
            Burn(
                float(epoch),
                np.asarray(delta_v, dtype=float),
                "ECI",
                labels[index] if index < len(labels) else f"Maneuver {index + 1}",
            )
            for index, (epoch, delta_v) in enumerate(
                zip(solution.maneuver_times_s, solution.maneuver_delta_v_eci_m_s, strict=True)
            )
        ]

    def _populate_automatic_solution_table(self, solution: TrajectorySolution) -> None:
        burns = self._burns_from_solution(solution)
        performance = list(solution.metadata.get("burn_performance", []))
        self.auto_solution_table.setRowCount(0)
        for row, burn in enumerate(burns):
            self.auto_solution_table.insertRow(row)
            perf = performance[row] if row < len(performance) else {}
            duration = perf.get("estimated_full_thrust_duration_s")
            values = [
                f"{burn.epoch_s:,.3f}",
                burn.frame,
                f"{burn.vector_m_s[0]:,.6f}",
                f"{burn.vector_m_s[1]:,.6f}",
                f"{burn.vector_m_s[2]:,.6f}",
                f"{float(perf.get('delta_v_m_s', np.linalg.norm(burn.vector_m_s))):,.6f}",
                f"{float(perf.get('propellant_used_kg', 0.0)):,.6f}",
                "Unavailable" if duration is None else f"{float(duration):,.3f}",
                burn.label,
            ]
            for column, value in enumerate(values):
                self.auto_solution_table.setItem(row, column, QTableWidgetItem(value))
        self.copy_auto_button.setEnabled(bool(burns))

    @Slot()
    def copy_automatic_solution_to_manual(self) -> None:
        if self.solution is None or not self.solution.metadata.get("intercept_planned"):
            QMessageBox.information(self, "No automatic solution", "Run an automatic rendezvous before copying its maneuvers.")
            return
        burns = self._burns_from_solution(self.solution)
        self.maneuver_mode_combo.setCurrentIndex(self.maneuver_mode_combo.findData(False))
        self.burn_table.setRowCount(0)
        for burn in burns:
            self._add_burn_row(burn)
        self.statusBar().showMessage("Automatic burns copied to the editable manual maneuver plan")

    @Slot()
    def run_automatic_intercept(self) -> None:
        self.maneuver_mode_combo.setCurrentIndex(self.maneuver_mode_combo.findData(True))
        self.run_simulation()

    @Slot()
    def run_manual_plan(self) -> None:
        self.maneuver_mode_combo.setCurrentIndex(self.maneuver_mode_combo.findData(False))
        self.run_simulation()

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
        if result.metadata.get("intercept_planned"):
            self._populate_automatic_solution_table(result)
        self._update_result_summary()
        self._update_comparison_table()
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
            "Rendezvous marker", "Comparison flight path",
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
        if self.baseline_solution is not None:
            self.plotter.add_lines(
                self.baseline_solution.chaser_position_eci_m / 1000.0,
                color="#73e2a7",
                width=3,
                name="Comparison flight path",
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
        rendezvous_index = solution.rendezvous_index
        if solution.rendezvous_separation_m < 1_000.0:
            rendezvous_position = (
                0.5
                * (solution.chaser_position_eci_m[rendezvous_index] + solution.target_position_eci_m[rendezvous_index])
                / 1000.0
            )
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
        intercept_planned = bool(self.solution.metadata.get("intercept_planned"))
        intercept_status = "Automatically targeted Lambert rendezvous" if intercept_planned else "Manual maneuver propagation"
        design_details = ""
        if intercept_planned:
            design_details = (
                f"<p><b>Departure time:</b> {float(self.solution.metadata.get('intercept_departure_time_s', 0.0)) / 3600.0:,.4f} h</p>"
                f"<p><b>Transfer time:</b> {float(self.solution.metadata.get('intercept_transfer_time_s', self.solution.duration_s)) / 3600.0:,.4f} h</p>"
                f"<p><b>Lambert solution:</b> {self.solution.metadata.get('intercept_direction', 'unknown')}, "
                f"{self.solution.metadata.get('intercept_branch', 'unknown')}</p>"
            )
        self.result_summary.setHtml(
            f"<h2>{self.mission.name}</h2>"
            f"<p><b>Mode:</b> {intercept_status}</p>"
            f"<p><b>Backend:</b> {self.solution.metadata.get('backend', 'unknown')}</p>"
            f"<p><b>Duration:</b> {self.solution.duration_s / 3600.0:,.3f} h</p>"
            f"{design_details}"
            f"<p><b>Output samples:</b> {self.solution.time_s.size:,}</p>"
            f"<p><b>Maneuvers:</b> {self.solution.maneuver_times_s.size}</p>"
            f"<p><b>Total impulsive Δv:</b> {self.solution.total_delta_v_m_s:,.6f} m/s</p>"
            f"<p><b>Propellant used:</b> {self.solution.propellant_used_kg:,.6f} kg</p>"
            f"<p><b>Rendezvous separation:</b> {self.solution.rendezvous_separation_m:,.6f} m</p>"
            f"<p><b>Rendezvous relative speed:</b> {self.solution.rendezvous_relative_speed_m_s:,.9f} m/s</p>"
            f"<p><b>Final separation:</b> {self.solution.final_separation_m:,.6f} m</p>"
            f"<p><b>Final relative speed:</b> {self.solution.final_relative_speed_m_s:,.9f} m/s</p>"
            f"<ul>{burn_rows}</ul>"
            "<p><b>Model note:</b> Milestone 2 uses ideal impulsive maneuvers. Thrust changes the estimated burn duration, "
            "while mass and specific impulse change propellant use. Continuous electric thrust is introduced in a later milestone.</p>"
            "<p>The magenta polyline is built directly from every chaser position in this result. A saved comparison baseline "
            "is rendered in green.</p>"
        )

    def _metric_values(self, solution: TrajectorySolution, label: str) -> list[str]:
        return [
            f"{solution.duration_s / 3600.0:,.6f}",
            f"{solution.total_delta_v_m_s:,.6f}",
            f"{solution.propellant_used_kg:,.6f}",
            f"{solution.rendezvous_separation_m:,.6f}",
            f"{solution.rendezvous_relative_speed_m_s:,.9f}",
            f"{solution.final_separation_m:,.6f}",
            f"{solution.final_relative_speed_m_s:,.9f}",
            label,
        ]

    def _set_comparison_row(self, row: int, values: list[str]) -> None:
        for column, value in enumerate(values):
            self.comparison_table.setItem(row, column, QTableWidgetItem(value))

    def _update_comparison_table(self) -> None:
        self.comparison_table.clearContents()
        if self.baseline_solution is not None:
            self._set_comparison_row(0, self._metric_values(self.baseline_solution, self.baseline_label))
        if self.solution is not None:
            current_label = "Automatic Lambert" if self.solution.metadata.get("intercept_planned") else "Manual plan"
            self._set_comparison_row(1, self._metric_values(self.solution, current_label))
        if self.baseline_solution is None or self.solution is None:
            return
        comparison = compare_trajectories(
            self.baseline_solution,
            self.solution,
            baseline_label=self.baseline_label,
            candidate_label="Current",
        )
        delta_values = [
            f"{comparison.delta('duration_s') / 3600.0:+,.6f}",
            f"{comparison.delta('total_delta_v_m_s'):+,.6f}",
            f"{comparison.delta('propellant_used_kg'):+,.6f}",
            f"{comparison.delta('rendezvous_separation_m'):+,.6f}",
            f"{comparison.delta('rendezvous_relative_speed_m_s'):+,.9f}",
            f"{comparison.delta('final_separation_m'):+,.6f}",
            f"{comparison.delta('final_relative_speed_m_s'):+,.9f}",
            "Candidate minus baseline",
        ]
        self._set_comparison_row(2, delta_values)

    @Slot()
    def set_current_as_baseline(self) -> None:
        if self.solution is None:
            QMessageBox.information(self, "No current trajectory", "Run or load a trajectory before setting a baseline.")
            return
        self.baseline_solution = self.solution
        self.baseline_label = (
            "Automatic Lambert" if self.solution.metadata.get("intercept_planned") else "Manual plan"
        )
        self._update_comparison_table()
        self._render_solution(self.solution)
        self.statusBar().showMessage("Current trajectory saved as the green comparison baseline")

    @Slot()
    def clear_baseline(self) -> None:
        self.baseline_solution = None
        self.baseline_label = "Baseline"
        self._update_comparison_table()
        if self.solution is not None:
            self._render_solution(self.solution)

    @Slot()
    def load_baseline_result(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load baseline trajectory", "", "Trajectory result (*.npz)")
        if not path:
            return
        try:
            self.baseline_solution = TrajectorySolution.load_npz(path)
            self.baseline_label = Path(path).stem
            self._update_comparison_table()
            if self.solution is not None:
                self._render_solution(self.solution)
        except Exception as exc:
            QMessageBox.critical(self, "Could not load baseline", str(exc))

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
            if self.solution.metadata.get("intercept_planned"):
                self._populate_automatic_solution_table(self.solution)
            self._update_result_summary()
            self._update_comparison_table()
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
