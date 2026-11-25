"""Publicador/Suscriptor asíncrono en memoria con persistencia de auditoría y canal de ocupación."""

import asyncio
from datetime import datetime, timezone
import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from servidor.modelos.entidades import EventoSistema

_EVENTOS_OCUPACION = {
    "BOLETO_RESERVADO",
    "BOLETO_CAMBIADO",
    "BOLETO_CANCELADO",
    "SALIDA_CREADA",
    "SALIDA_ACTUALIZADA",
    "SALIDA_ELIMINADA",
    "SALIDA_CANCELADA_CONTINGENCIA",
    "RUTA_CREADA",
    "RUTA_ESTADO_ACTUALIZADO",
    "RUTA_ELIMINADA",
    "DEMO_REINICIADA",
}

_CLAVES_SEGURAS_OCUPACION = (
    "rutaId",
    "salidaId",
    "salidaOrigenId",
    "salidaDestinoId",
    "estado",
    "activa",
    "asiento",
    "asientoLiberado",
    "asientoOrigen",
    "asientoDestino",
)


class BusEventosAsincrono:
    """Distribuye eventos de negocio hacia paneles administrativos y apps de estudiantes."""

    def __init__(self) -> None:
        self._suscriptores: set[asyncio.Queue[dict[str, Any]]] = set()
        self._suscriptores_ocupacion: set[asyncio.Queue[dict[str, Any]]] = set()

    def suscribir(self) -> asyncio.Queue[dict[str, Any]]:
        """Registra un cliente administrativo WebSocket con cola acotada."""
        cola: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._suscriptores.add(cola)
        return cola

    def desuscribir(self, cola: asyncio.Queue[dict[str, Any]]) -> None:
        """Elimina un cliente administrativo cuando cierra su conexión."""
        self._suscriptores.discard(cola)

    def suscribir_ocupacion(self) -> asyncio.Queue[dict[str, Any]]:
        """Registra una app de estudiante en el canal anónimo de disponibilidad."""
        cola: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._suscriptores_ocupacion.add(cola)
        return cola

    def desuscribir_ocupacion(self, cola: asyncio.Queue[dict[str, Any]]) -> None:
        """Elimina un cliente de ocupación cuando cierra su conexión."""
        self._suscriptores_ocupacion.discard(cola)

    @staticmethod
    def _enviar_a_colas(colas: set[asyncio.Queue[dict[str, Any]]], paquete: dict[str, Any]) -> None:
        for cola in list(colas):
            if cola.full():
                try:
                    cola.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                cola.put_nowait(paquete)
            except asyncio.QueueFull:
                pass

    @staticmethod
    def _sanitizar_para_ocupacion(paquete: dict[str, Any]) -> dict[str, Any]:
        """Construye un evento de disponibilidad sin matrículas ni datos personales."""
        datos_origen = paquete.get("datos") or {}
        datos_limpios = {
            clave: datos_origen[clave]
            for clave in _CLAVES_SEGURAS_OCUPACION
            if clave in datos_origen
        }
        return {
            "tipo": paquete.get("tipo"),
            "fechaHora": paquete.get("fechaHora"),
            "datos": datos_limpios,
        }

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
        """Envía el evento confirmado a paneles administrativos y (si aplica) al canal de ocupación."""
        self._enviar_a_colas(self._suscriptores, paquete)
        if paquete.get("tipo") in _EVENTOS_OCUPACION:
            paquete_publico = self._sanitizar_para_ocupacion(paquete)
            self._enviar_a_colas(self._suscriptores_ocupacion, paquete_publico)

    async def difundir_solo_admin(self, paquete: dict[str, Any]) -> None:
        """Envía eventos efímeros en vivo (como dispositivos conectados) únicamente al Panel Web."""
        self._enviar_a_colas(self._suscriptores, paquete)


bus_eventos = BusEventosAsincrono()
