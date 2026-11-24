"""Esquemas Pydantic v2 de entrada y salida para la API REST de STU BUAP."""

from datetime import datetime, timezone
from pydantic import BaseModel, Field


class SolicitudIngreso(BaseModel):
    correo: str = ""
    matricula: str = ""
    contrasena: str = ""


class SolicitudRegistro(BaseModel):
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


class SolicitudCrearOrdenPago(BaseModel):
    cantidadPasajes: int = Field(..., ge=0)
    metodoPago: str = Field(default="SPEI")


class SolicitudWebhookPago(BaseModel):
    ordenId: str
    estado: str = Field(..., pattern="^(CONFIRMADO|RECHAZADO)$")
    motivoRechazo: str | None = None


class SolicitudReservarBoleto(BaseModel):
    salidaId: str


class SolicitudCambiarSalida(BaseModel):
    nuevaSalidaId: str


class SolicitudCancelarBoleto(BaseModel):
    motivo: str = "Cambio de planes del estudiante"


class SolicitudValidarAbordaje(BaseModel):
    codigoQr: str
    salidaId: str | None = None
    operador: str = "Validador Terminal STU"


class SolicitudActualizarPolitica(BaseModel):
    precio_pasaje: float | None = Field(default=None, gt=0)
    max_pasajes_recarga: int | None = Field(default=None, ge=1, le=100)
    min_minutos_cambio: int | None = Field(default=None, ge=0, le=1440)
    min_minutos_cancelacion: int | None = Field(default=None, ge=0, le=1440)
    max_cambios_por_boleto: int | None = Field(default=None, ge=0, le=10)
    cambio_misma_ruta_obligatorio: bool | None = None
    habilitar_spei: bool | None = None
    habilitar_codi: bool | None = None


class SolicitudSimularReserva(BaseModel):
    matricula: str
    salidaId: str


class SolicitudSimularOrden(BaseModel):
    matricula: str
    cantidadPasajes: int = Field(default=5, ge=1, le=50)
    metodoPago: str = "SPEI"
    confirmarInmediato: bool = False


class SolicitudCrearSalida(BaseModel):
    rutaId: str
    horaSalida: str = Field(..., min_length=3, max_length=40)
    fechaHoraSalida: str | None = None
    anden: str = Field(default="Andén 1", min_length=1, max_length=40)
    capacidad: int = Field(default=36, ge=1, le=60)
    estadoBase: str = Field(default="DISPONIBLE", pattern="^(DISPONIBLE|PROXIMO)$")


class SolicitudActualizarSalida(BaseModel):
    horaSalida: str | None = Field(default=None, min_length=3, max_length=40)
    fechaHoraSalida: str | None = None
    anden: str | None = Field(default=None, min_length=1, max_length=40)
    estadoBase: str | None = Field(default=None, pattern="^(DISPONIBLE|PROXIMO|FINALIZADA)$")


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
