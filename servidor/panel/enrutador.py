"""Rutas HTML del Panel Operativo STU BUAP."""

from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

CARPETA_PLANTILLAS = Path(__file__).resolve().parent / "plantillas"
plantillas = Jinja2Templates(directory=str(CARPETA_PLANTILLAS))

enrutador = APIRouter(tags=["Panel Operativo Web"])


@enrutador.get("/", include_in_schema=False)
@enrutador.get("/dashboard", include_in_schema=False)
async def redirigir_al_panel():
    return RedirectResponse(url="/panel")


@enrutador.get("/panel", response_class=HTMLResponse, include_in_schema=False)
async def mostrar_panel(peticion: Request):
    return plantillas.TemplateResponse(
        peticion, "panel.html", {"titulo": "STU BUAP — Panel Operativo"}
    )
