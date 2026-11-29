@echo off
setlocal DisableDelayedExpansion
set "testPython=%~dp0..\.venv\Scripts\pythonw.exe"
set "testScript=%~dp0synthetic_window.py"
if not exist "%testPython%" (
    echo The project Python environment is missing. Ask for setup help.
    pause
    exit /b 1
)
start "" "%testPython%" -I "%testScript%"
