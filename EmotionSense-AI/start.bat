@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo   EmotionSense AI - Local Development
echo ==========================================
if not exist ".venv\Scripts\python.exe" (
  echo Creating isolated Python environment...
  py -3.10 -m venv .venv
  if errorlevel 1 py -m venv .venv
  if errorlevel 1 python -m venv .venv
  if errorlevel 1 (
    echo ERROR: Python could not create the virtual environment. Install 64-bit Python 3.10 or 3.11 with the py launcher or on PATH.
    pause
    exit /b 1
  )
)
set "PY=.venv\Scripts\python.exe"
if not exist ".env" copy .env.example .env >nul
%PY% ensure_secret.py
if errorlevel 1 (
  echo ERROR: Could not initialize .env / SECRET_KEY.
  pause
  exit /b 1
)
if not exist "database" mkdir database

echo Checking core application dependencies...
%PY% -c "import fastapi,uvicorn,sqlalchemy" >nul 2>&1
if errorlevel 1 (
  echo Installing core dependencies. This does not install PyTorch or model weights.
  %PY% -m pip install -r requirements-core.txt
  if errorlevel 1 (
    echo Retrying package installation with trusted PyPI hosts due to local SSL certificate errors...
    %PY% -m pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements-core.txt
  )
)
%PY% -c "import fastapi,uvicorn,sqlalchemy" >nul 2>&1
if errorlevel 1 (
  echo ERROR: Core dependencies are still missing. Check internet / SSL and rerun this file.
  pause
  exit /b 1
)
echo Starting EmotionSense AI at http://127.0.0.1:8000
echo API documentation: http://127.0.0.1:8000/docs
%PY% -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
pause
