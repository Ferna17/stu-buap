"""Configuración tipada del servidor mediante Pydantic Settings."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    """Variables de entorno y valores por defecto listos para desarrollo local."""

    nombre_aplicacion: str = "STU BUAP — API y Panel Operativo"
    version: str = "1.0.0"
    url_base_datos: str = "sqlite+aiosqlite:///./stu_buap.db"
    secreto_jwt: str = "secreto-desarrollo-jwt-stu-buap-2026-cambiar-en-produccion"
    algoritmo_jwt: str = "HS256"
    minutos_expiracion_jwt: int = 720
    secreto_qr_hmac: str = "secreto-desarrollo-qr-hmac-stu-buap-2026-cambiar-en-produccion"
    secreto_webhook_spei: str = "stu-spei-webhook-2026"
    anfitrion: str = "127.0.0.1"
    puerto: int = 8000
    origenes_cors: str = "*"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def obtener_configuracion() -> Configuracion:
    """Devuelve la instancia única cacheada de configuración."""
    return Configuracion()


configuracion = obtener_configuracion()
