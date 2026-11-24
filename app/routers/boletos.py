"""Endpoints de reservación, boletos QR, cambio de horario (HU-09) y cancelación (HU-10)."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.entities import Usuario
from app.schemas import CambiarSalidaRequest, CancelarBoletoRequest, ReservarBoletoRequest
from app.security.jwt_auth import obtener_usuario_actual
from app.services.boletos_service import (
    cambiar_salida_boleto,
    cancelar_boleto,
    listar_boletos_usuario,
    obtener_boleto_usuario,
    obtener_opciones_cambio,
    previsualizar_cancelacion,
    reservar_boleto,
)

router = APIRouter(prefix="/api/v1/boletos", tags=["Boletos, Cambios y Cancelación (HU-06 a HU-10)"])


@router.post("/reservar")
async def post_reservar_boleto(
    req: ReservarBoletoRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    status_code, data = await reservar_boleto(db, usuario.id, req.salidaId)
    return JSONResponse(status_code=status_code, content=data)


@router.get("")
async def get_mis_boletos(
    incluir_qr: bool = Query(default=True),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    boletos = await listar_boletos_usuario(db, usuario.id, incluir_imagen_qr=incluir_qr)
    return {"ok": True, "boletos": boletos}


@router.get("/{boleto_id}")
async def get_detalle_boleto(
    boleto_id: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    status_code, data = await obtener_boleto_usuario(db, usuario.id, boleto_id)
    return JSONResponse(status_code=status_code, content=data)


@router.get("/{boleto_id}/opciones-cambio")
async def get_opciones_cambio(
    boleto_id: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    status_code, data = await obtener_opciones_cambio(db, usuario.id, boleto_id)
    return JSONResponse(status_code=status_code, content=data)


@router.post("/{boleto_id}/cambiar")
async def post_cambiar_salida(
    boleto_id: str,
    req: CambiarSalidaRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    status_code, data = await cambiar_salida_boleto(db, usuario.id, boleto_id, req.nuevaSalidaId)
    return JSONResponse(status_code=status_code, content=data)


@router.get("/{boleto_id}/previsualizar-cancelacion")
async def get_previsualizar_cancelacion(
    boleto_id: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    status_code, data = await previsualizar_cancelacion(db, usuario.id, boleto_id)
    return JSONResponse(status_code=status_code, content=data)


@router.post("/{boleto_id}/cancelar")
async def post_cancelar_boleto(
    boleto_id: str,
    req: CancelarBoletoRequest | None = None,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    motivo = req.motivo if req else "Cancelación solicitada por el estudiante"
    status_code, data = await cancelar_boleto(db, usuario.id, boleto_id, motivo=motivo)
    return JSONResponse(status_code=status_code, content=data)
