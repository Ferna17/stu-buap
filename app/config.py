"""Configuración tipada del servidor mediante Pydantic Settings."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Variables de entorno y valores por defecto para desarrollo local inmediato."""

    app_name: str = "STU BUAP API & Dashboard"
    version: str = "1.0.0"
    database_url: str = "sqlite+aiosqlite:///./stu_buap.db"
    jwt_secret: str = "dev-jwt-secret-stu-buap-2026-cambiar-en-produccion"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    qr_hmac_secret: str = "dev-qr-hmac-secret-stu-buap-2026-cambiar-en-produccion"
    spei_webhook_secret: str = "stu-spei-webhook-2026"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "*"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Devuelve instancia cacheada de configuración."""
    return Settings()


settings = get_settings()
