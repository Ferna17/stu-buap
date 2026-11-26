"""Rutas HTML del Panel Operativo STU BUAP."""

from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

CARPETA_PANEL = Path(__file__).resolve().parent
CARPETA_PLANTILLAS = CARPETA_PANEL / "plantillas"
CARPETA_ESTATICOS = CARPETA_PANEL / "estaticos"
plantillas = Jinja2Templates(directory=str(CARPETA_PLANTILLAS))

enrutador = APIRouter(tags=["Panel Operativo Web"])


def _version_estaticos() -> str:
    """Devuelve la marca de modificación más reciente de CSS/JS para evitar caché obsoleta."""
    mtimes = [int(p.stat().st_mtime) for p in CARPETA_ESTATICOS.rglob("*") if p.is_file()]
    return str(max(mtimes, default=1))


@enrutador.get("/", include_in_schema=False)
@enrutador.get("/dashboard", include_in_schema=False)
async def redirigir_al_panel():
    return RedirectResponse(url="/panel")


@enrutador.get("/panel", response_class=HTMLResponse, include_in_schema=False)
async def mostrar_panel(peticion: Request):
    respuesta = plantillas.TemplateResponse(
        peticion,
        "panel.html",
        {
            "titulo": "STU BUAP — Panel Operativo",
            "v_estaticos": _version_estaticos(),
        },
    )
    respuesta.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    respuesta.headers["Pragma"] = "no-cache"
    return respuesta
