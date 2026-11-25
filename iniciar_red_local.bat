@echo off
cd /d "%~dp0"
set DISABLE_SQLALCHEMY_CEXT_RUNTIME=1

echo ====================================================================
echo   STU BUAP - Servidor en Red Local (Wi-Fi) + Panel Operativo
echo ====================================================================
echo Direcciones IPv4 detectadas en esta PC (usa una en tu celular Android):
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4"') do (
    for /f "tokens=* delims= " %%b in ("%%a") do echo   - http://%%b:8000
)
echo.
echo Panel Operativo en esta PC: http://127.0.0.1:8000/panel
echo ====================================================================
echo.

".venv\Scripts\python.exe" iniciar_servidor.py --red-local --sin-recarga --abrir
pause
