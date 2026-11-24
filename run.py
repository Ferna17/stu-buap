"""Punto de entrada para iniciar el servidor STU BUAP y el Dashboard en tiempo real."""

import argparse
import os
import threading
import time
import webbrowser

os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")

import uvicorn

from app.config import settings


def _abrir_navegador_en_segundo_plano(url: str) -> None:
    def _tarea() -> None:
        time.sleep(1.5)
        webbrowser.open(url)

    hilo = threading.Thread(target=_tarea, daemon=True)
    hilo.start()


def main() -> None:
    parser = argparse.ArgumentParser(description="Inicia el Servidor STU BUAP y su Dashboard.")
    parser.add_argument("--host", default=settings.host, help="IP local (por defecto 127.0.0.1)")
    parser.add_argument("--lan", action="store_true", help="Escuchar en 0.0.0.0 para conectar un celular en Wi-Fi")
    parser.add_argument("--port", type=int, default=settings.port, help="Puerto HTTP (por defecto 8000)")
    parser.add_argument("--no-reload", action="store_true", help="Desactivar autoreload (recomendado para demos)")
    parser.add_argument("--open", action="store_true", help="Abrir el Dashboard automáticamente en el navegador")
    args = parser.parse_args()

    bind_host = "0.0.0.0" if args.lan else args.host
    url_dashboard = f"http://127.0.0.1:{args.port}/dashboard"
    url_docs = f"http://127.0.0.1:{args.port}/docs"

    print("\n============================================================")
    print("  STU BUAP — Servidor Operativo y Dashboard en Tiempo Real")
    print(f"  Dashboard:   {url_dashboard}")
    print(f"  API Swagger: {url_docs}")
    if bind_host == "0.0.0.0":
        print(f"  Red LAN:     activo en 0.0.0.0:{args.port} (usa la IP Wi-Fi desde Android)")
    print("============================================================\n", flush=True)

    if args.open:
        _abrir_navegador_en_segundo_plano(url_dashboard)

    uvicorn.run(
        "app.main:app",
        host=bind_host,
        port=args.port,
        reload=not args.no_reload,
    )


if __name__ == "__main__":
    main()
