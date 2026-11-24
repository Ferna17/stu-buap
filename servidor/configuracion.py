"""Configuración tipada del servidor con generación automática de secretos locales en .env."""

from functools import lru_cache
import os
from pathlib import Path
import secrets

from pydantic_settings import BaseSettings, SettingsConfigDict

_RUTA_ENV = Path(__file__).resolve().parent.parent / ".env"

_SECRETOS_INSEGUROS = {
    "",
    "secreto-desarrollo-jwt-stu-buap-2026-cambiar-en-produccion",
    "secreto-desarrollo-qr-hmac-stu-buap-2026-cambiar-en-produccion",
    "stu-spei-webhook-2026",
}


def _asegurar_archivo_env_local() -> None:
    """Si no existe .env local (ignorado por Git), genera secretos aleatorios de 256 bits."""
    if os.environ.get("MODO_PRUEBAS") == "1" or _RUTA_ENV.exists():
        return
    contenido = (
        "# Archivo generado automáticamente con secretos locales seguros (ignorado por Git)\n"
        "URL_BASE_DATOS=sqlite+aiosqlite:///./stu_buap.db\n"
        f"SECRETO_JWT={secrets.token_urlsafe(48)}\n"
        "MINUTOS_EXPIRACION_JWT=720\n"
        f"SECRETO_QR_HMAC={secrets.token_urlsafe(48)}\n"
        f"SECRETO_WEBHOOK_SPEI={secrets.token_urlsafe(32)}\n"
        "CONTRASENA_ADMIN_INICIAL=AdminStu2026\n"
        "ANFITRION=127.0.0.1\n"
        "PUERTO=8000\n"
        "ORIGENES_CORS=*\n"
        "LIMITE_PETICIONES_AUTH_POR_MINUTO=20\n"
        "LIMITE_PETICIONES_GENERAL_POR_MINUTO=180\n"
    )
    try:
        _RUTA_ENV.write_text(contenido, encoding="utf-8")
    except OSError:
        pass


_asegurar_archivo_env_local()


class Configuracion(BaseSettings):
    """Variables de entorno y parámetros de seguridad del servidor STU BUAP."""

    nombre_aplicacion: str = "STU BUAP — API y Panel Operativo"
    version: str = "1.0.0"
    url_base_datos: str = "sqlite+aiosqlite:///./stu_buap.db"
    secreto_jwt: str = secrets.token_urlsafe(48)
    algoritmo_jwt: str = "HS256"
    minutos_expiracion_jwt: int = 720
    secreto_qr_hmac: str = secrets.token_urlsafe(48)
    secreto_webhook_spei: str = secrets.token_urlsafe(32)
    contrasena_admin_inicial: str = "AdminStu2026"
    anfitrion: str = "127.0.0.1"
    puerto: int = 8000
    origenes_cors: str = "*"
    limite_peticiones_auth_por_minuto: int = 20
    limite_peticiones_general_por_minuto: int = 180
    tamano_maximo_cuerpo_bytes: int = 65536

    model_config = SettingsConfigDict(
        env_file=str(_RUTA_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def obtener_configuracion() -> Configuracion:
    """Devuelve la instancia única cacheada de configuración."""
    return Configuracion()


configuracion = obtener_configuracion()
