@echo off
title DM-MC02 Studio
cd /d "%~dp0"

set "PY=%~dp0venv\Scripts\python.exe"
set "PIP=%~dp0venv\Scripts\pip.exe"

echo ============================================
echo   DM-MC02 Studio - Development Mode
echo ============================================
echo.

if not exist "%PY%" (
    echo [ERROR] Virtual env not found.
    echo Run: python -m venv venv
    echo Then: venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

echo [INFO] Checking dependencies...
"%PY%" -c "import PySide6, pyqtgraph, serial, numpy" >nul 2>&1
if errorlevel 1 (
    echo [WARN] Dependencies missing, installing...
    "%PIP%" install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies
        pause
        exit /b 1
    )
)

echo [INFO] Starting DM-MC02 Studio...
echo.
"%PY%" main.py
pause
