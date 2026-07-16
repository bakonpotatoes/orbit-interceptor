from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_github_ready_files_exist():
    required = [
        "README.md",
        "CHANGELOG.md",
        "LICENSE",
        "CONTRIBUTING.md",
        ".gitignore",
        ".github/workflows/tests.yml",
        "pyproject.toml",
        "setup_windows.bat",
        "run_app.bat",
        "examples/milestone2_lambert_demo.json",
        "examples/milestone2_manual_plan.json",
    ]
    for relative in required:
        assert (ROOT / relative).is_file(), relative


def test_gui_contract_contains_named_thread_flight_path_and_milestone2_controls():
    source = (ROOT / "src/orbit_interceptor/gui/main_window.py").read_text(encoding="utf-8")
    assert 'thread.setObjectName("NativeTrajectoryPropagationThread")' in source
    assert 'name="Chaser flight path"' in source
    assert "window.showMaximized()" in source
    assert "def closeEvent" in source
    assert "QScrollArea" in source
    assert "Copy solution to manual editor" in source
    assert "Propagate manual maneuver plan" in source
    assert 'name="Comparison flight path"' in source


def test_engine_layer_does_not_import_qt_or_pyvista():
    engine_paths = list((ROOT / "src/orbit_interceptor/core").glob("*.py"))
    engine_paths += list((ROOT / "src/orbit_interceptor/propagation").glob("*.py"))
    engine_paths += list((ROOT / "src/orbit_interceptor/services").glob("*.py"))
    for path in engine_paths:
        source = path.read_text(encoding="utf-8")
        assert "PySide6" not in source, path
        lowered = source.lower()
        assert "import pyvista" not in lowered, path
        assert "from pyvista" not in lowered, path


def test_linux_ui_ci_installs_egl_runtime():
    workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    assert "libegl1" in workflow
    assert "libgl1" in workflow
    assert "libxkbcommon-x11-0" in workflow


def test_numpy_constraint_avoids_known_vtk_numpy_25_warning():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"numpy>=1.26,<2.5"' in pyproject
    assert "vtkmodules.util.numpy_support" in pyproject
