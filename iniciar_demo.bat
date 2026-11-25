@echo off
cd /d "%~dp0"
set DISABLE_SQLALCHEMY_CEXT_RUNTIME=1
echo Iniciando Servidor STU BUAP en http://127.0.0.1:8000/panel ...
".venv\Scripts\python.exe" iniciar_servidor.py --sin-recarga --abrir
pause
