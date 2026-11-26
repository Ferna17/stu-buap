"""Aplicación principal FastAPI del Servidor STU BUAP con endurecimiento defensivo."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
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
from servidor.seguridad.limitador_peticiones import limitador_peticiones

CARPETA_ESTATICOS = Path(__file__).resolve().parent / "panel" / "estaticos"

_RUTAS_LIMITE_ESTRICTO = (
    "/api/v1/autenticacion/ingresar",
    "/api/v1/autenticacion/registrar",
    "/api/v1/pagos/webhook-bancario",
    "/api/v1/abordaje/validar",
)


def _obtener_ip_cliente(peticion: Request) -> str:
    """Extrae la IP real del cliente respetando cabeceras de Cloudflare Tunnel."""
    cf_ip = peticion.headers.get("cf-connecting-ip")
    if cf_ip:
        return cf_ip.strip()
    if peticion.client and peticion.client.host:
        return peticion.client.host
    return "desconocida"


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
            "para el Sistema de Transporte Universitario BUAP."
        ),
        lifespan=ciclo_vida,
    )

    es_comodin = configuracion.origenes_cors.strip() == "*"
    origenes = ["*"] if es_comodin else [o.strip() for o in configuracion.origenes_cors.split(",") if o.strip()]
    instancia.add_middleware(
        CORSMiddleware,
        allow_origins=origenes,
        allow_credentials=not es_comodin,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Spei-Secret",
            "X-Dispositivo-Id",
            "X-Dispositivo-Modelo",
        ],
    )

    @instancia.middleware("http")
    async def proteger_peticiones(peticion: Request, llamar_siguiente):
        # 1. Límite máximo de tamaño de cuerpo para evitar ataques de saturación de memoria
        tamano_cabecera = peticion.headers.get("content-length")
        if tamano_cabecera and tamano_cabecera.isdigit():
            if int(tamano_cabecera) > configuracion.tamano_maximo_cuerpo_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"ok": False, "mensaje": "La petición excede el tamaño máximo permitido (64 KB)."},
                )

        if peticion.method in ("POST", "PUT", "PATCH"):
            cuerpo = await peticion.body()
            if len(cuerpo) > configuracion.tamano_maximo_cuerpo_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"ok": False, "mensaje": "La petición excede el tamaño máximo permitido (64 KB)."},
                )

        # 2. Control de frecuencia por dirección IP (defensa contra fuerza bruta)
        ruta = peticion.url.path
        if ruta.startswith("/api/v1/"):
            ip = _obtener_ip_cliente(peticion)
            if ruta in _RUTAS_LIMITE_ESTRICTO:
                permitido, espera = limitador_peticiones.verificar(
                    f"estricto:{ruta}:{ip}",
                    configuracion.limite_peticiones_auth_por_minuto,
                )
            else:
                permitido, espera = limitador_peticiones.verificar(
                    f"general:{ip}",
                    configuracion.limite_peticiones_general_por_minuto,
                )
            if not permitido:
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(espera)},
                    content={
                        "ok": False,
                        "mensaje": "Demasiadas peticiones desde esta dirección. Intenta nuevamente en unos segundos.",
                    },
                )

        respuesta = await llamar_siguiente(peticion)

        # 3. Cabeceras defensivas HTTP (CSP estricta para el panel; compatible con /docs Swagger)
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        respuesta.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        if ruta.startswith("/estaticos/"):
            respuesta.headers["Cache-Control"] = "no-cache, must-revalidate"
        if not ruta.startswith(("/docs", "/redoc", "/openapi.json")):
            respuesta.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; connect-src 'self' ws: wss:; object-src 'none'; base-uri 'self'",
            )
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
