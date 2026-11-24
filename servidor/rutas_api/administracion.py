"""Endpoints administrativos, métricas en vivo, políticas y simulador del Panel Operativo."""

import json
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import candado_escritura_critica, obtener_sesion
from servidor.datos_iniciales import cargar_datos_iniciales
from servidor.esquemas import (
    SolicitudActualizarPolitica,
    SolicitudActualizarSalida,
    SolicitudCambiarSalida,
    SolicitudCancelarBoleto,
    SolicitudCrearSalida,
    SolicitudSimularOrden,
    SolicitudSimularReserva,
    SolicitudValidarAbordaje,
    SolicitudWebhookPago,
)
from servidor.eventos.bus_eventos import bus_eventos
from servidor.modelos.entidades import (
    Boleto,
    CambioBoleto,
    CorreoAlias,
    EventoSistema,
    MovimientoSaldo,
    OcupacionAsiento,
    OrdenPago,
    PoliticaStu,
    Ruta,
    Salida,
    Usuario,
    ValidacionAbordaje,
)
from servidor.seguridad.autenticacion_jwt import requerir_operador_o_admin
from servidor.seguridad.motor_qr import generar_codigo_qr, generar_imagen_qr_base64
from servidor.servicios.servicio_abordaje import validar_qr_abordaje
from servidor.servicios.servicio_boletos import (
    cambiar_salida_boleto,
    cancelar_boleto,
    obtener_opciones_cambio,
    previsualizar_cancelacion,
    reservar_boleto,
)
from servidor.servicios.servicio_pagos import (
    crear_orden_pago,
    obtener_politica,
    procesar_conciliacion_pago,
)
from servidor.servicios.servicio_rutas import (
    actualizar_salida,
    crear_salida,
    eliminar_salida,
)

enrutador = APIRouter(
    prefix="/api/v1/administracion",
    tags=["Panel Operativo y Administración"],
    dependencies=[Depends(requerir_operador_o_admin)],
)


async def _contar_registros(sesion: AsyncSession, modelo, *condiciones) -> int:
    consulta = select(func.count()).select_from(modelo)
    for condicion in condiciones:
        consulta = consulta.where(condicion)
    return int((await sesion.execute(consulta)).scalar_one() or 0)


@enrutador.get("/metricas")
async def consultar_metricas(sesion: AsyncSession = Depends(obtener_sesion)):
    total_estudiantes = await _contar_registros(sesion, Usuario, Usuario.rol == "ESTUDIANTE")
    total_pasajes_activos = (
        await sesion.execute(select(func.coalesce(func.sum(Usuario.pasajes_disponibles), 0)))
    ).scalar_one()

    boletos_confirmados = await _contar_registros(sesion, Boleto, Boleto.estado == "CONFIRMADO")
    boletos_cancelados = await _contar_registros(sesion, Boleto, Boleto.estado == "CANCELADO")
    boletos_utilizados = await _contar_registros(sesion, Boleto, Boleto.estado == "UTILIZADO")
    total_cambios = await _contar_registros(sesion, CambioBoleto)

    pagos_confirmados = await _contar_registros(sesion, OrdenPago, OrdenPago.estado == "CONFIRMADO")
    pagos_pendientes = await _contar_registros(sesion, OrdenPago, OrdenPago.estado == "PENDIENTE")
    pagos_rechazados = await _contar_registros(sesion, OrdenPago, OrdenPago.estado == "RECHAZADO")
    recaudacion_mxn = (
        await sesion.execute(
            select(func.coalesce(func.sum(OrdenPago.monto_total), 0.0)).where(OrdenPago.estado == "CONFIRMADO")
        )
    ).scalar_one()

    abordajes_aprobados = await _contar_registros(sesion, ValidacionAbordaje, ValidacionAbordaje.permitido.is_(True))
    abordajes_rechazados = await _contar_registros(sesion, ValidacionAbordaje, ValidacionAbordaje.permitido.is_(False))

    politica = await obtener_politica(sesion)
    eventos_orm = (
        await sesion.execute(select(EventoSistema).order_by(EventoSistema.id.desc()).limit(30))
    ).scalars().all()

    return {
        "ok": True,
        "indicadores": {
            "estudiantesRegistrados": total_estudiantes,
            "pasajesDisponiblesTotales": int(total_pasajes_activos or 0),
            "boletosConfirmados": boletos_confirmados,
            "boletosCancelados": boletos_cancelados,
            "boletosUtilizados": boletos_utilizados,
            "cambiosHorarioHu09": total_cambios,
            "pasajesRecuperadosHu10": boletos_cancelados,
            "pagosConfirmados": pagos_confirmados,
            "pagosPendientes": pagos_pendientes,
            "pagosRechazados": pagos_rechazados,
            "recaudacionMxn": round(float(recaudacion_mxn or 0.0), 2),
            "abordajesAprobados": abordajes_aprobados,
            "abordajesRechazados": abordajes_rechazados,
        },
        "politicas": {
            "precio_pasaje": politica.precio_pasaje,
            "max_pasajes_recarga": politica.max_pasajes_recarga,
            "min_minutos_cambio": politica.min_minutos_cambio,
            "min_minutos_cancelacion": politica.min_minutos_cancelacion,
            "max_cambios_por_boleto": politica.max_cambios_por_boleto,
            "cambio_misma_ruta_obligatorio": politica.cambio_misma_ruta_obligatorio,
            "habilitar_spei": politica.habilitar_spei,
            "habilitar_codi": politica.habilitar_codi,
        },
        "eventos": [
            {
                "id": ev.id,
                "tipo": ev.tipo,
                "entidadId": ev.entidad_id,
                "matricula": ev.matricula,
                "mensaje": ev.mensaje,
                "datos": json.loads(ev.datos_json or "{}"),
                "fechaHora": ev.creado_en.isoformat(),
            }
            for ev in eventos_orm
        ],
    }


@enrutador.get("/estudiantes")
async def consultar_estudiantes(sesion: AsyncSession = Depends(obtener_sesion)):
    estudiantes = (
        await sesion.execute(select(Usuario).where(Usuario.rol == "ESTUDIANTE").order_by(Usuario.id.asc()))
    ).scalars().all()
    return {
        "ok": True,
        "estudiantes": [
            {
                "id": u.id,
                "matricula": u.matricula,
                "nombre": u.nombre,
                "correo": u.correo,
                "pasajesDisponibles": u.pasajes_disponibles,
                "estado": u.estado,
            }
            for u in estudiantes
        ],
    }


@enrutador.get("/pagos")
async def consultar_ordenes_admin(sesion: AsyncSession = Depends(obtener_sesion)):
    ordenes = (
        await sesion.execute(select(OrdenPago).order_by(OrdenPago.creado_en.desc()).limit(40))
    ).scalars().all()
    mapa_usuarios = {u.id: u for u in (await sesion.execute(select(Usuario))).scalars().all()}
    return {
        "ok": True,
        "ordenes": [
            {
                "id": o.id,
                "matricula": mapa_usuarios[o.usuario_id].matricula if o.usuario_id in mapa_usuarios else "",
                "estudiante": mapa_usuarios[o.usuario_id].nombre if o.usuario_id in mapa_usuarios else "",
                "cantidadPasajes": o.cantidad_pasajes,
                "montoTotal": o.monto_total,
                "metodoPago": o.metodo_pago,
                "referenciaBancaria": o.referencia_bancaria,
                "estado": o.estado,
                "creadoEn": o.creado_en.isoformat(),
            }
            for o in ordenes
        ],
    }


@enrutador.get("/boletos")
async def consultar_boletos_admin(sesion: AsyncSession = Depends(obtener_sesion)):
    boletos = (
        await sesion.execute(select(Boleto).order_by(Boleto.actualizado_en.desc()).limit(40))
    ).scalars().all()
    mapa_usuarios = {u.id: u for u in (await sesion.execute(select(Usuario))).scalars().all()}
    mapa_salidas = {s.id: s for s in (await sesion.execute(select(Salida))).scalars().all()}
    mapa_rutas = {r.id: r for r in (await sesion.execute(select(Ruta))).scalars().all()}

    elementos = []
    for b in boletos:
        u = mapa_usuarios.get(b.usuario_id)
        s = mapa_salidas.get(b.salida_id)
        r = mapa_rutas.get(s.ruta_id) if s else None
        codigo_qr = generar_codigo_qr(b.id, b.salida_id, b.version_qr)
        elementos.append(
            {
                "id": b.id,
                "matricula": u.matricula if u else "",
                "estudiante": u.nombre if u else "",
                "salidaId": b.salida_id,
                "rutaId": s.ruta_id if s else "",
                "nombreRuta": r.nombre if r else "",
                "horaSalida": s.hora_salida if s else "",
                "anden": s.anden if s else "",
                "asiento": b.asiento_actual,
                "estado": b.estado,
                "versionQr": b.version_qr,
                "codigoQr": codigo_qr,
                "imagenQrBase64": generar_imagen_qr_base64(codigo_qr) if b.estado == "CONFIRMADO" else None,
                "cambiosRealizados": b.cambios_realizados,
                "actualizadoEn": b.actualizado_en.isoformat(),
            }
        )
    return {"ok": True, "boletos": elementos}


@enrutador.put("/politicas")
async def actualizar_politicas(
    solicitud: SolicitudActualizarPolitica, sesion: AsyncSession = Depends(obtener_sesion)
):
    politica = await obtener_politica(sesion)
    cambios = solicitud.model_dump(exclude_none=True)
    for campo, valor in cambios.items():
        setattr(politica, campo, valor)
    evento = await bus_eventos.registrar_evento(
        sesion,
        tipo="POLITICA_ACTUALIZADA",
        entidad_id="1",
        mensaje="Políticas operativas STU actualizadas desde el Panel Web",
        datos=cambios,
    )
    await sesion.commit()
    await bus_eventos.difundir(evento)
    return {"ok": True, "mensaje": "Políticas actualizadas correctamente.", "cambios": cambios}


@enrutador.post("/simular/orden-pago")
async def simular_orden_pago(
    solicitud: SolicitudSimularOrden, sesion: AsyncSession = Depends(obtener_sesion)
):
    usuario = (
        await sesion.execute(select(Usuario).where(Usuario.matricula == solicitud.matricula.strip()))
    ).scalar_one_or_none()
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Estudiante no encontrado")
    codigo, resultado = await crear_orden_pago(
        sesion, usuario, solicitud.cantidadPasajes, solicitud.metodoPago
    )
    if codigo != 201 or not solicitud.confirmarInmediato:
        return JSONResponse(status_code=codigo, content=resultado)
    cod_conf, res_conf = await procesar_conciliacion_pago(sesion, resultado["orden"]["id"], "CONFIRMADO")
    return JSONResponse(status_code=cod_conf, content=res_conf)


@enrutador.post("/simular/conciliar-pago")
async def simular_conciliar_pago(
    solicitud: SolicitudWebhookPago, sesion: AsyncSession = Depends(obtener_sesion)
):
    codigo, datos = await procesar_conciliacion_pago(
        sesion, solicitud.ordenId, solicitud.estado, solicitud.motivoRechazo
    )
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.post("/simular/reserva")
async def simular_reserva(
    solicitud: SolicitudSimularReserva, sesion: AsyncSession = Depends(obtener_sesion)
):
    usuario = (
        await sesion.execute(select(Usuario).where(Usuario.matricula == solicitud.matricula.strip()))
    ).scalar_one_or_none()
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Estudiante no encontrado")
    codigo, datos = await reservar_boleto(sesion, usuario.id, solicitud.salidaId)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("/boletos/{boleto_id}/opciones-cambio")
async def consultar_opciones_cambio_admin(boleto_id: str, sesion: AsyncSession = Depends(obtener_sesion)):
    boleto = await sesion.get(Boleto, boleto_id.strip())
    if boleto is None:
        return JSONResponse(status_code=404, content={"ok": False, "mensaje": "Boleto no encontrado"})
    codigo, datos = await obtener_opciones_cambio(sesion, boleto.usuario_id, boleto.id)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.post("/boletos/{boleto_id}/cambiar")
async def cambiar_boleto_admin(
    boleto_id: str, solicitud: SolicitudCambiarSalida, sesion: AsyncSession = Depends(obtener_sesion)
):
    boleto = await sesion.get(Boleto, boleto_id.strip())
    if boleto is None:
        return JSONResponse(status_code=404, content={"ok": False, "mensaje": "Boleto no encontrado"})
    codigo, datos = await cambiar_salida_boleto(sesion, boleto.usuario_id, boleto.id, solicitud.nuevaSalidaId)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("/boletos/{boleto_id}/previsualizar-cancelacion")
async def previsualizar_cancelacion_admin(boleto_id: str, sesion: AsyncSession = Depends(obtener_sesion)):
    boleto = await sesion.get(Boleto, boleto_id.strip())
    if boleto is None:
        return JSONResponse(status_code=404, content={"ok": False, "mensaje": "Boleto no encontrado"})
    codigo, datos = await previsualizar_cancelacion(sesion, boleto.usuario_id, boleto.id)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.post("/boletos/{boleto_id}/cancelar")
async def cancelar_boleto_admin(
    boleto_id: str,
    solicitud: SolicitudCancelarBoleto | None = None,
    sesion: AsyncSession = Depends(obtener_sesion),
):
    boleto = await sesion.get(Boleto, boleto_id.strip())
    if boleto is None:
        return JSONResponse(status_code=404, content={"ok": False, "mensaje": "Boleto no encontrado"})
    motivo = solicitud.motivo if solicitud else "Cancelación desde el Panel Operativo"
    codigo, datos = await cancelar_boleto(sesion, boleto.usuario_id, boleto.id, motivo=motivo)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.post("/simular/abordaje")
async def simular_abordaje(
    solicitud: SolicitudValidarAbordaje, sesion: AsyncSession = Depends(obtener_sesion)
):
    codigo, datos = await validar_qr_abordaje(
        sesion,
        codigo_qr=solicitud.codigoQr,
        salida_id_esperada=solicitud.salidaId,
        operador=solicitud.operador or "Terminal Web STU",
    )
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.post("/salidas")
async def crear_horario_admin(
    solicitud: SolicitudCrearSalida, sesion: AsyncSession = Depends(obtener_sesion)
):
    codigo, datos = await crear_salida(sesion, solicitud)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.put("/salidas/{salida_id}")
async def actualizar_horario_admin(
    salida_id: str,
    solicitud: SolicitudActualizarSalida,
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await actualizar_salida(sesion, salida_id, solicitud)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.delete("/salidas/{salida_id}")
async def eliminar_horario_admin(salida_id: str, sesion: AsyncSession = Depends(obtener_sesion)):
    codigo, datos = await eliminar_salida(sesion, salida_id)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.post("/demo/reiniciar")
async def reiniciar_demostracion(sesion: AsyncSession = Depends(obtener_sesion)):
    """Restaura datos iniciales limpios en 1 clic para exposiciones y demostraciones en vivo."""
    async with candado_escritura_critica(sesion):
        for entidad in (
            ValidacionAbordaje,
            CambioBoleto,
            OcupacionAsiento,
            Boleto,
            OrdenPago,
            MovimientoSaldo,
            EventoSistema,
            Salida,
            Ruta,
            CorreoAlias,
            Usuario,
            PoliticaStu,
        ):
            await sesion.execute(delete(entidad))
        await sesion.commit()
        await cargar_datos_iniciales(sesion)
        evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="DEMO_REINICIADA",
            mensaje="Entorno de demostración restaurado con datos iniciales limpios.",
        )
        await sesion.commit()
    await bus_eventos.difundir(evento)
    return {"ok": True, "mensaje": "Datos de demostración reiniciados correctamente."}
