@echo off
setlocal EnableExtensions

REM Change to the directory where this script lives
cd /d "%~dp0"

echo ============================================================
echo   Enrollix - Course Registration Agentic Workflow Launcher
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment ^(.venv^)...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment. Ensure Python 3.10+ is on PATH.
        pause
        exit /b 1
    )
) else (
    echo [1/4] Virtual environment ^(.venv^) found.
)

".venv\Scripts\python.exe" -c "import streamlit, dotenv, pytest" >nul 2>&1
if errorlevel 1 (
    echo [2/4] Installing dependencies from requirements.txt...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: Dependency installation failed.
        pause
        exit /b 1
    )
) else (
    echo [2/4] Dependencies already installed.
)

echo [3/4] Initializing SQLite database ^(course_registration.db^)...
".venv\Scripts\python.exe" database.py
if errorlevel 1 (
    echo ERROR: Database initialization failed.
    pause
    exit /b 1
)

echo [4/4] Starting Enrollix Streamlit application...
echo.
".venv\Scripts\python.exe" -m streamlit run app.py %*
if errorlevel 1 (
    echo.
    echo Enrollix exited with an error.
    pause
    exit /b 1
)

endlocal
