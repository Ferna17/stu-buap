@echo off
cd /d "%~dp0"
set DISABLE_SQLALCHEMY_CEXT_RUNTIME=1
echo Iniciando Servidor STU BUAP en http://127.0.0.1:8000/dashboard ...
".venv\Scripts\python.exe" run.py --no-reload --open
pause
