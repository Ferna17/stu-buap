"""Monitor en vivo de dispositivos conectados (WebSockets y sesiones HTTP recientes)."""

from datetime import datetime, timedelta, timezone
import uuid


class GestorDispositivosConectados:
    """Contabiliza celulares Android y Paneles Web conectados al servidor en tiempo real."""

    def __init__(
        self,
        ttl_http_segundos: int = 300,
        max_http_por_matricula: int = 5,
        max_http_totales: int = 500,
    ) -> None:
        self._ttl_http_segundos = ttl_http_segundos
        self._max_http_por_matricula = max_http_por_matricula
        self._max_http_totales = max_http_totales
        self._conexiones_ws: dict[str, dict] = {}
        self._sesiones_http: dict[str, dict] = {}

    @staticmethod
    def _ahora_utc() -> datetime:
        return datetime.now(timezone.utc)

    def _purgar_http_expirados(self, ahora: datetime) -> None:
        limite = ahora - timedelta(seconds=self._ttl_http_segundos)
        expirados = [
            clave
            for clave, dato in self._sesiones_http.items()
            if dato["_marca_dt"] < limite
        ]
        for clave in expirados:
            del self._sesiones_http[clave]

    def registrar_ws(
        self,
        tipo_cliente: str,
        canal: str,
        matricula: str,
        nombre: str,
        rol: str,
        modelo: str,
        ip: str,
        es_cloudflare: bool,
        dispositivo_id: str | None = None,
        pantalla_actual: str = "En vivo",
    ) -> str:
        """Registra una conexión WebSocket activa y devuelve su identificador único."""
        ahora = self._ahora_utc()
        conexion_id = uuid.uuid4().hex[:12]
        disp_id = (dispositivo_id or f"ws-{conexion_id}").strip()[:80]
        self._conexiones_ws[conexion_id] = {
            "id": conexion_id,
            "dispositivoId": disp_id,
            "tipoCliente": tipo_cliente,
            "canal": canal,
            "matricula": matricula,
            "nombre": nombre,
            "rol": rol,
            "modelo": (modelo or "Navegador / App")[:100],
            "red": "Internet (Cloudflare)" if es_cloudflare else "Local",
            "ip": ip or "desconocida",
            "pantallaActual": pantalla_actual[:80],
            "enVivo": True,
            "conectadoEn": ahora.isoformat(),
            "ultimaActividad": ahora.isoformat(),
            "_marca_dt": ahora,
        }
        return conexion_id

    def actualizar_latido_ws(self, conexion_id: str) -> None:
        """Renueva la marca de última actividad de una conexión WebSocket abierta."""
        if conexion_id in self._conexiones_ws:
            ahora = self._ahora_utc()
            self._conexiones_ws[conexion_id]["ultimaActividad"] = ahora.isoformat()
            self._conexiones_ws[conexion_id]["_marca_dt"] = ahora

    def desconectar_ws(self, conexion_id: str) -> None:
        """Elimina una conexión WebSocket cerrada."""
        self._conexiones_ws.pop(conexion_id, None)

    def registrar_latido_http(
        self,
        dispositivo_id: str,
        matricula: str,
        nombre: str,
        rol: str,
        modelo: str,
        ip: str,
        es_cloudflare: bool,
        pantalla_actual: str,
    ) -> dict:
        """Registra o actualiza una sesión HTTP activa reportada por una app móvil."""
        ahora = self._ahora_utc()
        self._purgar_http_expirados(ahora)
        clave = dispositivo_id.strip()[:80]
        if clave not in self._sesiones_http:
            sesiones_usuario = [
                (k, v["_marca_dt"])
                for k, v in self._sesiones_http.items()
                if v["matricula"] == matricula
            ]
            if len(sesiones_usuario) >= self._max_http_por_matricula:
                sesiones_usuario.sort(key=lambda item: item[1])
                for clave_vieja, _ in sesiones_usuario[: len(sesiones_usuario) - self._max_http_por_matricula + 1]:
                    self._sesiones_http.pop(clave_vieja, None)
            if len(self._sesiones_http) >= self._max_http_totales:
                clave_mas_vieja = min(self._sesiones_http.items(), key=lambda item: item[1]["_marca_dt"])[0]
                self._sesiones_http.pop(clave_mas_vieja, None)
        tipo_cliente = "APP_ESTUDIANTE" if rol == "ESTUDIANTE" else "PANEL_ADMIN"
        existente = self._sesiones_http.get(clave)
        conectado_en = existente["conectadoEn"] if existente else ahora.isoformat()
        registro = {
            "id": f"http-{clave}",
            "dispositivoId": clave,
            "tipoCliente": tipo_cliente,
            "canal": "HTTP REST (Latido)",
            "matricula": matricula,
            "nombre": nombre,
            "rol": rol,
            "modelo": (modelo or "Dispositivo Android STU")[:100],
            "red": "Internet (Cloudflare)" if es_cloudflare else "Local",
            "ip": ip or "desconocida",
            "pantallaActual": (pantalla_actual or "Inicio")[:80],
            "enVivo": False,
            "conectadoEn": conectado_en,
            "ultimaActividad": ahora.isoformat(),
            "_marca_dt": ahora,
        }
        self._sesiones_http[clave] = registro
        return {k: v for k, v in registro.items() if not k.startswith("_")}

    def obtener_resumen(self) -> dict:
        """Devuelve conteos en vivo y listado deduplicado de dispositivos conectados."""
        ahora = self._ahora_utc()
        self._purgar_http_expirados(ahora)

        dispositivos_publicos: list[dict] = []
        ids_ws_por_dispositivo: set[str] = set()

        for registro in self._conexiones_ws.values():
            ids_ws_por_dispositivo.add(registro["dispositivoId"])
            dispositivos_publicos.append({k: v for k, v in registro.items() if not k.startswith("_")})

        for disp_id, registro in self._sesiones_http.items():
            if disp_id in ids_ws_por_dispositivo:
                continue
            dispositivos_publicos.append({k: v for k, v in registro.items() if not k.startswith("_")})

        dispositivos_publicos.sort(key=lambda item: item["ultimaActividad"], reverse=True)
        estudiantes = sum(1 for d in dispositivos_publicos if d["tipoCliente"] == "APP_ESTUDIANTE")
        paneles = sum(1 for d in dispositivos_publicos if d["tipoCliente"] == "PANEL_ADMIN")

        return {
            "totalConectados": len(dispositivos_publicos),
            "estudiantesConectados": estudiantes,
            "panelesConectados": paneles,
            "wsActivos": len(self._conexiones_ws),
            "sesionesHttpRecientes": len(self._sesiones_http),
            "dispositivos": dispositivos_publicos,
        }

    def reiniciar(self) -> None:
        """Limpia los registros en memoria (útil entre pruebas automatizadas)."""
        self._conexiones_ws.clear()
        self._sesiones_http.clear()


gestor_dispositivos = GestorDispositivosConectados()
