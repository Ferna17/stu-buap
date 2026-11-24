"""Publicador/Suscriptor asíncrono en memoria con persistencia de auditoría en EventoSistema."""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from servidor.modelos.entidades import EventoSistema


class BusEventosAsincrono:
    """Distribuye eventos de negocio hacia múltiples navegadores WebSocket sin frenar transacciones."""

    def __init__(self) -> None:
        self._suscriptores: set[asyncio.Queue[dict[str, Any]]] = set()

    def suscribir(self) -> asyncio.Queue[dict[str, Any]]:
        """Registra un nuevo cliente WebSocket con cola acotada."""
        cola: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._suscriptores.add(cola)
        return cola

    def desuscribir(self, cola: asyncio.Queue[dict[str, Any]]) -> None:
        """Elimina un cliente cuando cierra su conexión."""
        self._suscriptores.discard(cola)

    async def registrar_evento(
        self,
        sesion: AsyncSession,
        tipo: str,
        mensaje: str,
        entidad_id: str | None = None,
        matricula: str | None = None,
        datos: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Guarda el evento en la base de datos y devuelve el paquete listo para difundir tras el commit."""
        datos_seguros = datos or {}
        evento_orm = EventoSistema(
            tipo=tipo,
            entidad_id=entidad_id,
            matricula=matricula,
            mensaje=mensaje,
            datos_json=json.dumps(datos_seguros, ensure_ascii=False, default=str),
        )
        sesion.add(evento_orm)
        return {
            "tipo": tipo,
            "entidadId": entidad_id,
            "matricula": matricula,
            "mensaje": mensaje,
            "datos": datos_seguros,
            "fechaHora": datetime.now(timezone.utc).isoformat(),
        }

    async def difundir(self, paquete: dict[str, Any]) -> None:
        """Envía el evento ya confirmado a todos los clientes WebSocket conectados."""
        for cola in list(self._suscriptores):
            if cola.full():
                try:
                    cola.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                cola.put_nowait(paquete)
            except asyncio.QueueFull:
                pass


bus_eventos = BusEventosAsincrono()
