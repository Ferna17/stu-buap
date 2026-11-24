"""Endpoints de autenticación, registro y consulta de saldo/perfil (HU-01, HU-01.1, HU-02)."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import obtener_sesion
from servidor.esquemas import SolicitudIngreso, SolicitudRegistro
from servidor.modelos.entidades import Usuario
from servidor.seguridad.autenticacion_jwt import obtener_usuario_actual
from servidor.servicios.servicio_autenticacion import (
    iniciar_sesion,
    obtener_perfil_con_movimientos,
    registrar_estudiante,
)

enrutador = APIRouter(prefix="/api/v1", tags=["Autenticación y Saldo (HU-01, HU-02)"])


@enrutador.post("/autenticacion/ingresar")
async def ingresar_usuario(solicitud: SolicitudIngreso, sesion: AsyncSession = Depends(obtener_sesion)):
    codigo, respuesta = await iniciar_sesion(sesion, solicitud)
    return JSONResponse(status_code=codigo, content=respuesta.model_dump())


@enrutador.post("/autenticacion/registrar")
async def registrar_usuario(solicitud: SolicitudRegistro, sesion: AsyncSession = Depends(obtener_sesion)):
    codigo, respuesta = await registrar_estudiante(sesion, solicitud)
    return JSONResponse(status_code=codigo, content=respuesta.model_dump())


@enrutador.get("/usuarios/perfil")
async def consultar_perfil(
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    return await obtener_perfil_con_movimientos(sesion, usuario)
