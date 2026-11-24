"""Servicio de recarga digital sin comprobantes e idempotencia SPEI/CoDi (HU-03, HU-04, HU-05)."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import aplicar_bloqueo_fila, candado_escritura_critica
from servidor.eventos.bus_eventos import bus_eventos
from servidor.modelos.entidades import MovimientoSaldo, OrdenPago, PoliticaStu, Usuario


def _orden_a_diccionario(orden: OrdenPago, matricula: str | None = None) -> dict:
    instrucciones = (
        f"Realiza una transferencia SPEI a la CLABE {orden.clabe_destino} por ${orden.monto_total:.2f} MXN "
        f"usando el concepto/referencia exacta {orden.referencia_bancaria}. No necesitas subir imagen."
        if orden.metodo_pago == "SPEI"
        else f"Autoriza el cobro CoDi por ${orden.monto_total:.2f} MXN con referencia {orden.referencia_bancaria}."
    )
    return {
        "id": orden.id,
        "usuarioId": orden.usuario_id,
        "matricula": matricula,
        "cantidadPasajes": orden.cantidad_pasajes,
        "precioUnitario": orden.precio_unitario,
        "montoTotal": orden.monto_total,
        "metodoPago": orden.metodo_pago,
        "referenciaBancaria": orden.referencia_bancaria,
        "clabeDestino": orden.clabe_destino,
        "estado": orden.estado,
        "motivoRechazo": orden.motivo_rechazo,
        "instrucciones": instrucciones,
        "creadoEn": orden.creado_en.isoformat(),
        "confirmadoEn": orden.confirmado_en.isoformat() if orden.confirmado_en else None,
    }


async def obtener_politica(sesion: AsyncSession) -> PoliticaStu:
    """Obtiene la configuración operativa vigente del STU."""
    politica = await sesion.get(PoliticaStu, 1)
    if politica is None:
        politica = PoliticaStu(id=1)
        sesion.add(politica)
        await sesion.flush()
    return politica


async def crear_orden_pago(
    sesion: AsyncSession,
    usuario: Usuario,
    cantidad_pasajes: int,
    metodo_pago: str,
) -> tuple[int, dict]:
    """Genera una orden en estado PENDIENTE sin acreditar pasajes hasta conciliación bancaria."""
    politica = await obtener_politica(sesion)
    metodo = (metodo_pago or "").strip().upper()

    if cantidad_pasajes < 1:
        return 400, {
            "ok": False,
            "mensaje": "Debes seleccionar al menos 1 pasaje entero positivo para recargar.",
        }
    if cantidad_pasajes > politica.max_pasajes_recarga:
        return 400, {
            "ok": False,
            "mensaje": f"La recarga máxima permitida por operación es de {politica.max_pasajes_recarga} pasajes.",
        }

    if metodo == "SPEI" and not politica.habilitar_spei:
        return 400, {"ok": False, "mensaje": "El método de pago SPEI no está disponible en este momento."}
    if metodo == "CODI" and not politica.habilitar_codi:
        return 400, {
            "ok": False,
            "mensaje": "CoDi no está habilitado actualmente en el MVP; utiliza transferencia SPEI.",
        }
    if metodo not in ("SPEI", "CODI"):
        return 400, {"ok": False, "mensaje": "Método bancario no reconocido. Usa SPEI o CoDi."}

    orden_id = str(uuid.uuid4())
    referencia = f"STU-{uuid.uuid4().hex[:10].upper()}"
    monto_total = round(cantidad_pasajes * politica.precio_pasaje, 2)

    orden = OrdenPago(
        id=orden_id,
        usuario_id=usuario.id,
        cantidad_pasajes=cantidad_pasajes,
        precio_unitario=politica.precio_pasaje,
        monto_total=monto_total,
        metodo_pago=metodo,
        referencia_bancaria=referencia,
        clabe_destino="646180110400000123",
        estado="PENDIENTE",
    )
    sesion.add(orden)
    paquete_evento = await bus_eventos.registrar_evento(
        sesion,
        tipo="PAGO_CREADO",
        entidad_id=orden.id,
        matricula=usuario.matricula,
        mensaje=f"Orden {metodo} creada por {cantidad_pasajes} pasajes (${monto_total:.2f} MXN)",
        datos={"referencia": referencia, "estado": "PENDIENTE"},
    )
    await sesion.commit()
    await bus_eventos.difundir(paquete_evento)

    return 201, {
        "ok": True,
        "mensaje": "Orden de recarga generada en estado PENDIENTE. Completa tu transferencia bancaria.",
        "orden": _orden_a_diccionario(orden, usuario.matricula),
    }


async def procesar_conciliacion_pago(
    sesion: AsyncSession,
    orden_id: str,
    estado_nuevo: str,
    motivo_rechazo: str | None = None,
) -> tuple[int, dict]:
    """Confirma o rechaza una orden de pago con idempotencia estricta (HU-05)."""
    estado_norm = estado_nuevo.strip().upper()
    paquete_evento = None

    async with candado_escritura_critica(sesion):
        consulta = aplicar_bloqueo_fila(select(OrdenPago).where(OrdenPago.id == orden_id), sesion)
        orden = (await sesion.execute(consulta)).scalar_one_or_none()
        if orden is None:
            return 404, {"ok": False, "mensaje": "No se encontró la orden de pago solicitada."}

        usuario = (
            await sesion.execute(
                aplicar_bloqueo_fila(select(Usuario).where(Usuario.id == orden.usuario_id), sesion)
            )
        ).scalar_one()

        # Idempotencia ante notificaciones bancarias duplicadas (HU-05)
        if orden.estado == "CONFIRMADO":
            if estado_norm == "CONFIRMADO":
                return 200, {
                    "ok": True,
                    "idempotente": True,
                    "mensaje": "El pago ya había sido confirmado previamente; no se acreditaron pasajes duplicados.",
                    "orden": _orden_a_diccionario(orden, usuario.matricula),
                    "pasajesDisponibles": usuario.pasajes_disponibles,
                }
            return 409, {
                "ok": False,
                "mensaje": "No se puede rechazar una orden que ya fue confirmada y acreditada.",
            }

        if orden.estado == "RECHAZADO":
            return 200 if estado_norm == "RECHAZADO" else 409, {
                "ok": estado_norm == "RECHAZADO",
                "idempotente": estado_norm == "RECHAZADO",
                "mensaje": "La orden ya se encontraba en estado RECHAZADO.",
                "orden": _orden_a_diccionario(orden, usuario.matricula),
                "pasajesDisponibles": usuario.pasajes_disponibles,
            }

        if estado_norm == "RECHAZADO":
            orden.estado = "RECHAZADO"
            orden.motivo_rechazo = motivo_rechazo or "Transferencia no conciliada o rechazada por el banco"
            paquete_evento = await bus_eventos.registrar_evento(
                sesion,
                tipo="PAGO_RECHAZADO",
                entidad_id=orden.id,
                matricula=usuario.matricula,
                mensaje=f"Pago {orden.referencia_bancaria} rechazado; no se acreditaron pasajes",
                datos={"motivo": orden.motivo_rechazo},
            )
            await sesion.commit()
            respuesta = {
                "ok": True,
                "idempotente": False,
                "mensaje": "Pago marcado como RECHAZADO. Los pasajes no fueron acreditados.",
                "orden": _orden_a_diccionario(orden, usuario.matricula),
                "pasajesDisponibles": usuario.pasajes_disponibles,
            }
        else:
            clave_unica = f"pago:{orden.id}"
            mov_existente = (
                await sesion.execute(
                    select(MovimientoSaldo).where(MovimientoSaldo.clave_idempotencia == clave_unica)
                )
            ).scalar_one_or_none()
            if mov_existente is None:
                usuario.pasajes_disponibles += orden.cantidad_pasajes
                sesion.add(
                    MovimientoSaldo(
                        usuario_id=usuario.id,
                        tipo=f"RECARGA_{orden.metodo_pago}",
                        variacion=orden.cantidad_pasajes,
                        saldo_resultante=usuario.pasajes_disponibles,
                        referencia_id=orden.id,
                        clave_idempotencia=clave_unica,
                        descripcion=f"Recarga {orden.metodo_pago} ({orden.referencia_bancaria})",
                    )
                )

            orden.estado = "CONFIRMADO"
            orden.confirmado_en = datetime.now(timezone.utc)
            paquete_evento = await bus_eventos.registrar_evento(
                sesion,
                tipo="PAGO_CONFIRMADO",
                entidad_id=orden.id,
                matricula=usuario.matricula,
                mensaje=(
                    f"Pago {orden.referencia_bancaria} confirmado: +{orden.cantidad_pasajes} pasajes "
                    f"(saldo actual: {usuario.pasajes_disponibles})"
                ),
                datos={
                    "cantidadPasajes": orden.cantidad_pasajes,
                    "montoTotal": orden.monto_total,
                    "saldoActual": usuario.pasajes_disponibles,
                },
            )
            await sesion.commit()
            respuesta = {
                "ok": True,
                "idempotente": mov_existente is not None,
                "mensaje": f"Pago confirmado. Se acreditaron {orden.cantidad_pasajes} pasajes a tu cuenta.",
                "orden": _orden_a_diccionario(orden, usuario.matricula),
                "pasajesDisponibles": usuario.pasajes_disponibles,
            }

    if paquete_evento is not None:
        await bus_eventos.difundir(paquete_evento)
    return 200, respuesta


async def listar_ordenes_usuario(sesion: AsyncSession, usuario_id: int) -> list[dict]:
    """Consulta el historial y estado de pagos de un estudiante (HU-05)."""
    ordenes = (
        await sesion.execute(
            select(OrdenPago).where(OrdenPago.usuario_id == usuario_id).order_by(OrdenPago.creado_en.desc())
        )
    ).scalars().all()
    return [_orden_a_diccionario(o) for o in ordenes]
