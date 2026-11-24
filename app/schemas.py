"""Esquemas Pydantic v2 de entrada/salida para la API REST STU BUAP."""

from datetime import datetime
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    correo: str = ""
    matricula: str = ""
    contrasena: str = ""


class RegisterRequest(BaseModel):
    correo: str = ""
    matricula: str = ""
    contrasena: str = ""
    nombres: str | None = None
    apellidos: str | None = None


class UsuarioDTO(BaseModel):
    id: int
    correo: str
    matricula: str
    nombres: str
    apellidos: str
    nombre: str
    pasajesDisponibles: int
    rol: str
    estado: str


class AuthResponse(BaseModel):
    ok: bool
    campoError: str | None = None
    mensaje: str
    puedeRegistrarse: bool = False
    token: str | None = None
    usuario: UsuarioDTO | None = None


class CrearOrdenPagoRequest(BaseModel):
    cantidadPasajes: int = Field(..., ge=0)
    metodoPago: str = Field(default="SPEI")


class WebhookPagoRequest(BaseModel):
    ordenId: str
    estado: str = Field(..., pattern="^(CONFIRMADO|RECHAZADO)$")
    motivoRechazo: str | None = None


class ReservarBoletoRequest(BaseModel):
    salidaId: str


class CambiarSalidaRequest(BaseModel):
    nuevaSalidaId: str


class CancelarBoletoRequest(BaseModel):
    motivo: str = "Cambio de planes del estudiante"


class ValidarAbordajeRequest(BaseModel):
    qrToken: str
    salidaId: str | None = None
    operador: str = "Validador Terminal STU"


class PoliticaUpdateRequest(BaseModel):
    precio_pasaje: float | None = Field(default=None, gt=0)
    max_pasajes_recarga: int | None = Field(default=None, ge=1, le=100)
    min_minutos_cambio: int | None = Field(default=None, ge=0, le=1440)
    min_minutos_cancelacion: int | None = Field(default=None, ge=0, le=1440)
    max_cambios_por_boleto: int | None = Field(default=None, ge=0, le=10)
    cambio_misma_ruta_obligatorio: bool | None = None
    habilitar_spei: bool | None = None
    habilitar_codi: bool | None = None


class SimularReservaAdminRequest(BaseModel):
    matricula: str
    salidaId: str


class SimularOrdenAdminRequest(BaseModel):
    matricula: str
    cantidadPasajes: int = Field(default=5, ge=1, le=50)
    metodoPago: str = "SPEI"
    confirmarInmediato: bool = False


def asegurar_utc(dt: datetime | None) -> datetime | None:
    """Normaliza datetimes leídos de SQLite a UTC timezone-aware."""
    from datetime import timezone

    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def usuario_a_dto(u) -> UsuarioDTO:
    """Convierte una entidad ORM Usuario a DTO seguro sin hash de contraseña."""
    return UsuarioDTO(
        id=u.id,
        correo=u.correo,
        matricula=u.matricula,
        nombres=u.nombres,
        apellidos=u.apellidos,
        nombre=u.nombre,
        pasajesDisponibles=u.pasajes_disponibles,
        rol=u.rol,
        estado=u.estado,
    )
