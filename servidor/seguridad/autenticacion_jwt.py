"""Emisión y verificación de tokens JWT para estudiantes y personal autorizado STU."""

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import obtener_sesion
from servidor.configuracion import configuracion
from servidor.modelos.entidades import Usuario

_esquema_portador = HTTPBearer(auto_error=False)


def crear_token_acceso(usuario: Usuario) -> str:
    """Genera un JWT firmado con vigencia configurable."""
    ahora = datetime.now(timezone.utc)
    carga_util = {
        "sub": str(usuario.id),
        "matricula": usuario.matricula,
        "rol": usuario.rol,
        "iat": int(ahora.timestamp()),
        "exp": int((ahora + timedelta(minutes=configuracion.minutos_expiracion_jwt)).timestamp()),
    }
    return jwt.encode(carga_util, configuracion.secreto_jwt, algorithm=configuracion.algoritmo_jwt)


def decodificar_token(token: str) -> dict:
    """Decodifica y valida firma y expiración del JWT."""
    try:
        return jwt.decode(token, configuracion.secreto_jwt, algorithms=[configuracion.algoritmo_jwt])
    except jwt.PyJWTError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de sesión inválido o expirado",
        ) from error


async def obtener_usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(_esquema_portador),
    sesion: AsyncSession = Depends(obtener_sesion),
) -> Usuario:
    """Dependencia FastAPI que resuelve al usuario autenticado."""
    if credenciales is None or not credenciales.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticación requerida (token Bearer)",
        )
    carga = decodificar_token(credenciales.credentials)
    identificador = carga.get("sub")
    if not identificador or not str(identificador).isdigit():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token malformado")

    usuario = await sesion.get(Usuario, int(identificador))
    if usuario is None or usuario.estado != "ACTIVO":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cuenta no encontrada o inactiva",
        )
    return usuario


async def requerir_operador_o_admin(
    usuario: Usuario = Depends(obtener_usuario_actual),
) -> Usuario:
    """Restringe endpoints operativos a personal autorizado del STU."""
    if usuario.rol not in ("OPERADOR", "ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere rol OPERADOR o ADMIN del STU",
        )
    return usuario
