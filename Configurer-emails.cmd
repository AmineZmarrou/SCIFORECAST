@echo off
setlocal
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Installez d'abord l'environnement Python du backend.
  pause
  exit /b 1
)
"backend\.venv\Scripts\python.exe" "backend\scripts\configure_smtp.py"
if errorlevel 1 pause
