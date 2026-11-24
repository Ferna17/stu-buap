"""Servicio de rutas, salidas y mapa 2+2 de 36 asientos en tiempo real (HU-06)."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import OcupacionAsiento, Ruta, Salida
from app.schemas import asegurar_utc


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
) -> list[dict]:
    """Genera lista ordenada 1..36 con estado DISPONIBLE, OCUPADO o MI_ASIENTO."""
    matricula_limpia = (matricula_actual or "").strip().lower()
    mapa = []
    for num in range(1, capacidad + 1):
        titular = ocupacion_por_asiento.get(num)
        if titular is None:
            estado = "DISPONIBLE"
        elif matricula_limpia and titular.strip().lower() == matricula_limpia:
            estado = "MI_ASIENTO"
        else:
            estado = "OCUPADO"
        mapa.append({"numero": num, "estado": estado})
    return mapa


def salida_a_dict(
    salida: Salida,
    ruta: Ruta | None,
    ocupacion_por_asiento: dict[int, str],
    matricula_actual: str | None = None,
    incluir_mapa: bool = False,
) -> dict:
    """Serializa una salida junto con conteo de cupo y estado en tiempo real."""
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
        mat_low = matricula_actual.strip().lower()
        for num, mat in ocupacion_por_asiento.items():
            if mat.strip().lower() == mat_low:
                mi_asiento = num
                break

    data = {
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
        data["mapaAsientos"] = construir_mapa_asientos(
            salida.capacidad, ocupacion_por_asiento, matricula_actual
        )
    return data


async def listar_rutas(session: AsyncSession) -> list[dict]:
    """Retorna todas las rutas activas del STU BUAP."""
    rutas = (await session.execute(select(Ruta).where(Ruta.activa.is_(True)))).scalars().all()
    return [
        {"id": r.id, "nombre": r.nombre, "origen": r.origen, "destino": r.destino, "activa": r.activa}
        for r in rutas
    ]


async def listar_salidas(
    session: AsyncSession,
    ruta_id: str | None = None,
    matricula_actual: str | None = None,
    incluir_mapa: bool = False,
) -> list[dict]:
    """Retorna salidas filtradas opcionalmente por ruta con ocupación en vivo."""
    rutas_map = {r.id: r for r in (await session.execute(select(Ruta))).scalars().all()}
    stmt = select(Salida)
    if ruta_id:
        stmt = stmt.where(Salida.ruta_id == ruta_id.strip())
    salidas = (await session.execute(stmt.order_by(Salida.fecha_hora_salida.asc().nulls_last(), Salida.id))).scalars().all()

    salida_ids = [s.id for s in salidas]
    ocup_por_salida: dict[str, dict[int, str]] = {sid: {} for sid in salida_ids}
    if salida_ids:
        ocupaciones = (
            await session.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id.in_(salida_ids)))
        ).scalars().all()
        for o in ocupaciones:
            ocup_por_salida.setdefault(o.salida_id, {})[o.numero_asiento] = o.matricula_titular

    return [
        salida_a_dict(
            s,
            rutas_map.get(s.ruta_id),
            ocup_por_salida.get(s.id, {}),
            matricula_actual=matricula_actual,
            incluir_mapa=incluir_mapa,
        )
        for s in salidas
    ]


async def obtener_detalle_salida(
    session: AsyncSession,
    salida_id: str,
    matricula_actual: str | None = None,
) -> dict | None:
    """Retorna una salida específica con su mapa de 36 asientos."""
    salida = await session.get(Salida, salida_id.strip())
    if salida is None:
        return None
    ruta = await session.get(Ruta, salida.ruta_id)
    ocupaciones = (
        await session.execute(select(OcupacionAsiento).where(OcupacionAsiento.salida_id == salida.id))
    ).scalars().all()
    mapa = {o.numero_asiento: o.matricula_titular for o in ocupaciones}
    return salida_a_dict(salida, ruta, mapa, matricula_actual=matricula_actual, incluir_mapa=True)
