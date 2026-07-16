@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The local environment is missing. Run setup_windows.bat first.
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
orbit-interceptor-simulate examples\milestone2_lambert_demo.json --output results\milestone2_lambert_demo_result.npz
pause
