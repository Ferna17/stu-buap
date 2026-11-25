"""Definición de tablas SQLAlchemy 2.0 con restricciones ACID e índices compuestos."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from servidor.base_datos import Base


def ahora_utc() -> datetime:
    """Retorna la fecha y hora actual en UTC con zona horaria."""
    return datetime.now(timezone.utc)


class Usuario(Base):
    """Estudiante o personal autorizado del STU BUAP (HU-01, HU-01.1, HU-02)."""

    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint("pasajes_disponibles >= 0", name="ck_usuario_pasajes_no_negativos"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    matricula: Mapped[str] = mapped_column(String(9), unique=True, index=True, nullable=False)
    correo: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    nombres: Mapped[str] = mapped_column(String(60), nullable=False)
    apellidos: Mapped[str] = mapped_column(String(60), nullable=False)
    nombre: Mapped[str] = mapped_column(String(130), nullable=False)
    hash_contrasena: Mapped[str] = mapped_column(String(255), nullable=False)
    pasajes_disponibles: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rol: Mapped[str] = mapped_column(String(20), default="ESTUDIANTE", nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default="ACTIVO", nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)

    correos_alternos: Mapped[list["CorreoAlias"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )


class CorreoAlias(Base):
    """Correos institucionales alternos vinculados a un mismo estudiante."""

    __tablename__ = "correos_alias"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    correo: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)

    usuario: Mapped[Usuario] = relationship(back_populates="correos_alternos")


class PoliticaStu(Base):
    """Reglas operativas configurables en vivo desde el Panel Web (HU-03, HU-09, HU-10)."""

    __tablename__ = "politicas_stu"
    __table_args__ = (
        CheckConstraint("precio_pasaje > 0", name="ck_politica_precio_positivo"),
        CheckConstraint("max_pasajes_recarga >= 1", name="ck_politica_max_recarga"),
        CheckConstraint("min_minutos_cambio >= 0", name="ck_politica_min_cambio"),
        CheckConstraint("min_minutos_cancelacion >= 0", name="ck_politica_min_cancelacion"),
        CheckConstraint("max_cambios_por_boleto >= 0", name="ck_politica_max_cambios"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    precio_pasaje: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    max_pasajes_recarga: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    min_minutos_cambio: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    min_minutos_cancelacion: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    max_cambios_por_boleto: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    cambio_misma_ruta_obligatorio: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    habilitar_spei: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    habilitar_codi: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc, nullable=False
    )


class OrdenPago(Base):
    """Órdenes de recarga digital bancaria sin carga de comprobantes (HU-03, HU-04, HU-05)."""

    __tablename__ = "ordenes_pago"
    __table_args__ = (
        CheckConstraint("cantidad_pasajes > 0", name="ck_orden_cantidad_positiva"),
        CheckConstraint("monto_total > 0", name="ck_orden_monto_positivo"),
        Index("ix_ordenes_usuario_estado", "usuario_id", "estado"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    cantidad_pasajes: Mapped[int] = mapped_column(Integer, nullable=False)
    precio_unitario: Mapped[float] = mapped_column(Float, nullable=False)
    monto_total: Mapped[float] = mapped_column(Float, nullable=False)
    metodo_pago: Mapped[str] = mapped_column(String(20), nullable=False)
    referencia_bancaria: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    clabe_destino: Mapped[str] = mapped_column(String(24), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default="PENDIENTE", index=True, nullable=False)
    motivo_rechazo: Mapped[str | None] = mapped_column(String(200), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    confirmado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MovimientoSaldo(Base):
    """Libro mayor inmutable e idempotente de movimientos de pasajes (HU-02, HU-05, HU-10)."""

    __tablename__ = "movimientos_saldo"
    __table_args__ = (
        Index("ix_movimientos_usuario_fecha", "usuario_id", "creado_en"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    tipo: Mapped[str] = mapped_column(String(32), nullable=False)
    variacion: Mapped[int] = mapped_column(Integer, nullable=False)
    saldo_resultante: Mapped[int] = mapped_column(Integer, nullable=False)
    referencia_id: Mapped[str] = mapped_column(String(80), nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    descripcion: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)


class Ruta(Base):
    """Catálogo oficial de rutas STU BUAP (HU-06)."""

    __tablename__ = "rutas"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    origen: Mapped[str] = mapped_column(String(80), nullable=False)
    destino: Mapped[str] = mapped_column(String(80), nullable=False)
    activa: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Salida(Base):
    """Salidas programadas de autobús con capacidad de 36 asientos (HU-06)."""

    __tablename__ = "salidas"
    __table_args__ = (
        CheckConstraint("capacidad > 0 AND capacidad <= 60", name="ck_salida_capacidad"),
        Index("ix_salidas_ruta_fecha", "ruta_id", "fecha_hora_salida"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ruta_id: Mapped[str] = mapped_column(ForeignKey("rutas.id", ondelete="CASCADE"), nullable=False)
    hora_salida: Mapped[str] = mapped_column(String(40), nullable=False)
    fecha_hora_salida: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    anden: Mapped[str] = mapped_column(String(40), nullable=False)
    capacidad: Mapped[int] = mapped_column(Integer, default=36, nullable=False)
    estado_base: Mapped[str] = mapped_column(String(20), default="DISPONIBLE", nullable=False)


class Boleto(Base):
    """Boleto digital QR versionado con trazabilidad de cambios y cancelación (HU-07 a HU-11)."""

    __tablename__ = "boletos"
    __table_args__ = (
        CheckConstraint("version_qr >= 1", name="ck_boleto_version_qr"),
        CheckConstraint("cambios_realizados >= 0", name="ck_boleto_cambios"),
        Index("ix_boletos_usuario_estado", "usuario_id", "estado"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    salida_id: Mapped[str] = mapped_column(ForeignKey("salidas.id", ondelete="RESTRICT"), index=True, nullable=False)
    asiento_actual: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), default="CONFIRMADO", index=True, nullable=False)
    version_qr: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    semilla_qr: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cambios_realizados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    motivo_cancelacion: Mapped[str | None] = mapped_column(String(255), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc, nullable=False
    )
    cancelado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    utilizado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OcupacionAsiento(Base):
    """Garantía relacional contra sobreventa y asiento duplicado por matrícula (HU-06, HU-09, HU-10)."""

    __tablename__ = "ocupacion_asientos"
    __table_args__ = (
        UniqueConstraint("salida_id", "numero_asiento", name="uq_salida_asiento"),
        UniqueConstraint("salida_id", "matricula_titular", name="uq_salida_matricula"),
        CheckConstraint("numero_asiento >= 1 AND numero_asiento <= 36", name="ck_asiento_rango_36"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    salida_id: Mapped[str] = mapped_column(ForeignKey("salidas.id", ondelete="CASCADE"), index=True, nullable=False)
    numero_asiento: Mapped[int] = mapped_column(Integer, nullable=False)
    matricula_titular: Mapped[str] = mapped_column(String(16), nullable=False)
    boleto_id: Mapped[str | None] = mapped_column(
        ForeignKey("boletos.id", ondelete="CASCADE"), unique=True, nullable=True
    )


class CambioBoleto(Base):
    """Bitácora de cambios de horario/salida y rotación de versión QR (HU-09)."""

    __tablename__ = "cambios_boleto"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    boleto_id: Mapped[str] = mapped_column(ForeignKey("boletos.id", ondelete="CASCADE"), index=True, nullable=False)
    salida_origen_id: Mapped[str] = mapped_column(String(64), nullable=False)
    asiento_origen: Mapped[int] = mapped_column(Integer, nullable=False)
    salida_destino_id: Mapped[str] = mapped_column(String(64), nullable=False)
    asiento_destino: Mapped[int] = mapped_column(Integer, nullable=False)
    version_qr_anterior: Mapped[int] = mapped_column(Integer, nullable=False)
    version_qr_nueva: Mapped[int] = mapped_column(Integer, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)


class ValidacionAbordaje(Base):
    """Auditoría de escaneos QR al abordar un autobús STU (HU-11)."""

    __tablename__ = "validaciones_abordaje"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    boleto_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    salida_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    operador: Mapped[str] = mapped_column(String(80), default="Operador STU", nullable=False)
    version_qr_presentada: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resultado: Mapped[str] = mapped_column(String(50), nullable=False)
    permitido: Mapped[bool] = mapped_column(Boolean, nullable=False)
    mensaje: Mapped[str] = mapped_column(String(255), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)


class EventoSistema(Base):
    """Registro persistente de eventos de negocio para observabilidad y Panel Web (E-05)."""

    __tablename__ = "eventos_sistema"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tipo: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    entidad_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    matricula: Mapped[str | None] = mapped_column(String(20), nullable=True)
    mensaje: Mapped[str] = mapped_column(String(255), nullable=False)
    datos_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
