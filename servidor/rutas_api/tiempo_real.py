"""Canal WebSocket autenticado para transmitir eventos de negocio en tiempo real al Panel Web."""

import asyncio
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import obtener_sesion
from servidor.eventos.bus_eventos import bus_eventos
from servidor.seguridad.autenticacion_jwt import validar_operador_websocket

enrutador = APIRouter(tags=["WebSockets Tiempo Real"])


@enrutador.websocket("/ws/eventos")
async def flujo_eventos_tiempo_real(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    """Requiere JWT de OPERADOR o ADMIN para suscribirse al flujo en vivo del servidor."""
    operador = await validar_operador_websocket(token, sesion)
    if operador is None:
        await websocket.close(code=1008, reason="Acceso restringido a personal autorizado STU")
        return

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
