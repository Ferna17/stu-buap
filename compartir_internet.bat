@echo off
cd /d "%~dp0"
set DISABLE_SQLALCHEMY_CEXT_RUNTIME=1

set "CF_EXE=cloudflared"
where cloudflared >nul 2>&1
if errorlevel 1 (
    if exist "C:\Program Files (x86)\cloudflared\cloudflared.exe" (
        set "CF_EXE=C:\Program Files (x86)\cloudflared\cloudflared.exe"
    ) else if exist "C:\Program Files\cloudflared\cloudflared.exe" (
        set "CF_EXE=C:\Program Files\cloudflared\cloudflared.exe"
    ) else (
        echo [AVISO] No se encontro cloudflared instalado.
        echo Instalalo con: winget install --id Cloudflare.cloudflared
        pause
        exit /b 1
    )
)

echo ====================================================================
echo   STU BUAP — Servidor en tu Laptop + Enlace Publico HTTPS
echo ====================================================================
echo 1) Iniciando servidor local en http://127.0.0.1:8000/panel ...
start "Servidor STU BUAP" cmd /k "cd /d "%~dp0" && set DISABLE_SQLALCHEMY_CEXT_RUNTIME=1 && .venv\Scripts\python.exe iniciar_servidor.py --sin-recarga --abrir"

timeout /t 3 /nobreak >nul
echo.
echo 2) Abriendo tunel HTTPS por Internet (Cloudflare Tunnel)...
echo    Copia el enlace https://xxxxx.trycloudflare.com que aparecera abajo
echo    y agregale /panel para abrirlo desde otro celular o ciudad.
echo    (No cierres estas ventanas mientras pruebes con tu hermano)
echo ====================================================================
echo.
"%CF_EXE%" tunnel --url http://127.0.0.1:8000
pause
