"""Aplicación principal FastAPI del Servidor STU BUAP."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.dashboard.router import router as dashboard_router
from app.database import async_session_factory, inicializar_tablas
from app.routers import abordaje, admin, auth, boletos, pagos, rutas, ws
from app.seed import seed_initial_data

STATIC_DIR = Path(__file__).resolve().parent / "dashboard" / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Inicializa tablas SQLite WAL / PostgreSQL y datos iniciales de forma idempotente."""
    await inicializar_tablas()
    async with async_session_factory() as session:
        await seed_initial_data(session)
    yield


def create_app() -> FastAPI:
    """Construye y configura la aplicación FastAPI."""
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=(
            "API REST transaccional, orientada a eventos y Dashboard en tiempo real "
            "para el Sistema de Transporte Universitario BUAP (HU-01 a HU-11)."
        ),
        lifespan=lifespan,
    )

    origenes = ["*"] if settings.cors_origins == "*" else [o.strip() for o in settings.cors_origins.split(",")]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origenes,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def agregar_cabeceras_seguridad(request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/health", tags=["Salud"])
    async def health_check():
        return {"ok": True, "servicio": settings.app_name, "version": settings.version}

    app.include_router(dashboard_router)
    app.include_router(auth.router)
    app.include_router(pagos.router)
    app.include_router(rutas.router)
    app.include_router(boletos.router)
    app.include_router(abordaje.router)
    app.include_router(admin.router)
    app.include_router(ws.router)
    return app


app = create_app()
