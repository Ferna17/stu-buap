"""Endpoints de recarga digital SPEI/CoDi y conciliación por webhook (HU-03, HU-04, HU-05)."""

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import obtener_sesion
from servidor.configuracion import configuracion
from servidor.esquemas import SolicitudCrearOrdenPago, SolicitudWebhookPago
from servidor.modelos.entidades import Usuario
from servidor.seguridad.autenticacion_jwt import obtener_usuario_actual
from servidor.servicios.servicio_pagos import (
    crear_orden_pago,
    listar_ordenes_usuario,
    obtener_politica,
    procesar_conciliacion_pago,
)

enrutador = APIRouter(prefix="/api/v1/pagos", tags=["Pagos y Recargas"])


@enrutador.get("/metodos")
async def obtener_metodos_pago(sesion: AsyncSession = Depends(obtener_sesion)):
    politica = await obtener_politica(sesion)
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
                    else "Pospuesto en la primera fase MVP; utiliza transferencia SPEI."
                ),
            },
        ],
    }


@enrutador.post("/ordenes")
async def generar_orden(
    solicitud: SolicitudCrearOrdenPago,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await crear_orden_pago(sesion, usuario, solicitud.cantidadPasajes, solicitud.metodoPago)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("/ordenes")
async def consultar_mis_ordenes(
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    ordenes = await listar_ordenes_usuario(sesion, usuario.id)
    return {"ok": True, "ordenes": ordenes}


@enrutador.post("/webhook-bancario")
async def recibir_webhook_bancario(
    solicitud: SolicitudWebhookPago,
    x_spei_secret: str | None = Header(default=None),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    if not hmac.compare_digest(x_spei_secret or "", configuracion.secreto_webhook_spei):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Secreto de conciliación bancaria inválido",
        )
    codigo, datos = await procesar_conciliacion_pago(
        sesion, solicitud.ordenId, solicitud.estado, solicitud.motivoRechazo
    )
    return JSONResponse(status_code=codigo, content=datos)
