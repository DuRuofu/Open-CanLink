@echo off
setlocal
pushd "%~dp0" || exit /b 1
".venv\Scripts\python.exe" -c "import PyInstaller, PIL, PySide6, serial" 2>nul
if errorlevel 1 goto uv
".venv\Scripts\python.exe" tools\build.py %* || goto failed
goto done
:uv
uv run --locked --group dev python tools\build.py %* || goto failed
:done
popd
exit /b 0
:failed
echo Build failed. Install uv and check the output above.
popd
pause
exit /b 1
