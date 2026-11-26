"""Servicio transaccional de boletos QR: reservación, cambio de horario y cancelación."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import aplicar_bloqueo_fila, candado_escritura_critica
from servidor.esquemas import asegurar_utc
from servidor.eventos.bus_eventos import bus_eventos
from servidor.modelos.entidades import (
    Boleto,
    CambioBoleto,
    MovimientoSaldo,
    OcupacionAsiento,
    PoliticaStu,
    Ruta,
    Salida,
    Usuario,
)
from servidor.seguridad.motor_qr import generar_codigo_qr, generar_imagen_qr_base64
from servidor.servicios.servicio_pagos import obtener_politica
from servidor.servicios.servicio_rutas import calcular_estado_actual, salida_a_diccionario


def _boleto_a_diccionario(
    boleto: Boleto,
    salida: Salida,
    ruta: Ruta | None,
    usuario: Usuario | None = None,
    incluir_imagen_qr: bool = True,
) -> dict:
    codigo_qr = None
    imagen_qr = None
    if boleto.estado == "CONFIRMADO":
        codigo_qr = generar_codigo_qr(boleto.id, boleto.salida_id, boleto.version_qr)
        if incluir_imagen_qr:
            imagen_qr = generar_imagen_qr_base64(codigo_qr)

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
        "versionQr": boleto.version_qr,
        "codigoQr": codigo_qr,
        "imagenQrBase64": imagen_qr,
        "cambiosRealizados": boleto.cambios_realizados,
        "motivoCancelacion": boleto.motivo_cancelacion,
        "creadoEn": boleto.creado_en.isoformat(),
        "actualizadoEn": boleto.actualizado_en.isoformat(),
        "canceladoEn": boleto.cancelado_en.isoformat() if boleto.cancelado_en else None,
        "utilizadoEn": boleto.utilizado_en.isoformat() if boleto.utilizado_en else None,
    }


def _menor_asiento_libre(ocupados: set[int], capacidad: int) -> int | None:
    for numero in range(1, capacidad + 1):
        if numero not in ocupados:
            return numero
    return None


async def reservar_boleto(
    sesion: AsyncSession,
    usuario_id: int,
    salida_id: str,
    asiento_solicitado: int | None = None,
) -> tuple[int, dict]:
    """Reserva un asiento 1..36 (elegido o menor disponible), descuenta 1 pasaje atómicamente y emite QR v1 (HU-06, HU-07)."""
    paquete_evento = None
    ahora = datetime.now(timezone.utc)

    async with candado_escritura_critica(sesion):
        usuario = (
            await sesion.execute(aplicar_bloqueo_fila(select(Usuario).where(Usuario.id == usuario_id), sesion))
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
            await sesion.execute(
                aplicar_bloqueo_fila(select(Salida).where(Salida.id == salida_id.strip()), sesion)
            )
        ).scalar_one_or_none()
        if salida is None:
            return 404, {"ok": False, "mensaje": "No se encontró la salida seleccionada."}

        ruta = await sesion.get(Ruta, salida.ruta_id)
        if ruta is None or not ruta.activa:
            return 400, {
                "ok": False,
                "mensaje": "La ruta se encuentra suspendida temporalmente y no admite reservaciones.",
            }
        ocupaciones = (
            await sesion.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == salida.id))
        ).scalars().all()
        asientos_ocupados = {oc.numero_asiento for oc in ocupaciones}
        estado_actual = calcular_estado_actual(salida, len(asientos_ocupados), ahora, ruta_activa=ruta.activa)

        if estado_actual in ("CANCELADA", "SUSPENDIDA"):
            return 400, {
                "ok": False,
                "mensaje": "Esta salida fue cancelada por contingencia o su ruta está suspendida.",
            }
        if estado_actual == "PROXIMO":
            return 400, {"ok": False, "mensaje": "Este autobús es próximo y aún tiene hora por confirmar"}
        if estado_actual == "FINALIZADA":
            return 400, {"ok": False, "mensaje": "Esta salida ya finalizó y no admite reservaciones"}

        if any(oc.matricula_titular.lower() == usuario.matricula.lower() for oc in ocupaciones):
            return 409, {"ok": False, "mensaje": "Ya tienes un asiento asignado en esta salida"}

        if estado_actual == "LLENO":
            return 409, {
                "ok": False,
                "mensaje": f"El autobús se encuentra lleno ({salida.capacidad} de {salida.capacidad} asientos ocupados)",
            }

        if asiento_solicitado is not None:
            if asiento_solicitado < 1 or asiento_solicitado > salida.capacidad:
                return 400, {
                    "ok": False,
                    "mensaje": f"El asiento #{asiento_solicitado} no existe en esta unidad (1 a {salida.capacidad}).",
                }
            if asiento_solicitado in asientos_ocupados:
                return 409, {
                    "ok": False,
                    "mensaje": f"El asiento #{asiento_solicitado} ya está ocupado. Elige otro asiento disponible.",
                }
            asiento_libre = asiento_solicitado
        else:
            asiento_libre = _menor_asiento_libre(asientos_ocupados, salida.capacidad)
            if asiento_libre is None:
                return 409, {
                    "ok": False,
                    "mensaje": f"El autobús se encuentra lleno ({salida.capacidad} de {salida.capacidad} asientos ocupados)",
                }

        boleto_id = str(uuid.uuid4())
        boleto = Boleto(
            id=boleto_id,
            usuario_id=usuario.id,
            salida_id=salida.id,
            asiento_actual=asiento_libre,
            estado="CONFIRMADO",
            version_qr=1,
            semilla_qr=uuid.uuid4().hex,
            cambios_realizados=0,
        )
        usuario.pasajes_disponibles -= 1

        sesion.add(boleto)
        await sesion.flush()
        sesion.add(
            OcupacionAsiento(
                salida_id=salida.id,
                numero_asiento=asiento_libre,
                matricula_titular=usuario.matricula,
                boleto_id=boleto.id,
            )
        )
        sesion.add(
            MovimientoSaldo(
                usuario_id=usuario.id,
                tipo="COMPRA_BOLETO",
                variacion=-1,
                saldo_resultante=usuario.pasajes_disponibles,
                referencia_id=boleto.id,
                clave_idempotencia=f"reserva:{boleto.id}",
                descripcion=f"Reservación {salida.ruta_id} {salida.hora_salida} asiento #{asiento_libre}",
            )
        )

        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="BOLETO_RESERVADO",
            entidad_id=boleto.id,
            matricula=usuario.matricula,
            mensaje=f"{usuario.matricula} reservó asiento #{asiento_libre} en {salida.ruta_id} ({salida.hora_salida})",
            datos={
                "salidaId": salida.id,
                "rutaId": salida.ruta_id,
                "asiento": asiento_libre,
                "versionQr": 1,
                "pasajesDisponibles": usuario.pasajes_disponibles,
            },
        )
        try:
            await sesion.commit()
        except IntegrityError:
            await sesion.rollback()
            return 409, {"ok": False, "mensaje": "El asiento fue ocupado por otro estudiante en este instante."}

        boleto_respuesta = _boleto_a_diccionario(boleto, salida, ruta, usuario=usuario)
        saldo_restante = usuario.pasajes_disponibles

    if paquete_evento is not None:
        await bus_eventos.difundir(paquete_evento)

    return 201, {
        "ok": True,
        "mensaje": f"Salida confirmada. Tu asiento asignado es el {asiento_libre} de {salida.capacidad}.",
        "boleto": boleto_respuesta,
        "pasajesDisponibles": saldo_restante,
    }


async def listar_boletos_usuario(
    sesion: AsyncSession, usuario_id: int, incluir_imagen_qr: bool = True
) -> list[dict]:
    """Consulta el historial completo de boletos del estudiante (HU-08)."""
    boletos = (
        await sesion.execute(
            select(Boleto).where(Boleto.usuario_id == usuario_id).order_by(Boleto.creado_en.desc())
        )
    ).scalars().all()
    if not boletos:
        return []
    mapa_salidas = {s.id: s for s in (await sesion.execute(select(Salida))).scalars().all()}
    mapa_rutas = {r.id: r for r in (await sesion.execute(select(Ruta))).scalars().all()}
    usuario = await sesion.get(Usuario, usuario_id)

    resultado = []
    for b in boletos:
        salida = mapa_salidas.get(b.salida_id)
        if salida is None:
            continue
        resultado.append(_boleto_a_diccionario(b, salida, mapa_rutas.get(salida.ruta_id), usuario, incluir_imagen_qr))
    return resultado


async def obtener_boleto_usuario(sesion: AsyncSession, usuario_id: int, boleto_id: str) -> tuple[int, dict]:
    """Consulta el detalle y código QR vigente de un boleto específico (HU-07, HU-08)."""
    boleto = await sesion.get(Boleto, boleto_id.strip())
    if boleto is None or boleto.usuario_id != usuario_id:
        return 404, {"ok": False, "mensaje": "No se encontró el boleto solicitado."}
    salida = await sesion.get(Salida, boleto.salida_id)
    if salida is None:
        return 404, {"ok": False, "mensaje": "Salida asociada no encontrada."}
    ruta = await sesion.get(Ruta, salida.ruta_id)
    usuario = await sesion.get(Usuario, usuario_id)
    return 200, {"ok": True, "boleto": _boleto_a_diccionario(boleto, salida, ruta, usuario)}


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
    sesion: AsyncSession,
    usuario_id: int,
    boleto_id: str,
) -> tuple[int, dict]:
    """Lista salidas alternativas válidas para adelantar o retrasar un viaje (HU-09)."""
    ahora = datetime.now(timezone.utc)
    boleto = await sesion.get(Boleto, boleto_id.strip())
    if boleto is None or boleto.usuario_id != usuario_id:
        return 404, {"ok": False, "mensaje": "No se encontró el boleto."}

    usuario = await sesion.get(Usuario, usuario_id)
    salida_actual = await sesion.get(Salida, boleto.salida_id)
    if salida_actual is None or usuario is None:
        return 404, {"ok": False, "mensaje": "No se encontró la salida actual del boleto."}

    politica = await obtener_politica(sesion)
    elegible, motivo = await _evaluar_elegibilidad_cambio(boleto, salida_actual, politica, ahora)
    if not elegible:
        return 200, {
            "ok": True,
            "elegible": False,
            "motivo": motivo,
            "salidasAlternativas": [],
        }

    consulta = select(Salida).where(Salida.id != salida_actual.id)
    if politica.cambio_misma_ruta_obligatorio:
        consulta = consulta.where(Salida.ruta_id == salida_actual.ruta_id)
    candidatas = (
        await sesion.execute(consulta.order_by(Salida.fecha_hora_salida.asc().nulls_last()))
    ).scalars().all()
    mapa_rutas = {r.id: r for r in (await sesion.execute(select(Ruta))).scalars().all()}

    alternativas = []
    for candidata in candidatas:
        ruta_cand = mapa_rutas.get(candidata.ruta_id)
        if ruta_cand is None or not ruta_cand.activa:
            continue
        ocupaciones = (
            await sesion.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == candidata.id))
        ).scalars().all()
        mapa = {oc.numero_asiento: oc.matricula_titular for oc in ocupaciones}
        estado_cand = calcular_estado_actual(candidata, len(mapa), ahora, ruta_activa=ruta_cand.activa)
        ya_tiene_asiento = any(m.lower() == usuario.matricula.lower() for m in mapa.values())
        if estado_cand == "DISPONIBLE" and not ya_tiene_asiento:
            alternativas.append(salida_a_diccionario(candidata, ruta_cand, mapa, usuario.matricula))

    return 200, {
        "ok": True,
        "elegible": True,
        "motivo": motivo,
        "cambiosRestantes": politica.max_cambios_por_boleto - boleto.cambios_realizados,
        "salidasAlternativas": alternativas,
    }


async def cambiar_salida_boleto(
    sesion: AsyncSession,
    usuario_id: int,
    boleto_id: str,
    nueva_salida_id: str,
) -> tuple[int, dict]:
    """Reasigna el boleto a otra salida atómicamente, libera asiento viejo y rota QR (HU-09)."""
    ahora = datetime.now(timezone.utc)
    paquete_evento = None

    async with candado_escritura_critica(sesion):
        boleto = (
            await sesion.execute(aplicar_bloqueo_fila(select(Boleto).where(Boleto.id == boleto_id.strip()), sesion))
        ).scalar_one_or_none()
        if boleto is None or boleto.usuario_id != usuario_id:
            return 404, {"ok": False, "mensaje": "No se encontró el boleto."}

        usuario = await sesion.get(Usuario, usuario_id)
        salida_origen = await sesion.get(Salida, boleto.salida_id)
        salida_destino = (
            await sesion.execute(
                aplicar_bloqueo_fila(select(Salida).where(Salida.id == nueva_salida_id.strip()), sesion)
            )
        ).scalar_one_or_none()
        if usuario is None or salida_origen is None or salida_destino is None:
            return 404, {"ok": False, "mensaje": "Salida de destino no encontrada."}

        if salida_destino.id == salida_origen.id:
            return 400, {"ok": False, "mensaje": "El boleto ya pertenece a la salida seleccionada."}

        politica = await obtener_politica(sesion)
        elegible, motivo = await _evaluar_elegibilidad_cambio(boleto, salida_origen, politica, ahora)
        if not elegible:
            return 400, {"ok": False, "mensaje": motivo}

        if politica.cambio_misma_ruta_obligatorio and salida_destino.ruta_id != salida_origen.ruta_id:
            return 400, {
                "ok": False,
                "mensaje": f"Las políticas activas solo permiten cambios dentro de la ruta {salida_origen.ruta_id}.",
            }

        ruta_destino = await sesion.get(Ruta, salida_destino.ruta_id)
        if ruta_destino is None or not ruta_destino.activa:
            return 400, {
                "ok": False,
                "mensaje": "La ruta de destino está suspendida y no admite cambios de horario.",
            }

        ocup_destino = (
            await sesion.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == salida_destino.id))
        ).scalars().all()
        asientos_destino = {oc.numero_asiento for oc in ocup_destino}
        estado_destino = calcular_estado_actual(
            salida_destino, len(asientos_destino), ahora, ruta_activa=ruta_destino.activa
        )

        if estado_destino in ("CANCELADA", "SUSPENDIDA"):
            return 400, {
                "ok": False,
                "mensaje": "La salida destino fue cancelada o pertenece a una ruta suspendida.",
            }
        if estado_destino != "DISPONIBLE":
            return 409, {
                "ok": False,
                "mensaje": f"La salida destino no está disponible para cambios (estado: {estado_destino}).",
            }
        if any(oc.matricula_titular.lower() == usuario.matricula.lower() for oc in ocup_destino):
            return 409, {
                "ok": False,
                "mensaje": "Ya cuentas con otro asiento asignado en la salida de destino.",
            }

        nuevo_asiento = _menor_asiento_libre(asientos_destino, salida_destino.capacidad)
        if nuevo_asiento is None:
            return 409, {"ok": False, "mensaje": "La salida de destino se encuentra llena."}

        asiento_anterior = boleto.asiento_actual or 0
        version_anterior = boleto.version_qr
        version_nueva = version_anterior + 1

        # 1. Liberar asiento en la salida anterior
        await sesion.execute(delete(OcupacionAsiento).where(OcupacionAsiento.boleto_id == boleto.id))
        await sesion.flush()

        # 2. Bloquear nuevo asiento en la salida destino
        sesion.add(
            OcupacionAsiento(
                salida_id=salida_destino.id,
                numero_asiento=nuevo_asiento,
                matricula_titular=usuario.matricula,
                boleto_id=boleto.id,
            )
        )

        # 3. Actualizar boleto e invalidar QR anterior rotando versión y semilla
        boleto.salida_id = salida_destino.id
        boleto.asiento_actual = nuevo_asiento
        boleto.version_qr = version_nueva
        boleto.semilla_qr = uuid.uuid4().hex
        boleto.cambios_realizados += 1
        boleto.actualizado_en = ahora

        sesion.add(
            CambioBoleto(
                boleto_id=boleto.id,
                salida_origen_id=salida_origen.id,
                asiento_origen=asiento_anterior,
                salida_destino_id=salida_destino.id,
                asiento_destino=nuevo_asiento,
                version_qr_anterior=version_anterior,
                version_qr_nueva=version_nueva,
            )
        )

        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="BOLETO_CAMBIADO",
            entidad_id=boleto.id,
            matricula=usuario.matricula,
            mensaje=(
                f"{usuario.matricula} cambió boleto de {salida_origen.hora_salida} (#{asiento_anterior}) "
                f"a {salida_destino.hora_salida} (#{nuevo_asiento}). QR v{version_anterior} invalidado -> v{version_nueva}"
            ),
            datos={
                "salidaOrigenId": salida_origen.id,
                "asientoOrigen": asiento_anterior,
                "salidaDestinoId": salida_destino.id,
                "asientoDestino": nuevo_asiento,
                "versionQrAnterior": version_anterior,
                "versionQrNueva": version_nueva,
            },
        )
        await sesion.commit()
        boleto_respuesta = _boleto_a_diccionario(boleto, salida_destino, ruta_destino, usuario)

    if paquete_evento is not None:
        await bus_eventos.difundir(paquete_evento)

    return 200, {
        "ok": True,
        "mensaje": (
            f"Viaje modificado a las {salida_destino.hora_salida} (asiento #{nuevo_asiento}). "
            "Tu código QR anterior quedó invalidado y se generó uno nuevo."
        ),
        "boleto": boleto_respuesta,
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
    sesion: AsyncSession,
    usuario_id: int,
    boleto_id: str,
) -> tuple[int, dict]:
    """Muestra al estudiante las consecuencias antes de confirmar la cancelación (HU-10 Criterio 1)."""
    ahora = datetime.now(timezone.utc)
    boleto = await sesion.get(Boleto, boleto_id.strip())
    if boleto is None or boleto.usuario_id != usuario_id:
        return 404, {"ok": False, "mensaje": "No se encontró el boleto."}
    salida = await sesion.get(Salida, boleto.salida_id)
    if salida is None:
        return 404, {"ok": False, "mensaje": "No se encontró la salida."}
    politica = await obtener_politica(sesion)
    elegible, motivo, minutos = _evaluar_cancelacion(boleto, salida, politica, ahora)

    consecuencias = (
        [
            f"Tu boleto pasará a estado CANCELADO y su QR v{boleto.version_qr} dejará de ser válido para abordar.",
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
        "minutosRestantesSalida": minutos,
        "minMinutosRequeridos": politica.min_minutos_cancelacion,
        "pasajesARecuperar": 1 if elegible else 0,
        "consecuencias": consecuencias,
    }


async def cancelar_boleto(
    sesion: AsyncSession,
    usuario_id: int,
    boleto_id: str,
    motivo: str = "Cancelación solicitada por el estudiante",
) -> tuple[int, dict]:
    """Cancela el boleto, libera el asiento 1..36, invalida QR y devuelve +1 pasaje (HU-10)."""
    ahora = datetime.now(timezone.utc)
    paquete_evento = None

    async with candado_escritura_critica(sesion):
        boleto = (
            await sesion.execute(aplicar_bloqueo_fila(select(Boleto).where(Boleto.id == boleto_id.strip()), sesion))
        ).scalar_one_or_none()
        if boleto is None or boleto.usuario_id != usuario_id:
            return 404, {"ok": False, "mensaje": "No se encontró el boleto."}

        usuario = (
            await sesion.execute(aplicar_bloqueo_fila(select(Usuario).where(Usuario.id == usuario_id), sesion))
        ).scalar_one()
        salida = await sesion.get(Salida, boleto.salida_id)
        if salida is None:
            return 404, {"ok": False, "mensaje": "Salida no encontrada."}

        politica = await obtener_politica(sesion)
        elegible, mensaje_eval, _ = _evaluar_cancelacion(boleto, salida, politica, ahora)
        if not elegible:
            codigo = 409 if boleto.estado != "CONFIRMADO" else 400
            return codigo, {"ok": False, "mensaje": mensaje_eval}

        asiento_liberado = boleto.asiento_actual

        # 1. Liberar asiento en la salida para otro estudiante
        await sesion.execute(delete(OcupacionAsiento).where(OcupacionAsiento.boleto_id == boleto.id))

        # 2. Revocar boleto y QR
        boleto.estado = "CANCELADO"
        boleto.asiento_actual = None
        boleto.semilla_qr = None
        boleto.motivo_cancelacion = (motivo or "Cancelado por el estudiante")[:255]
        boleto.cancelado_en = ahora
        boleto.actualizado_en = ahora

        # 3. Devolver +1 pasaje de forma idempotente
        clave_unica = f"cancel:{boleto.id}"
        mov_existente = (
            await sesion.execute(
                select(MovimientoSaldo).where(MovimientoSaldo.clave_idempotencia == clave_unica)
            )
        ).scalar_one_or_none()
        if mov_existente is None:
            usuario.pasajes_disponibles += 1
            sesion.add(
                MovimientoSaldo(
                    usuario_id=usuario.id,
                    tipo="REEMBOLSO_CANCELACION",
                    variacion=1,
                    saldo_resultante=usuario.pasajes_disponibles,
                    referencia_id=boleto.id,
                    clave_idempotencia=clave_unica,
                    descripcion=f"Recuperación de pasaje por cancelación ({salida.ruta_id} {salida.hora_salida})",
                )
            )

        ruta = await sesion.get(Ruta, salida.ruta_id)
        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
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
        await sesion.commit()
        boleto_respuesta = _boleto_a_diccionario(boleto, salida, ruta, usuario, incluir_imagen_qr=False)
        saldo_nuevo = usuario.pasajes_disponibles

    if paquete_evento is not None:
        await bus_eventos.difundir(paquete_evento)

    return 200, {
        "ok": True,
        "mensaje": "Boleto cancelado. El QR quedó invalidado y recuperaste 1 pasaje en tu saldo.",
        "boleto": boleto_respuesta,
        "pasajesDisponibles": saldo_nuevo,
    }
