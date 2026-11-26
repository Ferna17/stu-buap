"""Endpoints de reservación, boletos QR, cambio de horario (HU-09) y cancelación (HU-10)."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import obtener_sesion
from servidor.esquemas import (
    SolicitudCambiarSalida,
    SolicitudCancelarBoleto,
    SolicitudReservarBoleto,
)
from servidor.modelos.entidades import Usuario
from servidor.seguridad.autenticacion_jwt import obtener_usuario_actual
from servidor.servicios.servicio_boletos import (
    cambiar_salida_boleto,
    cancelar_boleto,
    listar_boletos_usuario,
    obtener_boleto_usuario,
    obtener_opciones_cambio,
    previsualizar_cancelacion,
    reservar_boleto,
)

enrutador = APIRouter(prefix="/api/v1/boletos", tags=["Boletos, Cambios y Cancelación"])


@enrutador.post("/reservar")
async def crear_reserva(
    solicitud: SolicitudReservarBoleto,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await reservar_boleto(
        sesion,
        usuario.id,
        solicitud.salidaId,
        asiento_solicitado=solicitud.asiento,
    )
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("")
async def consultar_mis_boletos(
    incluir_qr: bool = Query(default=True),
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    boletos = await listar_boletos_usuario(sesion, usuario.id, incluir_imagen_qr=incluir_qr)
    return {"ok": True, "boletos": boletos}


@enrutador.get("/{boleto_id}")
async def consultar_boleto(
    boleto_id: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await obtener_boleto_usuario(sesion, usuario.id, boleto_id)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("/{boleto_id}/opciones-cambio")
async def consultar_opciones_cambio(
    boleto_id: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await obtener_opciones_cambio(sesion, usuario.id, boleto_id)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.post("/{boleto_id}/cambiar")
async def ejecutar_cambio_salida(
    boleto_id: str,
    solicitud: SolicitudCambiarSalida,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await cambiar_salida_boleto(sesion, usuario.id, boleto_id, solicitud.nuevaSalidaId)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("/{boleto_id}/previsualizar-cancelacion")
async def consultar_previsualizacion_cancelacion(
    boleto_id: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await previsualizar_cancelacion(sesion, usuario.id, boleto_id)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.post("/{boleto_id}/cancelar")
async def ejecutar_cancelacion_boleto(
    boleto_id: str,
    solicitud: SolicitudCancelarBoleto | None = None,
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    motivo = solicitud.motivo if solicitud else "Cancelación solicitada por el estudiante"
    codigo, datos = await cancelar_boleto(sesion, usuario.id, boleto_id, motivo=motivo)
    return JSONResponse(status_code=codigo, content=datos)
