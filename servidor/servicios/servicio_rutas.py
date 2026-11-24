"""Servicio de rutas, salidas, gestión de horarios y mapa 2+2 de 36 asientos en tiempo real."""

from datetime import datetime, timedelta, timezone
import re
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import candado_escritura_critica
from servidor.esquemas import (
    SolicitudActualizarSalida,
    SolicitudCrearSalida,
    asegurar_utc,
)
from servidor.eventos.bus_eventos import bus_eventos
from servidor.modelos.entidades import Boleto, OcupacionAsiento, Ruta, Salida


def calcular_estado_actual(salida: Salida, total_ocupados: int, ahora: datetime | None = None) -> str:
    """Calcula el estado operativo real de una salida STU."""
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
    total_ocupados = min(len(ocupacion_por_asiento), salida.capacidad)
    total_disponibles = max(0, salida.capacidad - total_ocupados)
    estado_actual = calcular_estado_actual(salida, total_ocupados, ahora)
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
    rutas = (await sesion.execute(select(Ruta).where(Ruta.activa.is_(True)))).scalars().all()
    return [
        {"id": r.id, "nombre": r.nombre, "origen": r.origen, "destino": r.destino, "activa": r.activa}
        for r in rutas
    ]


async def listar_salidas(
    sesion: AsyncSession,
    ruta_id: str | None = None,
    matricula_actual: str | None = None,
    incluir_mapa: bool = False,
    incluir_titulares: bool = False,
) -> list[dict]:
    """Retorna las salidas filtradas por ruta con ocupación actualizada."""
    mapa_rutas = {r.id: r for r in (await sesion.execute(select(Ruta))).scalars().all()}
    consulta = select(Salida)
    if ruta_id:
        consulta = consulta.where(Salida.ruta_id == ruta_id.strip())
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

    coincidencia = re.match(r"^(\d{1,2}):(\d{2})$", hora_salida.strip())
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
    ruta = await sesion.get(Ruta, solicitud.rutaId.strip())
    if ruta is None:
        return 404, {"ok": False, "mensaje": "La ruta seleccionada no existe."}

    hora_limpia = (
        "Hora por confirmar"
        if solicitud.estadoBase == "PROXIMO" and not solicitud.horaSalida.strip()
        else solicitud.horaSalida.strip()
    )
    ok_fecha, error_fecha, fecha_utc = _resolver_fecha_hora_salida(
        solicitud.estadoBase, hora_limpia, solicitud.fechaHoraSalida
    )
    if not ok_fecha:
        return 400, {"ok": False, "mensaje": error_fecha}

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

    async with candado_escritura_critica(sesion):
        sesion.add(nueva_salida)
        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
            tipo="SALIDA_CREADA",
            entidad_id=nueva_salida.id,
            mensaje=f"Nuevo horario agregado en {ruta.nombre}: {nueva_salida.hora_salida} ({nueva_salida.anden})",
            datos={"rutaId": ruta.id, "salidaId": nueva_salida.id, "estado": nueva_salida.estado_base},
        )
        await sesion.commit()

    await bus_eventos.difundir(paquete_evento)
    return 201, {
        "ok": True,
        "mensaje": f"Horario {nueva_salida.hora_salida} agregado correctamente a la ruta {ruta.nombre}.",
        "salida": salida_a_diccionario(nueva_salida, ruta, {}, incluir_mapa=True, incluir_titulares=True),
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
        nueva_hora = solicitud.horaSalida.strip() if solicitud.horaSalida is not None else salida.hora_salida

        if nuevo_estado == "DISPONIBLE" and (
            salida.fecha_hora_salida is None
            or solicitud.fechaHoraSalida is not None
            or solicitud.horaSalida is not None
        ):
            ok_fecha, error_fecha, fecha_utc = _resolver_fecha_hora_salida(
                nuevo_estado, nueva_hora, solicitud.fechaHoraSalida
            )
            if not ok_fecha:
                return 400, {"ok": False, "mensaje": error_fecha}
            salida.fecha_hora_salida = fecha_utc
        elif nuevo_estado == "PROXIMO":
            salida.fecha_hora_salida = None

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
