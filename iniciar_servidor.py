"""Punto de entrada para iniciar el Servidor STU BUAP y el Panel Operativo en tiempo real."""

import argparse
import os
import threading
import time
import webbrowser

# Permite ejecutar SQLAlchemy en modo Python puro cuando Windows Application Control restringe .pyd externos
os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")

import uvicorn

from servidor.configuracion import configuracion


def _abrir_navegador_en_segundo_plano(url: str) -> None:
    """Abre el Panel Operativo automáticamente después de que Uvicorn levante el puerto."""

    def _tarea() -> None:
        time.sleep(1.5)
        webbrowser.open(url)

    hilo = threading.Thread(target=_tarea, daemon=True)
    hilo.start()


def main() -> None:
    analizador = argparse.ArgumentParser(description="Inicia el Servidor STU BUAP y su Panel Operativo.")
    analizador.add_argument("--anfitrion", default=configuracion.anfitrion, help="IP local (por defecto 127.0.0.1)")
    analizador.add_argument("--red-local", action="store_true", help="Escuchar en 0.0.0.0 para conectar un celular en Wi-Fi")
    analizador.add_argument("--puerto", type=int, default=configuracion.puerto, help="Puerto HTTP (por defecto 8000)")
    analizador.add_argument("--sin-recarga", action="store_true", help="Desactivar recarga automática (ideal para demostraciones)")
    analizador.add_argument("--abrir", action="store_true", help="Abrir el Panel automáticamente en Chrome")
    argumentos = analizador.parse_args()

    direccion_enlace = "0.0.0.0" if argumentos.red_local else argumentos.anfitrion
    url_panel = f"http://127.0.0.1:{argumentos.puerto}/panel"
    url_docs = f"http://127.0.0.1:{argumentos.puerto}/docs"

    print("\n============================================================")
    print("  STU BUAP — Servidor Operativo y Panel en Tiempo Real")
    print(f"  Panel Web:   {url_panel}")
    print(f"  API Swagger: {url_docs}")
    print(f"  Base datos:  {configuracion.url_base_datos}")
    if direccion_enlace == "0.0.0.0":
        print(f"  Red Wi-Fi:   activo en 0.0.0.0:{argumentos.puerto} (usa la IP Wi-Fi desde Android)")
    print("============================================================\n", flush=True)

    if argumentos.abrir:
        _abrir_navegador_en_segundo_plano(url_panel)

    uvicorn.run(
        "servidor.principal:aplicacion",
        host=direccion_enlace,
        port=argumentos.puerto,
        reload=not argumentos.sin_recarga,
    )


if __name__ == "__main__":
    main()
