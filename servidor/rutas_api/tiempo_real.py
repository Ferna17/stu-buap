"""Canales WebSocket en tiempo real y pulso de actividad para monitoreo de dispositivos."""

import asyncio
from fastapi import APIRouter, Depends, Query, Request, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import obtener_sesion
from servidor.esquemas import SolicitudLatidoDispositivo
from servidor.eventos.bus_eventos import bus_eventos
from servidor.eventos.gestor_dispositivos import gestor_dispositivos
from servidor.modelos.entidades import Usuario
from servidor.seguridad.autenticacion_jwt import (
    obtener_usuario_actual,
    validar_operador_websocket,
    validar_usuario_websocket,
)

enrutador = APIRouter(tags=["WebSockets y Dispositivos"])


def _extraer_red_y_modelo(
    cabeceras, cliente_host: str | None, modelo_explicito: str | None = None
) -> tuple[str, bool, str]:
    """Determina IP real, si entra por Cloudflare Internet Tunnel y modelo del dispositivo."""
    cf_ip = cabeceras.get("cf-connecting-ip")
    es_cloudflare = bool(cf_ip)
    ip_real = cf_ip.strip() if cf_ip else (cliente_host or "desconocida")
    modelo = (
        modelo_explicito
        or cabeceras.get("x-dispositivo-modelo")
        or cabeceras.get("user-agent")
        or "Cliente STU"
    )
    return ip_real, es_cloudflare, str(modelo).strip()[:100]


async def _notificar_cambio_dispositivos() -> None:
    await bus_eventos.difundir_solo_admin(
        {
            "tipo": "DISPOSITIVOS_ACTUALIZADOS",
            "resumen": gestor_dispositivos.obtener_resumen(),
        }
    )


@enrutador.websocket("/ws/eventos")
async def flujo_eventos_tiempo_real(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    dispositivo_id: str | None = Query(default=None),
    modelo: str | None = Query(default=None),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    """Requiere JWT de OPERADOR o ADMIN para suscribirse al flujo en vivo del servidor."""
    operador = await validar_operador_websocket(token, sesion)
    if operador is None:
        await websocket.close(code=1008, reason="Acceso restringido a personal autorizado STU")
        return

    await websocket.accept()
    ip, es_cf, modelo_resuelto = _extraer_red_y_modelo(
        websocket.headers,
        websocket.client.host if websocket.client else None,
        modelo_explicito=modelo or "Panel Web STU",
    )
    conexion_id = gestor_dispositivos.registrar_ws(
        tipo_cliente="PANEL_ADMIN",
        canal="WS /ws/eventos",
        matricula=operador.matricula,
        nombre=operador.nombre,
        rol=operador.rol,
        modelo=modelo_resuelto,
        ip=ip,
        es_cloudflare=es_cf,
        dispositivo_id=dispositivo_id or websocket.headers.get("x-dispositivo-id"),
        pantalla_actual="Panel Operativo",
    )
    cola = bus_eventos.suscribir()
    await _notificar_cambio_dispositivos()
    try:
        await websocket.send_json({"tipo": "CONEXION_ESTABLECIDA", "mensaje": "Conectado al canal STU BUAP"})
        while True:
            try:
                evento = await asyncio.wait_for(cola.get(), timeout=25.0)
                await websocket.send_json(evento)
            except asyncio.TimeoutError:
                gestor_dispositivos.actualizar_latido_ws(conexion_id)
                await websocket.send_json({"tipo": "LATIDO"})
    except WebSocketDisconnect:
        pass
    finally:
        bus_eventos.desuscribir(cola)
        gestor_dispositivos.desconectar_ws(conexion_id)
        await _notificar_cambio_dispositivos()


@enrutador.websocket("/ws/ocupacion")
async def flujo_ocupacion_estudiantes(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    dispositivo_id: str | None = Query(default=None),
    modelo: str | None = Query(default=None),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    """Canal WebSocket ligero para apps Android autenticadas: recibe cambios de cupo sin datos personales."""
    usuario = await validar_usuario_websocket(token, sesion)
    if usuario is None:
        await websocket.close(code=1008, reason="Sesión de estudiante requerida")
        return

    await websocket.accept()
    ip, es_cf, modelo_resuelto = _extraer_red_y_modelo(
        websocket.headers,
        websocket.client.host if websocket.client else None,
        modelo_explicito=modelo or "App Android STU",
    )
    tipo_cliente = "APP_ESTUDIANTE" if usuario.rol == "ESTUDIANTE" else "PANEL_ADMIN"
    conexion_id = gestor_dispositivos.registrar_ws(
        tipo_cliente=tipo_cliente,
        canal="WS /ws/ocupacion",
        matricula=usuario.matricula,
        nombre=usuario.nombre,
        rol=usuario.rol,
        modelo=modelo_resuelto,
        ip=ip,
        es_cloudflare=es_cf,
        dispositivo_id=dispositivo_id or websocket.headers.get("x-dispositivo-id"),
        pantalla_actual="Rutas y Asientos",
    )
    cola = bus_eventos.suscribir_ocupacion(matricula=usuario.matricula)
    await _notificar_cambio_dispositivos()
    try:
        await websocket.send_json(
            {
                "tipo": "CONEXION_OCUPACION_ESTABLECIDA",
                "mensaje": "Conectado a disponibilidad en vivo STU BUAP",
            }
        )
        while True:
            try:
                evento = await asyncio.wait_for(cola.get(), timeout=25.0)
                await websocket.send_json(evento)
            except asyncio.TimeoutError:
                gestor_dispositivos.actualizar_latido_ws(conexion_id)
                await websocket.send_json({"tipo": "LATIDO"})
    except WebSocketDisconnect:
        pass
    finally:
        bus_eventos.desuscribir_ocupacion(cola)
        gestor_dispositivos.desconectar_ws(conexion_id)
        await _notificar_cambio_dispositivos()


@enrutador.post("/api/v1/dispositivos/latido")
async def registrar_latido_dispositivo(
    solicitud: SolicitudLatidoDispositivo,
    peticion: Request,
    usuario: Usuario = Depends(obtener_usuario_actual),
):
    """Permite a la app móvil reportar presencia activa, modelo y pantalla actual al monitor del servidor."""
    ip, es_cf, modelo_resuelto = _extraer_red_y_modelo(
        peticion.headers,
        peticion.client.host if peticion.client else None,
        modelo_explicito=solicitud.modelo,
    )
    registro = gestor_dispositivos.registrar_latido_http(
        dispositivo_id=solicitud.dispositivoId,
        matricula=usuario.matricula,
        nombre=usuario.nombre,
        rol=usuario.rol,
        modelo=modelo_resuelto,
        ip=ip,
        es_cloudflare=es_cf,
        pantalla_actual=solicitud.pantallaActual,
    )
    resumen = gestor_dispositivos.obtener_resumen()
    await bus_eventos.difundir_solo_admin({"tipo": "DISPOSITIVOS_ACTUALIZADOS", "resumen": resumen})
    return {
        "ok": True,
        "dispositivo": registro,
        "resumen": {
            "totalConectados": resumen["totalConectados"],
            "estudiantesConectados": resumen["estudiantesConectados"],
            "panelesConectados": resumen["panelesConectados"],
        },
    }
