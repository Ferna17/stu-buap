"""Procesa los resultados reales de las 5 pruebas de usabilidad (U01-U05).

Genera automaticamente:
- docs/usabilidad/03_informe_resultados_y_mejoras.md (tablas, metricas y backlog)
- Graficas PNG (si matplotlib esta instalado) para el Reporte PDF y la presentacion.
"""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "datos_usabilidad_U01_U05.json"
OUT_MD = BASE_DIR / "03_informe_resultados_y_mejoras.md"
TAREAS = ["T1", "T2", "T3", "T4"]
NOMBRES_TAREA = {
    "T1": "T1: Registro, Ingreso y Saldo",
    "T2": "T2: Recarga SPEI y Estado de Pago",
    "T3": "T3: Rutas, Horario y Asiento (Mapa 36)",
    "T4": "T4: Boleto QR y Cambio/Cancelación",
}
CSUQ_KEYS = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]


def generar_graficas(resumen_tareas: dict, csuq_por_usuario: dict) -> list[str]:
    rutas: list[str] = []
    try:
        import matplotlib.pyplot as plt
    except Exception:
        return rutas

    plt.style.use("ggplot")
    # Grafica 1: Tiempo promedio y % de exito por tarea
    fig, ax1 = plt.subplots(figsize=(8, 4.2))
    labels = TAREAS
    tiempos = [resumen_tareas[t]["tiempo_prom"] for t in labels]
    exitos = [resumen_tareas[t]["pct_exito"] for t in labels]

    bars = ax1.bar(labels, tiempos, color="#003B5C", width=0.45, label="Tiempo promedio (s)")
    ax1.set_ylabel("Tiempo promedio (segundos)", color="#003B5C", fontweight="bold")
    ax1.set_title("Usabilidad STU-BUAP (U01-U05): Tiempo Promedio vs. Tasa de Éxito")
    for b, v in zip(bars, tiempos):
        ax1.text(b.get_x() + b.get_width() / 2, v + 1, f"{v:.1f}s", ha="center", va="bottom", fontsize=9)

    ax2 = ax1.twinx()
    ax2.plot(labels, exitos, color="#00A9E0", marker="o", linewidth=2.5, label="% Éxito completo")
    ax2.set_ylabel("Tasa de éxito completo (%)", color="#0077A3", fontweight="bold")
    ax2.set_ylim(0, 115)
    for idx, v in enumerate(exitos):
        ax2.text(idx, v + 3, f"{v:.0f}%", ha="center", color="#0077A3", fontweight="bold", fontsize=9)

    fig.tight_layout()
    img1 = BASE_DIR / "grafica_tiempos_exito.png"
    fig.savefig(img1, dpi=160)
    plt.close(fig)
    rutas.append(img1.name)

    # Grafica 2: Satisfaccion CSUQ por participante
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    uids = list(csuq_por_usuario.keys())
    vals = list(csuq_por_usuario.values())
    bars = ax.bar(uids, vals, color="#0077A3", width=0.5)
    ax.axhline(y=mean(vals) if vals else 0, color="#D97706", linestyle="--", label=f"Promedio: {mean(vals):.2f}/7")
    ax.set_ylim(0, 7.5)
    ax.set_ylabel("Puntaje CSUQ (1-7)")
    ax.set_title("Nivel de Satisfacción Reportado por Participante (CSUQ)")
    ax.legend()
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.15, f"{v:.2f}", ha="center", fontweight="bold")
    fig.tight_layout()
    img2 = BASE_DIR / "grafica_satisfaccion_csuq.png"
    fig.savefig(img2, dpi=160)
    plt.close(fig)
    rutas.append(img2.name)

    return rutas


def main() -> None:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    participantes = data["participantes"]
    hallazgos = data.get("hallazgos", [])

    pendiente = any(
        p["tareas"][t]["resultado"] == "PENDIENTE"
        for p in participantes
        for t in TAREAS
    )

    lines: list[str] = [
        "# Informe de Evaluación con Usuarios (U01–U05) y Backlog de Mejoras",
        "",
        f"**Fecha de aplicación:** {data.get('fecha_pruebas', '')}  ",
        f"**Versión evaluada:** {data.get('version_mvp', '')}  ",
        f"**Total de participantes externos:** {len(participantes)} (`U01`–`U05`)",
        "",
    ]

    if pendiente:
        lines.extend([
            "> **AVISO:** Aún existen tareas marcadas como `PENDIENTE` en `datos_usabilidad_U01_U05.json`. "
            "Completa las 5 sesiones con usuarios reales y vuelve a ejecutar `python docs/usabilidad/procesar_resultados_usabilidad.py` "
            "para generar las métricas definitivas y gráficas reales.",
            "",
        ])

    # Tabla comparativa por participante
    lines.extend([
        "## 1. Registro Comparativo de los Cinco Participantes (U01–U05)",
        "",
        "| ID | Perfil | T1 (Seg / Res / Err) | T2 (Seg / Res / Err) | T3 (Seg / Res / Err) | T4 (Seg / Res / Err) | CSUQ Prom (1–7) | Evidencia |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
    ])

    csuq_por_usuario: dict[str, float] = {}
    for p in participantes:
        csuq_vals = [p["csuq"][k] for k in CSUQ_KEYS]
        csuq_prom = mean(csuq_vals) if any(csuq_vals) else 0.0
        csuq_por_usuario[p["id"]] = csuq_prom
        celdas = []
        for t in TAREAS:
            info = p["tareas"][t]
            celdas.append(f"{info['tiempo_seg']}s / **{info['resultado']}** / {info['errores']}")
        lines.append(
            f"| **{p['id']}** | {p['perfil']} | {celdas[0]} | {celdas[1]} | {celdas[2]} | {celdas[3]} | "
            f"{csuq_prom:.2f} | `{p.get('evidencia', '')}` |"
        )

    # Resumen por tarea
    resumen_tareas: dict[str, dict] = {}
    total_eval = 0
    total_exito = 0
    total_parcial = 0
    total_fracaso = 0
    total_errores = 0

    lines.extend([
        "",
        "## 2. Métricas Consolidadas por Tarea y Globales",
        "",
        "| Tarea | Éxito Completo (E) | Éxito Parcial (EP) | Fracaso (F) | % Éxito Completo | Tiempo Promedio (s) | Errores Totales |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])

    for t in TAREAS:
        resultados = [p["tareas"][t]["resultado"] for p in participantes]
        tiempos = [p["tareas"][t]["tiempo_seg"] for p in participantes]
        errores = [p["tareas"][t]["errores"] for p in participantes]
        c_e = resultados.count("E")
        c_ep = resultados.count("EP")
        c_f = resultados.count("F")
        n = len(participantes)
        pct_e = (c_e / n * 100.0) if n else 0.0
        t_prom = mean(tiempos) if tiempos else 0.0
        err_sum = sum(errores)

        resumen_tareas[t] = {
            "pct_exito": pct_e,
            "tiempo_prom": t_prom,
            "errores": err_sum,
        }
        total_eval += n
        total_exito += c_e
        total_parcial += c_ep
        total_fracaso += c_f
        total_errores += err_sum

        lines.append(
            f"| {NOMBRES_TAREA[t]} | {c_e}/{n} | {c_ep}/{n} | {c_f}/{n} | **{pct_e:.1f}%** | {t_prom:.1f} s | {err_sum} |"
        )

    pct_global = (total_exito / total_eval * 100.0) if total_eval else 0.0
    csuq_global = mean(csuq_por_usuario.values()) if csuq_por_usuario else 0.0
    lines.extend([
        "",
        f"- **Porcentaje global de tareas completadas exitosamente:** **{pct_global:.1f}%** ({total_exito}/{total_eval} completas, {total_parcial} parciales, {total_fracaso} fracasos).",
        f"- **Total de errores / dificultades observadas:** **{total_errores}** (promedio de {total_errores / len(participantes):.2f} por participante).",
        f"- **Nivel de satisfacción global reportado (CSUQ 1–7):** **{csuq_global:.2f} / 7.00**.",
        "",
    ])

    if not pendiente:
        graficas = generar_graficas(resumen_tareas, csuq_por_usuario)
        if graficas:
            lines.append("### Gráficas Generadas")
            for g in graficas:
                lines.append(f"![{g}]({g})")
            lines.append("")

    # Detalle cualitativo
    lines.extend([
        "## 3. Observaciones y Comentarios Relevantes por Participante",
        "",
    ])
    for p in participantes:
        lines.append(f"### Participante {p['id']} ({p['perfil']})")
        for t in TAREAS:
            dif = p["tareas"][t]["dificultades"] or "Sin dificultades registradas."
            lines.append(f"- **{t} ({p['tareas'][t]['resultado']}, {p['tareas'][t]['tiempo_seg']}s):** {dif}")
        lines.append(f"- **Comentario relevante:** {p['comentarios'] or 'Pendiente de registro.'}")
        lines.append(f"- **Mejora sugerida:** {p['mejora_sugerida'] or 'Pendiente de registro.'}")
        lines.append("")

    # Hallazgos y Backlog de Mejoras
    lines.extend([
        "## 4. Hallazgos Relevantes y Backlog de Mejoras Priorizadas",
        "",
        "| ID | Problema de Usabilidad Identificado | Evidencia | Severidad | Impacto en la Experiencia | Prioridad | Solución Propuesta | Estado |",
        "| :---: | :--- | :--- | :---: | :--- | :---: | :--- | :---: |",
    ])
    for h in hallazgos:
        lines.append(
            f"| **{h['id']}** | {h['problema']} | {h['evidencia']} | **{h['severidad']}** | "
            f"{h['impacto']} | {h['prioridad']} | {h['solucion']} | **{h['estado']}** |"
        )

    lines.extend([
        "",
        "## 5. Mejora Implementada Derivada de las Pruebas con Usuarios",
        "",
        "- **Hallazgo atendido:** *(Actualizar con el ID del hallazgo real atendido tras ejecutar U01–U05)*",
        "- **Cambio implementado en código:** *(Archivo(s), commit verificable y pruebas en verde)*",
        "- **Evidencia Antes vs. Después:** *(Capturas comparativas tras aplicar la corrección)*",
        "",
    ])

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Generado: {OUT_MD}")


if __name__ == "__main__":
    main()
