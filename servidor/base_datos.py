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

from servidor.configuracion import configuracion


class Base(DeclarativeBase):
    """Clase base declarativa para todas las tablas ORM de STU BUAP."""


def _es_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def crear_motor_y_fabrica(url_base_datos: str) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Crea el motor asíncrono optimizado (modo WAL en SQLite o pool en PostgreSQL)."""
    es_sqlite = _es_sqlite(url_base_datos)
    argumentos: dict = {"echo": False, "future": True}
    if es_sqlite:
        argumentos["connect_args"] = {"timeout": 30}
    else:
        argumentos["pool_pre_ping"] = True
        argumentos["pool_size"] = 10
        argumentos["max_overflow"] = 20

    motor_creado = create_async_engine(url_base_datos, **argumentos)

    if es_sqlite:

        @event.listens_for(motor_creado.sync_engine, "connect")
        def _configurar_pragmas_sqlite(conexion_dbapi, _registro) -> None:
            cursor = conexion_dbapi.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.execute("PRAGMA temp_store=MEMORY;")
            cursor.close()

    fabrica = async_sessionmaker(
        bind=motor_creado,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return motor_creado, fabrica


motor, fabrica_sesiones = crear_motor_y_fabrica(configuracion.url_base_datos)

# Candado de escritura por bucle de eventos para serializar mutaciones críticas en SQLite
# sin errores de "database is locked" ni conflictos entre pruebas asíncronas.
_candados_sqlite_por_bucle: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
    weakref.WeakKeyDictionary()
)


def _obtener_candado_sqlite() -> asyncio.Lock:
    bucle = asyncio.get_running_loop()
    candado = _candados_sqlite_por_bucle.get(bucle)
    if candado is None:
        candado = asyncio.Lock()
        _candados_sqlite_por_bucle[bucle] = candado
    return candado


@asynccontextmanager
async def candado_escritura_critica(sesion: AsyncSession) -> AsyncGenerator[None, None]:
    """Serializa mutaciones de asientos y saldo en SQLite; PostgreSQL utiliza FOR UPDATE."""
    dialecto = sesion.bind.dialect.name if sesion.bind is not None else "sqlite"
    if dialecto == "sqlite":
        async with _obtener_candado_sqlite():
            # Descarta cualquier snapshot de lectura previa (p. ej. Depends(obtener_usuario_actual))
            # para leer siempre el estado más reciente ya confirmado en SQLite WAL.
            if not sesion.new and not sesion.dirty and not sesion.deleted:
                if sesion.in_transaction():
                    await sesion.rollback()
                sesion.expire_all()
            yield
    else:
        yield


def aplicar_bloqueo_fila(consulta, sesion: AsyncSession):
    """Aplica SELECT ... FOR UPDATE en motores que lo soportan (como PostgreSQL)."""
    dialecto = sesion.bind.dialect.name if sesion.bind is not None else "sqlite"
    if dialecto != "sqlite":
        return consulta.with_for_update()
    return consulta


async def obtener_sesion() -> AsyncGenerator[AsyncSession, None]:
    """Dependencia FastAPI que entrega una sesión asíncrona por cada petición."""
    async with fabrica_sesiones() as sesion:
        yield sesion


async def inicializar_tablas(motor_objetivo: AsyncEngine | None = None) -> None:
    """Crea todas las tablas e índices si aún no existen en la base de datos."""
    motor_actual = motor_objetivo or motor
    import servidor.modelos.entidades  # noqa: F401

    async with motor_actual.begin() as conexion:
        await conexion.run_sync(Base.metadata.create_all)
        if motor_actual.dialect.name == "sqlite":
            await conexion.execute(text("PRAGMA journal_mode=WAL;"))
            await conexion.execute(text("PRAGMA foreign_keys=ON;"))
