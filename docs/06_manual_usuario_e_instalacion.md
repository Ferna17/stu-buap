# Manual Breve de Usuario e Instrucciones de Instalación y Acceso — STU-BUAP

## 1. Instrucciones de Instalación y Ejecución del MVP

El sistema se compone de dos piezas coordinadas: el **Servidor FastAPI + Panel Operativo Web (`Servidor-STU-BUAP`)** y la **Aplicación Móvil Android (`stu-buap/android-app`)**.

### Paso 1 — Iniciar el Servidor y Panel Operativo Web
**Requisitos:** Windows 10/11 con Python 3.13 (entorno virtual `.venv` ya configurado en `Servidor-STU-BUAP`).

- **Opción A — Demostración local rápida (doble clic):**
  Ejecutar `Servidor-STU-BUAP\iniciar_demo.bat`. Inicia en `http://127.0.0.1:8000` y abre el Panel Operativo en `http://127.0.0.1:8000/panel`.
- **Opción B — Conectar teléfonos Android en la misma red Wi-Fi:**
  Ejecutar `Servidor-STU-BUAP\iniciar_red_local.bat` (o `.\.venv\Scripts\python.exe iniciar_servidor.py --red-local`). Anota la IP local mostrada (ej. `http://192.168.1.X:8000`).
- **Opción C — Compartir por Internet (pruebas remotas / datos móviles):**
  Ejecutar `Servidor-STU-BUAP\compartir_internet.bat`. Genera un túnel HTTPS público (`https://xxxxx.trycloudflare.com`) accesible desde cualquier celular.

### Paso 2 — Instalar y Ejecutar la App Móvil Android
- **Opción A — Instalar APK compilada (recomendado para pruebas en teléfono real):**
  1. Compilar (si hubo cambios):
     ```powershell
     cd "d:\Ingieneria de software\Ingieneria de software ii\stu-buap\android-app"
     .\gradlew.bat assembleDebug
     ```
  2. Instalar `android-app\app\build\outputs\apk\debug\app-debug.apk` enviándola por WhatsApp/USB al teléfono Android (compatible con Android 7.0 a Android 17).
  3. Al abrir la app, si estás en Wi-Fi o túnel remoto, toca el ícono de configuración del servidor en la pantalla de Ingreso e introduce la URL (`http://192.168.1.X:8000` o `https://xxxxx.trycloudflare.com`).
- **Opción B — Emulador / USB-C desde Android Studio o consola:**
  ```powershell
  cd "d:\Ingieneria de software\Ingieneria de software ii\stu-buap\android-app"
  .\gradlew.bat installDebug
  ```

### Credenciales de Prueba (Datos 100% Ficticios)
| Rol | Correo Institucional | Matrícula | Contraseña | Saldo Inicial |
| :--- | :--- | :---: | :---: | :---: |
| **Estudiante con saldo** | `mateo.morales@alumno.buap.mx` *(alias: `@correo.buap.mx`)* | `202345678` | `AccesoStu99` | 10 pasajes |
| **Estudiante saldo medio** | `jesus.maldonado@alumno.buap.mx` | `202198765` | `StuBuap2026` | 3 pasajes |
| **Estudiante sin saldo** | `fernando.hernandez@alumno.buap.mx` | `202112345` | `StuBuap2026` | 0 pasajes |
| **Operador / Panel Web** | `admin.stu@correo.buap.mx` | `999000111` | *(clave configurada en `.env`)* | N/A |

---

## 2. Manual Breve de Usuario — Estudiante (App Android)

1. **Registro e Ingreso:**
   - Si no tienes cuenta, pulsa **¿No estás registrado? Regístrate**, captura tus **5 datos** (`Nombre(s)`, `Apellidos`, correo `@alumno.buap.mx` o `@correo.buap.mx`, matrícula de 9 dígitos y contraseña de 8–20 caracteres sin espacios) y confirma.
   - Inicia sesión con tus credenciales para entrar a **Inicio STU**.
2. **Consultar Saldo (Inicio STU):**
   - En la tarjeta superior verás tu nombre y número de **pasajes disponibles**. Si tienes `0`, la app te ofrecerá acceso directo para recargar.
3. **Recargar Pasajes (SPEI) y Ver Estado de Pagos:**
   - Entra a **Recargar pasajes**, elige cuántos pasajes deseas (tarifa base \$5.00 MXN c/u) y pulsa **Generar orden SPEI** para obtener tu referencia bancaria única y CLABE.
   - Entra a **Estado de mis pagos** para verificar si la orden está `PENDIENTE`, `CONFIRMADO` o `RECHAZADO`. Al confirmarse, tu saldo se actualiza automáticamente.
4. **Consultar Rutas, Horarios y Elegir Asiento:**
   - Entra a **Rutas y salidas**, selecciona una de las **9 rutas oficiales** y un horario en estado **Disponible**.
   - Observa el **mapa de 36 asientos** (verdes/libres vs. ocupados), toca el asiento de tu preferencia y pulsa **Confirmar reserva**. Se descontará 1 pasaje y se generará tu boleto QR.
5. **Mostrar Boleto QR, Cambiar Horario o Cancelar:**
   - Entra a **Mis boletos** para abrir tu boleto activo con **código QR** listo para mostrar al abordar.
   - Desde la misma tarjeta puedes pulsar **Cambiar horario** (seleccionando otra salida disponible dentro de la ventana de 15 min antes de salir) o **Cancelar boleto** (previsualizando la devolución automática de tu pasaje si estás dentro de la ventana de 30 min).

---

## 3. Manual Breve del Operador — Panel Web (`/panel`)

1. Abre `http://127.0.0.1:8000/panel` e inicia sesión con la cuenta de operador.
2. **Resumen y Dispositivos:** Consulta métricas en vivo (estudiantes, recargas, ocupación, boletos) y dispositivos Android conectados en tiempo real.
3. **Pagos SPEI:** Revisa órdenes pendientes, pulsa **Conciliar** para confirmar el pago y acreditar el saldo al estudiante al instante, o descarga reportes en `.csv`.
4. **Rutas y Horarios:** Crea/edita salidas en formato AM/PM, inspecciona qué estudiante ocupa cada asiento y ejecuta **Cancelar por contingencia** (reembolsa automáticamente 1 pasaje a todos los afectados).
5. **Boletos y Abordaje QR:** Valida el código QR del estudiante al abordar (marca el boleto como `UTILIZADO` e impide reutilización o QR alterados).
6. **Reinicio de Demo:** Usa **Reiniciar demo** para restaurar padrón, saldos y asientos a su estado limpio antes de cada presentación o prueba de usabilidad.
