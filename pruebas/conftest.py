"""Configuración de fixtures aislados en SQLite WAL para la suite funcional y adversarial."""

import os

os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")
os.environ["MODO_PRUEBAS"] = "1"

from pathlib import Path
from typing import AsyncGenerator

import httpx
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import crear_motor_y_fabrica, inicializar_tablas, obtener_sesion
from servidor.configuracion import configuracion
from servidor.datos_iniciales import cargar_datos_iniciales
from servidor.eventos.gestor_dispositivos import gestor_dispositivos
from servidor.principal import crear_aplicacion
from servidor.seguridad.limitador_peticiones import limitador_peticiones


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
async def aplicacion_prueba(fabrica_bd):
    """Instancia aislada de FastAPI conectada a la BD temporal de la prueba."""
    limitador_peticiones.reiniciar()
    limitador_peticiones.activo = True
    gestor_dispositivos.reiniciar()
    app_instancia = crear_aplicacion()

    async def _reemplazar_sesion() -> AsyncGenerator[AsyncSession, None]:
        async with fabrica_bd() as sesion:
            yield sesion

    app_instancia.dependency_overrides[obtener_sesion] = _reemplazar_sesion
    try:
        yield app_instancia
    finally:
        app_instancia.dependency_overrides.clear()
        limitador_peticiones.reiniciar()
        gestor_dispositivos.reiniciar()


@pytest_asyncio.fixture
async def cliente(aplicacion_prueba) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Cliente HTTP ASGI conectado a la aplicación aislada."""
    transporte = httpx.ASGITransport(app=aplicacion_prueba)
    async with httpx.AsyncClient(transport=transporte, base_url="http://pruebas") as cliente_http:
        yield cliente_http


async def obtener_token(cliente: httpx.AsyncClient, correo: str, matricula: str, contrasena: str) -> str:
    """Inicia sesión con un usuario de prueba y devuelve su token JWT."""
    respuesta = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": correo, "matricula": matricula, "contrasena": contrasena},
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["token"]


async def obtener_cabeceras_admin(cliente: httpx.AsyncClient) -> dict[str, str]:
    """Inicia sesión como administrador y devuelve la cabecera Authorization Bearer."""
    token = await obtener_token(
        cliente,
        "admin.stu@correo.buap.mx",
        "999000111",
        configuracion.contrasena_admin_inicial,
    )
    return {"Authorization": f"Bearer {token}"}
