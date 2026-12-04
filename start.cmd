@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "VIEWER_PY=.venv\Scripts\python.exe"
if exist "%VIEWER_PY%" goto check_install
where py >nul 2>&1
if errorlevel 1 goto use_python
py -3 -m venv .venv
if errorlevel 1 goto failed
goto check_install
:use_python
python -m venv .venv
if errorlevel 1 goto failed
:check_install
"%VIEWER_PY%" -c "from PySide6 import QtWidgets; from importlib.metadata import version; assert version('PySide6-Essentials') == '6.11.1'" >nul 2>&1
if not errorlevel 1 goto launch
"%VIEWER_PY%" -m pip install .
if errorlevel 1 goto failed
:launch
set "PYTHONPATH=%CD%\src"
start "" ".venv\Scripts\pythonw.exe" -m macviewer
if errorlevel 1 goto failed
popd
exit /b 0
:failed
echo MacViewer could not start. Check that Python 3.10-3.14 x64 is installed.
pause
popd
exit /b 1
