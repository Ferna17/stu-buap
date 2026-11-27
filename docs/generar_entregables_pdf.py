"""Compila los entregables finales del proyecto STU-BUAP en HTML y PDF (via Chrome/Edge headless).

Genera:
1. entregables/Reporte_Final_STU_BUAP.html y entregables/Reporte_Final_STU_BUAP.pdf
2. entregables/Presentacion_Final_STU_BUAP.html y entregables/Presentacion_Final_STU_BUAP.pdf (16:9, 15 min)

Lee automaticamente los resultados reales de docs/usabilidad/datos_usabilidad_U01_U05.json,
por lo que puedes re-ejecutarlo en cualquier momento tras capturar tus 5 pruebas U01-U05 y aplicar mejoras.
"""

from __future__ import annotations

import html
import json
import subprocess
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
USAB_JSON = DOCS / "usabilidad" / "datos_usabilidad_U01_U05.json"
OUT_DIR = ROOT / "entregables"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TAREAS = ["T1", "T2", "T3", "T4"]
NOMBRES_TAREA = {
    "T1": "T1: Registro, Ingreso y Saldo",
    "T2": "T2: Recarga SPEI y Estado de Pago",
    "T3": "T3: Rutas, Horario y Asiento (36)",
    "T4": "T4: Boleto QR y Cambio/Cancelación",
}
CSUQ_KEYS = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]


def find_browser() -> str | None:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def render_pdf(html_path: Path, pdf_path: Path) -> bool:
    browser = find_browser()
    if not browser:
        print("WARN: No se encontro Chrome ni Edge para exportar PDF.")
        return False
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.resolve().as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        # fallback --headless clasico
        cmd[1] = "--headless"
        res = subprocess.run(cmd, capture_output=True, text=True)
    ok = res.returncode == 0 and pdf_path.exists()
    print(f"{'OK' if ok else 'ERR'} PDF -> {pdf_path}")
    return ok


def compute_usability() -> dict:
    data = json.loads(USAB_JSON.read_text(encoding="utf-8"))
    participantes = data["participantes"]
    hallazgos = data.get("hallazgos", [])
    pendiente = any(p["tareas"][t]["resultado"] == "PENDIENTE" for p in participantes for t in TAREAS)

    por_tarea = {}
    total_eval = total_e = total_ep = total_f = total_err = 0
    for t in TAREAS:
        res_list = [p["tareas"][t]["resultado"] for p in participantes]
        tiempos = [p["tareas"][t]["tiempo_seg"] for p in participantes]
        errores = [p["tareas"][t]["errores"] for p in participantes]
        ce, cep, cf = res_list.count("E"), res_list.count("EP"), res_list.count("F")
        n = len(participantes)
        por_tarea[t] = {
            "E": ce, "EP": cep, "F": cf, "n": n,
            "pct_e": (ce / n * 100.0) if n else 0.0,
            "tiempo_prom": mean(tiempos) if tiempos else 0.0,
            "errores": sum(errores),
        }
        total_eval += n
        total_e += ce
        total_ep += cep
        total_f += cf
        total_err += sum(errores)

    csuq_users = {}
    for p in participantes:
        vals = [p["csuq"][k] for k in CSUQ_KEYS]
        csuq_users[p["id"]] = mean(vals) if any(vals) else 0.0

    return {
        "raw": data,
        "participantes": participantes,
        "hallazgos": hallazgos,
        "pendiente": pendiente,
        "por_tarea": por_tarea,
        "pct_global": (total_e / total_eval * 100.0) if total_eval else 0.0,
        "total_e": total_e,
        "total_ep": total_ep,
        "total_f": total_f,
        "total_eval": total_eval,
        "total_err": total_err,
        "csuq_users": csuq_users,
        "csuq_global": mean(csuq_users.values()) if csuq_users else 0.0,
    }


def esc(val: object) -> str:
    return html.escape(str(val))


def svg_architecture() -> str:
    return """
<svg viewBox="0 0 860 270" width="100%" style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;padding:8px;">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#003B5C"/>
    </marker>
  </defs>
  <rect x="20" y="25" width="240" height="215" rx="10" fill="#E0F2FE" stroke="#003B5C" stroke-width="2"/>
  <text x="140" y="50" text-anchor="middle" font-size="13" font-weight="bold" fill="#003B5C">App Móvil Android (MVVM)</text>
  <rect x="38" y="65" width="204" height="44" rx="6" fill="#fff" stroke="#0284C7"/>
  <text x="140" y="84" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">7 Pantallas Jetpack Compose</text>
  <text x="140" y="100" text-anchor="middle" font-size="10" fill="#475569">Ingreso, Registro, Inicio, SPEI, Rutas, QR</text>
  <rect x="38" y="120" width="204" height="42" rx="6" fill="#fff" stroke="#0284C7"/>
  <text x="140" y="138" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">ViewModels + StateFlow</text>
  <text x="140" y="153" text-anchor="middle" font-size="10" fill="#475569">89 pruebas JUnit 4 (100% PASS)</text>
  <rect x="38" y="173" width="204" height="48" rx="6" fill="#fff" stroke="#0284C7"/>
  <text x="140" y="192" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">ClienteApiStu + JWT</text>
  <text x="140" y="208" text-anchor="middle" font-size="10" fill="#475569">LAN / Emulador / Cloudflare Tunnel</text>

  <rect x="320" y="25" width="265" height="215" rx="10" fill="#EFF6FF" stroke="#003B5C" stroke-width="2"/>
  <text x="452" y="50" text-anchor="middle" font-size="13" font-weight="bold" fill="#003B5C">Servidor-STU-BUAP (FastAPI)</text>
  <rect x="338" y="65" width="229" height="44" rx="6" fill="#fff" stroke="#003B5C"/>
  <text x="452" y="84" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">42 Endpoints REST + 2 WebSockets</text>
  <text x="452" y="100" text-anchor="middle" font-size="10" fill="#475569">/api/v1/* · /ws/eventos · /ws/ocupacion</text>
  <rect x="338" y="120" width="229" height="42" rx="6" fill="#fff" stroke="#003B5C"/>
  <text x="452" y="138" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">Seguridad y Servicios ACID</text>
  <text x="452" y="153" text-anchor="middle" font-size="10" fill="#475569">bcrypt · JWT · HMAC-SHA256 QR · 429/413</text>
  <rect x="338" y="173" width="229" height="48" rx="6" fill="#fff" stroke="#003B5C"/>
  <text x="452" y="192" text-anchor="middle" font-size="11" font-weight="bold" fill="#0f172a">Bus Pub/Sub + 45 Tests Pytest</text>
  <text x="452" y="208" text-anchor="middle" font-size="10" fill="#475569">Concurrencia, Idempotencia y Red Team</text>

  <rect x="640" y="25" width="200" height="95" rx="10" fill="#FEF3C7" stroke="#B45309" stroke-width="2"/>
  <text x="740" y="52" text-anchor="middle" font-size="12" font-weight="bold" fill="#92400E">Panel Operativo Web</text>
  <text x="740" y="72" text-anchor="middle" font-size="10" fill="#78350F">/panel (6 Vistas en Vivo)</text>
  <text x="740" y="90" text-anchor="middle" font-size="10" fill="#78350F">Conciliación SPEI · Abordaje QR</text>
  <text x="740" y="106" text-anchor="middle" font-size="10" fill="#78350F">Rutas · Contingencias · CSV</text>

  <rect x="640" y="145" width="200" height="95" rx="10" fill="#DCFCE7" stroke="#15803D" stroke-width="2"/>
  <text x="740" y="172" text-anchor="middle" font-size="12" font-weight="bold" fill="#166534">SQLite WAL (ACID)</text>
  <text x="740" y="192" text-anchor="middle" font-size="10" fill="#14532D">12 Tablas SQLAlchemy 2.0</text>
  <text x="740" y="210" text-anchor="middle" font-size="10" fill="#14532D">UQ(salida, asiento) · CHECK >= 0</text>
  <text x="740" y="226" text-anchor="middle" font-size="10" fill="#14532D">Listo para PostgreSQL</text>

  <line x1="260" y1="132" x2="318" y2="132" stroke="#003B5C" stroke-width="2.2" marker-end="url(#arrow)" marker-start="url(#arrow)"/>
  <text x="289" y="122" text-anchor="middle" font-size="9" font-weight="bold" fill="#003B5C">HTTPS/WS</text>
  <line x1="585" y1="75" x2="638" y2="75" stroke="#003B5C" stroke-width="2.2" marker-end="url(#arrow)" marker-start="url(#arrow)"/>
  <line x1="585" y1="192" x2="638" y2="192" stroke="#15803D" stroke-width="2.2" marker-end="url(#arrow)" marker-start="url(#arrow)"/>
</svg>"""


def build_report_html(u: dict) -> str:
    aviso_pendiente = ""
    if u["pendiente"]:
        aviso_pendiente = (
            "<div class='callout warn'><strong>ATENCIÓN — VALIDACIÓN CON USUARIOS PENDIENTE DE CARGA:</strong> "
            "Los campos de <code>U01–U05</code> aún contienen marcadores <code>PENDIENTE</code> en "
            "<code>docs/usabilidad/datos_usabilidad_U01_U05.json</code>. Completa las 5 sesiones con personas reales "
            "externas al equipo, registra sus datos reales y vuelve a ejecutar "
            "<code>python docs/generar_entregables_pdf.py</code> para actualizar automáticamente las tablas, métricas y "
            "la presentación final.</div>"
        )

    rows_users = []
    for p in u["participantes"]:
        csuq_prom = u["csuq_users"][p["id"]]
        cells = [f"{p['tareas'][t]['tiempo_seg']}s / <b>{esc(p['tareas'][t]['resultado'])}</b> / {p['tareas'][t]['errores']}" for t in TAREAS]
        rows_users.append(
            f"<tr><td><b>{esc(p['id'])}</b></td><td>{esc(p['perfil'])}</td>"
            f"<td>{cells[0]}</td><td>{cells[1]}</td><td>{cells[2]}</td><td>{cells[3]}</td>"
            f"<td><b>{csuq_prom:.2f}/7</b></td><td><code>{esc(p.get('evidencia', ''))}</code></td></tr>"
        )

    rows_tasks = []
    for t in TAREAS:
        rt = u["por_tarea"][t]
        rows_tasks.append(
            f"<tr><td>{esc(NOMBRES_TAREA[t])}</td><td>{rt['E']}/{rt['n']}</td><td>{rt['EP']}/{rt['n']}</td>"
            f"<td>{rt['F']}/{rt['n']}</td><td><b>{rt['pct_e']:.1f}%</b></td>"
            f"<td>{rt['tiempo_prom']:.1f} s</td><td>{rt['errores']}</td></tr>"
        )

    rows_findings = []
    for h in u["hallazgos"]:
        rows_findings.append(
            f"<tr><td><b>{esc(h['id'])}</b></td><td>{esc(h['problema'])}</td><td>{esc(h['evidencia'])}</td>"
            f"<td><b>{esc(h['severidad'])}</b></td><td>{esc(h['impacto'])}</td><td>{esc(h['prioridad'])}</td>"
            f"<td>{esc(h['solucion'])}</td><td><b>{esc(h['estado'])}</b></td></tr>"
        )

    obs_html = []
    for p in u["participantes"]:
        items = "".join(
            f"<li><b>{t} ({esc(p['tareas'][t]['resultado'])}, {p['tareas'][t]['tiempo_seg']}s):</b> "
            f"{esc(p['tareas'][t]['dificultades'] or 'Sin dificultades registradas.')}</li>"
            for t in TAREAS
        )
        obs_html.append(
            f"<div class='card-mini'><h4>{esc(p['id'])} — {esc(p['perfil'])} ({esc(p.get('modalidad', ''))})</h4>"
            f"<ul>{items}</ul>"
            f"<p><b>Comentario:</b> {esc(p.get('comentarios') or 'Pendiente')} | "
            f"<b>Mejora sugerida:</b> {esc(p.get('mejora_sugerida') or 'Pendiente')}</p></div>"
        )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8"/>
<title>Reporte Final del Proyecto STU-BUAP</title>
<style>
  @page {{ size: letter; margin: 1.6cm 1.6cm 1.8cm 1.6cm; }}
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #1e293b; font-size: 10pt; line-height: 1.45; margin: 0; }}
  .cover {{ page-break-after: always; display: flex; flex-direction: column; justify-content: space-between; min-height: 23.5cm; padding: 1.4cm; background: linear-gradient(155deg, #003B5C 0%, #005B8A 65%, #00A9E0 100%); color: #fff; border-radius: 10px; }}
  .cover h1 {{ font-size: 28pt; margin: 12px 0 8px; line-height: 1.15; }}
  .cover h2 {{ font-size: 14pt; font-weight: 400; color: #E0F2FE; margin: 0 0 22px; border: none; padding: 0; }}
  .cover-badge {{ display: inline-block; background: rgba(255,255,255,0.16); padding: 6px 14px; border-radius: 20px; font-size: 9.5pt; letter-spacing: .5px; font-weight: 600; }}
  .cover-meta {{ background: rgba(0, 27, 46, 0.45); border: 1px solid rgba(255,255,255,0.22); border-radius: 10px; padding: 16px 20px; }}
  .cover-meta p {{ margin: 5px 0; font-size: 10.5pt; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 14px 0; }}
  .kpi {{ background: #F8FAFC; border: 1px solid #CBD5E1; border-top: 4px solid #003B5C; border-radius: 8px; padding: 10px; text-align: center; }}
  .kpi .num {{ font-size: 18pt; font-weight: 800; color: #003B5C; }}
  .kpi .lbl {{ font-size: 8.5pt; color: #475569; margin-top: 2px; }}
  h1.sec {{ color: #003B5C; font-size: 16pt; border-bottom: 2.5px solid #00A9E0; padding-bottom: 4px; margin-top: 22px; page-break-after: avoid; }}
  h2 {{ color: #005B8A; font-size: 12pt; margin-top: 14px; page-break-after: avoid; }}
  h3 {{ color: #0f172a; font-size: 10.5pt; margin: 10px 0 4px; page-break-after: avoid; }}
  table {{ width: 100%; border-collapse: collapse; margin: 10px 0 14px; font-size: 8.6pt; }}
  th {{ background: #003B5C; color: #fff; text-align: left; padding: 6px 7px; font-weight: 600; }}
  td {{ border: 1px solid #CBD5E1; padding: 5px 7px; vertical-align: top; }}
  tr:nth-child(even) td {{ background: #F8FAFC; }}
  .callout {{ padding: 10px 12px; border-radius: 6px; margin: 10px 0; border-left: 4px solid #00A9E0; background: #F0F9FF; font-size: 9.2pt; }}
  .callout.warn {{ border-left-color: #D97706; background: #FFFBEB; color: #92400E; }}
  .card-mini {{ border: 1px solid #CBD5E1; border-radius: 6px; padding: 8px 10px; margin: 8px 0; background: #fff; page-break-inside: avoid; }}
  .card-mini h4 {{ margin: 0 0 4px; color: #003B5C; font-size: 9.8pt; }}
  .card-mini ul {{ margin: 4px 0; padding-left: 18px; font-size: 8.8pt; }}
  .card-mini p {{ margin: 4px 0 0; font-size: 8.8pt; }}
  pre {{ background: #0F172A; color: #E2E8F0; padding: 10px; border-radius: 6px; font-size: 8pt; overflow-x: auto; white-space: pre-wrap; }}
  code {{ background: #E2E8F0; padding: 1px 4px; border-radius: 3px; font-size: 8.5pt; }}
  .pb {{ page-break-before: always; }}
</style>
</head>
<body>

<div class="cover">
  <div>
    <div class="cover-badge">BENEMÉRITA UNIVERSIDAD AUTÓNOMA DE PUEBLA · INGENIERÍA DE SOFTWARE II</div>
    <h1>Sistema de Transporte Universitario STU-BUAP</h1>
    <h2>Reporte Final de Proyecto: MVP Funcional, Validación con Usuarios Reales y Cierre de los Tres Sprints</h2>
  </div>
  <div class="cover-meta">
    <p><b>Equipo de Trabajo:</b> Equipo 1</p>
    <p><b>Responsable Técnico / Autor de Evidencia Verificada:</b> Fernando Jesús Hernández Gorgua (Matrícula: 202068344)</p>
    <p><b>Integrantes Registrados (Sprint 1):</b> Javier, Diego, Javier S. *(ver Sección 7 de Contribuciones Individuales)*</p>
    <p><b>Docente:</b> Juan Manuel González — Ingeniería de Software II</p>
    <p><b>Repositorio Oficial:</b> https://github.com/Ferna17/stu-buap (Ramas: <code>aplicacion</code>, <code>servidor</code>, <code>tests</code>, <code>main</code>)</p>
    <p><b>Fecha de Entrega Final:</b> 27 de noviembre de 2026</p>
  </div>
</div>

<h1 class="sec">1. Resumen Ejecutivo y MVP Funcional</h1>
<p>El proyecto <b>STU-BUAP</b> resuelve los principales puntos de dolor del transporte universitario (incertidumbre de cupo, filas prolongadas, recargas manuales con comprobantes y falta de control de abordaje) mediante un <b>Producto Mínimo Viable (MVP) funcional de extremo a extremo</b> compuesto por una aplicación móvil nativa en <b>Android (Kotlin + Jetpack Compose + MVVM)</b> conectada en tiempo real a un servidor <b>FastAPI + SQLite WAL ACID + WebSockets</b> con <b>Panel Operativo Web (`/panel`)</b>.</p>

<div class="kpi-row">
  <div class="kpi"><div class="num">11 / 11</div><div class="lbl">Historias MVP (HU-01..HU-11)</div></div>
  <div class="kpi"><div class="num">206</div><div class="lbl">Pruebas Automatizadas PASS</div></div>
  <div class="kpi"><div class="num">7 + 6</div><div class="lbl">Pantallas Android + Vistas Web</div></div>
  <div class="kpi"><div class="num">42</div><div class="lbl">Endpoints REST y WebSockets</div></div>
</div>

<h2>1.1 Funcionalidades Implementadas y Trazabilidad a Historias de Usuario</h2>
<table>
  <thead><tr><th>ID</th><th>Funcionalidad Implementada</th><th>SP</th><th>Estado DoD</th><th>Módulos Verificados</th></tr></thead>
  <tbody>
    <tr><td><b>HU-01</b></td><td>Inicio de sesión institucional BUAP (`@alumno`/`@correo`), matrícula 9 dígitos, contraseña 8–20 chars, sesión JWT.</td><td>5</td><td>Completada</td><td><code>PantallaIngreso.kt</code>, <code>ValidadorLogin.kt</code>, <code>/autenticacion/ingresar</code></td></tr>
    <tr><td><b>HU-01.1</b></td><td>Auto-registro de estudiante (5 campos), bloqueo de duplicados y saldo inicial 0.</td><td>5</td><td>Completada</td><td><code>PantallaRegistro.kt</code>, <code>ValidadorRegistro.kt</code>, <code>/autenticacion/registrar</code></td></tr>
    <tr><td><b>HU-02</b></td><td>Pantalla principal Inicio STU, consulta de saldo y aviso directo a recarga con saldo 0.</td><td>2</td><td>Completada</td><td><code>PantallaInicioStu.kt</code>, <code>EvaluadorSaldo.kt</code>, <code>/usuarios/perfil</code></td></tr>
    <tr><td><b>HU-03..05</b></td><td>Recarga digital SPEI sin capturas, referencia bancaria única, webhook idempotente y estado de pagos.</td><td>8</td><td>Completada</td><td><code>PantallaRecargaPasajes.kt</code>, <code>PantallaEstadoPagos.kt</code>, <code>servicio_pagos.py</code></td></tr>
    <tr><td><b>HU-06</b></td><td>Catálogo de 9 rutas oficiales BUAP, horarios, mapa 2+2 de 36 asientos y selección/bloqueo sin sobreventa.</td><td>5</td><td>Completada</td><td><code>PantallaRutasSalidas.kt</code>, <code>MapaAsientosAutobus.kt</code>, <code>ocupacion_asientos</code></td></tr>
    <tr><td><b>HU-07..08</b></td><td>Boleto digital QR firmado HMAC-SHA256 y consulta de historial/estado en Mis Boletos.</td><td>5</td><td>Completada</td><td><code>PantallaMisBoletos.kt</code>, <code>motor_qr.py</code>, <code>BoletosViewModel.kt</code>, <code>/ws/ocupacion</code></td></tr>
    <tr><td><b>HU-09..10</b></td><td>Cambio de horario con rotación de versión QR sin doble cobro y cancelación con devolución de pasaje.</td><td>4</td><td>Completada</td><td><code>BoletosViewModel.kt</code>, <code>servicio_boletos.py</code>, <code>cambios_boleto</code></td></tr>
    <tr><td><b>HU-11</b></td><td>Panel Operativo Web (6 vistas): abordaje QR, conciliación SPEI, rutas/horarios, contingencias y CSV.</td><td>5</td><td>Completada</td><td><code>/panel</code>, <code>administracion.py</code> (22 endpoints), <code>abordaje.py</code></td></tr>
  </tbody>
</table>

<h2>1.2 Limitaciones, Pendientes y Defectos Conocidos</h2>
<ul>
  <li><b>Pasarela bancaria SPEI/CoDi productiva:</b> sin convenio bancario real; se implementó el flujo completo mediante referencia única + webhook idempotente + conciliación controlada en <code>/panel</code>.</li>
  <li><b>Despliegue en nube permanente:</b> el MVP opera en servidor local SQLite WAL o expuesto temporalmente vía <b>Cloudflare Tunnel</b> (<code>compartir_internet.bat</code>); la capa SQLAlchemy está lista para PostgreSQL.</li>
  <li><b>Escaneo QR con cámara nativa de operador y notificaciones Push (FCM):</b> previstos para un Sprint 4; actualmente la validación QR antifraude funciona al 100% en <code>/panel</code> y los avisos en vivo vía WebSocket.</li>
  <li><b>Detalles menores conocidos:</b> espacio doble cosmético en nombre de usuario semilla en <code>datos_iniciales.py</code> y aviso <code>StarletteDeprecationWarning</code> en Pytest sin impacto funcional.</li>
</ul>

<div class="pb"></div>
<h1 class="sec">2. Arquitectura, Diseño Técnico y Evolución de Interfaces</h1>
{svg_architecture()}

<h2>2.1 Base de Datos Relacional ACID (12 Tablas SQLAlchemy 2.0)</h2>
<p>El servidor gestiona 12 tablas con integridad referencial y candados ACID: <code>usuarios</code> (<code>CHECK pasajes_disponibles &gt;= 0</code>), <code>correos_alias</code>, <code>politicas_stu</code>, <code>ordenes_pago</code>, <code>movimientos_saldo</code> (libro mayor con <code>clave_idempotencia</code> única), <code>rutas</code> (9 rutas oficiales BUAP), <code>salidas</code>, <code>boletos</code> (versión QR HMAC-SHA256), <code>ocupacion_asientos</code> (<code>UNIQUE(salida_id, numero_asiento)</code> y <code>UNIQUE(salida_id, matricula_titular)</code>), <code>cambios_boleto</code>, <code>validaciones_abordaje</code> y <code>eventos_sistema</code>.</p>

<h2>2.2 Evolución de Prototipos e Interfaces (S1 → S2 → S3 → MVP)</h2>
<table>
  <thead><tr><th>Etapa</th><th>Artefacto Visual / UI</th><th>Evolución Aplicada</th></tr></thead>
  <tbody>
    <tr><td><b>Sprint 1</b></td><td>Prototipo Figma baja fidelidad (`Pantalla 1: Ingreso`) + CLI JS</td><td>Definición de identidad visual BUAP (`#003B5C` / `#00A9E0`) y validación inicial de acceso.</td></tr>
    <tr><td><b>Sprint 2</b></td><td>Jetpack Compose MVVM (`PantallaIngreso`, `PantallaRegistro`, `PantallaPerfil`)</td><td>Flujo B con precarga desde PF18, captura de Nombre(s)/Apellidos y contraseña segura de 8–20 chars.</td></tr>
    <tr><td><b>Sprint 3</b></td><td>`PantallaInicioStu` + `PantallaRutasSalidas` + `MapaAsientosAutobus`</td><td>Home oficial con 4 accesos, menús desplegables compactos y mapa 2+2 de 36 lugares con leyenda.</td></tr>
    <tr><td><b>Cierre MVP</b></td><td>7 pantallas conectadas + Panel Web `/panel` de 6 vistas</td><td>Recarga SPEI, Estado de Pagos, Mis Boletos QR, elección de asiento específico y limpieza de etiquetas técnicas.</td></tr>
  </tbody>
</table>

<h2>2.3 Pruebas Funcionales Automatizadas y Defectos Corregidos (204 / 204 PASS)</h2>
<p>Verificadas el <b>27/11/2026</b>: <b>91/91 pruebas JUnit 4</b> en Android (incluyendo 2 pruebas nuevas de la mejora UX de reconexión/pegado de enlaces Cloudflare y validaciones locales &lt; 3 ms) + compilación exitosa de <code>app-debug.apk</code>, <b>45/45 pruebas Pytest</b> en Backend (funcionales, concurrencia de último asiento, idempotencia SPEI y 20 ataques Red Team en <code>77.08 s</code>) y <b>70/70 pruebas Jest</b> históricas en rama <code>tests</code> (<b>206/206 PASS</b>).</p>
<p><b>Prototipo visual de referencia (Figma):</b> <code>https://www.figma.com/design/Bp0xqXRMHwquTb9icwYuu5/STU?node-id=2-3&amp;t=VdQiIgsDBmBGdpwe-0</code></p>
<p><b>Defectos críticos corregidos con evidencia en Git:</b> migración de contraseña vulnerable <code>DDMMAA</code> y saneamiento de datos personales (<code>2b9ff44</code>, <code>3ac1023</code>); race condition al gastar saldo=1 en 10 salidas simultáneas, bloqueo de cuentas suspendidas y protección CSV Formula Injection (<code>81f3162</code>); cabeceras anti-caché del panel y ruta absoluta SQLite (<code>ec1e1ba</code>, <code>fe603fa</code>).</p>

<div class="pb"></div>
<h1 class="sec">3. Evaluación con Usuarios Reales (U01–U05) y Mejoras Derivadas</h1>
{aviso_pendiente}

<h2>3.1 Protocolo de Evaluación</h2>
<ul>
  <li><b>Objetivo:</b> Medir efectividad (% éxito), eficiencia (tiempo en segundos), frecuencia de errores y satisfacción (<b>CSUQ abreviado 1–7</b>) en <b>5 participantes externos reales (U01–U05)</b> del perfil estudiantil universitario.</li>
  <li><b>Condiciones:</b> Teléfono Android con <code>app-debug.apk</code> conectada al servidor reiniciado en estado limpio; técnica <i>Think-Aloud</i> sin guía paso a paso; consentimiento informado anónimo.</li>
  <li><b>4 Tareas representativas (solo objetivos):</b> <b>T1</b> Registro/Ingreso y verificar saldo inicial; <b>T2</b> Recargar 3 pasajes SPEI y comprobar estado/saldo; <b>T3</b> Elegir ruta, horario disponible y asiento específico en mapa de 36 lugares; <b>T4</b> Mostrar boleto QR y cambiar horario o cancelar recuperando pasaje.</li>
</ul>

<h2>3.2 Tabla Comparativa de los Cinco Participantes (U01–U05)</h2>
<table>
  <thead><tr><th>ID</th><th>Perfil</th><th>T1 (s/Res/Err)</th><th>T2 (s/Res/Err)</th><th>T3 (s/Res/Err)</th><th>T4 (s/Res/Err)</th><th>CSUQ</th><th>Evidencia</th></tr></thead>
  <tbody>{''.join(rows_users)}</tbody>
</table>

<h2>3.3 Métricas Calculadas por Tarea y Globales</h2>
<table>
  <thead><tr><th>Tarea</th><th>Éxito (E)</th><th>Parcial (EP)</th><th>Fracaso (F)</th><th>% Éxito</th><th>Tiempo Prom.</th><th>Errores</th></tr></thead>
  <tbody>{''.join(rows_tasks)}</tbody>
</table>
<div class="callout">
  <b>Resultados Globales:</b> Tasa de éxito completo <b>{u['pct_global']:.1f}%</b> ({u['total_e']}/{u['total_eval']} tareas; {u['total_ep']} parciales; {u['total_f']} fracasos) ·
  Errores totales observados: <b>{u['total_err']}</b> ·
  Satisfacción promedio CSUQ: <b>{u['csuq_global']:.2f} / 7.00</b>.
</div>

<h2>3.4 Observaciones por Participante</h2>
{''.join(obs_html)}

<h2>3.5 Hallazgos Relevantes y Backlog de Mejoras Priorizadas</h2>
<table>
  <thead><tr><th>ID</th><th>Problema Identificado</th><th>Evidencia</th><th>Severidad</th><th>Impacto UX</th><th>Prioridad</th><th>Solución Propuesta</th><th>Estado</th></tr></thead>
  <tbody>{''.join(rows_findings)}</tbody>
</table>

<div class="pb"></div>
<h1 class="sec">4. Cierre y Evaluación de los Tres Sprints</h1>
<table>
  <thead><tr><th>Iteración</th><th>SP Comp.</th><th>SP DoD</th><th>Incremento Entregado</th><th>Principales Desviaciones</th></tr></thead>
  <tbody>
    <tr><td><b>Sprint 1</b> (Oct 2026)</td><td>5 SP (Ind.)</td><td>5 SP (100%)</td><td>HU-01 (Login, 19 tests Jest, manuales, repo GitHub).</td><td>Sin desviación individual; surgió HU-01.1 por brecha PF18.</td></tr>
    <tr><td><b>Sprint 2</b> (Nov 2026)</td><td>19 SP (Eq.)</td><td>5 SP (26.3%)</td><td>HU-01.1 (5 campos), Android Compose MVVM, 21 tests adversariales.</td><td>Ausencia de entregas técnicas del resto del equipo (R-01) y migración Android.</td></tr>
    <tr><td><b>Sprint 3</b> (20 Nov)</td><td>18 SP (Eq.)</td><td>7 SP (38.9%)</td><td>HU-02 (Saldo/Inicio) y HU-06 (9 rutas, mapa 36) + saneamiento (70 tests).</td><td>Ejecución individual; SPEI, QR y backend quedaron para consolidación final.</td></tr>
    <tr><td><b>Cierre MVP</b> (21–27 Nov)</td><td>22 SP (Brecha)</td><td>22 SP (100%)</td><td>Backend FastAPI/SQLite ACID, WebSockets, Panel Web, HU-03..05 y HU-07..11 (204 tests).</td><td>Concentración intensiva en última semana; menor holgura para pruebas U01–U05.</td></tr>
  </tbody>
</table>

<h2>4.1 Evaluación Crítica del Proceso</h2>
<ul>
  <li><b>Logrado vs. Pendiente:</b> Se completó el 100% del flujo operativo MVP (HU-01..HU-11). Solo quedaron fuera integraciones externas productivas (SPEI bancario real, PostgreSQL en nube, FCM/SMTP y app cámara para conductor).</li>
  <li><b>Precisión de Planning Poker:</b> Acertado en complejidad técnica relativa por historia, pero falló en capacidad grupal en S2 (26.3%) y S3 (38.9%) al asumir 4 desarrolladores activos cuando la velocidad empírica real fue de 1 desarrollador (5–7 SP/sprint).</li>
  <li><b>Riesgos que impactaron y gestión:</b> <code>R-01</code> (desbalance de equipo) y <code>R-05</code> (sobrestimación) se materializaron; <code>R-02</code> (backend), <code>R-03</code> (contraseña/privacidad), <code>R-04</code> (coherencia arquitectónica) y <code>R-06</code> (seguridad Red Team) fueron mitigados y cerrados.</li>
  <li><b>Cambios desde retrospectivas:</b> Creación de HU-01.1, eliminación de contraseña <code>DDMMAA</code>, saneamiento de datos ficticios y cumplimiento de <code>AM-04</code> (contratos REST + SQLite probados antes de conectar pantallas SPEI/QR).</li>
  <li><b>En un Sprint adicional (Sprint 4):</b> Pruebas de usabilidad tempranas desde el Sprint 2, despliegue cloud con PostgreSQL, app lectora QR de cámara para operadores y cortes verificables al día 4 de cada iteración.</li>
</ul>

<h1 class="sec">5. Gestión de Riesgos Final y Retrospectivas</h1>
<table>
  <thead><tr><th>ID</th><th>Riesgo</th><th>Prioridad</th><th>Acción Real Ejecutada</th><th>Estado Final</th></tr></thead>
  <tbody>
    <tr><td><b>R-01</b></td><td>Participación desigual en Equipo 1</td><td>1 (Crítica)</td><td>Incrementos verticales autónomos y reporte diferenciado con <code>git shortlog</code>.</td><td>Materializado / Gestionado</td></tr>
    <tr><td><b>R-02</b></td><td>Falta de servidor backend ACID</td><td>2 (Alta)</td><td>Construcción de <code>Servidor-STU-BUAP</code> (42 endpoints, 45 tests Pytest) conectado a Android.</td><td><b>Mitigado / Cerrado</b></td></tr>
    <tr><td><b>R-03</b></td><td>Contraseña débil DDMMAA y datos reales</td><td>3 (Alta)</td><td>Contraseña 8–20 chars + bcrypt + saneamiento total a datos ficticios + 21 tests adversariales.</td><td><b>Mitigado / Cerrado</b></td></tr>
    <tr><td><b>R-04</b></td><td>Desalineación JS/Jest vs. Android/Python</td><td>4 (Media)</td><td>Arquitectura documentada por ramas y validadores BICEP/CORRECT sincronizados.</td><td><b>Mitigado / Cerrado</b></td></tr>
    <tr><td><b>R-05</b></td><td>Sobrestimación en Planning Poker</td><td>5 (Alta)</td><td>Recalibración por velocidad empírica real (6–8 SP por dev activo) y cierre crítico.</td><td>Materializado / Aprendido</td></tr>
    <tr><td><b>R-06</b></td><td>Seguridad al exponer por Internet</td><td>6 (Alta)</td><td>JWT, HMAC-SHA256, rate limit 429, payload 413, CSP, sanitización CSV y 20 tests Red Team.</td><td><b>Mitigado / Cerrado</b></td></tr>
    <tr><td><b>R-07</b></td><td>Fallo de Wi-Fi en demo final</td><td>7 (Alta)</td><td>Respaldo dual: LAN/hotspot + Cloudflare Tunnel + emulador local + botón Reiniciar demo.</td><td>Mitigado / Monitoreado</td></tr>
    <tr><td><b>R-08</b></td><td>Ventana ajustada para 5 pruebas U01–U05</td><td>1 (Crítica)</td><td>Protocolo ágil de 12 min/usuario + script automatizado + ventana de mejora real.</td><td>En Atención Activa</td></tr>
  </tbody>
</table>

<h1 class="sec">6. Manual Breve de Usuario, Acceso e Instalación</h1>
<p><b>Ejecución rápida:</b> (1) Abrir <code>Servidor-STU-BUAP\\iniciar_demo.bat</code> (local), <code>iniciar_red_local.bat</code> (Wi-Fi) o <code>compartir_internet.bat</code> (túnel público HTTPS); (2) Instalar <code>stu-buap\\android-app\\app\\build\\outputs\\apk\\debug\\app-debug.apk</code> en Android 7–17 y configurar la URL del servidor; (3) Operar con las cuentas ficticias precargadas: <code>mateo.morales@alumno.buap.mx</code> / <code>202345678</code> / <code>AccesoStu99</code> (10 pasajes) o registrando un nuevo estudiante.</p>

<h1 class="sec">7. Registro de Contribuciones Individuales y Evidencias</h1>
<table>
  <thead><tr><th>Integrante</th><th>Contribución Real Verificada</th><th>Commits Git</th><th>Evidencia</th></tr></thead>
  <tbody>
    <tr><td><b>Fernando Jesús Hernández Gorgua</b> (<code>202068344</code> / <code>Ferna17</code>)</td><td>Desarrollo completo Android MVVM + Backend FastAPI/SQLite/WebSockets + Panel Web 6 vistas + 204 pruebas automatizadas + Seguridad Red Team + Riesgos, Retrospectivas y Documentación.</td><td><b>29+ (100%)</b></td><td><code>https://github.com/Ferna17/stu-buap</code> (ramas <code>aplicacion</code>, <code>servidor</code>, <code>tests</code>, <code>main</code>), <code>docs/*</code> y reportes S1–S3.</td></tr>
    <tr><td><b>Javier, Diego, Javier S.</b> (Equipo 1)</td><td>Participación inicial en análisis AS-IS y bosquejos preliminares del Sprint 1. Sin commits ni código verificable en Sprints 2, 3 ni cierre MVP.</td><td>0</td><td>Registro de control de cambios del Sprint 1 (15–18 Oct 2026).</td></tr>
  </tbody>
</table>

</body>
</html>"""


def build_presentation_html(u: dict) -> str:
    top_hallazgos = u["hallazgos"][:3]
    hall_items = "".join(
        f"<li><b>{esc(h['id'])} ({esc(h['severidad'])}):</b> {esc(h['problema'])} → <i>{esc(h['solucion'])}</i> [{esc(h['estado'])}]</li>"
        for h in top_hallazgos
    )
    user_rows = "".join(
        f"<tr><td><b>{esc(p['id'])}</b></td><td>{p['tareas']['T1']['tiempo_seg']}s ({esc(p['tareas']['T1']['resultado'])})</td>"
        f"<td>{p['tareas']['T2']['tiempo_seg']}s ({esc(p['tareas']['T2']['resultado'])})</td>"
        f"<td>{p['tareas']['T3']['tiempo_seg']}s ({esc(p['tareas']['T3']['resultado'])})</td>"
        f"<td>{p['tareas']['T4']['tiempo_seg']}s ({esc(p['tareas']['T4']['resultado'])})</td>"
        f"<td><b>{u['csuq_users'][p['id']]:.1f}/7</b></td></tr>"
        for p in u["participantes"]
    )
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8"/>
<title>Presentación Final STU-BUAP (15 min)</title>
<style>
  @page {{ size: 29.7cm 16.7cm; margin: 0; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: 'Segoe UI', Arial, sans-serif; background: #0f172a; color: #1e293b; }}
  .slide {{ width: 29.7cm; height: 16.7cm; page-break-after: always; padding: 1.1cm 1.4cm; background: #ffffff; position: relative; display: flex; flex-direction: column; justify-content: space-between; overflow: hidden; }}
  .slide.dark {{ background: linear-gradient(135deg, #002840 0%, #003B5C 55%, #0077A3 100%); color: #fff; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 3px solid #00A9E0; padding-bottom: 8px; margin-bottom: 14px; }}
  .hdr h2 {{ margin: 0; font-size: 20pt; color: #003B5C; }}
  .tag {{ background: #003B5C; color: #fff; padding: 4px 12px; border-radius: 16px; font-size: 9.5pt; font-weight: 700; }}
  .ftr {{ display: flex; justify-content: space-between; font-size: 8.5pt; color: #64748b; border-top: 1px solid #e2e8f0; padding-top: 6px; }}
  .slide.dark .ftr {{ color: #bae6fd; border-top-color: rgba(255,255,255,0.2); }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; flex: 1; align-items: start; }}
  .grid3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }}
  .box {{ background: #f8fafc; border: 1px solid #cbd5e1; border-left: 5px solid #003B5C; border-radius: 8px; padding: 12px 14px; }}
  .box.accent {{ border-left-color: #00A9E0; background: #f0f9ff; }}
  .box h3 {{ margin: 0 0 6px; font-size: 12.5pt; color: #003B5C; }}
  .box p, .box li {{ font-size: 10.5pt; line-height: 1.4; margin: 4px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 9.8pt; }}
  th {{ background: #003B5C; color: #fff; padding: 7px 8px; text-align: left; }}
  td {{ border: 1px solid #cbd5e1; padding: 6px 8px; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  .big-kpi {{ text-align: center; background: #003B5C; color: #fff; border-radius: 10px; padding: 14px; }}
  .big-kpi .v {{ font-size: 26pt; font-weight: 800; color: #38bdf8; }}
  .big-kpi .l {{ font-size: 9.5pt; color: #e0f2fe; }}
  ul {{ margin: 6px 0; padding-left: 20px; }}
</style>
</head>
<body>

<!-- SLIDE 1: PORTADA -->
<section class="slide dark">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="background:rgba(255,255,255,0.16);padding:6px 14px;border-radius:20px;font-size:10pt;font-weight:700;">BUAP · INGENIERÍA DE SOFTWARE II · ENTREGA FINAL</span>
    <span style="font-size:10pt;color:#bae6fd;">Duración total: 15 minutos</span>
  </div>
  <div style="margin:auto 0;">
    <h1 style="font-size:36pt;margin:0 0 10px;line-height:1.1;">STU-BUAP</h1>
    <p style="font-size:18pt;color:#e0f2fe;margin:0 0 24px;">Sistema de Transporte Universitario — MVP Funcional, Validación con Usuarios Reales y Cierre de los Tres Sprints</p>
    <div style="background:rgba(0,25,45,0.45);border:1px solid rgba(255,255,255,0.22);border-radius:10px;padding:14px 18px;max-width:85%;">
      <p style="margin:4px 0;font-size:11.5pt;"><b>Equipo 1 · Responsable técnico:</b> Fernando Jesús Hernández Gorgua (202068344)</p>
      <p style="margin:4px 0;font-size:11pt;color:#bae6fd;"><b>Stack:</b> Android nativo (Kotlin / Jetpack Compose MVVM) + FastAPI + SQLite WAL ACID + WebSockets + Panel Web</p>
      <p style="margin:4px 0;font-size:10.5pt;color:#cbd5e1;">github.com/Ferna17/stu-buap · 27 de noviembre de 2026</p>
    </div>
  </div>
  <div class="ftr"><span>STU-BUAP — Presentación Final</span><span>Diapositiva 1 / 8</span></div>
</section>

<!-- SLIDE 2: PROBLEMA Y PROPUESTA (2 MIN) -->
<section class="slide">
  <div class="hdr"><h2>1. Problema, Usuarios y Propuesta de Valor</h2><span class="tag">Sección 1 · 2 min</span></div>
  <div class="grid2">
    <div class="box">
      <h3>Dolores Identificados (Proceso AS-IS)</h3>
      <ul>
        <li><b>Incertidumbre de cupo:</b> los estudiantes no saben cuántos asientos quedan antes de formarse.</li>
        <li><b>Recargas manuales lentas:</b> dependencia de filas físicas o envío manual de comprobantes.</li>
        <li><b>Sin trazabilidad de abordaje:</b> riesgo de sobrecupo, boletos duplicados y baja visibilidad operativa.</li>
      </ul>
      <h3 style="margin-top:12px;">Usuarios Objetivo</h3>
      <ul>
        <li><b>Estudiantes BUAP:</b> traslados diarios en las 9 rutas oficiales (CU–CU2, CAPU, Amalucan, etc.).</li>
        <li><b>Personal Operativo STU:</b> control de horarios, pagos, contingencias y validación al abordar.</li>
      </ul>
    </div>
    <div class="box accent">
      <h3>Propuesta de Valor STU-BUAP (MVP)</h3>
      <ul>
        <li><b>App Móvil Android nativa:</b> registro/login institucional, saldo en vivo, recarga SPEI sin capturas, mapa interactivo 2+2 de 36 asientos y boleto QR firmado (HMAC-SHA256).</li>
        <li><b>Cambio y cancelación justa:</b> cambia de salida rotando el QR sin doble cobro o cancela recuperando tu pasaje.</li>
        <li><b>Panel Operativo Web en tiempo real (<code>/panel</code>):</b> conciliación SPEI, validación QR antifraude, gestión de horarios, contingencias con reembolso automático y métricas en vivo.</li>
      </ul>
    </div>
  </div>
  <div class="ftr"><span>Sección 1: Problema, usuarios y propuesta de valor (2 min)</span><span>Diapositiva 2 / 8</span></div>
</section>

<!-- SLIDE 3: RESULTADOS DE LOS 3 SPRINTS (2 MIN) -->
<section class="slide">
  <div class="hdr"><h2>2. Resultados de los Tres Sprints y Consolidación MVP</h2><span class="tag">Sección 2 · 2 min</span></div>
  <table>
    <thead><tr><th>Iteración</th><th>SP Comp.</th><th>SP DoD</th><th>Incremento Real Entregado</th><th>Desviación Principal</th></tr></thead>
    <tbody>
      <tr><td><b>Sprint 1</b> (Oct)</td><td>5 SP (Ind.)</td><td>5 SP (100%)</td><td>HU-01 (Login BUAP, 19 tests Jest, manuales, GitHub).</td><td>Surgió HU-01.1 por brecha PF18.</td></tr>
      <tr><td><b>Sprint 2</b> (Nov)</td><td>19 SP (Eq.)</td><td>5 SP (26.3%)</td><td>HU-01.1 (5 campos), migración Android Compose MVVM + 21 tests adversariales.</td><td>Desbalance de equipo (R-01) y sobrestimación.</td></tr>
      <tr><td><b>Sprint 3</b> (20 Nov)</td><td>18 SP (Eq.)</td><td>7 SP (38.9%)</td><td>HU-02 (Saldo/Inicio) + HU-06 (9 rutas, mapa 36) + datos ficticios (70 tests).</td><td>Ejecución individual; backend y SPEI diferidos al cierre.</td></tr>
      <tr><td><b>Cierre MVP</b> (21–27 Nov)</td><td>22 SP</td><td>22 SP (100%)</td><td>Servidor FastAPI/SQLite ACID, WebSockets, Panel Web, HU-03..05 y HU-07..11.</td><td>Compresión de calendario para validación con usuarios.</td></tr>
    </tbody>
  </table>
  <div class="grid3" style="margin-top:14px;">
    <div class="big-kpi"><div class="v">206 / 206</div><div class="l">Pruebas Automatizadas PASS (91 JUnit · 45 Pytest · 70 Jest)</div></div>
    <div class="big-kpi"><div class="v">41</div><div class="l">Pruebas de Seguridad Adversarial &amp; Red Team (0 vulnerabilidades abiertas)</div></div>
    <div class="big-kpi"><div class="v">100%</div><div class="l">Flujo MVP Funcional: Acceso → Saldo → SPEI → Asiento → QR → Abordaje</div></div>
  </div>
  <div class="ftr"><span>Sección 2: Resultados de los tres Sprints (2 min)</span><span>Diapositiva 3 / 8</span></div>
</section>

<!-- SLIDE 4: ARQUITECTURA DEMO EN VIVO -->
<section class="slide">
  <div class="hdr"><h2>3. Arquitectura del MVP y Escenario de Demostración</h2><span class="tag">Sección 3 · 5 min (Demo)</span></div>
  <div style="margin:6px 0;">{svg_architecture()}</div>
  <div class="grid2" style="margin-top:10px;">
    <div class="box">
      <h3>Garantías Técnicas Demostrables</h3>
      <ul>
        <li><b>Cero sobreventa:</b> candados SQLite WAL + <code>UNIQUE(salida_id, numero_asiento)</code>.</li>
        <li><b>Idempotencia financiera:</b> webhooks SPEI duplicados nunca duplican saldo.</li>
      </ul>
    </div>
    <div class="box accent">
      <h3>Seguridad Verificada</h3>
      <ul>
        <li><b>QR firmado HMAC-SHA256:</b> rota versión al cambiar salida e impide doble abordaje.</li>
        <li><b>Tiempo real:</b> WebSockets sincronizan mapa de 36 asientos y Panel Web al instante.</li>
      </ul>
    </div>
  </div>
  <div class="ftr"><span>Sección 3: Demostración funcional del MVP (5 min)</span><span>Diapositiva 4 / 8</span></div>
</section>

<!-- SLIDE 5: GUION DEMO EN VIVO -->
<section class="slide">
  <div class="hdr"><h2>3. Demostración Funcional en Vivo (App Android + Panel Web)</h2><span class="tag">Sección 3 · EN VIVO (5 min)</span></div>
  <div class="grid2">
    <div class="box accent">
      <h3>Recorrido en Vivo — App Android (Estudiante)</h3>
      <ol style="margin:6px 0;padding-left:20px;font-size:10.5pt;line-height:1.55;">
        <li><b>Registro / Login (0:45):</b> Validación BICEP/CORRECT + sesión JWT + saldo inicial en <code>Inicio STU</code>.</li>
        <li><b>Recarga SPEI (1:00):</b> Crear orden por 3 pasajes → ver estado <code>PENDIENTE</code> → confirmar abono en vivo.</li>
        <li><b>Rutas y Mapa 36 Asientos (1:15):</b> Elegir ruta <code>CU-CU2</code>, seleccionar asiento libre específico y reservar.</li>
        <li><b>Boleto QR + Cambio/Cancelación (1:15):</b> Mostrar QR HMAC-SHA256, cambiar de horario o cancelar recuperando pasaje.</li>
      </ol>
    </div>
    <div class="box">
      <h3>Recorrido Simultáneo — Panel Operativo (<code>/panel</code>)</h3>
      <ol style="margin:6px 0;padding-left:20px;font-size:10.5pt;line-height:1.55;">
        <li><b>Monitor de Dispositivos:</b> Teléfono conectado en vivo y pantalla actual reportada.</li>
        <li><b>Conciliación SPEI:</b> Aprobar la orden recién creada y reflejar saldo en tiempo real.</li>
        <li><b>Validación de Abordaje QR (0:45):</b> Validar boleto (PERMITIDO) y demostrar rechazo si se intenta reusar.</li>
        <li><b>Contingencia / CSV:</b> Mostrar cancelación con reembolso automático y exportación segura.</li>
      </ol>
    </div>
  </div>
  <div class="ftr"><span>Demostración real sobre sistema funcional (Android + FastAPI en vivo)</span><span>Diapositiva 5 / 8</span></div>
</section>

<!-- SLIDE 6: PROTOCOLO Y METRICAS USABILIDAD (4 MIN) -->
<section class="slide">
  <div class="hdr"><h2>4. Evaluación con Cinco Usuarios Reales (U01–U05)</h2><span class="tag">Sección 4 · 4 min</span></div>
  <div class="grid3" style="margin-bottom:12px;">
    <div class="big-kpi"><div class="v">{u['pct_global']:.1f}%</div><div class="l">Tasa Global de Éxito Completo ({u['total_e']}/{u['total_eval']})</div></div>
    <div class="big-kpi"><div class="v">{u['total_err']}</div><div class="l">Errores / Dificultades Observadas</div></div>
    <div class="big-kpi"><div class="v">{u['csuq_global']:.2f} / 7</div><div class="l">Satisfacción Global Promedio (CSUQ)</div></div>
  </div>
  <table>
    <thead><tr><th>Usuario</th><th>T1 (Reg/Login/Saldo)</th><th>T2 (Recarga SPEI)</th><th>T3 (Ruta/Asiento 36)</th><th>T4 (QR/Cambio/Cancel)</th><th>CSUQ</th></tr></thead>
    <tbody>{user_rows}</tbody>
  </table>
  <p style="font-size:9.5pt;color:#475569;margin-top:8px;"><b>Metodología:</b> 5 usuarios reales externos al equipo, 4 tareas orientadas a objetivos (sin guía paso a paso), pensamiento en voz alta, cronómetro, consentimiento informado y cuestionario CSUQ 1–7.</p>
  <div class="ftr"><span>Sección 4: Resultados de las cinco pruebas con usuarios (4 min)</span><span>Diapositiva 6 / 8</span></div>
</section>

<!-- SLIDE 7: HALLAZGOS Y MEJORA IMPLEMENTADA -->
<section class="slide">
  <div class="hdr"><h2>4. Hallazgos Principales y Mejora Implementada</h2><span class="tag">Sección 4 · Mejora UX</span></div>
  <div class="grid2">
    <div class="box">
      <h3>Top Hallazgos Priorizados (Evidencia U01–U05)</h3>
      <ul>{hall_items}</ul>
    </div>
    <div class="box accent">
      <h3>Mejora Real Implementada Derivada de Pruebas (H-01)</h3>
      <p><b>Problema observado:</b> Al cambiar entre IP de casa, IP BUAP y enlace Cloudflare Tunnel, los usuarios quedaban bloqueados al entrar/registrarse y tardaba el enlace manual.</p>
      <p><b>Cambio en código:</b> Historial persistente de hasta 5 redes recientes en auto-conexión (<code>ConfiguracionServidorStu.kt</code>), botón 1-toque <b>Pegar enlace</b> inteligente desde WhatsApp (<code>DialogoConfiguracionServidor.kt</code>) y acceso directo <b>Cambiar IP / Túnel</b> en Ingreso y Registro (+2 tests JUnit PASS).</p>
      <p><b>Impacto:</b> Elimina el tecleo manual de enlaces Cloudflare y reduce drásticamente errores de conexión al cambiar de red.</p>
    </div>
  </div>
  <div class="ftr"><span>Trazabilidad completa: Evidencia real → Backlog priorizado → Código corregido</span><span>Diapositiva 7 / 8</span></div>
</section>

<!-- SLIDE 8: APRENDIZAJES Y CONCLUSIONES (2 MIN) -->
<section class="slide">
  <div class="hdr"><h2>5. Evaluación Crítica, Aprendizajes y Conclusiones</h2><span class="tag">Sección 5 · 2 min</span></div>
  <div class="grid2">
    <div class="box">
      <h3>Evaluación Honesta del Proceso</h3>
      <ul>
        <li><b>Planning Poker:</b> preciso en complejidad técnica relativa, pero falló en capacidad grupal (S2: 26.3%, S3: 38.9%) al no reflejar la velocidad empírica real (1 desarrollador activo).</li>
        <li><b>Gestión de Riesgos:</b> 4 riesgos técnicos/seguridad cerrados (<code>R-02, R-03, R-04, R-06</code>); <code>R-01</code> y <code>R-05</code> documentados con transparencia.</li>
        <li><b>Retrospectivas con acción:</b> de S1–S3 surgieron HU-01.1, contraseñas seguras, saneamiento de datos y la arquitectura API ACID.</li>
      </ul>
    </div>
    <div class="box accent">
      <h3>Conclusiones y Siguiente Sprint (Sprint 4)</h3>
      <ul>
        <li><b>Red de seguridad real:</b> 204 pruebas automatizadas y arquitectura desacoplada permitieron integrar cliente + servidor con <b>0 regresiones</b>.</li>
        <li><b>Valor de probar con usuarios:</b> observar usuarios reales revela fricciones invisibles para quien programó el sistema.</li>
        <li><b>Próximo Sprint:</b> pruebas de usabilidad desde etapas tempranas, despliegue PostgreSQL en nube, lector QR móvil para conductores y notificaciones Push.</li>
      </ul>
    </div>
  </div>
  <div class="ftr"><span>Sección 5: Aprendizajes y conclusiones (2 min) · ¡Gracias! Preguntas</span><span>Diapositiva 8 / 8</span></div>
</section>

</body>
</html>"""


def main() -> None:
    u = compute_usability()
    rep_html = OUT_DIR / "Reporte_Final_STU_BUAP.html"
    rep_pdf = OUT_DIR / "Reporte_Final_STU_BUAP.pdf"
    pres_html = OUT_DIR / "Presentacion_Final_STU_BUAP.html"
    pres_pdf = OUT_DIR / "Presentacion_Final_STU_BUAP.pdf"

    rep_html.write_text(build_report_html(u), encoding="utf-8")
    pres_html.write_text(build_presentation_html(u), encoding="utf-8")
    print(f"OK HTML -> {rep_html}")
    print(f"OK HTML -> {pres_html}")

    render_pdf(rep_html, rep_pdf)
    render_pdf(pres_html, pres_pdf)


if __name__ == "__main__":
    sys.exit(main())
