"""Rutas HTML del Dashboard operativo STU BUAP."""

from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["Dashboard Web"])


@router.get("/", include_in_schema=False)
async def root_redirect():
    return RedirectResponse(url="/dashboard")


@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
async def get_dashboard(request: Request):
    return templates.TemplateResponse(request, "dashboard.html", {"title": "STU BUAP — Centro de Control"})
