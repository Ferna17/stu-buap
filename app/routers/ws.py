"""Canal WebSocket para transmitir eventos de negocio en tiempo real al Dashboard."""

import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.events.event_bus import event_bus

router = APIRouter(tags=["WebSockets Tiempo Real"])


@router.websocket("/ws/eventos")
async def ws_eventos(websocket: WebSocket):
    """Mantiene abierta la suscripción de eventos en vivo hacia el navegador o app."""
    await websocket.accept()
    cola = event_bus.suscribir()
    try:
        await websocket.send_json({"tipo": "CONEXION_ESTABLECIDA", "mensaje": "Conectado al stream STU BUAP"})
        while True:
            try:
                evento = await asyncio.wait_for(cola.get(), timeout=25.0)
                await websocket.send_json(evento)
            except asyncio.TimeoutError:
                await websocket.send_json({"tipo": "HEARTBEAT"})
    except WebSocketDisconnect:
        pass
    finally:
        event_bus.desuscribir(cola)
