# Servidor Python, Base de Datos ACID y Panel Operativo en Tiempo Real — STU BUAP

Backend asíncrono en **español**, orientado a eventos, para el MVP completo del **Sistema de Transporte Universitario BUAP (HU-01 a HU-11)**, ubicado en la rama **`servidor`** sin modificar la app Android (`aplicacion`) ni las pruebas Jest (`tests`).

## Estructura del Proyecto (100% en español)

```text
Servidor-STU-BUAP/
├── iniciar_servidor.py              # Punto de entrada principal
├── iniciar_demo.bat                 # Doble clic para iniciar y abrir Chrome
├── servidor/
│   ├── configuracion.py             # Variables de entorno y ajustes del servidor
│   ├── base_datos.py                # Motor asíncrono SQLite WAL / PostgreSQL y candados ACID
│   ├── datos_iniciales.py           # Padrón inicial y 9 rutas oficiales BUAP
│   ├── esquemas.py                  # Esquemas Pydantic de peticiones y respuestas
│   ├── principal.py                 # Aplicación FastAPI y cabeceras HTTP
│   ├── modelos/entidades.py         # Tablas ORM (usuarios, pagos, salidas, boletos, etc.)
│   ├── validadores/credenciales.py  # Reglas BICEP/CORRECT sincronizadas con Android
│   ├── seguridad/
│   │   ├── autenticacion_jwt.py     # Emisión y validación de tokens JWT
│   │   └── motor_qr.py              # Firma HMAC-SHA256 y generación de imágenes QR
│   ├── eventos/bus_eventos.py       # Bus asíncrono Pub/Sub para tiempo real
│   ├── servicios/                   # Lógica de negocio (autenticación, pagos, rutas, boletos, abordaje)
│   ├── rutas_api/                   # Endpoints REST (/api/v1/...) y WebSocket (/ws/eventos)
│   └── panel/                       # Panel Operativo Web (/panel)
└── pruebas/                         # Suite automatizada en español (Pytest)
```

## Ejecución Rápida (Chrome y VS Code)

### Opción 1 — Doble clic para demostración local
Haz doble clic en **`iniciar_demo.bat`**: levanta el servidor en `127.0.0.1:8000` y abre automáticamente Chrome en `http://127.0.0.1:8000/panel`.

### Opción 2 — Compartir por Internet desde tu laptop (para probar desde otro celular o ciudad)
Haz doble clic en **`compartir_internet.bat`**:
1. Arranca el servidor en tu laptop (`http://127.0.0.1:8000/panel`).
2. Abre un túnel seguro con **Cloudflare Tunnel** y te muestra un enlace público **`https://xxxxx.trycloudflare.com`**.
3. Comparte ese enlace (o `https://xxxxx.trycloudflare.com/panel`) a tu hermano: podrá conectarse con datos móviles desde la universidad u otra ciudad mientras tu laptop tenga las ventanas abiertas.

### Opción 3 — Desde VS Code (`code`)
1. Abre la carpeta `Servidor-STU-BUAP` en VS Code (ya incluye `.vscode/settings.json`, `launch.json` y `tasks.json`).
2. Presiona **F5** (*"Iniciar Servidor y Panel STU BUAP"*).

### Opción 4 — Desde PowerShell
```powershell
cd "D:\Ingieneria de software\Ingieneria de software ii\Servidor-STU-BUAP"
.\.venv\Scripts\python.exe iniciar_servidor.py --abrir
```

> **Nota en Windows:** Abre siempre **`http://127.0.0.1:8000/panel`** (nunca `http://0.0.0.0:8000`). Si necesitas conectar un celular Android en tu Wi-Fi, ejecuta `.\.venv\Scripts\python.exe iniciar_servidor.py --red-local`.

## Pruebas Automatizadas (Pytest — 45 pruebas PASS)

Incluye **45 pruebas automatizadas** en 8 suites (`prueba_01` a `prueba_08`): autenticación/saldo, recargas SPEI e idempotencia, concurrencia de reservas en 36 asientos, cambios/cancelaciones con ventanas de tiempo, abordaje QR y panel web, ciclo de vida de rutas/contingencias y **20 pruebas de seguridad adversarial (Red Team)**.

```powershell
cd "D:\Ingieneria de software\Ingieneria de software ii\Servidor-STU-BUAP"
.\.venv\Scripts\pytest.exe pruebas -v
```

## Resumen de API y Panel Operativo
- **42 endpoints REST y WebSocket** (`/api/v1/autenticacion/*`, `/api/v1/usuarios/*`, `/api/v1/pagos/*`, `/api/v1/rutas`, `/api/v1/salidas/*`, `/api/v1/boletos/*`, `/api/v1/abordaje/validar`, `/api/v1/admin/*`, `/ws/eventos`, `/ws/ocupacion`).
- **Base de datos ACID:** SQLite WAL con SQLAlchemy 2.0 Async (12 tablas relacionales con restricciones `UNIQUE` y `CHECK`), preparado para PostgreSQL vía `DATABASE_URL`.
- **Panel Operativo Web (`/panel`):** 6 vistas en tiempo real (Métricas, Dispositivos conectados, Estudiantes, Pagos/CSV, Rutas/Horarios/Contingencias, Boletos/Validación QR y botón **Reiniciar demo**).

## Subir la Rama al Repositorio Remoto

```powershell
cd "D:\Ingieneria de software\Ingieneria de software ii\Servidor-STU-BUAP"
git push -u origin servidor
```
