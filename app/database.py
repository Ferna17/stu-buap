"""Motor asíncrono SQLAlchemy 2.0, optimización SQLite WAL y control transaccional ACID."""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import weakref

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    """Clase base declarativa para todas las tablas ORM de STU BUAP."""


def _es_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def crear_motor_y_fabrica(database_url: str) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Crea un motor asíncrono optimizado (WAL para SQLite o pool para PostgreSQL)."""
    es_sqlite = _es_sqlite(database_url)
    kwargs: dict = {"echo": False, "future": True}
    if es_sqlite:
        kwargs["connect_args"] = {"timeout": 30}
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20

    motor = create_async_engine(database_url, **kwargs)

    if es_sqlite:

        @event.listens_for(motor.sync_engine, "connect")
        def _configurar_pragmas_sqlite(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.execute("PRAGMA temp_store=MEMORY;")
            cursor.close()

    fabrica = async_sessionmaker(
        bind=motor,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return motor, fabrica


engine, async_session_factory = crear_motor_y_fabrica(settings.database_url)

# Candado de escritura por event loop para serializar mutaciones críticas en SQLite
# sin errores de "database is locked" ni conflictos entre event loops en pruebas.
_sqlite_locks_por_loop: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
    weakref.WeakKeyDictionary()
)


def _obtener_sqlite_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _sqlite_locks_por_loop.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _sqlite_locks_por_loop[loop] = lock
    return lock


@asynccontextmanager
async def candado_escritura_critica(session: AsyncSession) -> AsyncGenerator[None, None]:
    """Serializa mutaciones de asientos/saldo en SQLite; PostgreSQL usa FOR UPDATE."""
    dialecto = session.bind.dialect.name if session.bind is not None else "sqlite"
    if dialecto == "sqlite":
        async with _obtener_sqlite_lock():
            yield
    else:
        yield


def aplicar_bloqueo_fila(stmt, session: AsyncSession):
    """Aplica SELECT ... FOR UPDATE cuando el motor lo soporta (ej. PostgreSQL)."""
    dialecto = session.bind.dialect.name if session.bind is not None else "sqlite"
    if dialecto != "sqlite":
        return stmt.with_for_update()
    return stmt


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependencia FastAPI que entrega una sesión asíncrona por petición."""
    async with async_session_factory() as session:
        yield session


async def inicializar_tablas(motor: AsyncEngine | None = None) -> None:
    """Crea todas las tablas e índices si aún no existen."""
    target_engine = motor or engine
    # Importar entidades para registrar metadatos antes de create_all
    import app.models.entities  # noqa: F401

    async with target_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if target_engine.dialect.name == "sqlite":
            await conn.execute(text("PRAGMA journal_mode=WAL;"))
            await conn.execute(text("PRAGMA foreign_keys=ON;"))
