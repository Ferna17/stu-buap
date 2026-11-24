"""Endpoint de validación de boletos QR al abordar el autobús (HU-11)."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.entities import Usuario
from app.schemas import ValidarAbordajeRequest
from app.security.jwt_auth import requerir_operador_o_admin
from app.services.abordaje_service import validar_qr_abordaje

router = APIRouter(prefix="/api/v1/abordaje", tags=["Validación de Abordaje QR (HU-11)"])


@router.post("/validar")
async def post_validar_abordaje(
    req: ValidarAbordajeRequest,
    operador: Usuario = Depends(requerir_operador_o_admin),
    db: AsyncSession = Depends(get_db),
):
    nombre_operador = f"{operador.nombre} ({operador.matricula})"
    status_code, data = await validar_qr_abordaje(
        db,
        qr_token=req.qrToken,
        salida_id_esperada=req.salidaId,
        operador=nombre_operador,
    )
    return JSONResponse(status_code=status_code, content=data)
