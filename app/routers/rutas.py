"""Endpoints de catálogo de rutas, salidas y ocupación de 36 asientos (HU-06)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.rutas_service import listar_rutas, listar_salidas, obtener_detalle_salida

router = APIRouter(prefix="/api/v1", tags=["Rutas y Salidas (HU-06)"])


@router.get("/rutas")
async def get_rutas(db: AsyncSession = Depends(get_db)):
    rutas = await listar_rutas(db)
    return {"ok": True, "rutas": rutas}


@router.get("/salidas")
async def get_salidas(
    ruta_id: str | None = Query(default=None),
    matricula: str | None = Query(default=None),
    incluir_mapa: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
):
    salidas = await listar_salidas(db, ruta_id=ruta_id, matricula_actual=matricula, incluir_mapa=incluir_mapa)
    return {"ok": True, "salidas": salidas}


@router.get("/salidas/{salida_id}")
async def get_salida_detalle(
    salida_id: str,
    matricula: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    salida = await obtener_detalle_salida(db, salida_id, matricula_actual=matricula)
    if salida is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Salida no encontrada")
    return {"ok": True, "salida": salida}
