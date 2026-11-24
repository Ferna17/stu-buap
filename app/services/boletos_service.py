"""Servicio transaccional de boletos QR: reserva (HU-06..08), cambio de horario (HU-09) y cancelación (HU-10)."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import aplicar_bloqueo_fila, candado_escritura_critica
from app.events.event_bus import event_bus
from app.models.entities import (
    Boleto,
    CambioBoleto,
    MovimientoSaldo,
    OcupacionAsiento,
    PoliticaStu,
    Ruta,
    Salida,
    Usuario,
)
from app.schemas import asegurar_utc
from app.security.qr_engine import generar_qr_base64_png, generar_qr_token
from app.services.pagos_service import obtener_politica
from app.services.rutas_service import calcular_estado_actual, salida_a_dict


def _boleto_a_dict(
    boleto: Boleto,
    salida: Salida,
    ruta: Ruta | None,
    usuario: Usuario | None = None,
    incluir_imagen_qr: bool = True,
) -> dict:
    qr_token = None
    qr_imagen = None
    if boleto.estado == "CONFIRMADO":
        qr_token = generar_qr_token(boleto.id, boleto.salida_id, boleto.qr_version)
        if incluir_imagen_qr:
            qr_imagen = generar_qr_base64_png(qr_token)

    fecha_salida = asegurar_utc(salida.fecha_hora_salida)
    return {
        "id": boleto.id,
        "usuarioId": boleto.usuario_id,
        "matricula": usuario.matricula if usuario else None,
        "nombreEstudiante": usuario.nombre if usuario else None,
        "salidaId": boleto.salida_id,
        "rutaId": salida.ruta_id,
        "nombreRuta": ruta.nombre if ruta else salida.ruta_id,
        "origen": ruta.origen if ruta else "",
        "destino": ruta.destino if ruta else "",
        "horaSalida": salida.hora_salida,
        "fechaHoraSalida": fecha_salida.isoformat() if fecha_salida else None,
        "anden": salida.anden,
        "asiento": boleto.asiento_actual,
        "estado": boleto.estado,
        "qrVersion": boleto.qr_version,
        "qrToken": qr_token,
        "qrImagenBase64": qr_imagen,
        "cambiosRealizados": boleto.cambios_realizados,
        "motivoCancelacion": boleto.motivo_cancelacion,
        "creadoEn": boleto.creado_en.isoformat(),
        "actualizadoEn": boleto.actualizado_en.isoformat(),
        "canceladoEn": boleto.cancelado_en.isoformat() if boleto.cancelado_en else None,
        "utilizadoEn": boleto.utilizado_en.isoformat() if boleto.utilizado_en else None,
    }


def _menor_asiento_libre(ocupados: set[int], capacidad: int) -> int | None:
    for n in range(1, capacidad + 1):
        if n not in ocupados:
            return n
    return None


async def reservar_boleto(
    session: AsyncSession,
    usuario_id: int,
    salida_id: str,
) -> tuple[int, dict]:
    """Reserva un asiento 1..36, descuenta 1 pasaje atómicamente y emite QR v1 (HU-06, HU-07)."""
    evento_payload = None
    ahora = datetime.now(timezone.utc)

    async with candado_escritura_critica(session):
        usuario = (
            await session.execute(aplicar_bloqueo_fila(select(Usuario).where(Usuario.id == usuario_id), session))
        ).scalar_one_or_none()
        if usuario is None:
            return 404, {"ok": False, "mensaje": "Estudiante no encontrado."}

        if usuario.pasajes_disponibles < 1:
            return 400, {
                "ok": False,
                "redirigirARecarga": True,
                "mensaje": "Necesitas al menos un pasaje disponible para seleccionar una salida",
            }

        salida = (
            await session.execute(aplicar_bloqueo_fila(select(Salida).where(Salida.id == salida_id.strip()), session))
        ).scalar_one_or_none()
        if salida is None:
            return 404, {"ok": False, "mensaje": "No se encontró la salida seleccionada."}

        ruta = await session.get(Ruta, salida.ruta_id)
        ocupaciones = (
            await session.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == salida.id))
        ).scalars().all()
        asientos_ocupados = {o.numero_asiento for o in ocupaciones}
        estado_actual = calcular_estado_actual(salida, len(asientos_ocupados), ahora)

        if estado_actual == "PROXIMO":
            return 400, {"ok": False, "mensaje": "Este autobús es próximo y aún tiene hora por confirmar"}
        if estado_actual == "FINALIZADA":
            return 400, {"ok": False, "mensaje": "Esta salida ya finalizó y no admite reservaciones"}

        if any(o.matricula_titular.lower() == usuario.matricula.lower() for o in ocupaciones):
            return 409, {"ok": False, "mensaje": "Ya tienes un asiento asignado en esta salida"}

        if estado_actual == "LLENO":
            return 409, {
                "ok": False,
                "mensaje": f"El autobús se encuentra lleno ({salida.capacidad} de {salida.capacidad} asientos ocupados)",
            }

        asiento_libre = _menor_asiento_libre(asientos_ocupados, salida.capacidad)
        if asiento_libre is None:
            return 409, {
                "ok": False,
                "mensaje": f"El autobús se encuentra lleno ({salida.capacidad} de {salida.capacidad} asientos ocupados)",
            }

        boleto_id = str(uuid.uuid4())
        qr_nonce = uuid.uuid4().hex
        boleto = Boleto(
            id=boleto_id,
            usuario_id=usuario.id,
            salida_id=salida.id,
            asiento_actual=asiento_libre,
            estado="CONFIRMADO",
            qr_version=1,
            qr_nonce=qr_nonce,
            cambios_realizados=0,
        )
        usuario.pasajes_disponibles -= 1

        session.add(boleto)
        await session.flush()
        session.add(
            OcupacionAsiento(
                salida_id=salida.id,
                numero_asiento=asiento_libre,
                matricula_titular=usuario.matricula,
                boleto_id=boleto.id,
            )
        )
        session.add(
            MovimientoSaldo(
                usuario_id=usuario.id,
                tipo="COMPRA_BOLETO",
                delta=-1,
                saldo_resultante=usuario.pasajes_disponibles,
                referencia_id=boleto.id,
                idempotency_key=f"reserva:{boleto.id}",
                descripcion=f"Reservación {salida.ruta_id} {salida.hora_salida} asiento #{asiento_libre}",
            )
        )

        evento_payload = await event_bus.registrar_y_publicar(
            session,
            tipo="BOLETO_RESERVADO",
            entidad_id=boleto.id,
            matricula=usuario.matricula,
            mensaje=f"{usuario.matricula} reservó asiento #{asiento_libre} en {salida.ruta_id} ({salida.hora_salida})",
            datos={
                "salidaId": salida.id,
                "rutaId": salida.ruta_id,
                "asiento": asiento_libre,
                "qrVersion": 1,
                "pasajesDisponibles": usuario.pasajes_disponibles,
            },
        )
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            return 409, {"ok": False, "mensaje": "El asiento fue ocupado por otro estudiante en este instante."}

        boleto_dict = _boleto_a_dict(boleto, salida, ruta, usuario=usuario)
        saldo_restante = usuario.pasajes_disponibles

    if evento_payload is not None:
        await event_bus.difundir(evento_payload)

    return 201, {
        "ok": True,
        "mensaje": f"Salida confirmada. Tu asiento asignado es el {asiento_libre} de {salida.capacidad}.",
        "boleto": boleto_dict,
        "pasajesDisponibles": saldo_restante,
    }


async def listar_boletos_usuario(session: AsyncSession, usuario_id: int, incluir_imagen_qr: bool = True) -> list[dict]:
    """Consulta el historial completo de boletos del estudiante (HU-08)."""
    boletos = (
        await session.execute(
            select(Boleto).where(Boleto.usuario_id == usuario_id).order_by(Boleto.creado_en.desc())
        )
    ).scalars().all()
    if not boletos:
        return []
    salidas_map = {s.id: s for s in (await session.execute(select(Salida))).scalars().all()}
    rutas_map = {r.id: r for r in (await session.execute(select(Ruta))).scalars().all()}
    usuario = await session.get(Usuario, usuario_id)

    resultado = []
    for b in boletos:
        sal = salidas_map.get(b.salida_id)
        if sal is None:
            continue
        resultado.append(_boleto_a_dict(b, sal, rutas_map.get(sal.ruta_id), usuario, incluir_imagen_qr))
    return resultado


async def obtener_boleto_usuario(session: AsyncSession, usuario_id: int, boleto_id: str) -> tuple[int, dict]:
    """Consulta el detalle y QR vigente de un boleto específico (HU-07, HU-08)."""
    boleto = await session.get(Boleto, boleto_id.strip())
    if boleto is None or boleto.usuario_id != usuario_id:
        return 404, {"ok": False, "mensaje": "No se encontró el boleto solicitado."}
    salida = await session.get(Salida, boleto.salida_id)
    if salida is None:
        return 404, {"ok": False, "mensaje": "Salida asociada no encontrada."}
    ruta = await session.get(Ruta, salida.ruta_id)
    usuario = await session.get(Usuario, usuario_id)
    return 200, {"ok": True, "boleto": _boleto_a_dict(boleto, salida, ruta, usuario)}


async def _evaluar_elegibilidad_cambio(
    boleto: Boleto,
    salida_actual: Salida,
    politica: PoliticaStu,
    ahora: datetime,
) -> tuple[bool, str]:
    if boleto.estado != "CONFIRMADO":
        return False, f"Solo puedes modificar boletos en estado CONFIRMADO (estado actual: {boleto.estado})."
    if boleto.cambios_realizados >= politica.max_cambios_por_boleto:
        return False, f"Alcanzaste el máximo permitido de {politica.max_cambios_por_boleto} cambios para este boleto."
    fecha_salida = asegurar_utc(salida_actual.fecha_hora_salida)
    if fecha_salida is None:
        return False, "La salida actual aún no tiene fecha/hora confirmada."
    minutos_faltantes = (fecha_salida - ahora).total_seconds() / 60.0
    if minutos_faltantes < politica.min_minutos_cambio:
        return False, (
            f"El cambio requiere al menos {politica.min_minutos_cambio} minutos de anticipación "
            f"(faltan {max(0, int(minutos_faltantes))} min)."
        )
    return True, "El boleto es elegible para cambiar de horario."


async def obtener_opciones_cambio(
    session: AsyncSession,
    usuario_id: int,
    boleto_id: str,
) -> tuple[int, dict]:
    """Lista salidas alternativas válidas para adelantar o retrasar un viaje (HU-09)."""
    ahora = datetime.now(timezone.utc)
    boleto = await session.get(Boleto, boleto_id.strip())
    if boleto is None or boleto.usuario_id != usuario_id:
        return 404, {"ok": False, "mensaje": "No se encontró el boleto."}

    usuario = await session.get(Usuario, usuario_id)
    salida_actual = await session.get(Salida, boleto.salida_id)
    if salida_actual is None or usuario is None:
        return 404, {"ok": False, "mensaje": "No se encontró la salida actual del boleto."}

    politica = await obtener_politica(session)
    elegible, motivo = await _evaluar_elegibilidad_cambio(boleto, salida_actual, politica, ahora)
    if not elegible:
        return 200, {
            "ok": True,
            "elegible": False,
            "motivo": motivo,
            "salidasAlternativas": [],
        }

    stmt = select(Salida).where(Salida.id != salida_actual.id)
    if politica.cambio_misma_ruta_obligatorio:
        stmt = stmt.where(Salida.ruta_id == salida_actual.ruta_id)
    candidatas = (await session.execute(stmt.order_by(Salida.fecha_hora_salida.asc().nulls_last()))).scalars().all()
    rutas_map = {r.id: r for r in (await session.execute(select(Ruta))).scalars().all()}

    alternativas = []
    for cand in candidatas:
        ocupaciones = (
            await session.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == cand.id))
        ).scalars().all()
        mapa = {o.numero_asiento: o.matricula_titular for o in ocupaciones}
        estado_cand = calcular_estado_actual(cand, len(mapa), ahora)
        ya_tiene_asiento = any(m.lower() == usuario.matricula.lower() for m in mapa.values())
        if estado_cand == "DISPONIBLE" and not ya_tiene_asiento:
            alternativas.append(salida_a_dict(cand, rutas_map.get(cand.ruta_id), mapa, usuario.matricula))

    return 200, {
        "ok": True,
        "elegible": True,
        "motivo": motivo,
        "cambiosRestantes": politica.max_cambios_por_boleto - boleto.cambios_realizados,
        "salidasAlternativas": alternativas,
    }


async def cambiar_salida_boleto(
    session: AsyncSession,
    usuario_id: int,
    boleto_id: str,
    nueva_salida_id: str,
) -> tuple[int, dict]:
    """Reasigna el boleto a otra salida atómicamente, libera asiento viejo y rota QR (HU-09)."""
    ahora = datetime.now(timezone.utc)
    evento_payload = None

    async with candado_escritura_critica(session):
        boleto = (
            await session.execute(aplicar_bloqueo_fila(select(Boleto).where(Boleto.id == boleto_id.strip()), session))
        ).scalar_one_or_none()
        if boleto is None or boleto.usuario_id != usuario_id:
            return 404, {"ok": False, "mensaje": "No se encontró el boleto."}

        usuario = await session.get(Usuario, usuario_id)
        salida_origen = await session.get(Salida, boleto.salida_id)
        salida_destino = (
            await session.execute(
                aplicar_bloqueo_fila(select(Salida).where(Salida.id == nueva_salida_id.strip()), session)
            )
        ).scalar_one_or_none()
        if usuario is None or salida_origen is None or salida_destino is None:
            return 404, {"ok": False, "mensaje": "Salida de destino no encontrada."}

        if salida_destino.id == salida_origen.id:
            return 400, {"ok": False, "mensaje": "El boleto ya pertenece a la salida seleccionada."}

        politica = await obtener_politica(session)
        elegible, motivo = await _evaluar_elegibilidad_cambio(boleto, salida_origen, politica, ahora)
        if not elegible:
            return 400, {"ok": False, "mensaje": motivo}

        if politica.cambio_misma_ruta_obligatorio and salida_destino.ruta_id != salida_origen.ruta_id:
            return 400, {
                "ok": False,
                "mensaje": f"Las políticas activas solo permiten cambios dentro de la ruta {salida_origen.ruta_id}.",
            }

        ocup_destino = (
            await session.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == salida_destino.id))
        ).scalars().all()
        asientos_destino = {o.numero_asiento for o in ocup_destino}
        estado_destino = calcular_estado_actual(salida_destino, len(asientos_destino), ahora)

        if estado_destino != "DISPONIBLE":
            return 409, {
                "ok": False,
                "mensaje": f"La salida destino no está disponible para cambios (estado: {estado_destino}).",
            }
        if any(o.matricula_titular.lower() == usuario.matricula.lower() for o in ocup_destino):
            return 409, {
                "ok": False,
                "mensaje": "Ya cuentas con otro asiento asignado en la salida de destino.",
            }

        nuevo_asiento = _menor_asiento_libre(asientos_destino, salida_destino.capacidad)
        if nuevo_asiento is None:
            return 409, {"ok": False, "mensaje": "La salida de destino se encuentra llena."}

        asiento_anterior = boleto.asiento_actual or 0
        qr_anterior = boleto.qr_version
        qr_nuevo = qr_anterior + 1

        # 1. Liberar asiento en la salida anterior
        await session.execute(delete(OcupacionAsiento).where(OcupacionAsiento.boleto_id == boleto.id))
        await session.flush()

        # 2. Bloquear nuevo asiento en la salida destino
        session.add(
            OcupacionAsiento(
                salida_id=salida_destino.id,
                numero_asiento=nuevo_asiento,
                matricula_titular=usuario.matricula,
                boleto_id=boleto.id,
            )
        )

        # 3. Actualizar boleto e invalidar QR anterior rotando versión y nonce
        boleto.salida_id = salida_destino.id
        boleto.asiento_actual = nuevo_asiento
        boleto.qr_version = qr_nuevo
        boleto.qr_nonce = uuid.uuid4().hex
        boleto.cambios_realizados += 1
        boleto.actualizado_en = ahora

        session.add(
            CambioBoleto(
                boleto_id=boleto.id,
                salida_origen_id=salida_origen.id,
                asiento_origen=asiento_anterior,
                salida_destino_id=salida_destino.id,
                asiento_destino=nuevo_asiento,
                qr_version_anterior=qr_anterior,
                qr_version_nueva=qr_nuevo,
            )
        )

        ruta_destino = await session.get(Ruta, salida_destino.ruta_id)
        evento_payload = await event_bus.registrar_y_publicar(
            session,
            tipo="BOLETO_CAMBIADO",
            entidad_id=boleto.id,
            matricula=usuario.matricula,
            mensaje=(
                f"{usuario.matricula} cambió boleto de {salida_origen.hora_salida} (#{asiento_anterior}) "
                f"a {salida_destino.hora_salida} (#{nuevo_asiento}). QR v{qr_anterior} invalidado -> v{qr_nuevo}"
            ),
            datos={
                "salidaOrigenId": salida_origen.id,
                "asientoOrigen": asiento_anterior,
                "salidaDestinoId": salida_destino.id,
                "asientoDestino": nuevo_asiento,
                "qrVersionAnterior": qr_anterior,
                "qrVersionNueva": qr_nuevo,
            },
        )
        await session.commit()
        boleto_dict = _boleto_a_dict(boleto, salida_destino, ruta_destino, usuario)

    if evento_payload is not None:
        await event_bus.difundir(evento_payload)

    return 200, {
        "ok": True,
        "mensaje": (
            f"Viaje modificado a las {salida_destino.hora_salida} (asiento #{nuevo_asiento}). "
            "Tu código QR anterior quedó invalidado y se generó uno nuevo."
        ),
        "boleto": boleto_dict,
    }


def _evaluar_cancelacion(
    boleto: Boleto,
    salida: Salida,
    politica: PoliticaStu,
    ahora: datetime,
) -> tuple[bool, str, int | None]:
    if boleto.estado == "CANCELADO":
        return False, "Este boleto ya fue cancelado previamente.", None
    if boleto.estado != "CONFIRMADO":
        return False, f"No se puede cancelar un boleto en estado {boleto.estado}.", None
    fecha_salida = asegurar_utc(salida.fecha_hora_salida)
    if fecha_salida is None:
        return False, "La salida no tiene fecha/hora confirmada.", None
    minutos_faltantes = int((fecha_salida - ahora).total_seconds() // 60)
    if minutos_faltantes < politica.min_minutos_cancelacion:
        return (
            False,
            (
                f"La cancelación requiere al menos {politica.min_minutos_cancelacion} minutos de anticipación "
                f"(faltan {max(0, minutos_faltantes)} min)."
            ),
            minutos_faltantes,
        )
    return True, "El boleto cumple las políticas de cancelación con recuperación de pasaje.", minutos_faltantes


async def previsualizar_cancelacion(
    session: AsyncSession,
    usuario_id: int,
    boleto_id: str,
) -> tuple[int, dict]:
    """Muestra al estudiante las consecuencias antes de confirmar la cancelación (HU-10 Criterio 1)."""
    ahora = datetime.now(timezone.utc)
    boleto = await session.get(Boleto, boleto_id.strip())
    if boleto is None or boleto.usuario_id != usuario_id:
        return 404, {"ok": False, "mensaje": "No se encontró el boleto."}
    salida = await session.get(Salida, boleto.salida_id)
    if salida is None:
        return 404, {"ok": False, "mensaje": "No se encontró la salida."}
    politica = await obtener_politica(session)
    elegible, motivo, mins = _evaluar_cancelacion(boleto, salida, politica, ahora)

    consecuencias = (
        [
            f"Tu boleto pasará a estado CANCELADO y su QR v{boleto.qr_version} dejará de ser válido para abordar.",
            f"Se liberará inmediatamente tu asiento #{boleto.asiento_actual} en la salida {salida.ruta_id} ({salida.hora_salida}).",
            "Se acreditará +1 pasaje recuperado como crédito en tu cuenta STU (no implica reembolso bancario).",
        ]
        if elegible
        else [motivo]
    )

    return 200, {
        "ok": True,
        "elegible": elegible,
        "motivo": motivo,
        "minutosRestantesSalida": mins,
        "minMinutosRequeridos": politica.min_minutos_cancelacion,
        "pasajesARecuperar": 1 if elegible else 0,
        "consecuencias": consecuencias,
    }


async def cancelar_boleto(
    session: AsyncSession,
    usuario_id: int,
    boleto_id: str,
    motivo: str = "Cancelación solicitada por el estudiante",
) -> tuple[int, dict]:
    """Cancela el boleto, libera el asiento 1..36, invalida QR y devuelve +1 pasaje (HU-10)."""
    ahora = datetime.now(timezone.utc)
    evento_payload = None

    async with candado_escritura_critica(session):
        boleto = (
            await session.execute(aplicar_bloqueo_fila(select(Boleto).where(Boleto.id == boleto_id.strip()), session))
        ).scalar_one_or_none()
        if boleto is None or boleto.usuario_id != usuario_id:
            return 404, {"ok": False, "mensaje": "No se encontró el boleto."}

        usuario = (
            await session.execute(aplicar_bloqueo_fila(select(Usuario).where(Usuario.id == usuario_id), session))
        ).scalar_one()
        salida = await session.get(Salida, boleto.salida_id)
        if salida is None:
            return 404, {"ok": False, "mensaje": "Salida no encontrada."}

        politica = await obtener_politica(session)
        elegible, mensaje_eval, _ = _evaluar_cancelacion(boleto, salida, politica, ahora)
        if not elegible:
            codigo = 409 if boleto.estado != "CONFIRMADO" else 400
            return codigo, {"ok": False, "mensaje": mensaje_eval}

        asiento_liberado = boleto.asiento_actual

        # 1. Liberar asiento en la salida para otro estudiante
        await session.execute(delete(OcupacionAsiento).where(OcupacionAsiento.boleto_id == boleto.id))

        # 2. Revocar boleto y QR
        boleto.estado = "CANCELADO"
        boleto.asiento_actual = None
        boleto.qr_nonce = None
        boleto.motivo_cancelacion = (motivo or "Cancelado por el estudiante")[:255]
        boleto.cancelado_en = ahora
        boleto.actualizado_en = ahora

        # 3. Devolver +1 pasaje de forma idempotente
        idem_key = f"cancel:{boleto.id}"
        mov_existente = (
            await session.execute(select(MovimientoSaldo).where(MovimientoSaldo.idempotency_key == idem_key))
        ).scalar_one_or_none()
        if mov_existente is None:
            usuario.pasajes_disponibles += 1
            session.add(
                MovimientoSaldo(
                    usuario_id=usuario.id,
                    tipo="REEMBOLSO_CANCELACION",
                    delta=1,
                    saldo_resultante=usuario.pasajes_disponibles,
                    referencia_id=boleto.id,
                    idempotency_key=idem_key,
                    descripcion=f"Recuperación de pasaje por cancelación ({salida.ruta_id} {salida.hora_salida})",
                )
            )

        ruta = await session.get(Ruta, salida.ruta_id)
        evento_payload = await event_bus.registrar_y_publicar(
            session,
            tipo="BOLETO_CANCELADO",
            entidad_id=boleto.id,
            matricula=usuario.matricula,
            mensaje=(
                f"{usuario.matricula} canceló boleto en {salida.ruta_id} ({salida.hora_salida}); "
                f"asiento #{asiento_liberado} liberado y +1 pasaje recuperado"
            ),
            datos={
                "salidaId": salida.id,
                "asientoLiberado": asiento_liberado,
                "pasajesDisponibles": usuario.pasajes_disponibles,
            },
        )
        await session.commit()
        boleto_dict = _boleto_a_dict(boleto, salida, ruta, usuario, incluir_imagen_qr=False)
        saldo_nuevo = usuario.pasajes_disponibles

    if evento_payload is not None:
        await event_bus.difundir(evento_payload)

    return 200, {
        "ok": True,
        "mensaje": "Boleto cancelado. El QR quedó invalidado y recuperaste 1 pasaje en tu saldo.",
        "boleto": boleto_dict,
        "pasajesDisponibles": saldo_nuevo,
    }
