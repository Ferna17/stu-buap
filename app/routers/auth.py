"""Endpoints de autenticación, registro y consulta de saldo/perfil (HU-01, HU-01.1, HU-02)."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.entities import Usuario
from app.schemas import LoginRequest, RegisterRequest
from app.security.jwt_auth import obtener_usuario_actual
from app.services.auth_service import (
    iniciar_sesion,
    obtener_perfil_con_movimientos,
    registrar_estudiante,
)

router = APIRouter(prefix="/api/v1", tags=["Autenticación y Saldo (HU-01, HU-02)"])


@router.post("/auth/login")
async def post_login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    status_code, resp = await iniciar_sesion(db, req)
    return JSONResponse(status_code=status_code, content=resp.model_dump())


@router.post("/auth/register")
async def post_register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    status_code, resp = await registrar_estudiante(db, req)
    return JSONResponse(status_code=status_code, content=resp.model_dump())


@router.get("/users/me")
async def get_me(
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    return await obtener_perfil_con_movimientos(db, usuario)
