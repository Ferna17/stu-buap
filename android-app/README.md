# STU BUAP — Aplicación Móvil Android (MVP Completo HU-01 a HU-10)

Proyecto nativo de **Android (Kotlin + Jetpack Compose + MVVM + Navigation Compose + OkHttp + JUnit 4)**, compatible desde **Android 7.0 (API 24)** hasta **Android 17 (API 37)**, integrado en tiempo real con el backend **`Servidor-STU-BUAP`** (FastAPI + SQLite WAL ACID + WebSockets + Panel Web `/panel`).

## Funcionalidades del MVP Implementadas

- **HU-01 (Login):** `PantallaIngreso` con validación institucional BUAP (`@alumno.buap.mx` / `@correo.buap.mx`, matrícula 9 dígitos, contraseña 8–20 caracteres sin espacios), sesión JWT (`GestorSesionStu`) y diálogo de configuración del servidor (`DialogoConfiguracionServidor`).
- **HU-01.1 (Registro):** `PantallaRegistro` con 5 campos obligatorios (`Nombre(s)`, `Apellidos`, correo, matrícula, contraseña), prevención de duplicados y saldo inicial `0`.
- **HU-02 (Saldo e Inicio):** `PantallaInicioStu` y `EvaluadorSaldo` con consulta de saldo en vivo, accesos principales y aviso directo a recarga cuando el saldo es `0`.
- **HU-03 / HU-04 / HU-05 (Recargas SPEI y Estado de Pagos):** `PantallaRecargaPasajes` y `PantallaEstadoPagos` con generación de orden SPEI sin capturas de pantalla, referencia única y seguimiento `PENDIENTE` / `CONFIRMADO` / `RECHAZADO`.
- **HU-06 (Rutas, Horarios y Mapa de 36 Asientos):** `PantallaRutasSalidas` y `MapaAsientosAutobus` con las **9 rutas oficiales BUAP**, estados `DISPONIBLE`/`PROXIMO`/`LLENO` y selección interactiva de asiento libre en tiempo real.
- **HU-07 / HU-08 / HU-09 / HU-10 (Boletos QR, Cambio y Cancelación):** `PantallaMisBoletos` y `DecodificadorQrAndroid` con visualización de QR firmado HMAC-SHA256, cambio de horario sin doble cobro y cancelación con devolución automática de pasaje.

---

## Pruebas Unitarias y Adversariales (JUnit 4 — 89 pruebas PASS)

```powershell
cd "d:\Ingieneria de software\Ingieneria de software ii\stu-buap\android-app"
.\gradlew.bat testDebugUnitTest --rerun-tasks
```

Suites verificadas (`89 / 89 PASS`, `1.675 s`):
- `ValidadorLoginTest.kt` (19 pruebas `PF1`–`PF19`)
- `ValidadorRegistroTest.kt` (16 pruebas `PR1`–`PR16`)
- `ValidadorAdversarialTest.kt` (21 pruebas de seguridad/robustez)
- `EvaluadorSaldoTest.kt` (6 pruebas `PS1`–`PS6`)
- `GestorSalidasTest.kt` (11 pruebas `PRU1`–`PRU11`)
- `ClienteApiStuTest.kt` (6 pruebas HTTP/REST/JWT con MockWebServer)
- `ClienteApiAdversarialTest.kt` (10 pruebas adversariales de red `ADV-NET-01`–`10`)

---

## Compilación e Instalación de la APK

```powershell
cd "d:\Ingieneria de software\Ingieneria de software ii\stu-buap\android-app"
.\gradlew.bat assembleDebug
```

- **APK generada:** `android-app\app\build\outputs\apk\debug\app-debug.apk`
- **Instalación por WhatsApp/archivo:** Enviar la APK al dispositivo Android, habilitar *"Permitir desde esta fuente"* e instalar.
- **Instalación por USB-C:** `.\gradlew.bat installDebug`
- **Conexión al servidor:** Inicia `Servidor-STU-BUAP\iniciar_red_local.bat` (Wi-Fi) o `compartir_internet.bat` (túnel público HTTPS) y configura la URL desde el ícono de servidor en la app.

## Credenciales de Prueba (Datos 100% Ficticios)
- **Estudiante con saldo (10 pasajes):** `mateo.morales@alumno.buap.mx` (alias `@correo.buap.mx`) | Matrícula `202345678` | Contraseña `AccesoStu99`
- **Estudiante saldo medio (3 pasajes):** `jesus.maldonado@alumno.buap.mx` | Matrícula `202198765` | Contraseña `StuBuap2026`
- **Estudiante sin saldo (0 pasajes):** `fernando.hernandez@alumno.buap.mx` | Matrícula `202112345` | Contraseña `StuBuap2026`
