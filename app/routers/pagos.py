"""Endpoints de recarga digital bancaria SPEI/CoDi y conciliación por webhook (HU-03, HU-04, HU-05)."""

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.entities import Usuario
from app.schemas import CrearOrdenPagoRequest, WebhookPagoRequest
from app.security.jwt_auth import obtener_usuario_actual
from app.services.pagos_service import (
    crear_orden_pago,
    listar_ordenes_usuario,
    obtener_politica,
    procesar_conciliacion_pago,
)

router = APIRouter(prefix="/api/v1/pagos", tags=["Pagos y Recargas (HU-03 a HU-05)"])


@router.get("/metodos")
async def get_metodos_pago(db: AsyncSession = Depends(get_db)):
    politica = await obtener_politica(db)
    return {
        "ok": True,
        "precioUnitario": politica.precio_pasaje,
        "maxPasajesRecarga": politica.max_pasajes_recarga,
        "metodos": [
            {
                "id": "SPEI",
                "nombre": "Transferencia bancaria SPEI",
                "disponible": politica.habilitar_spei,
                "descripcion": "Pago interbancario con referencia única sin subir capturas.",
            },
            {
                "id": "CODI",
                "nombre": "CoDi (Cobro Digital)",
                "disponible": politica.habilitar_codi,
                "descripcion": (
                    "Cobro digital instantáneo Banco de México."
                    if politica.habilitar_codi
                    else "Pospuesto en la primera fase MVP; usa transferencia SPEI."
                ),
            },
        ],
    }


@router.post("/ordenes")
async def post_crear_orden(
    req: CrearOrdenPagoRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    status_code, data = await crear_orden_pago(db, usuario, req.cantidadPasajes, req.metodoPago)
    return JSONResponse(status_code=status_code, content=data)


@router.get("/ordenes")
async def get_mis_ordenes(
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: AsyncSession = Depends(get_db),
):
    ordenes = await listar_ordenes_usuario(db, usuario.id)
    return {"ok": True, "ordenes": ordenes}


@router.post("/webhook-bancario")
async def post_webhook_bancario(
    req: WebhookPagoRequest,
    x_spei_secret: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    if x_spei_secret != settings.spei_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Firma/secreto de conciliación bancaria inválido",
        )
    status_code, data = await procesar_conciliacion_pago(db, req.ordenId, req.estado, req.motivoRechazo)
    return JSONResponse(status_code=status_code, content=data)
