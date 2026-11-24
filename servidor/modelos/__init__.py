"""Modelos relacionales ORM de STU BUAP."""

from servidor.modelos.entidades import (
    Boleto,
    CambioBoleto,
    CorreoAlias,
    EventoSistema,
    MovimientoSaldo,
    OcupacionAsiento,
    OrdenPago,
    PoliticaStu,
    Ruta,
    Salida,
    Usuario,
    ValidacionAbordaje,
)

__all__ = [
    "Usuario",
    "CorreoAlias",
    "PoliticaStu",
    "OrdenPago",
    "MovimientoSaldo",
    "Ruta",
    "Salida",
    "Boleto",
    "OcupacionAsiento",
    "CambioBoleto",
    "ValidacionAbordaje",
    "EventoSistema",
]
