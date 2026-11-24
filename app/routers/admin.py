"""Endpoints administrativos, métricas en vivo, políticas y consola operativa del Dashboard."""

import json
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from app.database import candado_escritura_critica, get_db
from app.events.event_bus import event_bus
from app.models.entities import (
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
from app.seed import seed_initial_data
from app.schemas import (
    CambiarSalidaRequest,
    CancelarBoletoRequest,
    PoliticaUpdateRequest,
    SimularOrdenAdminRequest,
    SimularReservaAdminRequest,
    ValidarAbordajeRequest,
    WebhookPagoRequest,
)
from app.security.qr_engine import generar_qr_base64_png, generar_qr_token
from app.services.abordaje_service import validar_qr_abordaje
from app.services.boletos_service import (
    cambiar_salida_boleto,
    cancelar_boleto,
    obtener_opciones_cambio,
    previsualizar_cancelacion,
    reservar_boleto,
)
from app.services.pagos_service import (
    crear_orden_pago,
    obtener_politica,
    procesar_conciliacion_pago,
)

router = APIRouter(prefix="/api/v1/admin", tags=["Dashboard y Operación STU (E-05)"])


@router.get("/metricas")
async def get_metricas(db: AsyncSession = Depends(get_db)):
    total_estudiantes = (
        await session_count(db, Usuario, Usuario.rol == "ESTUDIANTE")
    )
    total_pasajes_circulantes = (
        await db.execute(select(func.coalesce(func.sum(Usuario.pasajes_disponibles), 0)))
    ).scalar_one()

    boletos_confirmados = await session_count(db, Boleto, Boleto.estado == "CONFIRMADO")
    boletos_cancelados = await session_count(db, Boleto, Boleto.estado == "CANCELADO")
    boletos_utilizados = await session_count(db, Boleto, Boleto.estado == "UTILIZADO")
    total_cambios = await session_count(db, CambioBoleto)

    pagos_confirmados = await session_count(db, OrdenPago, OrdenPago.estado == "CONFIRMADO")
    pagos_pendientes = await session_count(db, OrdenPago, OrdenPago.estado == "PENDIENTE")
    pagos_rechazados = await session_count(db, OrdenPago, OrdenPago.estado == "RECHAZADO")
    recaudacion_mxn = (
        await db.execute(
            select(func.coalesce(func.sum(OrdenPago.monto_total), 0.0)).where(OrdenPago.estado == "CONFIRMADO")
        )
    ).scalar_one()

    abordajes_aprobados = await session_count(db, ValidacionAbordaje, ValidacionAbordaje.permitido.is_(True))
    abordajes_rechazados = await session_count(db, ValidacionAbordaje, ValidacionAbordaje.permitido.is_(False))

    politica = await obtener_politica(db)
    eventos_orm = (
        await db.execute(select(EventoSistema).order_by(EventoSistema.id.desc()).limit(30))
    ).scalars().all()

    return {
        "ok": True,
        "kpis": {
            "estudiantesRegistrados": total_estudiantes,
            "pasajesDisponiblesTotales": int(total_pasajes_circulantes or 0),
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
                "timestamp": ev.creado_en.isoformat(),
            }
            for ev in eventos_orm
        ],
    }


async def session_count(db: AsyncSession, model, *criteria) -> int:
    stmt = select(func.count()).select_from(model)
    for c in criteria:
        stmt = stmt.where(c)
    return int((await db.execute(stmt)).scalar_one() or 0)


@router.get("/estudiantes")
async def get_estudiantes(db: AsyncSession = Depends(get_db)):
    estudiantes = (
        await db.execute(select(Usuario).where(Usuario.rol == "ESTUDIANTE").order_by(Usuario.id.asc()))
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


@router.get("/pagos")
async def get_ordenes_admin(db: AsyncSession = Depends(get_db)):
    ordenes = (await db.execute(select(OrdenPago).order_by(OrdenPago.creado_en.desc()).limit(40))).scalars().all()
    usuarios_map = {u.id: u for u in (await db.execute(select(Usuario))).scalars().all()}
    return {
        "ok": True,
        "ordenes": [
            {
                "id": o.id,
                "matricula": usuarios_map[o.usuario_id].matricula if o.usuario_id in usuarios_map else "",
                "estudiante": usuarios_map[o.usuario_id].nombre if o.usuario_id in usuarios_map else "",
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


@router.get("/boletos")
async def get_boletos_admin(db: AsyncSession = Depends(get_db)):
    boletos = (await db.execute(select(Boleto).order_by(Boleto.actualizado_en.desc()).limit(40))).scalars().all()
    usuarios_map = {u.id: u for u in (await db.execute(select(Usuario))).scalars().all()}
    salidas_map = {s.id: s for s in (await db.execute(select(Salida))).scalars().all()}
    rutas_map = {r.id: r for r in (await db.execute(select(Ruta))).scalars().all()}

    items = []
    for b in boletos:
        u = usuarios_map.get(b.usuario_id)
        s = salidas_map.get(b.salida_id)
        r = rutas_map.get(s.ruta_id) if s else None
        qr_token = generar_qr_token(b.id, b.salida_id, b.qr_version)
        items.append(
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
                "qrVersion": b.qr_version,
                "qrToken": qr_token,
                "qrImagenBase64": generar_qr_base64_png(qr_token) if b.estado == "CONFIRMADO" else None,
                "cambiosRealizados": b.cambios_realizados,
                "actualizadoEn": b.actualizado_en.isoformat(),
            }
        )
    return {"ok": True, "boletos": items}


@router.put("/politicas")
async def put_politicas(req: PoliticaUpdateRequest, db: AsyncSession = Depends(get_db)):
    politica = await obtener_politica(db)
    cambios = req.model_dump(exclude_none=True)
    for campo, valor in cambios.items():
        setattr(politica, campo, valor)
    evento = await event_bus.registrar_y_publicar(
        db,
        tipo="POLITICA_ACTUALIZADA",
        entidad_id="1",
        mensaje="Políticas operativas STU actualizadas desde el Dashboard",
        datos=cambios,
    )
    await db.commit()
    await event_bus.difundir(evento)
    return {"ok": True, "mensaje": "Políticas actualizadas correctamente.", "cambios": cambios}


@router.post("/simular/orden-pago")
async def post_simular_orden(req: SimularOrdenAdminRequest, db: AsyncSession = Depends(get_db)):
    usuario = (
        await db.execute(select(Usuario).where(Usuario.matricula == req.matricula.strip()))
    ).scalar_one_or_none()
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Estudiante no encontrado")
    status_code, res = await crear_orden_pago(db, usuario, req.cantidadPasajes, req.metodoPago)
    if status_code != 201 or not req.confirmarInmediato:
        return JSONResponse(status_code=status_code, content=res)
    status_conf, res_conf = await procesar_conciliacion_pago(db, res["orden"]["id"], "CONFIRMADO")
    return JSONResponse(status_code=status_conf, content=res_conf)


@router.post("/simular/conciliar-pago")
async def post_simular_conciliar_pago(req: WebhookPagoRequest, db: AsyncSession = Depends(get_db)):
    status_code, data = await procesar_conciliacion_pago(db, req.ordenId, req.estado, req.motivoRechazo)
    return JSONResponse(status_code=status_code, content=data)


@router.post("/simular/reserva")
async def post_simular_reserva(req: SimularReservaAdminRequest, db: AsyncSession = Depends(get_db)):
    usuario = (
        await db.execute(select(Usuario).where(Usuario.matricula == req.matricula.strip()))
    ).scalar_one_or_none()
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Estudiante no encontrado")
    status_code, data = await reservar_boleto(db, usuario.id, req.salidaId)
    return JSONResponse(status_code=status_code, content=data)


@router.get("/boletos/{boleto_id}/opciones-cambio")
async def get_admin_opciones_cambio(boleto_id: str, db: AsyncSession = Depends(get_db)):
    boleto = await db.get(Boleto, boleto_id.strip())
    if boleto is None:
        return JSONResponse(status_code=404, content={"ok": False, "mensaje": "Boleto no encontrado"})
    status_code, data = await obtener_opciones_cambio(db, boleto.usuario_id, boleto.id)
    return JSONResponse(status_code=status_code, content=data)


@router.post("/boletos/{boleto_id}/cambiar")
async def post_admin_cambiar(boleto_id: str, req: CambiarSalidaRequest, db: AsyncSession = Depends(get_db)):
    boleto = await db.get(Boleto, boleto_id.strip())
    if boleto is None:
        return JSONResponse(status_code=404, content={"ok": False, "mensaje": "Boleto no encontrado"})
    status_code, data = await cambiar_salida_boleto(db, boleto.usuario_id, boleto.id, req.nuevaSalidaId)
    return JSONResponse(status_code=status_code, content=data)


@router.get("/boletos/{boleto_id}/previsualizar-cancelacion")
async def get_admin_previsualizar_cancelacion(boleto_id: str, db: AsyncSession = Depends(get_db)):
    boleto = await db.get(Boleto, boleto_id.strip())
    if boleto is None:
        return JSONResponse(status_code=404, content={"ok": False, "mensaje": "Boleto no encontrado"})
    status_code, data = await previsualizar_cancelacion(db, boleto.usuario_id, boleto.id)
    return JSONResponse(status_code=status_code, content=data)


@router.post("/boletos/{boleto_id}/cancelar")
async def post_admin_cancelar(
    boleto_id: str, req: CancelarBoletoRequest | None = None, db: AsyncSession = Depends(get_db)
):
    boleto = await db.get(Boleto, boleto_id.strip())
    if boleto is None:
        return JSONResponse(status_code=404, content={"ok": False, "mensaje": "Boleto no encontrado"})
    motivo = req.motivo if req else "Cancelación desde Dashboard"
    status_code, data = await cancelar_boleto(db, boleto.usuario_id, boleto.id, motivo=motivo)
    return JSONResponse(status_code=status_code, content=data)


@router.post("/simular/abordaje")
async def post_simular_abordaje(req: ValidarAbordajeRequest, db: AsyncSession = Depends(get_db)):
    status_code, data = await validar_qr_abordaje(
        db,
        qr_token=req.qrToken,
        salida_id_esperada=req.salidaId,
        operador=req.operador or "Terminal Dashboard STU",
    )
    return JSONResponse(status_code=status_code, content=data)


@router.post("/demo/reiniciar")
async def post_reiniciar_demo(db: AsyncSession = Depends(get_db)):
    """Restaura datos iniciales limpios en 1 clic para presentaciones y demos en vivo."""
    async with candado_escritura_critica(db):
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
            await db.execute(delete(entidad))
        await db.commit()
        await seed_initial_data(db)
        evento = await event_bus.registrar_y_publicar(
            db,
            tipo="DEMO_REINICIADA",
            mensaje="Entorno de demostración restaurado con datos iniciales limpios.",
        )
        await db.commit()
    await event_bus.difundir(evento)
    return {"ok": True, "mensaje": "Datos de demostración reiniciados correctamente."}
