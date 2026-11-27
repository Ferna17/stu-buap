# Cierre y Evaluación de los Tres Sprints y Retrospectivas — STU-BUAP

## 1. Comparativa: Planeación Original vs. Resultados Obtenidos

| Iteración | Objetivo Planeado | SP Comprometidos | SP Completados (DoD) | Incremento Real Entregado | Principales Desviaciones |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **Sprint 1** *(Oct 2026)* | Definir problema AS-IS, prototipo Login, backlog y módulo `HU-01`. | 5 SP *(Ind.)* | **5 SP (100%)** | `HU-01` (Login BUAP con validadores JS, 19 pruebas Jest PF1–PF19, manuales iniciales y repo GitHub). | Sin desviaciones en alcance individual; se detectó la brecha `PF18` que originó `HU-01.1`. |
| **Sprint 2** *(Nov 2026)* | Incorporar registro (`HU-01.1`), migrar a Android MVVM y avanzar saldo/recarga/rutas. | 19 SP *(Equipo)* | **5 SP (26.3%)** | `HU-01.1` (Registro 5 campos, contraseña 8–20 chars, app Android Jetpack Compose MVVM + 21 tests adversariales = 56 pruebas). | Ausencia de entregas técnicas del resto del equipo (`R-01`) y sobrecarga por migración a Android nativo. `HU-02`, `HU-03/04` y `HU-06` diferidas al Sprint 3. |
| **Sprint 3** *(Corte 20 Nov 2026)* | Operar saldo (`HU-02`), rutas/mapa 36 (`HU-06`), recargas SPEI, QR y servidor local. | 18 SP *(Equipo)* | **7 SP (38.9%)** | `HU-02` (2 SP: `PantallaInicioStu` + `EvaluadorSaldo`) y `HU-06` (5 SP: 9 rutas, horarios y mapa 2+2 de 36 asientos) + saneamiento de datos (70 pruebas JUnit 4). | Nuevamente solo hubo ejecución técnica individual (`R-01`); al corte del 20/11 quedaron pendientes SPEI (`HU-03`–`05`), QR/Cambios (`HU-07`/`09`) y servidor backend. |
| **Consolidación Final MVP** *(21–27 Nov 2026)* | Cerrar brecha cliente–servidor y completar flujo E2E antes de validación con usuarios. | 22 SP *(Brecha MVP)* | **22 SP (100%)** | `Servidor-STU-BUAP` (FastAPI + SQLite WAL ACID + WebSockets + Panel Web 6 vistas + 45 tests Pytest) + integración Android de `HU-03`–`05`, `HU-07`–`11` (89 tests JUnit 4 + 70 Jest = **204 pruebas**). | Ejecución intensiva concentrada en la última semana, reduciendo holgura de calendario para la validación con 5 usuarios (`R-08`). |
| **TOTAL ACUMULADO** | **MVP Funcional STU-BUAP** | **42 SP (S1–S3)** *(39 SP catálogo final)* | **17 SP al corte S3 / 39 SP al cierre MVP** | **MVP completo de extremo a extremo** (Login/Registro → Saldo → Recarga SPEI → Rutas/Mapa 36 → Boleto QR → Abordaje → Cambio/Cancelación + Panel Web). | Cumplimiento técnico final logrado a costa de esfuerzo individual intensivo y desfase respecto a los cortes parciales de S2 y S3. |

---

## 2. Evaluación Crítica del Proceso (Respuestas a las 6 Preguntas Obligatorias)

### 2.1 ¿Qué funcionalidades se lograron completar?
Se completó el flujo operativo íntegro del MVP del STU-BUAP tanto en el cliente móvil Android como en el servidor y panel web:
- Autenticación institucional (`HU-01`) y auto-registro con 5 campos (`HU-01.1`) bajo reglas BICEP/CORRECT y `bcrypt`/JWT.
- Pantalla principal y consulta de saldo con libro mayor idempotente (`HU-02`).
- Recargas digitales SPEI con referencia única y seguimiento de estado `PENDIENTE`/`CONFIRMADO`/`RECHAZADO` (`HU-03` a `HU-05`).
- Catálogo de 9 rutas oficiales BUAP, horarios, mapa interactivo 2+2 de 36 asientos con elección de lugar y protección ACID contra sobreventa (`HU-06`).
- Emisión de boletos digitales QR firmados con HMAC-SHA256 (`HU-07`), sincronización en tiempo real por WebSocket (`HU-08`), cambio de horario con rotación de QR (`HU-09`), cancelación con reembolso automático de pasaje (`HU-10`) y Panel Operativo Web de 6 vistas con validación de abordaje, contingencias y exportación CSV (`HU-11`).

### 2.2 ¿Qué historias quedaron pendientes y por qué?
Dentro del alcance funcional del MVP no quedaron historias centrales sin implementar; sin embargo, quedaron **fuera del MVP por restricciones externas y de tiempo**:
1. **Integración real con pasarela bancaria SPEI / CoDi:** requiere convenios bancarios productivos; se simuló fielmente con webhook bancario idempotente y conciliación administrativa.
2. **Despliegue permanente en servidor nube con PostgreSQL y SMTP/FCM:** el MVP opera con SQLite WAL + Cloudflare Tunnel para pruebas y demostración.
3. **App móvil dedicada para el conductor con escáner de cámara:** la validación QR opera desde el Panel Operativo Web (`/panel`), cubriendo la lógica criptográfica y antifraude completa.

### 2.3 ¿Qué tan acertadas fueron las estimaciones de Planning Poker?
A nivel de **complejidad técnica relativa por historia**, Planning Poker fue razonablemente acertado (`HU-01 = 5 SP`, `HU-01.1 = 5 SP`, `HU-02 = 2 SP`, `HU-06 = 5 SP` reflejaron bien el esfuerzo relativo de desarrollo y pruebas). Sin embargo, la **planeación de capacidad por Sprint falló en S2 (26.3%) y S3 (38.9%)** porque se proyectaron compromisos de 18–19 SP asumiendo un equipo de 4 desarrolladores activos cuando en la práctica la velocidad real fue la de **un solo desarrollador** (5–7 SP por sprint). Lección clave: los Story Points solo son útiles si se calibran contra la **velocidad empírica real** del equipo.

### 2.4 ¿Qué riesgos afectaron al proyecto y cómo se gestionaron?
- **`R-01` (Participación desigual del equipo):** impactó directamente los Sprints 2 y 3. Se gestionó priorizando incrementos verticales autónomos, manteniendo arquitectura desacoplada y reportando con total transparencia las contribuciones verificables.
- **`R-02` (Falta de servidor backend en S3):** se mitigó desde S2/S3 diseñando interfaces de repositorio (`RepositorioUsuario`, `RepositorioSalidas`), lo que permitió construir `Servidor-STU-BUAP` e integrarlo al cierre sin reescribir las pantallas Compose.
- **`R-03` y `R-06` (Seguridad de contraseñas, privacidad y exposición en red):** se cerraron migrando a contraseñas de 8–20 caracteres + `bcrypt`, saneando a datos ficticios y agregando 41 pruebas adversariales (21 Android + 20 Backend Red Team) antes de exponer el túnel.
- **`R-05` y `R-08` (Sobrestimación y holgura de calendario):** obligaron a compactar la validación con usuarios al tramo final del cierre.

### 2.5 ¿Qué cambios surgieron de las retrospectivas?
1. **De Sprint 1 → Sprint 2:** Nació la historia emergente `HU-01.1` (al detectar que `PF18` dejaba sin salida a alumnos no registrados) y se inició la migración hacia Android nativo MVVM.
2. **De Sprint 2 → Sprint 3:** Se eliminó la contraseña vulnerable `DDMMAA`, se instituyó la batería adversarial obligatoria y se saneó todo el repositorio a datos ficticios.
3. **De Sprint 3 → Cierre MVP:** Se ejecutó la acción de mejora `AM-04` (definir y probar contratos API REST + SQLite ACID antes de conectar pantallas dependientes de red como SPEI y QR), se eliminaron etiquetas técnicas (`HU-XX`) de la UI y se agregaron scripts de arranque en un clic (`iniciar_demo.bat`, `compartir_internet.bat`).

### 2.6 ¿Qué mejorarían si tuvieran un Sprint adicional (Sprint 4)?
1. **Validación iterativa temprana con usuarios:** Aplicar pruebas de usabilidad desde el Sprint 2 (no solo al cierre) y ejecutar una segunda ronda tras corregir los hallazgos de `U01`–`U05`.
2. **Infraestructura productiva y operación en campo:** Migrar SQLite a PostgreSQL en la nube, agregar modo lector de cámara QR para operadores en Android y notificaciones Push (FCM) ante contingencias.
3. **Gobernanza de equipo:** Establecer cortes obligatorios con evidencia de commits al día 4 de cada Sprint y limitar el compromiso inicial a la velocidad real comprobada.

---

## 3. Resumen Consolidado de Retrospectivas (Sprints 1, 2 y 3 / Cierre)

### Sprint 1 — Arranque y Base de Calidad
- **Lo positivo:** Especificación clara de `HU-01` con técnicas Right-BICEP/CORRECT y 19 pruebas Jest rápidas (`0.439 s`).
- **A mejorar:** El flujo quedaba incompleto sin registro de nuevos alumnos y la contraseña `DDMMAA` era insegura.
- **Acción tomada:** Crear `HU-01.1` y planear migración a Android nativo.

### Sprint 2 — Migración Android MVVM y Seguridad
- **Lo positivo:** Adopción sólida de Kotlin + Jetpack Compose + MVVM + 21 pruebas adversariales (56 pruebas totales).
- **A mejorar:** Desbalance severo de entregas en el equipo y sobrestimación de 19 SP.
- **Acción tomada:** Priorizar flujo vertical autónomo y fortalecer criterios de DoD.

### Sprint 3 y Cierre del MVP — Integración Total y Validación Real
- **Qué funcionó bien:** El desacoplamiento por interfaces y las 204 pruebas automatizadas actuaron como red de seguridad para integrar el servidor FastAPI, WebSockets, pagos SPEI, mapa de 36 asientos y boletos QR sin romper ningún módulo previo (`0 regresiones`).
- **Qué no funcionó:** Ausencia persistente de entregas técnicas de parte del resto del equipo, falta de dailies y compresión del calendario final para pruebas con usuarios.
- **Plan de acciones de mejora verificadas (`AM-01` a `AM-04`):**
  - `AM-01` (Velocidad empírica): Documentada y aplicada al cierre priorizado.
  - `AM-02` (Checklist de calidad previo a entrega): Aplicada en verificación de 204 tests, saneamiento de datos y documentación consolidada.
  - `AM-03` (Evidencia individual verificable): Respaldada mediante `git shortlog` y registro de contribuciones.
  - `AM-04` (API REST + SQLite ACID antes de pantallas de red): **Cumplida al 100%** con `Servidor-STU-BUAP` y 45 pruebas Pytest.
