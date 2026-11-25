"""Endpoints de catálogo de rutas, salidas y mapa de 36 asientos."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import obtener_sesion
from servidor.modelos.entidades import Usuario
from servidor.seguridad.autenticacion_jwt import obtener_usuario_opcional
from servidor.servicios.servicio_rutas import listar_rutas, listar_salidas, obtener_detalle_salida

enrutador = APIRouter(prefix="/api/v1", tags=["Rutas y Salidas"])


@enrutador.get("/rutas")
async def consultar_rutas(sesion: AsyncSession = Depends(obtener_sesion)):
    rutas = await listar_rutas(sesion)
    return {"ok": True, "rutas": rutas}


@enrutador.get("/salidas")
async def consultar_salidas(
    ruta_id: str | None = Query(default=None),
    matricula: str | None = Query(default=None),
    incluir_mapa: bool = Query(default=False),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    salidas = await listar_salidas(
        sesion, ruta_id=ruta_id, matricula_actual=matricula, incluir_mapa=incluir_mapa
    )
    return {"ok": True, "salidas": salidas}


@enrutador.get("/salidas/{salida_id}")
async def consultar_detalle_salida(
    salida_id: str,
    matricula: str | None = Query(default=None),
    incluir_titulares: bool = Query(default=False),
    usuario: Usuario | None = Depends(obtener_usuario_opcional),
    sesion: AsyncSession = Depends(obtener_sesion),
):
    # Solo personal autorizado (ADMIN/OPERADOR) puede ver matrículas titulares de otros alumnos
    puede_ver_titulares = bool(
        incluir_titulares and usuario is not None and usuario.rol in ("OPERADOR", "ADMIN")
    )
    salida = await obtener_detalle_salida(
        sesion,
        salida_id,
        matricula_actual=matricula,
        incluir_titulares=puede_ver_titulares,
    )
    if salida is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Salida no encontrada")
    return {"ok": True, "salida": salida}
