"""Pub/Sub en memoria con persistencia de auditoría en EventoSistema."""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import EventoSistema


class AsyncEventBus:
    """Distribuye eventos de negocio hacia múltiples clientes WebSocket sin bloquear transacciones."""

    def __init__(self) -> None:
        self._suscriptores: set[asyncio.Queue[dict[str, Any]]] = set()

    def suscribir(self) -> asyncio.Queue[dict[str, Any]]:
        """Registra un nuevo consumidor WebSocket con cola acotada."""
        cola: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._suscriptores.add(cola)
        return cola

    def desuscribir(self, cola: asyncio.Queue[dict[str, Any]]) -> None:
        """Elimina un consumidor desconectado."""
        self._suscriptores.discard(cola)

    async def registrar_y_publicar(
        self,
        session: AsyncSession,
        tipo: str,
        mensaje: str,
        entidad_id: str | None = None,
        matricula: str | None = None,
        datos: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Guarda el evento en BD y prepara el payload; difunde tras confirmar o inmediatamente."""
        datos_seguros = datos or {}
        evento_orm = EventoSistema(
            tipo=tipo,
            entidad_id=entidad_id,
            matricula=matricula,
            mensaje=mensaje,
            datos_json=json.dumps(datos_seguros, ensure_ascii=False, default=str),
        )
        session.add(evento_orm)
        payload = {
            "tipo": tipo,
            "entidadId": entidad_id,
            "matricula": matricula,
            "mensaje": mensaje,
            "datos": datos_seguros,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        return payload

    async def difundir(self, payload: dict[str, Any]) -> None:
        """Envía el evento ya confirmado a todos los WebSockets suscritos."""
        for cola in list(self._suscriptores):
            if cola.full():
                try:
                    cola.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                cola.put_nowait(payload)
            except asyncio.QueueFull:
                pass


event_bus = AsyncEventBus()
