@echo off
title DM-MC02 Studio - Build
cd /d "%~dp0"

set "PY=%~dp0venv\Scripts\python.exe"
set "PIP=%~dp0venv\Scripts\pip.exe"

echo ============================================
echo   DM-MC02 Studio - Build EXE
echo ============================================
echo.

if not exist "%PY%" (
    echo [ERROR] Virtual env not found.
    echo Run: python -m venv venv
    echo Then: venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

echo [1/3] Checking dependencies...
"%PY%" -c "import PySide6, pyqtgraph, serial, numpy, PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo [WARN] Dependencies missing, installing...
    "%PIP%" install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies
        pause
        exit /b 1
    )
)

echo [2/3] Cleaning old builds...
if exist "dist" rmdir /s /q "dist"
if exist "build" rmdir /s /q "build"

echo [3/3] Building with PyInstaller...
echo.

"%PY%" -m PyInstaller ^
    --name="DM-MC02_Studio" ^
    --onefile ^
    --windowed ^
    --clean ^
    --add-data="resources;resources" ^
    --hidden-import=PySide6.QtSerialPort ^
    --hidden-import=pyqtgraph ^
    --hidden-import=numpy ^
    main.py

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed!
    pause
    exit /b 1
)

echo.
echo ============================================
echo   Build success!
echo   Output: dist\DM-MC02_Studio.exe
echo ============================================
echo.

for %%A in ("dist\DM-MC02_Studio.exe") do echo   Size: %%~zA bytes
echo.
pause
