@echo off
setlocal
cd /d "%~dp0"

echo Orbit Interceptor Milestone 1 setup
echo ------------------------------------

py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 goto use312
py -3.11 -c "import sys" >nul 2>&1
if not errorlevel 1 goto use311
python -c "import sys; assert (3,11) <= sys.version_info[:2] < (3,13)" >nul 2>&1
if not errorlevel 1 goto usepython

echo ERROR: Python 3.11 or 3.12 was not found.
echo Install one of those versions, then run this file again.
pause
exit /b 1

:use312
set "PYCOMMAND=py -3.12"
goto create

:use311
set "PYCOMMAND=py -3.11"
goto create

:usepython
set "PYCOMMAND=python"

:create
echo Using %PYCOMMAND%
%PYCOMMAND% -m venv .venv
if errorlevel 1 goto failed
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto failed
python -m pip install -e ".[full]"
if errorlevel 1 goto failed
python -m pytest -m "not ui"
if errorlevel 1 goto failed
set "QT_QPA_PLATFORM=offscreen"
set "ORBIT_INTERCEPTOR_UI_TEST=1"
python -m pytest tests\test_ui_optional.py
if errorlevel 1 goto failed
set "QT_QPA_PLATFORM="
set "ORBIT_INTERCEPTOR_UI_TEST="

echo.
echo Installation, core tests, and non-rendering GUI contract tests completed successfully.
echo Run run_app.bat to start the GUI.
pause
exit /b 0

:failed
echo.
echo Setup failed. Review the error shown above.
pause
exit /b 1
