"""Endpoints administrativos, métricas en vivo, rutas, dispositivos, conciliación y reportes CSV."""

import csv
import io
import json
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import candado_escritura_critica, obtener_sesion
from servidor.datos_iniciales import cargar_datos_iniciales
from servidor.esquemas import (
    SolicitudActualizarPolitica,
    SolicitudActualizarSalida,
    SolicitudCancelarSalidaContingencia,
    SolicitudCrearRuta,
    SolicitudCrearSalida,
    SolicitudEstadoRuta,
    SolicitudEstadoUsuario,
    SolicitudValidarAbordaje,
    SolicitudWebhookPago,
)
from servidor.eventos.bus_eventos import bus_eventos
from servidor.eventos.gestor_dispositivos import gestor_dispositivos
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
from servidor.servicios.servicio_pagos import obtener_politica, procesar_conciliacion_pago
from servidor.servicios.servicio_rutas import (
    actualizar_salida,
    cambiar_estado_ruta,
    cancelar_salida_por_contingencia,
    crear_ruta,
    crear_salida,
    eliminar_ruta,
    eliminar_salida,
    listar_salidas,
    listar_todas_rutas_admin,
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


_PREFIJOS_FORMULA_CSV = ("=", "+", "-", "@", "\t", "\r")


def _sanitizar_celda_csv(valor):
    """Neutraliza inyección de fórmulas en hojas de cálculo (OWASP CSV Injection)."""
    if isinstance(valor, str) and valor.lstrip(" ").startswith(_PREFIJOS_FORMULA_CSV):
        return f"'{valor}"
    return valor


def _construir_respuesta_csv(nombre_archivo: str, encabezados: list[str], filas: list[list]) -> Response:
    buffer = io.StringIO()
    buffer.write("\ufeff")
    escritor = csv.writer(buffer)
    escritor.writerow([_sanitizar_celda_csv(c) for c in encabezados])
    for fila in filas:
        escritor.writerow([_sanitizar_celda_csv(celda) for celda in fila])
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'},
    )


@enrutador.get("/metricas")
async def consultar_metricas(sesion: AsyncSession = Depends(obtener_sesion)):
    total_estudiantes = await _contar_registros(sesion, Usuario, Usuario.rol == "ESTUDIANTE")
    total_pasajes_activos = (
        await sesion.execute(select(func.coalesce(func.sum(Usuario.pasajes_disponibles), 0)))
    ).scalar_one()

    rutas_activas = await _contar_registros(sesion, Ruta, Ruta.activa.is_(True))
    rutas_suspendidas = await _contar_registros(sesion, Ruta, Ruta.activa.is_(False))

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
    resumen_dispositivos = gestor_dispositivos.obtener_resumen()

    return {
        "ok": True,
        "indicadores": {
            "estudiantesRegistrados": total_estudiantes,
            "pasajesDisponiblesTotales": int(total_pasajes_activos or 0),
            "rutasActivas": rutas_activas,
            "rutasSuspendidas": rutas_suspendidas,
            "boletosConfirmados": boletos_confirmados,
            "boletosCancelados": boletos_cancelados,
            "boletosUtilizados": boletos_utilizados,
            "cambiosHorario": total_cambios,
            "pasajesRecuperados": boletos_cancelados,
            "pagosConfirmados": pagos_confirmados,
            "pagosPendientes": pagos_pendientes,
            "pagosRechazados": pagos_rechazados,
            "recaudacionMxn": round(float(recaudacion_mxn or 0.0), 2),
            "abordajesAprobados": abordajes_aprobados,
            "abordajesRechazados": abordajes_rechazados,
            "dispositivosConectados": resumen_dispositivos["totalConectados"],
        },
        "dispositivos": resumen_dispositivos,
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


@enrutador.get("/dispositivos")
async def consultar_dispositivos_conectados():
    """Retorna el conteo en vivo y detalle de dispositivos Android y Paneles Web conectados."""
    return {"ok": True, **gestor_dispositivos.obtener_resumen()}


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


@enrutador.put("/estudiantes/{matricula}/estado")
async def actualizar_estado_estudiante(
    matricula: str,
    solicitud: SolicitudEstadoUsuario,
    sesion: AsyncSession = Depends(obtener_sesion),
):
    """Permite suspender o reactivar la cuenta de un estudiante en tiempo real."""
    async with candado_escritura_critica(sesion):
        estudiante = (
            await sesion.execute(
                select(Usuario).where(
                    Usuario.matricula == matricula.strip(),
                    Usuario.rol == "ESTUDIANTE",
                )
            )
        ).scalar_one_or_none()
        if estudiante is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Estudiante no encontrado.",
            )

        estudiante.estado = solicitud.estado
        accion = "reactivada" if solicitud.estado == "ACTIVO" else "suspendida"
        evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="CUENTA_ESTADO_ACTUALIZADO",
            entidad_id=str(estudiante.id),
            matricula=estudiante.matricula,
            mensaje=f"Cuenta de {estudiante.nombre} ({estudiante.matricula}) {accion} desde el Panel Operativo.",
            datos={"matricula": estudiante.matricula, "estado": estudiante.estado},
        )
        await sesion.commit()

    await bus_eventos.difundir(evento)
    return {
        "ok": True,
        "mensaje": f"Cuenta de {estudiante.nombre} ({estudiante.matricula}) {accion}.",
        "estudiante": {
            "id": estudiante.id,
            "matricula": estudiante.matricula,
            "nombre": estudiante.nombre,
            "estado": estudiante.estado,
        },
    }


@enrutador.get("/pagos")
async def consultar_ordenes_admin(sesion: AsyncSession = Depends(obtener_sesion)):
    ordenes = (
        await sesion.execute(select(OrdenPago).order_by(OrdenPago.creado_en.desc()).limit(50))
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


@enrutador.get("/movimientos")
async def consultar_movimientos_admin(sesion: AsyncSession = Depends(obtener_sesion)):
    movimientos = (
        await sesion.execute(select(MovimientoSaldo).order_by(MovimientoSaldo.id.desc()).limit(50))
    ).scalars().all()
    mapa_usuarios = {u.id: u for u in (await sesion.execute(select(Usuario))).scalars().all()}
    return {
        "ok": True,
        "movimientos": [
            {
                "id": m.id,
                "matricula": mapa_usuarios[m.usuario_id].matricula if m.usuario_id in mapa_usuarios else "",
                "estudiante": mapa_usuarios[m.usuario_id].nombre if m.usuario_id in mapa_usuarios else "",
                "tipo": m.tipo,
                "variacion": m.variacion,
                "saldoResultante": m.saldo_resultante,
                "referenciaId": m.referencia_id,
                "descripcion": m.descripcion,
                "creadoEn": m.creado_en.isoformat(),
            }
            for m in movimientos
        ],
    }


@enrutador.post("/pagos/conciliar")
async def conciliar_pago_admin(
    solicitud: SolicitudWebhookPago, sesion: AsyncSession = Depends(obtener_sesion)
):
    """Confirma o rechaza una orden SPEI/CoDi pendiente desde el área de tesorería STU."""
    codigo, datos = await procesar_conciliacion_pago(
        sesion, solicitud.ordenId, solicitud.estado, solicitud.motivoRechazo
    )
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("/boletos")
async def consultar_boletos_admin(sesion: AsyncSession = Depends(obtener_sesion)):
    boletos = (
        await sesion.execute(select(Boleto).order_by(Boleto.actualizado_en.desc()).limit(60))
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
                "motivoCancelacion": b.motivo_cancelacion,
                "actualizadoEn": b.actualizado_en.isoformat(),
            }
        )
    return {"ok": True, "boletos": elementos}


@enrutador.post("/abordaje/validar")
async def validar_abordaje_terminal(
    solicitud: SolicitudValidarAbordaje, sesion: AsyncSession = Depends(obtener_sesion)
):
    """Valida un código QR presentado en el andén y marca el boleto como utilizado."""
    codigo, datos = await validar_qr_abordaje(
        sesion,
        codigo_qr=solicitud.codigoQr,
        salida_id_esperada=solicitud.salidaId,
        operador=solicitud.operador or "Terminal Web STU",
    )
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("/rutas")
async def consultar_todas_rutas_admin(sesion: AsyncSession = Depends(obtener_sesion)):
    rutas = await listar_todas_rutas_admin(sesion)
    return {"ok": True, "rutas": rutas}


@enrutador.post("/rutas")
async def crear_ruta_admin(
    solicitud: SolicitudCrearRuta, sesion: AsyncSession = Depends(obtener_sesion)
):
    codigo, datos = await crear_ruta(sesion, solicitud)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.put("/rutas/{ruta_id}/estado")
async def cambiar_estado_ruta_admin(
    ruta_id: str,
    solicitud: SolicitudEstadoRuta,
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await cambiar_estado_ruta(sesion, ruta_id, solicitud)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.delete("/rutas/{ruta_id}")
async def eliminar_ruta_admin(ruta_id: str, sesion: AsyncSession = Depends(obtener_sesion)):
    codigo, datos = await eliminar_ruta(sesion, ruta_id)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.get("/salidas")
async def consultar_salidas_admin(
    ruta_id: str | None = Query(default=None),
    incluir_mapa: bool = Query(default=False),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    """Lista todas las salidas (incluso de rutas suspendidas o canceladas) con titulares de asiento."""
    salidas = await listar_salidas(
        sesion,
        ruta_id=ruta_id,
        incluir_mapa=incluir_mapa,
        incluir_titulares=True,
        solo_rutas_activas=False,
    )
    return {"ok": True, "salidas": salidas}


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


@enrutador.post("/salidas/{salida_id}/cancelar-contingencia")
async def cancelar_horario_contingencia_admin(
    salida_id: str,
    solicitud: SolicitudCancelarSalidaContingencia,
    sesion: AsyncSession = Depends(obtener_sesion),
):
    codigo, datos = await cancelar_salida_por_contingencia(sesion, salida_id, solicitud.motivo)
    return JSONResponse(status_code=codigo, content=datos)


@enrutador.delete("/salidas/{salida_id}")
async def eliminar_horario_admin(salida_id: str, sesion: AsyncSession = Depends(obtener_sesion)):
    codigo, datos = await eliminar_salida(sesion, salida_id)
    return JSONResponse(status_code=codigo, content=datos)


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


@enrutador.get("/reportes/pagos.csv")
async def exportar_reporte_pagos_csv(sesion: AsyncSession = Depends(obtener_sesion)):
    ordenes = (await sesion.execute(select(OrdenPago).order_by(OrdenPago.creado_en.desc()))).scalars().all()
    mapa_usuarios = {u.id: u for u in (await sesion.execute(select(Usuario))).scalars().all()}
    encabezados = [
        "Orden ID",
        "Matrícula",
        "Estudiante",
        "Pasajes",
        "Monto MXN",
        "Método",
        "Referencia",
        "Estado",
        "Fecha Creación",
    ]
    filas = [
        [
            o.id,
            mapa_usuarios[o.usuario_id].matricula if o.usuario_id in mapa_usuarios else "",
            mapa_usuarios[o.usuario_id].nombre if o.usuario_id in mapa_usuarios else "",
            o.cantidad_pasajes,
            f"{o.monto_total:.2f}",
            o.metodo_pago,
            o.referencia_bancaria,
            o.estado,
            o.creado_en.isoformat(),
        ]
        for o in ordenes
    ]
    return _construir_respuesta_csv("pagos_stu_buap.csv", encabezados, filas)


@enrutador.get("/reportes/boletos.csv")
async def exportar_reporte_boletos_csv(sesion: AsyncSession = Depends(obtener_sesion)):
    boletos = (await sesion.execute(select(Boleto).order_by(Boleto.actualizado_en.desc()))).scalars().all()
    mapa_usuarios = {u.id: u for u in (await sesion.execute(select(Usuario))).scalars().all()}
    mapa_salidas = {s.id: s for s in (await sesion.execute(select(Salida))).scalars().all()}
    mapa_rutas = {r.id: r for r in (await sesion.execute(select(Ruta))).scalars().all()}
    encabezados = [
        "Boleto ID",
        "Matrícula",
        "Estudiante",
        "Ruta",
        "Horario",
        "Andén",
        "Asiento",
        "Estado",
        "Versión QR",
        "Cambios",
        "Motivo Cancelación",
        "Última Actualización",
    ]
    filas = []
    for b in boletos:
        u = mapa_usuarios.get(b.usuario_id)
        s = mapa_salidas.get(b.salida_id)
        r = mapa_rutas.get(s.ruta_id) if s else None
        filas.append(
            [
                b.id,
                u.matricula if u else "",
                u.nombre if u else "",
                r.nombre if r else (s.ruta_id if s else ""),
                s.hora_salida if s else "",
                s.anden if s else "",
                b.asiento_actual if b.asiento_actual is not None else "",
                b.estado,
                b.version_qr,
                b.cambios_realizados,
                b.motivo_cancelacion or "",
                b.actualizado_en.isoformat(),
            ]
        )
    return _construir_respuesta_csv("boletos_stu_buap.csv", encabezados, filas)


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
