"""Aplicación principal FastAPI del Servidor STU BUAP."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from servidor.base_datos import fabrica_sesiones, inicializar_tablas
from servidor.configuracion import configuracion
from servidor.datos_iniciales import cargar_datos_iniciales
from servidor.panel.enrutador import enrutador as enrutador_panel
from servidor.rutas_api import (
    abordaje,
    administracion,
    autenticacion,
    boletos,
    pagos,
    rutas,
    tiempo_real,
)

CARPETA_ESTATICOS = Path(__file__).resolve().parent / "panel" / "estaticos"


@asynccontextmanager
async def ciclo_vida(_aplicacion: FastAPI):
    """Inicializa tablas SQLite WAL / PostgreSQL y datos iniciales al arrancar el servidor."""
    await inicializar_tablas()
    async with fabrica_sesiones() as sesion:
        await cargar_datos_iniciales(sesion)
    yield


def crear_aplicacion() -> FastAPI:
    """Construye y configura la instancia principal de FastAPI."""
    instancia = FastAPI(
        title=configuracion.nombre_aplicacion,
        version=configuracion.version,
        description=(
            "API REST transaccional en español, orientada a eventos y Panel Operativo en tiempo real "
            "para el Sistema de Transporte Universitario BUAP (HU-01 a HU-11)."
        ),
        lifespan=ciclo_vida,
    )

    origenes = (
        ["*"]
        if configuracion.origenes_cors == "*"
        else [o.strip() for o in configuracion.origenes_cors.split(",")]
    )
    instancia.add_middleware(
        CORSMiddleware,
        allow_origins=origenes,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @instancia.middleware("http")
    async def agregar_cabeceras_seguridad(peticion, llamar_siguiente):
        respuesta = await llamar_siguiente(peticion)
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return respuesta

    instancia.mount("/estaticos", StaticFiles(directory=str(CARPETA_ESTATICOS)), name="estaticos")

    @instancia.get("/salud", tags=["Estado del Servidor"])
    async def verificar_salud():
        return {"ok": True, "servicio": configuracion.nombre_aplicacion, "version": configuracion.version}

    instancia.include_router(enrutador_panel)
    instancia.include_router(autenticacion.enrutador)
    instancia.include_router(pagos.enrutador)
    instancia.include_router(rutas.enrutador)
    instancia.include_router(boletos.enrutador)
    instancia.include_router(abordaje.enrutador)
    instancia.include_router(administracion.enrutador)
    instancia.include_router(tiempo_real.enrutador)
    return instancia


aplicacion = crear_aplicacion()
