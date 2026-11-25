# STU BUAP — Integración Completa (App Android + Servidor FastAPI + Panel Web)

Rama **`integracion`**: unifica la aplicación móvil nativa (**`android-app/`**) con el backend transaccional FastAPI, base de datos SQLite ACID, WebSockets en tiempo real y Panel Operativo Web (**`servidor/`**), manteniendo intactas las ramas originales (`aplicacion`, `servidor`, `tests`, `main`).

---

## 1. Iniciar el Servidor y el Panel Operativo

### Opción A — Red Local Wi-Fi (Recomendada para probar en celular físico en la misma red)
Haz doble clic en **`iniciar_red_local.bat`** (o desde PowerShell):
```powershell
$env:DISABLE_SQLALCHEMY_CEXT_RUNTIME="1"
.\.venv\Scripts\python.exe iniciar_servidor.py --red-local --sin-recarga --abrir
```
- Se abrirá el Panel Operativo en **`http://127.0.0.1:8000/panel`**.
- La consola mostrará tu IP local (ej. `http://192.168.1.45:8000`) para ingresarla en la app Android.

### Opción B — Demostración Local / Emulador / USB (`adb reverse`)
Haz doble clic en **`iniciar_demo.bat`** (escucha en `127.0.0.1:8000`):
- **Emulador Android Studio:** usa `http://10.0.2.2:8000` en el selector de la app.
- **Celular por cable USB-C:** ejecuta `adb reverse tcp:8000 tcp:8000` y usa `http://127.0.0.1:8000` en la app.

### Opción C — Internet desde otra red o datos móviles (Cloudflare Tunnel)
Haz doble clic en **`compartir_internet.bat`**:
- Copia la URL pública HTTPS (`https://xxxxx.trycloudflare.com`) en el selector de servidor de la app Android.

### Credenciales del Panel Operativo (`/panel`)
- **Correo:** `admin.stu@correo.buap.mx`
- **Matrícula:** `999000111`
- **Contraseña:** `AdminStu2026`

### Cuentas de Estudiante de Prueba
- **Mateo Morales Vega** (saldo inicial: `10` viajes): `mateo.morales@alumno.buap.mx` · `202345678` · `AccesoStu99`
- **Jesús Maldonado Águila** (saldo inicial: `3` viajes): `jesus.maldonado@alumno.buap.mx` · `202198765` · `StuBuap2026`
- **Fernando Hernández** (saldo inicial: `0` viajes): `fernando.hernandez@alumno.buap.mx` · `202112345` · `StuBuap2026`

---

## 2. Compilar e Instalar la App Android

```powershell
cd android-app
.\gradlew.bat assembleDebug
```
La APK lista para instalar se genera en:
`android-app\app\build\outputs\apk\debug\app-debug.apk`

Dentro de la app (**Configurar servidor** en Login o Inicio):
- Puedes elegir **Wi-Fi Local**, **Emulador (`10.0.2.2`)**, **USB (`127.0.0.1`)**, **Cloudflare HTTPS** o **Modo Local (Memoria)** y verificar la conectividad con **"Probar conexión"**.

---

## 3. Pruebas Automatizadas

### Servidor FastAPI (Pytest)
```powershell
$env:DISABLE_SQLALCHEMY_CEXT_RUNTIME="1"
.\.venv\Scripts\pytest.exe pruebas -v
```

### App Android (JUnit 4 + MockWebServer)
```powershell
cd android-app
.\gradlew.bat testDebugUnitTest --rerun-tasks
```
