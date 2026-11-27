# Product Backlog, Sprint Backlogs, Historias de Usuario y Alcance Real del MVP — STU-BUAP

**Proyecto:** Sistema de Transporte Universitario BUAP (STU-BUAP)  
**Equipo:** Equipo 1 — Ingeniería de Software II (Docente: Juan Manuel González)  
**Estado del MVP:** Funcional de extremo a extremo (App Android + Servidor FastAPI/SQLite ACID + Panel Operativo Web).

---

## 1. Product Backlog Consolidado y Trazabilidad al MVP Real

| ID | Historia de Usuario (Formato Connextra) | SP | Sprint Asignado | Estado Final | Evidencia en Código / Pantallas / API |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **HU-01** | Como estudiante BUAP, quiero iniciar sesión con mi correo institucional (`@alumno.buap.mx` o `@correo.buap.mx`), matrícula de 9 dígitos y contraseña segura (8–20 caracteres sin espacios) para acceder a mis servicios STU. | 5 | Sprint 1 | **Completada (DoD)** | `PantallaIngreso.kt`, `ValidadorLogin.kt`, `POST /api/v1/autenticacion/ingresar`, 19 tests PF1–PF19 + 21 adversariales. |
| **HU-01.1** | Como estudiante sin registro previo, quiero registrarme capturando Nombre(s), Apellidos, correo institucional, matrícula y contraseña segura para obtener una cuenta activa con saldo inicial `0`. | 5 | Sprint 2 | **Completada (DoD)** | `PantallaRegistro.kt`, `ValidadorRegistro.kt`, `POST /api/v1/autenticacion/registrar`, 16 tests PR1–PR16. |
| **HU-02** | Como estudiante autenticado, quiero consultar mi nombre completo y saldo actual de pasajes en la pantalla principal con accesos directos a los servicios del STU y aviso cuando mi saldo sea `0`. | 2 | Sprint 3 | **Completada (DoD)** | `PantallaInicioStu.kt`, `EvaluadorSaldo.kt`, `GET /api/v1/usuarios/perfil`, 6 tests PS1–PS6. |
| **HU-03** | Como estudiante, quiero seleccionar la cantidad de pasajes a recargar (respetando los límites de política operativa) y elegir método digital SPEI sin necesidad de subir capturas de pantalla. | 3 | Sprint 3 → Cierre MVP | **Completada (DoD)** | `PantallaRecargaPasajes.kt`, `PagosViewModel.kt`, `GET /api/v1/pagos/metodos`, `POST /api/v1/pagos/ordenes`. |
| **HU-04** | Como estudiante, quiero recibir una referencia bancaria única y CLABE destino para mi orden de recarga SPEI con protección contra cobros duplicados (idempotencia). | 3 | Sprint 3 → Cierre MVP | **Completada (DoD)** | `PantallaRecargaPasajes.kt`, `servicio_pagos.py`, `POST /api/v1/pagos/webhook-bancario` (tests idempotencia). |
| **HU-05** | Como estudiante, quiero consultar el estado de mis pagos (`PENDIENTE`, `CONFIRMADO`, `RECHAZADO`) y ver reflejado automáticamente el abono en mi saldo al confirmarse. | 2 | Sprint 3 → Cierre MVP | **Completada (DoD)** | `PantallaEstadoPagos.kt`, `GET /api/v1/pagos/ordenes`, `POST /api/v1/admin/pagos/conciliar`, libro mayor `movimientos_saldo`. |
| **HU-06** | Como estudiante, quiero consultar las 9 rutas oficiales BUAP, ver horarios (`DISPONIBLE`, `PROXIMO`, `LLENO`), visualizar el mapa 2+2 de 36 asientos en tiempo real y elegir o recibir un asiento bloqueado sin sobreventa. | 5 | Sprint 3 + Integración | **Completada (DoD)** | `PantallaRutasSalidas.kt`, `MapaAsientosAutobus.kt`, `GestorSalidas.kt`, `GET /api/v1/salidas`, `POST /api/v1/boletos/reservar`, 11 tests PRU1–PRU11 + concurrencia Pytest. |
| **HU-07** | *(E-03 · Must have)* Como estudiante con una reservación confirmada, quiero obtener mi boleto digital con código QR firmado criptográficamente (HMAC-SHA256) para identificar mi viaje y abordar el autobús. | 2 | Sprint 3 → Cierre MVP | **Completada (DoD)** | `PantallaMisBoletos.kt`, `DecodificadorQrAndroid.kt`, `motor_qr.py`, `GET /api/v1/boletos/{id}`. |
| **HU-08** | *(E-04 · Should have)* Como estudiante del STU, quiero consultar mis boletos y su estado (futuros, utilizados y cancelados) para localizar mis próximas salidas y revisar mi historial. | 3 | Cierre MVP | **Completada (DoD)** | `PantallaMisBoletos.kt`, `BoletosViewModel.kt`, `GET /api/v1/boletos/{id}`, sincronización en vivo vía `WS /ws/ocupacion`. |
| **HU-09** | *(E-04 · Must have)* Como estudiante con una reservación confirmada, quiero adelantar o retrasar mi viaje cambiando a otra salida disponible, liberando mi asiento anterior y rotando la versión del QR sin doble cobro. | 2 | Sprint 3 → Cierre MVP | **Completada (DoD)** | `PantallaMisBoletos.kt`, `BoletosViewModel.kt`, `GET /opciones-cambio`, `POST /api/v1/boletos/{id}/cambiar`, tabla `cambios_boleto`. |
| **HU-10** | *(E-04 · Should/Must)* Como estudiante, quiero previsualizar y cancelar una reservación elegible recuperando el pasaje como crédito en mi saldo conforme a las políticas del STU. | 2 | Cierre MVP | **Completada (DoD)** | `PantallaMisBoletos.kt`, `GET /previsualizar-cancelacion`, `POST /api/v1/boletos/{id}/cancelar`, devolución idempotente en `movimientos_saldo`. |
| **HU-11** | *(E-05 · Must have)* Como personal autorizado del STU, quiero validar el QR de un boleto al abordar (y operar recargas, rutas, horarios, contingencias y métricas) desde el Panel Operativo Web. | 5 | Cierre MVP | **Completada (DoD)** | Panel Web `/panel` (6 vistas), `administracion.py` (22 endpoints), `abordaje.py`, reportes CSV sanitizados y auditoría `validaciones_abordaje`. |

---

## 2. Criterios de Aceptación Clave y Definition of Done (DoD)

### Definition of Done (DoD) Aplicada
Una historia de usuario se consideró **Completada** únicamente al cumplir simultáneamente:
1. **Compilación limpia:** `gradlew assembleDebug` (`BUILD SUCCESSFUL`) en Android y arranque limpio en FastAPI/Python 3.13 sin errores de esquema.
2. **Criterios de aceptación al 100%:** Flujos felices, validaciones de frontera y mensajes claros en español verificados.
3. **Pruebas automatizadas en verde (0 regresiones):** Cobertura Right-BICEP / CORRECT en JUnit 4 (Android) y Pytest (Backend) más pruebas adversariales de seguridad y concurrencia.
4. **Persistencia e integridad ACID:** Sin sobreventa de asientos (`UNIQUE(salida_id, numero_asiento)`), sin doble reserva por matrícula (`UNIQUE(salida_id, matricula_titular)`) ni saldo negativo (`CHECK(pasajes_disponibles >= 0)`).
5. **Privacidad y saneamiento:** Uso estricto de datos 100% ficticios en padrón inicial y pruebas, contraseñas hasheadas con `bcrypt` y sesiones firmadas con JWT.
6. **Trazabilidad en Git y documentación actualizada:** Commit descriptivo y documentación sincronizada con el comportamiento real.

---

## 3. Evolución de los Sprint Backlogs

- **Sprint 1 (Octubre 2026 — 5 SP comprometidos / 5 SP completados):** Análisis AS-IS, prototipos iniciales en Figma, especificación del backlog, implementación y 19 pruebas Jest (PF1–PF19) de `HU-01`, manuales iniciales y repositorio GitHub.
- **Sprint 2 (Noviembre 2026 — 19 SP comprometidos equipo / 5 SP completados DoD):** Incorporación de historia emergente `HU-01.1` (Registro de 5 campos), migración tecnológica de prototipo JS a **Android nativo (Kotlin + Jetpack Compose MVVM)**, migración de contraseña débil `DDMMAA` a contraseña de 8–20 caracteres sin espacios y creación de 21 pruebas adversariales (56 pruebas totales).
- **Sprint 3 (Noviembre 2026 — 18 SP comprometidos equipo / 7 SP completados al corte S3 + 22 SP consolidados en cierre MVP):**
  - Al corte del 20/11/2026 se cerraron `HU-02` (2 SP) y `HU-06` (5 SP) con 70 pruebas JUnit 4.
  - En la fase de consolidación e integración final del MVP (21–26/11/2026) se implementó el backend completo (`Servidor-STU-BUAP` en FastAPI + SQLite WAL ACID + WebSockets + Panel Web de 6 vistas), se conectó la app Android vía HTTP/JWT y se completaron `HU-03`, `HU-04`, `HU-05`, `HU-07`, `HU-08`, `HU-09`, `HU-10` y `HU-11`, alcanzando **204 pruebas automatizadas en verde** (89 JUnit + 45 Pytest + 70 Jest).

---

## 4. Funcionalidades Pendientes, Limitaciones y Defectos Conocidos (Transparencia Técnica)

Para evaluar honestamente el alcance del MVP frente a un despliegue productivo institucional:

| Categoría | Elemento | Detalle e Impacto | Mitigación en el MVP |
| :--- | :--- | :--- | :--- |
| **Limitación de integración externa** | Pasarela bancaria SPEI / CoDi real | No se tiene convenio bancario productivo con Banxico/SPEI ni institución financiera real. | Se implementó flujo completo de orden SPEI + referencia única + `POST /api/v1/pagos/webhook-bancario` idempotente + botón de conciliación controlada en `/panel` (CoDi configurable como deshabilitado por política). |
| **Limitación de infraestructura** | Hospedaje en nube permanente | El servidor opera localmente en SQLite WAL (`iniciar_demo.bat` / `iniciar_red_local.bat`) o expuesto temporalmente vía **Cloudflare Tunnel** (`compartir_internet.bat`). | SQLAlchemy 2.0 está preparado para migrar la variable `DATABASE_URL` a PostgreSQL en producción sin cambiar los servicios. |
| **Funcionalidad pendiente (Futuro Sprint)** | Escaneo QR con cámara nativa del operador en app dedicada | El operador valida el QR desde el Panel Web (`/panel`) ingresando/pegando el payload o mediante lector USB tipo teclado. | La validación criptográfica HMAC-SHA256, control de versión de QR y prevención de doble abordaje están 100% operativas en backend y panel. |
| **Funcionalidad pendiente (Futuro Sprint)** | Notificaciones Push (FCM) y recuperación de contraseña por correo SMTP | No se integró servidor SMTP institucional ni Firebase Cloud Messaging. | Los avisos de saldo, recarga y contingencia se muestran en vivo dentro de la app vía WebSocket y actualización al entrar a cada pantalla. |
| **Defecto menor conocido** | Espacio doble en nombre inicial precargado (`Fernando  Hernández `) en `datos_iniciales.py` | Cosmético menor en un usuario semilla de demostración. | No afecta autenticación ni pruebas; fácil de limpiar en el siguiente ajuste. |
| **Dependencia menor** | Aviso de deprecación (`StarletteDeprecationWarning`) en `TestClient` de Pytest | Advertencia de librería de pruebas (`httpx` en Starlette), 0 fallos funcionales. | Documentado; sin impacto en producción ni en los 45 tests aprobados. |
