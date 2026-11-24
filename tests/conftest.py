"""Fixtures aislados por prueba con SQLite WAL temporal y cliente HTTP ASGI."""

import os

os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")

from pathlib import Path
from typing import AsyncGenerator

import httpx
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import crear_motor_y_fabrica, get_db, inicializar_tablas
from app.main import create_app
from app.seed import seed_initial_data


@pytest_asyncio.fixture
async def db_fabrica(tmp_path: Path):
    """Crea una base de datos SQLite WAL aislada e inicializada por cada prueba."""
    db_file = tmp_path / "test_stu_buap.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    motor, fabrica = crear_motor_y_fabrica(db_url)
    await inicializar_tablas(motor)
    async with fabrica() as session:
        await seed_initial_data(session)
    try:
        yield fabrica
    finally:
        await motor.dispose()


@pytest_asyncio.fixture
async def client(db_fabrica) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Cliente AsyncClient ASGI conectado a la BD temporal de la prueba."""
    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with db_fabrica() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
    app.dependency_overrides.clear()


async def obtener_token(client: httpx.AsyncClient, correo: str, matricula: str, contrasena: str) -> str:
    """Helper para autenticar un usuario existente y extraer su JWT."""
    res = await client.post(
        "/api/v1/auth/login",
        json={"correo": correo, "matricula": matricula, "contrasena": contrasena},
    )
    assert res.status_code == 200, res.text
    return res.json()["token"]
