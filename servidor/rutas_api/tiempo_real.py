"""Canal WebSocket para transmitir eventos de negocio en tiempo real al Panel Web."""

import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from servidor.eventos.bus_eventos import bus_eventos

enrutador = APIRouter(tags=["WebSockets Tiempo Real"])


@enrutador.websocket("/ws/eventos")
async def flujo_eventos_tiempo_real(websocket: WebSocket):
    """Mantiene abierta la suscripción de eventos en vivo hacia el navegador o app."""
    await websocket.accept()
    cola = bus_eventos.suscribir()
    try:
        await websocket.send_json({"tipo": "CONEXION_ESTABLECIDA", "mensaje": "Conectado al canal STU BUAP"})
        while True:
            try:
                evento = await asyncio.wait_for(cola.get(), timeout=25.0)
                await websocket.send_json(evento)
            except asyncio.TimeoutError:
                await websocket.send_json({"tipo": "LATIDO"})
    except WebSocketDisconnect:
        pass
    finally:
        bus_eventos.desuscribir(cola)
