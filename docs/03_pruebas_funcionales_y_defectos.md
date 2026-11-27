# Evidencias de Pruebas Funcionales, Seguridad y Corrección de Defectos — STU-BUAP

## 1. Resumen Ejecutivo de Calidad Automatizada (Verificado el 27/11/2026)

El sistema cuenta con **204 pruebas automatizadas aprobadas (100% PASS, 0 fallos)** distribuidas en tres capas complementarias:

| Capa / Suite | Herramienta | Rama / Ubicación | Suites | Pruebas | Resultado Verificado | Tiempo |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **App Móvil Android (Dominio, Red y Adversarial)** | JUnit 4 + MockWebServer | `aplicacion` (`android-app/`) | 7 | **89** | **89 / 89 PASS** | `1.675 s` |
| **Backend FastAPI, BD ACID, Concurrencia y Red Team** | Pytest + pytest-asyncio | `servidor` (`Servidor-STU-BUAP/`) | 8 | **45** | **45 / 45 PASS** | `77.08 s` |
| **Validadores Históricos JS (Sprints 1–3)** | Jest (Node.js) | `tests` (`tests/`) | 4 | **70** | **70 / 70 PASS** | `< 1.0 s` |
| **TOTAL CONSOLIDADO** | **JUnit 4 + Pytest + Jest** | **Repositorio STU-BUAP** | **19** | **204** | **204 / 204 PASS** | — |

Adicionalmente, la compilación de distribución móvil `.\gradlew.bat assembleDebug` concluyó con **`BUILD SUCCESSFUL`** generando `android-app/app/build/outputs/apk/debug/app-debug.apk`.

---

## 2. Desglose de Pruebas Ejecutadas el 27/11/2026

### 2.1 App Android (`.\gradlew.bat testDebugUnitTest` — 89 pruebas)
| Suite | Cobertura | Pruebas | Estado |
| :--- | :--- | :---: | :---: |
| `ValidadorLoginTest.kt` | HU-01 (`PF1`–`PF19`): dominios BUAP, matrícula, límites y sin registro previo | 19 | PASS |
| `ValidadorRegistroTest.kt` | HU-01.1 (`PR1`–`PR16`): 5 campos, duplicados y sanitización | 16 | PASS |
| `ValidadorAdversarialTest.kt` | Seguridad cliente (`ADV-PWD`, `ADV-INJ`, `ADV-TYP`, `ADV-WHT`, `ADV-MAT`) | 21 | PASS |
| `EvaluadorSaldoTest.kt` | HU-02 (`PS1`–`PS6`): saldo positivo, `0`, negativo corrupto y ViewModel | 6 | PASS |
| `GestorSalidasTest.kt` | HU-06 (`PRU1`–`PRU11`): catálogo, estados, mapa 36, selección de asiento y concurrencia | 11 | PASS |
| `ClienteApiStuTest.kt` | Integración HTTP/REST, sesión JWT, SPEI, reservas, cancelación y HTTP 401/422 | 6 | PASS |
| `ClienteApiAdversarialTest.kt` | Resiliencia de red (`ADV-NET-01`–`10`): 502 HTML, payload 256 KB, portales cautivos, URLs peligrosas | 10 | PASS |

### 2.2 Servidor FastAPI + BD ACID (`.\.venv\Scripts\pytest.exe pruebas -v` — 45 pruebas)
| Archivo de Pruebas | Cobertura | Pruebas | Estado |
| :--- | :--- | :---: | :---: |
| `prueba_01_autenticacion_y_saldo.py` | Login principal/alias, registro, duplicados y ruta absoluta SQLite | 4 | PASS |
| `prueba_02_pagos_spei_idempotencia.py` | Recarga SPEI y webhook bancario concurrente idempotente | 2 | PASS |
| `prueba_03_rutas_reservas_concurrencia.py` | Catálogo, mapa 36, asiento específico y carrera por último asiento | 3 | PASS |
| `prueba_04_cambio_y_cancelacion_boletos.py` | Cambio horario con rotación QR, cancelación con reembolso y ventanas | 3 | PASS |
| `prueba_05_abordaje_qr_y_panel.py` | Validación QR, panel HTML, métricas, reinicio demo, horarios AM/PM y no-cache | 6 | PASS |
| `prueba_06_seguridad_adversarial.py` | Control admin, WS sin token, aislamiento boletos, JWT alterado, QR falso, SQLi, 429, 413 | 10 | PASS |
| `prueba_07_rutas_dispositivos_y_contingencias.py` | Ciclo de vida de rutas, reembolso masivo por contingencia, suspensión y CSV | 7 | PASS |
| `prueba_08_adversarial_agresiva.py` | Red Team: carrera saldo=1 en 10 salidas, cambio vs. cancelación, fuzzing QR, CSV injection | 10 | PASS |

---

## 3. Registro de Defectos Detectados y Corregidos (Trazabilidad Real en Git)

| ID | Defecto Detectado | Severidad | Causa Raíz | Corrección Aplicada y Commit | Verificación |
| :---: | :--- | :---: | :--- | :--- | :--- |
| **DEF-01** | Contraseña fija basada en fecha (`DDMMAA`) y uso de datos personales en ejemplos | Crítica | Regla inicial del Sprint 1 vulnerable y poco realista | Migración a contraseña 8–20 caracteres sin espacios + saneamiento total a datos ficticios (`2b9ff44`, `3ac1023`) | 21 tests `ValidadorAdversarialTest` PASS |
| **DEF-02** | Condición de carrera (race condition) al consumir saldo `1` en múltiples reservas simultáneas | Crítica | Lectura y descuento sin candado atómico estricto | Bloqueo transaccional y verificación ACID antes de emitir boleto (`81f3162`) | `prueba_adv_02_carrera_saldo_1_en_10_salidas_simultaneas` PASS |
| **DEF-03** | Usuario con cuenta suspendida podía intentar acceso o mantener canal WebSocket | Alta | Validación de estado solo en registro y no en login/WS | Bloqueo explícito de `SUSPENDIDO` en login y WebSocket (`81f3162`) | `prueba_adv_01_cuenta_suspendida_bloqueada_en_login_y_ws` PASS |
| **DEF-04** | Potencial CSV Formula Injection al exportar reportes de pagos/boletos | Alta | Celdas que inician con `=`, `+`, `-`, `@` sin neutralizar | Sanitización de fórmulas al exportar CSV en administración (`81f3162`) | `prueba_adv_07_inyeccion_formula_csv_en_reportes` PASS |
| **DEF-05** | Panel web retenía estáticos JS/CSS en caché del navegador y fallaba envío de horarios | Media | Falta de cabeceras `no-cache` en archivos estáticos y validación de payload AM/PM | Cabeceras anti-caché y blindaje del formulario de horarios (`ec1e1ba`, `fe603fa`) | `prueba_panel_sin_cache_obsoleta_y_alta_horario_payload_navegador` PASS |
| **DEF-06** | Referencias técnicas (`HU-01`, `HU-06`) visibles en etiquetas de la interfaz web | Baja | Títulos heredados de la etapa de desarrollo interno | Limpieza de textos orientados al usuario final en `/panel` y app Android (`b2b46a2`, `3256534`) | Inspección UI + tests de panel PASS |
| **DEF-07** | Base de datos SQLite podía crearse en el directorio equivocado según desde dónde se ejecutara Python | Media | Ruta relativa `./stu_buap.db` dependiente del CWD | Resolución absoluta anclada a la raíz del proyecto (`fe603fa`) | `prueba_url_sqlite_relativa_se_resuelve_en_raiz_proyecto` PASS |

---

## 4. Extracto Verificable de Salida de Consola (27/11/2026)

```text
# Android JUnit 4 + APK
Suites de Prueba: 7 aprobadas, 7 total | Pruebas: 89 aprobadas, 89 total | Tiempo: 1.675 s
> Task :app:assembleDebug
BUILD SUCCESSFUL in 33s

# Backend FastAPI Pytest
collected 45 items
pruebas/prueba_01_autenticacion_y_saldo.py ....          [  8%]
pruebas/prueba_02_pagos_spei_idempotencia.py ..          [ 13%]
pruebas/prueba_03_rutas_reservas_concurrencia.py ...     [ 20%]
pruebas/prueba_04_cambio_y_cancelacion_boletos.py ...    [ 26%]
pruebas/prueba_05_abordaje_qr_y_panel.py ......          [ 40%]
pruebas/prueba_06_seguridad_adversarial.py ..........    [ 62%]
pruebas/prueba_07_rutas_dispositivos_y_contingencias.py ....... [ 77%]
pruebas/prueba_08_adversarial_agresiva.py ..........     [100%]
================== 45 passed, 1 warning in 77.08s ==================
```
