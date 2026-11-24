"""Configuración de fixtures aislados en SQLite WAL para la suite de pruebas."""

import os

os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")

from pathlib import Path
from typing import AsyncGenerator

import httpx
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import crear_motor_y_fabrica, inicializar_tablas, obtener_sesion
from servidor.datos_iniciales import cargar_datos_iniciales
from servidor.principal import crear_aplicacion


@pytest_asyncio.fixture
async def fabrica_bd(tmp_path: Path):
    """Crea una base de datos SQLite WAL limpia e inicializada por cada prueba."""
    archivo_bd = tmp_path / "prueba_stu_buap.db"
    url_bd = f"sqlite+aiosqlite:///{archivo_bd.as_posix()}"
    motor_prueba, fabrica = crear_motor_y_fabrica(url_bd)
    await inicializar_tablas(motor_prueba)
    async with fabrica() as sesion:
        await cargar_datos_iniciales(sesion)
    try:
        yield fabrica
    finally:
        await motor_prueba.dispose()


@pytest_asyncio.fixture
async def cliente(fabrica_bd) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Cliente HTTP ASGI conectado a la base de datos temporal de la prueba."""
    aplicacion_prueba = crear_aplicacion()

    async def _reemplazar_sesion() -> AsyncGenerator[AsyncSession, None]:
        async with fabrica_bd() as sesion:
            yield sesion

    aplicacion_prueba.dependency_overrides[obtener_sesion] = _reemplazar_sesion
    transporte = httpx.ASGITransport(app=aplicacion_prueba)
    async with httpx.AsyncClient(transport=transporte, base_url="http://pruebas") as cliente_http:
        yield cliente_http
    aplicacion_prueba.dependency_overrides.clear()


async def obtener_token(cliente: httpx.AsyncClient, correo: str, matricula: str, contrasena: str) -> str:
    """Inicia sesión con un usuario de prueba y devuelve su token JWT."""
    respuesta = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": correo, "matricula": matricula, "contrasena": contrasena},
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["token"]
