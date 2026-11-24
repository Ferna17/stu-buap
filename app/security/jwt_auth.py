"""Emisión y verificación de tokens JWT Bearer para estudiantes y operadores."""

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.entities import Usuario

_bearer_scheme = HTTPBearer(auto_error=False)


def crear_token_acceso(usuario: Usuario) -> str:
    """Genera un JWT firmado con vigencia configurable."""
    ahora = datetime.now(timezone.utc)
    payload = {
        "sub": str(usuario.id),
        "matricula": usuario.matricula,
        "rol": usuario.rol,
        "iat": int(ahora.timestamp()),
        "exp": int((ahora + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decodificar_token(token: str) -> dict:
    """Decodifica y valida firma/expiración del JWT."""
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de sesión inválido o expirado",
        ) from exc


async def obtener_usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Usuario:
    """Dependencia FastAPI que resuelve al estudiante/operador autenticado."""
    if credenciales is None or not credenciales.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticación requerida (Bearer token)",
        )
    payload = decodificar_token(credenciales.credentials)
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token malformado")

    usuario = await db.get(Usuario, int(sub))
    if usuario is None or usuario.estado != "ACTIVO":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cuenta no encontrada o inactiva",
        )
    return usuario


async def requerir_operador_o_admin(
    usuario: Usuario = Depends(obtener_usuario_actual),
) -> Usuario:
    """Restringe endpoints operativos a personal autorizado STU."""
    if usuario.rol not in ("OPERADOR", "ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere rol OPERADOR o ADMIN del STU",
        )
    return usuario
