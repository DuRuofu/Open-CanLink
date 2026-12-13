@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto setup
"%PY%" -c "import serial, PySide6.QtWidgets" 2>nul
if not errorlevel 1 goto launch

:setup
echo Preparing Open-CanLink...
where uv >nul 2>&1
if errorlevel 1 goto python
uv sync --locked --no-dev --inexact || goto failed
goto launch

:python
py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>nul
if errorlevel 1 goto checkpath
py -3 -m venv .venv || goto failed
goto install

:checkpath
python -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>nul
if errorlevel 1 goto missing
python -m venv .venv || goto failed

:install
"%PY%" -m pip install pyserial==3.5 PySide6==6.9.1 || goto failed

:launch
if not exist ".venv\Scripts\pythonw.exe" goto console
"%PY%" -c "import main" || goto failed
start "" ".venv\Scripts\pythonw.exe" main.py || goto failed
popd
exit /b 0

:console
"%PY%" main.py || goto failed
popd
exit /b 0

:missing
echo Please install uv or Python 3.12 or later and try again.
:failed
echo Open-CanLink failed. See the message above.
popd
pause
exit /b 1
