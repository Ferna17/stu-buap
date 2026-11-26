"""Servicio de rutas, salidas, gestión de horarios y mapa 2+2 de 36 asientos en tiempo real."""

from datetime import datetime, timedelta, timezone
import re
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import aplicar_bloqueo_fila, candado_escritura_critica
from servidor.esquemas import (
    SolicitudActualizarSalida,
    SolicitudCrearRuta,
    SolicitudCrearSalida,
    SolicitudEstadoRuta,
    asegurar_utc,
)
from servidor.eventos.bus_eventos import bus_eventos
from servidor.modelos.entidades import (
    Boleto,
    MovimientoSaldo,
    OcupacionAsiento,
    Ruta,
    Salida,
    Usuario,
)


def calcular_estado_actual(
    salida: Salida,
    total_ocupados: int,
    ahora: datetime | None = None,
    ruta_activa: bool = True,
) -> str:
    """Calcula el estado operativo real de una salida STU."""
    if not ruta_activa:
        return "SUSPENDIDA"
    if salida.estado_base == "CANCELADA":
        return "CANCELADA"
    ahora_utc = ahora or datetime.now(timezone.utc)
    if salida.estado_base == "PROXIMO":
        return "PROXIMO"
    if salida.estado_base == "FINALIZADA":
        return "FINALIZADA"
    fecha_salida = asegurar_utc(salida.fecha_hora_salida)
    if fecha_salida is not None and fecha_salida <= ahora_utc:
        return "FINALIZADA"
    if salida.estado_base == "LLENO" or total_ocupados >= salida.capacidad:
        return "LLENO"
    return "DISPONIBLE"


def construir_mapa_asientos(
    capacidad: int,
    ocupacion_por_asiento: dict[int, str],
    matricula_actual: str | None = None,
    incluir_titulares: bool = False,
) -> list[dict]:
    """Genera lista ordenada del asiento 1 al 36 con estado DISPONIBLE, OCUPADO o MI_ASIENTO."""
    matricula_limpia = (matricula_actual or "").strip().lower()
    mapa = []
    for numero in range(1, capacidad + 1):
        titular = ocupacion_por_asiento.get(numero)
        if titular is None:
            estado = "DISPONIBLE"
        elif matricula_limpia and titular.strip().lower() == matricula_limpia:
            estado = "MI_ASIENTO"
        else:
            estado = "OCUPADO"
        entrada = {"numero": numero, "estado": estado}
        if incluir_titulares:
            entrada["titular"] = titular
        mapa.append(entrada)
    return mapa


def salida_a_diccionario(
    salida: Salida,
    ruta: Ruta | None,
    ocupacion_por_asiento: dict[int, str],
    matricula_actual: str | None = None,
    incluir_mapa: bool = False,
    incluir_titulares: bool = False,
) -> dict:
    """Serializa una salida junto con su cupo y estado en tiempo real."""
    ahora = datetime.now(timezone.utc)
    ruta_activa = bool(ruta.activa) if ruta is not None else True
    total_ocupados = min(len(ocupacion_por_asiento), salida.capacidad)
    total_disponibles = max(0, salida.capacidad - total_ocupados)
    estado_actual = calcular_estado_actual(salida, total_ocupados, ahora, ruta_activa=ruta_activa)
    fecha_utc = asegurar_utc(salida.fecha_hora_salida)
    minutos_restantes = (
        int((fecha_utc - ahora).total_seconds() // 60) if fecha_utc is not None else None
    )

    mi_asiento = None
    if matricula_actual:
        mat_minusculas = matricula_actual.strip().lower()
        for numero, mat in ocupacion_por_asiento.items():
            if mat.strip().lower() == mat_minusculas:
                mi_asiento = numero
                break

    datos = {
        "id": salida.id,
        "rutaId": salida.ruta_id,
        "rutaActiva": ruta_activa,
        "nombreRuta": ruta.nombre if ruta else salida.ruta_id,
        "origen": ruta.origen if ruta else "",
        "destino": ruta.destino if ruta else "",
        "horaSalida": salida.hora_salida,
        "fechaHoraSalida": fecha_utc.isoformat() if fecha_utc else None,
        "minutosRestantes": minutos_restantes,
        "anden": salida.anden,
        "capacidad": salida.capacidad,
        "totalOcupados": total_ocupados,
        "totalDisponibles": total_disponibles,
        "estadoBase": salida.estado_base,
        "estadoActual": estado_actual,
        "miAsiento": mi_asiento,
    }
    if incluir_mapa:
        datos["mapaAsientos"] = construir_mapa_asientos(
            salida.capacidad,
            ocupacion_por_asiento,
            matricula_actual,
            incluir_titulares=incluir_titulares,
        )
    return datos


async def listar_rutas(sesion: AsyncSession) -> list[dict]:
    """Retorna todas las rutas activas del STU BUAP."""
    rutas = (await sesion.execute(select(Ruta).where(Ruta.activa.is_(True)).order_by(Ruta.id))).scalars().all()
    return [
        {"id": r.id, "nombre": r.nombre, "origen": r.origen, "destino": r.destino, "activa": r.activa}
        for r in rutas
    ]


async def listar_todas_rutas_admin(sesion: AsyncSession) -> list[dict]:
    """Retorna todas las rutas (activas y suspendidas) con conteo de salidas y boletos vigentes."""
    rutas = (await sesion.execute(select(Ruta).order_by(Ruta.id))).scalars().all()
    salidas = (await sesion.execute(select(Salida))).scalars().all()

    salidas_por_ruta: dict[str, int] = {}
    ruta_de_salida: dict[str, str] = {}
    for s in salidas:
        salidas_por_ruta[s.ruta_id] = salidas_por_ruta.get(s.ruta_id, 0) + 1
        ruta_de_salida[s.id] = s.ruta_id

    boletos_confirmados = (
        await sesion.execute(select(Boleto.salida_id).where(Boleto.estado == "CONFIRMADO"))
    ).scalars().all()
    boletos_por_ruta: dict[str, int] = {}
    for sid in boletos_confirmados:
        rid = ruta_de_salida.get(sid)
        if rid:
            boletos_por_ruta[rid] = boletos_por_ruta.get(rid, 0) + 1

    return [
        {
            "id": r.id,
            "nombre": r.nombre,
            "origen": r.origen,
            "destino": r.destino,
            "activa": r.activa,
            "totalSalidas": salidas_por_ruta.get(r.id, 0),
            "boletosConfirmados": boletos_por_ruta.get(r.id, 0),
        }
        for r in rutas
    ]


async def listar_salidas(
    sesion: AsyncSession,
    ruta_id: str | None = None,
    matricula_actual: str | None = None,
    incluir_mapa: bool = False,
    incluir_titulares: bool = False,
    solo_rutas_activas: bool = True,
) -> list[dict]:
    """Retorna las salidas filtradas por ruta con ocupación actualizada."""
    mapa_rutas = {r.id: r for r in (await sesion.execute(select(Ruta))).scalars().all()}
    consulta = select(Salida)
    if ruta_id:
        consulta = consulta.where(Salida.ruta_id == ruta_id.strip())
    if solo_rutas_activas:
        rutas_activas_ids = [rid for rid, r in mapa_rutas.items() if r.activa]
        if not rutas_activas_ids:
            return []
        consulta = consulta.where(Salida.ruta_id.in_(rutas_activas_ids), Salida.estado_base != "CANCELADA")

    salidas = (
        await sesion.execute(consulta.order_by(Salida.fecha_hora_salida.asc().nulls_last(), Salida.id))
    ).scalars().all()

    ids_salidas = [s.id for s in salidas]
    ocup_por_salida: dict[str, dict[int, str]] = {sid: {} for sid in ids_salidas}
    if ids_salidas:
        ocupaciones = (
            await sesion.execute(
                select(OcupacionAsiento).where(OcupacionAsiento.salida_id.in_(ids_salidas))
            )
        ).scalars().all()
        for oc in ocupaciones:
            ocup_por_salida.setdefault(oc.salida_id, {})[oc.numero_asiento] = oc.matricula_titular

    return [
        salida_a_diccionario(
            s,
            mapa_rutas.get(s.ruta_id),
            ocup_por_salida.get(s.id, {}),
            matricula_actual=matricula_actual,
            incluir_mapa=incluir_mapa,
            incluir_titulares=incluir_titulares,
        )
        for s in salidas
    ]


async def obtener_detalle_salida(
    sesion: AsyncSession,
    salida_id: str,
    matricula_actual: str | None = None,
    incluir_titulares: bool = False,
) -> dict | None:
    """Retorna una salida específica con su mapa completo de 36 asientos."""
    salida = await sesion.get(Salida, salida_id.strip())
    if salida is None:
        return None
    ruta = await sesion.get(Ruta, salida.ruta_id)
    ocupaciones = (
        await sesion.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == salida.id))
    ).scalars().all()
    mapa = {oc.numero_asiento: oc.matricula_titular for oc in ocupaciones}
    return salida_a_diccionario(
        salida,
        ruta,
        mapa,
        matricula_actual=matricula_actual,
        incluir_mapa=True,
        incluir_titulares=incluir_titulares,
    )


def _formatear_hora_12h(fecha: datetime) -> str:
    """Convierte una fecha con zona horaria a texto local de 12 horas en formato AM/PM (ej. '05:30 p. m.')."""
    local = fecha.astimezone()
    hora_24 = local.hour
    periodo = "a. m." if hora_24 < 12 else "p. m."
    hora_12 = hora_24 % 12 or 12
    return f"{hora_12:02d}:{local.minute:02d} {periodo}"


def _resolver_fecha_hora_salida(
    estado_base: str, hora_salida: str, fecha_hora_texto: str | None
) -> tuple[bool, str, datetime | None]:
    """Convierte fecha/hora ISO o deriva un horario futuro válido para salidas activas."""
    if estado_base == "PROXIMO":
        return True, "", None

    ahora_local = datetime.now().astimezone()
    if fecha_hora_texto and fecha_hora_texto.strip():
        try:
            texto = fecha_hora_texto.strip().replace("Z", "+00:00")
            parseada = datetime.fromisoformat(texto)
            if parseada.tzinfo is None:
                parseada = parseada.replace(tzinfo=ahora_local.tzinfo)
            fecha_utc = parseada.astimezone(timezone.utc)
        except ValueError:
            return False, "Formato de fecha y hora inválido. Usa AAAA-MM-DDTHH:MM.", None
        if fecha_utc <= datetime.now(timezone.utc):
            return False, "La fecha y hora de salida debe estar en el futuro.", None
        return True, "", fecha_utc

    texto_hora = hora_salida.strip()
    coincidencia_12 = re.match(
        r"^(\d{1,2}):(\d{2})\s*(a\.?\s*m\.?|p\.?\s*m\.?)$",
        texto_hora,
        flags=re.IGNORECASE,
    )
    if coincidencia_12:
        horas_12 = int(coincidencia_12.group(1))
        minutos = int(coincidencia_12.group(2))
        es_pm = coincidencia_12.group(3).lower().startswith("p")
        if not (1 <= horas_12 <= 12 and 0 <= minutos <= 59):
            return False, "La hora de salida en formato AM/PM debe estar entre 01:00 y 12:59.", None
        horas = (horas_12 % 12) + (12 if es_pm else 0)
        candidata = ahora_local.replace(hour=horas, minute=minutos, second=0, microsecond=0)
        if candidata <= ahora_local + timedelta(minutes=5):
            candidata = candidata + timedelta(days=1)
        return True, "", candidata.astimezone(timezone.utc)

    coincidencia = re.match(r"^(\d{1,2}):(\d{2})$", texto_hora)
    if coincidencia:
        horas, minutos = int(coincidencia.group(1)), int(coincidencia.group(2))
        if not (0 <= horas <= 23 and 0 <= minutos <= 59):
            return False, "La hora de salida debe estar entre 00:00 y 23:59.", None
        candidata = ahora_local.replace(hour=horas, minute=minutos, second=0, microsecond=0)
        if candidata <= ahora_local + timedelta(minutes=5):
            candidata = candidata + timedelta(days=1)
        return True, "", candidata.astimezone(timezone.utc)

    return True, "", datetime.now(timezone.utc) + timedelta(hours=2)


def _generar_id_salida(ruta_id: str, hora_salida: str) -> str:
    clave_ruta = re.sub(r"[^a-z0-9]+", "-", ruta_id.lower()).strip("-")
    clave_hora = re.sub(r"[^a-z0-9]+", "", hora_salida.lower())[:8] or "horario"
    sufijo = uuid.uuid4().hex[:4]
    return f"{clave_ruta}-{clave_hora}-{sufijo}"


async def crear_salida(
    sesion: AsyncSession, solicitud: SolicitudCrearSalida
) -> tuple[int, dict]:
    """Da de alta un nuevo horario en una ruta existente y lo publica en tiempo real."""
    hora_provista = (solicitud.horaSalida or "").strip()
    if solicitud.estadoBase != "PROXIMO" and not hora_provista and not (solicitud.fechaHoraSalida or "").strip():
        return 400, {"ok": False, "mensaje": "Debes indicar la fecha y hora de salida."}

    hora_limpia = (
        hora_provista or "Hora por confirmar"
        if solicitud.estadoBase == "PROXIMO"
        else hora_provista
    )
    ok_fecha, error_fecha, fecha_utc = _resolver_fecha_hora_salida(
        solicitud.estadoBase, hora_limpia, solicitud.fechaHoraSalida
    )
    if not ok_fecha:
        return 400, {"ok": False, "mensaje": error_fecha}

    if solicitud.estadoBase != "PROXIMO" and not hora_limpia and fecha_utc is not None:
        hora_limpia = _formatear_hora_12h(fecha_utc)

    async with candado_escritura_critica(sesion):
        ruta = await sesion.get(Ruta, solicitud.rutaId.strip())
        if ruta is None:
            return 404, {"ok": False, "mensaje": "La ruta seleccionada no existe."}

        salida_id = _generar_id_salida(ruta.id, hora_limpia)
        nueva_salida = Salida(
            id=salida_id,
            ruta_id=ruta.id,
            hora_salida=hora_limpia,
            fecha_hora_salida=fecha_utc,
            anden=solicitud.anden.strip(),
            capacidad=solicitud.capacidad,
            estado_base=solicitud.estadoBase,
        )
        sesion.add(nueva_salida)
        ruta_nombre = ruta.nombre
        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="SALIDA_CREADA",
            entidad_id=nueva_salida.id,
            mensaje=f"Nuevo horario agregado en {ruta_nombre}: {nueva_salida.hora_salida} ({nueva_salida.anden})",
            datos={"rutaId": ruta.id, "salidaId": nueva_salida.id, "estado": nueva_salida.estado_base},
        )
        await sesion.commit()
        salida_dict = salida_a_diccionario(nueva_salida, ruta, {}, incluir_mapa=True, incluir_titulares=True)

    await bus_eventos.difundir(paquete_evento)
    return 201, {
        "ok": True,
        "mensaje": f"Horario {salida_dict['horaSalida']} agregado correctamente a la ruta {ruta_nombre}.",
        "salida": salida_dict,
    }


async def actualizar_salida(
    sesion: AsyncSession, salida_id: str, solicitud: SolicitudActualizarSalida
) -> tuple[int, dict]:
    """Actualiza horario, andén o activa una salida PROXIMO pasándola a DISPONIBLE."""
    async with candado_escritura_critica(sesion):
        salida = await sesion.get(Salida, salida_id.strip())
        if salida is None:
            return 404, {"ok": False, "mensaje": "No se encontró la salida seleccionada."}

        ruta = await sesion.get(Ruta, salida.ruta_id)
        nuevo_estado = solicitud.estadoBase or salida.estado_base
        hora_solicitada = solicitud.horaSalida.strip() if solicitud.horaSalida is not None else None
        nueva_hora = hora_solicitada if hora_solicitada is not None else salida.hora_salida

        if nuevo_estado == "DISPONIBLE" and (
            salida.fecha_hora_salida is None
            or solicitud.fechaHoraSalida is not None
            or hora_solicitada is not None
        ):
            ok_fecha, error_fecha, fecha_utc = _resolver_fecha_hora_salida(
                nuevo_estado, nueva_hora, solicitud.fechaHoraSalida
            )
            if not ok_fecha:
                return 400, {"ok": False, "mensaje": error_fecha}
            salida.fecha_hora_salida = fecha_utc
            if hora_solicitada is None and solicitud.fechaHoraSalida is not None and fecha_utc is not None:
                nueva_hora = _formatear_hora_12h(fecha_utc)
        elif nuevo_estado == "PROXIMO":
            salida.fecha_hora_salida = None
            if hora_solicitada is None:
                nueva_hora = "Hora por confirmar"

        salida.estado_base = nuevo_estado
        salida.hora_salida = nueva_hora
        if solicitud.anden is not None:
            salida.anden = solicitud.anden.strip()

        ocupaciones = (
            await sesion.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == salida.id))
        ).scalars().all()
        mapa = {oc.numero_asiento: oc.matricula_titular for oc in ocupaciones}

        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="SALIDA_ACTUALIZADA",
            entidad_id=salida.id,
            mensaje=f"Horario actualizado en {salida.ruta_id}: {salida.hora_salida} · {salida.anden} ({salida.estado_base})",
            datos={"rutaId": salida.ruta_id, "salidaId": salida.id, "estado": salida.estado_base},
        )
        await sesion.commit()
        salida_dict = salida_a_diccionario(salida, ruta, mapa, incluir_mapa=True, incluir_titulares=True)

    await bus_eventos.difundir(paquete_evento)
    return 200, {
        "ok": True,
        "mensaje": f"Salida actualizada: {salida.hora_salida} ({salida.anden}).",
        "salida": salida_dict,
    }


async def eliminar_salida(sesion: AsyncSession, salida_id: str) -> tuple[int, dict]:
    """Elimina una salida únicamente si no tiene boletos confirmados o históricos asociados."""
    async with candado_escritura_critica(sesion):
        salida = await sesion.get(Salida, salida_id.strip())
        if salida is None:
            return 404, {"ok": False, "mensaje": "No se encontró la salida a eliminar."}

        boleto_asociado = (
            await sesion.execute(select(Boleto.id).where(Boleto.salida_id == salida.id).limit(1))
        ).scalar_one_or_none()
        if boleto_asociado is not None:
            return 409, {
                "ok": False,
                "mensaje": "No se puede eliminar este horario porque ya tiene boletos registrados.",
            }

        ruta_id = salida.ruta_id
        hora_texto = salida.hora_salida
        await sesion.execute(delete(OcupacionAsiento).where(OcupacionAsiento.salida_id == salida.id))
        await sesion.delete(salida)
        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="SALIDA_ELIMINADA",
            entidad_id=salida_id,
            mensaje=f"Horario eliminado de {ruta_id}: {hora_texto}",
            datos={"rutaId": ruta_id, "salidaId": salida_id},
        )
        await sesion.commit()

    await bus_eventos.difundir(paquete_evento)
    return 200, {"ok": True, "mensaje": f"Horario {hora_texto} eliminado correctamente."}


async def _cancelar_boletos_por_contingencia(
    sesion: AsyncSession,
    ids_salidas: list[str],
    motivo: str,
    ahora: datetime,
) -> tuple[int, int]:
    """Cancela boletos CONFIRMADO de las salidas dadas, libera asientos y devuelve +1 pasaje idempotente."""
    if not ids_salidas:
        return 0, 0

    boletos_activos = (
        await sesion.execute(
            aplicar_bloqueo_fila(
                select(Boleto).where(Boleto.salida_id.in_(ids_salidas), Boleto.estado == "CONFIRMADO"),
                sesion,
            )
        )
    ).scalars().all()

    boletos_cancelados = 0
    pasajes_reembolsados = 0
    motivo_limpio = (motivo or "Contingencia operativa STU BUAP")[:255]

    for boleto in boletos_activos:
        await sesion.execute(delete(OcupacionAsiento).where(OcupacionAsiento.boleto_id == boleto.id))
        boleto.estado = "CANCELADO"
        boleto.asiento_actual = None
        boleto.semilla_qr = None
        boleto.motivo_cancelacion = motivo_limpio
        boleto.cancelado_en = ahora
        boleto.actualizado_en = ahora
        boletos_cancelados += 1

        clave_unica = f"contingencia:{boleto.id}"
        mov_existente = (
            await sesion.execute(
                select(MovimientoSaldo).where(MovimientoSaldo.clave_idempotencia == clave_unica)
            )
        ).scalar_one_or_none()
        if mov_existente is None:
            usuario = (
                await sesion.execute(
                    aplicar_bloqueo_fila(select(Usuario).where(Usuario.id == boleto.usuario_id), sesion)
                )
            ).scalar_one_or_none()
            if usuario is not None:
                usuario.pasajes_disponibles += 1
                pasajes_reembolsados += 1
                sesion.add(
                    MovimientoSaldo(
                        usuario_id=usuario.id,
                        tipo="REEMBOLSO_CONTINGENCIA_STU",
                        variacion=1,
                        saldo_resultante=usuario.pasajes_disponibles,
                        referencia_id=boleto.id,
                        clave_idempotencia=clave_unica,
                        descripcion=f"Reembolso automático por contingencia STU: {motivo_limpio[:180]}",
                    )
                )

    # Liberar cualquier ocupación semilla o residual de esas salidas para dejarlas limpias
    await sesion.execute(delete(OcupacionAsiento).where(OcupacionAsiento.salida_id.in_(ids_salidas)))
    return boletos_cancelados, pasajes_reembolsados


async def crear_ruta(sesion: AsyncSession, solicitud: SolicitudCrearRuta) -> tuple[int, dict]:
    """Crea una ruta nueva en el catálogo oficial STU BUAP."""
    ruta_id = solicitud.id.strip()
    async with candado_escritura_critica(sesion):
        existente = await sesion.get(Ruta, ruta_id)
        if existente is not None:
            return 409, {"ok": False, "mensaje": f"Ya existe una ruta registrada con el código {ruta_id}."}

        nueva_ruta = Ruta(
            id=ruta_id,
            nombre=solicitud.nombre.strip(),
            origen=solicitud.origen.strip(),
            destino=solicitud.destino.strip(),
            activa=True,
        )
        sesion.add(nueva_ruta)
        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="RUTA_CREADA",
            entidad_id=nueva_ruta.id,
            mensaje=f"Nueva ruta STU registrada: {nueva_ruta.nombre} ({nueva_ruta.origen} -> {nueva_ruta.destino})",
            datos={"rutaId": nueva_ruta.id, "activa": True},
        )
        await sesion.commit()

    await bus_eventos.difundir(paquete_evento)
    return 201, {
        "ok": True,
        "mensaje": f"Ruta {nueva_ruta.nombre} creada y activada correctamente.",
        "ruta": {
            "id": nueva_ruta.id,
            "nombre": nueva_ruta.nombre,
            "origen": nueva_ruta.origen,
            "destino": nueva_ruta.destino,
            "activa": nueva_ruta.activa,
            "totalSalidas": 0,
            "boletosConfirmados": 0,
        },
    }


async def cambiar_estado_ruta(
    sesion: AsyncSession, ruta_id: str, solicitud: SolicitudEstadoRuta
) -> tuple[int, dict]:
    """Activa o suspende una ruta; al suspenderla puede cancelar boletos activos y devolver +1 pasaje."""
    ahora = datetime.now(timezone.utc)
    boletos_cancelados = 0
    pasajes_reembolsados = 0

    async with candado_escritura_critica(sesion):
        ruta = await sesion.get(Ruta, ruta_id.strip())
        if ruta is None:
            return 404, {"ok": False, "mensaje": "La ruta seleccionada no existe."}

        ruta.activa = solicitud.activa
        if not solicitud.activa and solicitud.reembolsarBoletosActivos:
            ids_salidas = (
                await sesion.execute(select(Salida.id).where(Salida.ruta_id == ruta.id))
            ).scalars().all()
            boletos_cancelados, pasajes_reembolsados = await _cancelar_boletos_por_contingencia(
                sesion, list(ids_salidas), solicitud.motivo, ahora
            )

        accion_txt = "reactivada" if ruta.activa else "suspendida"
        detalle_reembolso = (
            f" · {boletos_cancelados} boleto(s) cancelado(s) y {pasajes_reembolsados} pasaje(s) devueltos"
            if not ruta.activa and boletos_cancelados > 0
            else ""
        )
        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="RUTA_ESTADO_ACTUALIZADO",
            entidad_id=ruta.id,
            mensaje=f"Ruta {ruta.nombre} {accion_txt}{detalle_reembolso}",
            datos={
                "rutaId": ruta.id,
                "activa": ruta.activa,
                "boletosCancelados": boletos_cancelados,
                "pasajesReembolsados": pasajes_reembolsados,
            },
        )
        await sesion.commit()
        ruta_resp = {
            "id": ruta.id,
            "nombre": ruta.nombre,
            "origen": ruta.origen,
            "destino": ruta.destino,
            "activa": ruta.activa,
        }

    await bus_eventos.difundir(paquete_evento)
    return 200, {
        "ok": True,
        "mensaje": f"Ruta {ruta_resp['nombre']} {accion_txt} correctamente.{detalle_reembolso}",
        "ruta": ruta_resp,
        "boletosCancelados": boletos_cancelados,
        "pasajesReembolsados": pasajes_reembolsados,
    }


async def eliminar_ruta(sesion: AsyncSession, ruta_id: str) -> tuple[int, dict]:
    """Elimina una ruta únicamente si no tiene historial de boletos emitidos."""
    async with candado_escritura_critica(sesion):
        ruta = await sesion.get(Ruta, ruta_id.strip())
        if ruta is None:
            return 404, {"ok": False, "mensaje": "La ruta seleccionada no existe."}

        ids_salidas = (
            await sesion.execute(select(Salida.id).where(Salida.ruta_id == ruta.id))
        ).scalars().all()
        if ids_salidas:
            boleto_historico = (
                await sesion.execute(
                    select(Boleto.id).where(Boleto.salida_id.in_(list(ids_salidas))).limit(1)
                )
            ).scalar_one_or_none()
            if boleto_historico is not None:
                return 409, {
                    "ok": False,
                    "mensaje": (
                        "No se puede eliminar la ruta porque tiene historial de boletos emitidos. "
                        "Suspéndela para ocultarla sin perder la trazabilidad contable."
                    ),
                }
            await sesion.execute(
                delete(OcupacionAsiento).where(OcupacionAsiento.salida_id.in_(list(ids_salidas)))
            )
            await sesion.execute(delete(Salida).where(Salida.ruta_id == ruta.id))

        nombre_ruta = ruta.nombre
        id_limpio = ruta.id
        await sesion.delete(ruta)
        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="RUTA_ELIMINADA",
            entidad_id=id_limpio,
            mensaje=f"Ruta eliminada del catálogo: {nombre_ruta} ({id_limpio})",
            datos={"rutaId": id_limpio},
        )
        await sesion.commit()

    await bus_eventos.difundir(paquete_evento)
    return 200, {"ok": True, "mensaje": f"Ruta {nombre_ruta} eliminada permanentemente."}


async def cancelar_salida_por_contingencia(
    sesion: AsyncSession, salida_id: str, motivo: str
) -> tuple[int, dict]:
    """Cancela una salida operativa por contingencia, libera asientos y devuelve +1 pasaje a alumnos afectados."""
    ahora = datetime.now(timezone.utc)
    async with candado_escritura_critica(sesion):
        salida = await sesion.get(Salida, salida_id.strip())
        if salida is None:
            return 404, {"ok": False, "mensaje": "No se encontró la salida seleccionada."}

        ruta = await sesion.get(Ruta, salida.ruta_id)
        salida.estado_base = "CANCELADA"
        boletos_cancelados, pasajes_reembolsados = await _cancelar_boletos_por_contingencia(
            sesion, [salida.id], motivo, ahora
        )

        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="SALIDA_CANCELADA_CONTINGENCIA",
            entidad_id=salida.id,
            mensaje=(
                f"Contingencia en {salida.ruta_id} ({salida.hora_salida}): "
                f"{boletos_cancelados} boleto(s) cancelado(s) y +{pasajes_reembolsados} pasaje(s) devuelto(s)"
            ),
            datos={
                "rutaId": salida.ruta_id,
                "salidaId": salida.id,
                "estado": "CANCELADA",
                "boletosCancelados": boletos_cancelados,
                "pasajesReembolsados": pasajes_reembolsados,
            },
        )
        await sesion.commit()
        salida_dict = salida_a_diccionario(salida, ruta, {}, incluir_mapa=True, incluir_titulares=True)

    await bus_eventos.difundir(paquete_evento)
    return 200, {
        "ok": True,
        "mensaje": (
            f"Salida {salida_dict['horaSalida']} cancelada por contingencia. "
            f"Se reembolsaron {pasajes_reembolsados} pasaje(s) y se liberaron los asientos."
        ),
        "boletosCancelados": boletos_cancelados,
        "pasajesReembolsados": pasajes_reembolsados,
        "salida": salida_dict,
    }
