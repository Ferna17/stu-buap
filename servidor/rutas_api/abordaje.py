"""Endpoint de validación de boletos QR al abordar el autobús (HU-11)."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import obtener_sesion
from servidor.esquemas import SolicitudValidarAbordaje
from servidor.modelos.entidades import Usuario
from servidor.seguridad.autenticacion_jwt import requerir_operador_o_admin
from servidor.servicios.servicio_abordaje import validar_qr_abordaje

enrutador = APIRouter(prefix="/api/v1/abordaje", tags=["Validación de Abordaje QR (HU-11)"])


@enrutador.post("/validar")
async def validar_abordaje(
    solicitud: SolicitudValidarAbordaje,
    operador: Usuario = Depends(requerir_operador_o_admin),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    nombre_operador = f"{operador.nombre} ({operador.matricula})"
    codigo, datos = await validar_qr_abordaje(
        sesion,
        codigo_qr=solicitud.codigoQr,
        salida_id_esperada=solicitud.salidaId,
        operador=nombre_operador,
    )
    return JSONResponse(status_code=codigo, content=datos)
