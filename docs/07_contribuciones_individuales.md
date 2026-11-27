# Registro de Contribuciones Individuales y Evidencias Verificables — Equipo 1 (STU-BUAP)

En apego a la transparencia del proceso de ingeniería de software y a lo solicitado en la sección 7 de la rúbrica (*"Cada integrante deberá registrar sus contribuciones individuales y proporcionar evidencias de su participación"*), se presenta el desglose verificable con base en el historial de Git (`https://github.com/Ferna17/stu-buap`) y los entregables de los Sprints 1, 2, 3 y cierre del MVP.

---

## 1. Resumen de Participación por Integrante

| Integrante | Rol / Participación Real Verificada | Commits en GitHub | Evidencias Verificables |
| :--- | :--- | :---: | :--- |
| **Fernando Jesús Hernández Gorgua** *(Matrícula `202068344`, usuario Git `Ferna17`)* | **Desarrollo integral Full-Stack (Android MVVM + Backend FastAPI/SQLite/WebSockets + Panel Web), Arquitectura, QA Automatizado (204 pruebas), Seguridad Red Team, Gestión de Riesgos, Retrospectivas, Documentación y Validación con Usuarios.** | **29+ commits** *(100% de commits en ramas `main`, `tests`, `aplicacion`, `integracion` y `servidor`)* | Código fuente completo en `android-app/` y `Servidor-STU-BUAP/`, 89 tests JUnit 4 + 45 tests Pytest + 70 tests Jest, `Sprint2.docx`, `Reporte_Individual_Sprint3.docx`, `docs/*`, protocolo y reporte final. |
| **Javier** *(Equipo 1)* | Participación inicial en análisis AS-IS y bosquejos preliminares del Sprint 1. Sin commits, pruebas ni entregables técnicos registrados en Sprints 2, 3 ni cierre del MVP. | 0 | Actas/registro de control de cambios del Sprint 1 (15–18 Oct 2026). |
| **Diego** *(Equipo 1)* | Participación inicial en análisis AS-IS y bosquejos preliminares del Sprint 1. Sin commits, pruebas ni entregables técnicos registrados en Sprints 2, 3 ni cierre del MVP. | 0 | Actas/registro de control de cambios del Sprint 1 (15–18 Oct 2026). |
| **Javier S.** *(Equipo 1)* | Participación inicial en análisis AS-IS y bosquejos preliminares del Sprint 1. Sin commits, pruebas ni entregables técnicos registrados en Sprints 2, 3 ni cierre del MVP. | 0 | Actas/registro de control de cambios del Sprint 1 (15–18 Oct 2026). |

> **Nota:** Si algún otro integrante del equipo realiza aportaciones documentales, aplicación de pruebas de usabilidad o exposición antes del cierre definitivo, su evidencia específica deberá agregarse explícitamente en esta tabla con respaldo comprobable.

---

## 2. Evidencia Verificable de Commits (Extracto de `git log --all --oneline`)

```text
ec1e1ba (servidor)   fix(panel): evita cache obsoleta de estaticos y blinda envio de horarios
3256534 (aplicacion) feat(aplicacion): actualiza app Android con conexion al servidor, seleccion de asiento, sesion JWT y limpieza de pantallas
fe603fa              feat(servidor): actualiza panel AM/PM, seleccion de asiento, tiempo real, BD absoluta, seguridad y pruebas
719d84c (integracion) chore(integracion): guarda cambios completos de app y servidor antes de separar worktrees
81f3162              security(integracion): corrige race condition de saldo, bloquea login suspendido, sanitiza CSV y agrega 20 pruebas adversariales agresivas
7cb01f1              feat(android): conecta automaticamente la app al servidor LAN/Emulador/USB al iniciar
fadedf7              feat(integracion): unifica aplicacion Android y servidor FastAPI con API REST, WebSocket en vivo, recargas SPEI y boletos QR
6491f47              Rediseña panel modular de 6 vistas, monitor de dispositivos, ciclo de vida de rutas y reembolsos por contingencia
606803d              security(servidor): endurece control de acceso admin/WS, secretos en .env, CSP/XSS, rate limit 429 y 10 pruebas adversariales
5136407              feat(servidor): implementa API FastAPI, BD ACID, eventos HU-01..HU-11 y Dashboard en tiempo real
3ac1023              feat(rutas): implementa HU-06 con menu desplegable, mapa de 36 asientos, usuarios ficticios y pruebas PRU1-PRU8 (70 pruebas JUnit 4)
fed7065              feat(saldo): implementa HU-02 PantallaInicioStu, EvaluadorSaldo, InicioViewModel y pruebas PS1-PS6
52bbb92              test(android): agrega 21 pruebas adversariales Kotlin (56 pruebas totales en aplicacion)
15459d3              feat(auth): registro con nombre(s) y apellidos, pantallas separadas Flujo B, soporte Android 12-16 y pruebas PR1-PR16
5d29821 (main)       feat(auth): implementar validacion de Login HU-01 y pruebas unitarias con Jest
```

**Resumen `git shortlog -sn --all`:** `29 Ferna17`.
