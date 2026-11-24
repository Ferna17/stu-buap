# Servidor Python, Base de Datos ACID y Dashboard en Tiempo Real — STU BUAP

Backend asíncrono orientado a eventos para el MVP completo del **Sistema de Transporte Universitario BUAP (HU-01 a HU-11)**, ubicado en su propia rama (`servidor`) sin interferir con la app Android (`aplicacion`) ni la suite Jest (`tests`).

## Capacidades Implementadas

- **FastAPI + SQLAlchemy 2.0 Async + SQLite WAL / PostgreSQL:** Concurrencia segura bajo transacciones ACID, libro mayor inmutable de pasajes (`movimientos_saldo`) y prevención de *overbooking* de los **36 asientos** mediante restricciones `UNIQUE` en base de datos y candados transaccionales.
- **Autenticación y Padrón BUAP (HU-01, HU-01.1, HU-02):** Validación BICEP/CORRECT sincronizada con Android, contraseñas cifradas con `bcrypt`, alias de correo institucional y tokens JWT Bearer.
- **Pagos Digitales SPEI/CoDi sin Comprobantes (HU-03, HU-04, HU-05):** Creación de órdenes `PENDIENTE`, conciliación por webhook e idempotencia estricta (un webhook duplicado nunca acredita dos veces).
- **Rutas, Salidas y Boletos QR Versionados (HU-06, HU-07, HU-08):** Catálogo de las **9 rutas BUAP**, asignación automática del menor asiento libre `1..36` y QR firmado con `HMAC-SHA256`.
- **Cambio de Horario / Salida (HU-09):** Reasignación atómica sin doble cobro, liberación del asiento anterior e invalidación inmediata del QR viejo al incrementar `qr_version`.
- **Cancelación y Recuperación de Pasaje (HU-10):** Previsualización de consecuencias, liberación instantánea del asiento, revocación del QR y devolución idempotente de `+1` pasaje al saldo.
- **Validación al Abordar (HU-11) y Dashboard Web en Tiempo Real (`/dashboard`):** Stream WebSocket (`/ws/eventos`), monitor de 36 asientos, laboratorio de cambios/cancelaciones, simulador SPEI, terminal validadora QR y políticas editables en vivo.

## Ejecución Rápida

```powershell
cd "D:\Ingieneria de software\Ingieneria de software ii\Servidor-STU-BUAP"
.\.venv\Scripts\python.exe run.py
```

Luego abre en tu navegador:
- **Dashboard Operativo:** `http://localhost:8000/dashboard`
- **Documentación Interactiva API (Swagger):** `http://localhost:8000/docs`

## Pruebas Automatizadas (Pytest)

```powershell
cd "D:\Ingieneria de software\Ingieneria de software ii\Servidor-STU-BUAP"
.\.venv\Scripts\pytest.exe tests -v
```

## Subir la Rama al Repositorio Remoto

```powershell
cd "D:\Ingieneria de software\Ingieneria de software ii\Servidor-STU-BUAP"
git push -u origin servidor
```
