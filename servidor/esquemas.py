"""Esquemas Pydantic v2 estrictos (sin campos no autorizados ni caracteres de control)."""

from datetime import datetime, timezone
import re
from pydantic import BaseModel, ConfigDict, Field, field_validator

_REGEX_CONTROL = re.compile(r"[\r\n\x00]")


def _rechazar_control(valor: str | None) -> str | None:
    if valor is not None and _REGEX_CONTROL.search(valor):
        raise ValueError("El campo contiene caracteres de control no permitidos")
    return valor


class ModeloEstricto(BaseModel):
    """Bloquea campos adicionales inesperados para evitar inyección de privilegios o saldo."""

    model_config = ConfigDict(extra="forbid")


class SolicitudIngreso(ModeloEstricto):
    correo: str = ""
    matricula: str = ""
    contrasena: str = ""


class SolicitudRegistro(ModeloEstricto):
    correo: str = ""
    matricula: str = ""
    contrasena: str = ""
    nombres: str | None = None
    apellidos: str | None = None


class UsuarioRespuesta(BaseModel):
    id: int
    correo: str
    matricula: str
    nombres: str
    apellidos: str
    nombre: str
    pasajesDisponibles: int
    rol: str
    estado: str


class RespuestaAutenticacion(BaseModel):
    ok: bool
    campoError: str | None = None
    mensaje: str
    puedeRegistrarse: bool = False
    token: str | None = None
    usuario: UsuarioRespuesta | None = None


class SolicitudCrearOrdenPago(ModeloEstricto):
    cantidadPasajes: int = Field(..., ge=0, le=1000)
    metodoPago: str = Field(default="SPEI", max_length=20)

    @field_validator("metodoPago")
    @classmethod
    def validar_metodo(cls, v: str) -> str:
        return _rechazar_control(v) or ""


class SolicitudWebhookPago(ModeloEstricto):
    ordenId: str = Field(..., min_length=1, max_length=64)
    estado: str = Field(..., pattern="^(CONFIRMADO|RECHAZADO)$")
    motivoRechazo: str | None = Field(default=None, max_length=200)

    @field_validator("ordenId", "motivoRechazo")
    @classmethod
    def validar_textos(cls, v: str | None) -> str | None:
        return _rechazar_control(v)


class SolicitudReservarBoleto(ModeloEstricto):
    salidaId: str = Field(..., min_length=1, max_length=64)
    asiento: int | None = Field(default=None, ge=1, le=60)

    @field_validator("salidaId")
    @classmethod
    def validar_salida(cls, v: str) -> str:
        return _rechazar_control(v) or ""


class SolicitudCambiarSalida(ModeloEstricto):
    nuevaSalidaId: str = Field(..., min_length=1, max_length=64)

    @field_validator("nuevaSalidaId")
    @classmethod
    def validar_nueva_salida(cls, v: str) -> str:
        return _rechazar_control(v) or ""


class SolicitudCancelarBoleto(ModeloEstricto):
    motivo: str = Field(default="Cambio de planes del estudiante", max_length=200)

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, v: str) -> str:
        return _rechazar_control(v) or ""


class SolicitudValidarAbordaje(ModeloEstricto):
    codigoQr: str = Field(..., min_length=1, max_length=256)
    salidaId: str | None = Field(default=None, max_length=64)
    operador: str = Field(default="Validador Terminal STU", max_length=80)

    @field_validator("codigoQr", "salidaId", "operador")
    @classmethod
    def validar_campos(cls, v: str | None) -> str | None:
        return _rechazar_control(v)


class SolicitudActualizarPolitica(ModeloEstricto):
    precio_pasaje: float | None = Field(default=None, gt=0, le=500)
    max_pasajes_recarga: int | None = Field(default=None, ge=1, le=100)
    min_minutos_cambio: int | None = Field(default=None, ge=0, le=1440)
    min_minutos_cancelacion: int | None = Field(default=None, ge=0, le=1440)
    max_cambios_por_boleto: int | None = Field(default=None, ge=0, le=10)
    cambio_misma_ruta_obligatorio: bool | None = None
    habilitar_spei: bool | None = None
    habilitar_codi: bool | None = None


class SolicitudCrearRuta(ModeloEstricto):
    id: str = Field(..., min_length=2, max_length=40, pattern="^[A-Za-z0-9_-]+$")
    nombre: str = Field(..., min_length=2, max_length=80)
    origen: str = Field(..., min_length=2, max_length=80)
    destino: str = Field(..., min_length=2, max_length=80)

    @field_validator("id", "nombre", "origen", "destino")
    @classmethod
    def validar_textos(cls, v: str) -> str:
        return _rechazar_control(v) or ""


class SolicitudEstadoRuta(ModeloEstricto):
    activa: bool
    reembolsarBoletosActivos: bool = True
    motivo: str = Field(default="Suspensión operativa de ruta STU", max_length=200)

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, v: str) -> str:
        return _rechazar_control(v) or ""


class SolicitudCancelarSalidaContingencia(ModeloEstricto):
    motivo: str = Field(default="Contingencia operativa en unidad STU", min_length=3, max_length=200)

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, v: str) -> str:
        return _rechazar_control(v) or ""


class SolicitudEstadoUsuario(ModeloEstricto):
    estado: str = Field(..., pattern="^(ACTIVO|SUSPENDIDO)$")


class SolicitudLatidoDispositivo(ModeloEstricto):
    dispositivoId: str = Field(..., min_length=3, max_length=80)
    modelo: str = Field(default="Dispositivo Android STU", min_length=2, max_length=100)
    pantallaActual: str = Field(default="Inicio", max_length=80)

    @field_validator("dispositivoId", "modelo", "pantallaActual")
    @classmethod
    def validar_campos(cls, v: str) -> str:
        return _rechazar_control(v) or ""


class SolicitudCrearSalida(ModeloEstricto):
    rutaId: str = Field(..., min_length=1, max_length=40)
    horaSalida: str | None = Field(default=None, min_length=3, max_length=40)
    fechaHoraSalida: str | None = Field(default=None, max_length=40)
    anden: str = Field(default="Andén 1", min_length=1, max_length=40)
    capacidad: int = Field(default=36, ge=1, le=60)
    estadoBase: str = Field(default="DISPONIBLE", pattern="^(DISPONIBLE|PROXIMO)$")

    @field_validator("rutaId", "horaSalida", "fechaHoraSalida", "anden")
    @classmethod
    def validar_textos(cls, v: str | None) -> str | None:
        return _rechazar_control(v)


class SolicitudActualizarSalida(ModeloEstricto):
    horaSalida: str | None = Field(default=None, min_length=3, max_length=40)
    fechaHoraSalida: str | None = Field(default=None, max_length=40)
    anden: str | None = Field(default=None, min_length=1, max_length=40)
    estadoBase: str | None = Field(default=None, pattern="^(DISPONIBLE|PROXIMO|FINALIZADA)$")

    @field_validator("horaSalida", "fechaHoraSalida", "anden")
    @classmethod
    def validar_textos(cls, v: str | None) -> str | None:
        return _rechazar_control(v)


def asegurar_utc(fecha: datetime | None) -> datetime | None:
    """Normaliza fechas leídas desde SQLite a UTC con zona horaria."""
    if fecha is None:
        return None
    if fecha.tzinfo is None:
        return fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone(timezone.utc)


def usuario_a_respuesta(usuario) -> UsuarioRespuesta:
    """Convierte una entidad Usuario a respuesta segura sin exponer el hash de contraseña."""
    return UsuarioRespuesta(
        id=usuario.id,
        correo=usuario.correo,
        matricula=usuario.matricula,
        nombres=usuario.nombres,
        apellidos=usuario.apellidos,
        nombre=usuario.nombre,
        pasajesDisponibles=usuario.pasajes_disponibles,
        rol=usuario.rol,
        estado=usuario.estado,
    )
