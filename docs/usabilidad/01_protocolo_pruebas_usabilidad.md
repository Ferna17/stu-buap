# Protocolo de Evaluación de Usabilidad — Proyecto STU-BUAP (MVP)

**Proyecto:** Sistema de Transporte Universitario BUAP (STU-BUAP) — App Móvil Android + Backend FastAPI / Panel Operativo  
**Equipo:** Equipo 1 — Ingeniería de Software II  
**Versión evaluada:** MVP Funcional Consolidado (HU-01 a HU-10 + Panel Operativo)  
**Participantes requeridos:** Mínimo **5 usuarios reales diferentes** (`U01`, `U02`, `U03`, `U04`, `U05`) externos al equipo de desarrollo.

---

## 1. Objetivo de la Prueba de Usabilidad

Evaluar la **efectividad** (tasa de finalización), **eficiencia** (tiempo por tarea), **seguridad frente a errores** (número y tipo de dificultades observadas) y **satisfacción percibida** (cuestionario **CSUQ abreviado**, escala 1–7) de estudiantes representativos del público objetivo al completar los flujos críticos del MVP de **STU-BUAP** sin guía paso a paso.

---

## 2. Perfil de los 5 Participantes y Criterios de Selección

- **Público objetivo:** Estudiantes universitarios (preferentemente BUAP o nivel licenciatura) usuarios potenciales del transporte universitario que utilizan teléfonos inteligentes Android de forma cotidiana.
- **Criterios de inclusión:**
  1. No haber participado en el diseño, programación ni pruebas internas del sistema STU-BUAP.
  2. Experiencia básica con aplicaciones móviles de transporte, banca o trámites universitarios.
  3. Consentimiento informado voluntario para el registro anónimo (`U01`–`U05`) y evidencia visual respetando privacidad (sin rostro).
- **Criterios de exclusión:** Integrantes del Equipo 1, docentes evaluadores o personas que hayan recibido demostración previa guiada de la app.

| ID Anónimo | Perfil Esperado | Experiencia previa con la app |
| :---: | :--- | :---: |
| **U01** | Estudiante universitario / usuario potencial de transporte | Ninguna |
| **U02** | Estudiante universitario / usuario potencial de transporte | Ninguna |
| **U03** | Estudiante universitario / usuario potencial de transporte | Ninguna |
| **U04** | Estudiante universitario / usuario potencial de transporte | Ninguna |
| **U05** | Estudiante universitario / usuario potencial de transporte | Ninguna |

---

## 3. Escenarios de Uso y Condiciones de Evaluación

- **Dispositivo del usuario:** Teléfono Android físico con `app-debug.apk` (versión MVP) preinstalada y conectada al servidor `Servidor-STU-BUAP` (`iniciar_red_local.bat` o túnel seguro `compartir_internet.bat`).
- **Estado inicial controlado:** Antes de cada participante se restablece el entorno de demostración desde `/panel` (**Reiniciar demo**) y se deja la aplicación abierta en la pantalla de **Ingreso**.
- **Rol del facilitador/observador:**
  - Lee en voz alta el contexto y entrega cada tarea **solo como objetivo** (sin indicar qué botón presionar ni qué pantalla abrir).
  - Invita al participante a usar la técnica **Think-Aloud (pensar en voz alta)**.
  - Registra tiempo con cronómetro, resultado (`Éxito`, `Éxito parcial`, `Fracaso`), errores y comentarios textuales.
  - Solo interviene si el usuario se bloquea completamente por más de 180 s o solicita abandonar la tarea (en cuyo caso se registra como `Fracaso` o `Éxito parcial` según corresponda).
  - En la **Tarea 2 (Recarga SPEI)**, una vez que el usuario genera su orden de recarga, el facilitador concilia/confirma el pago en `/panel` (simulando el banco SPEI) para que el usuario valide el cambio de estado y actualización de saldo.

---

## 4. Tareas Representativas (Solo Objetivos — Sin Instrucciones Paso a Paso)

> **Nota metodológica:** Ninguna tarea indica botones, menús ni rutas exactas dentro de la aplicación.

| ID | Historias Cubiertas | Objetivo leído al participante | Criterio de Éxito |
| :---: | :---: | :--- | :--- |
| **T1** | HU-01.1, HU-01, HU-02 | *"Imagina que es tu primera vez usando el STU BUAP. Crea una cuenta nueva de estudiante usando un correo institucional ficticio (`@alumno.buap.mx`) y una matrícula de 9 dígitos, entra a la aplicación y dinos cuántos pasajes tienes disponibles."* | Se registra correctamente, inicia sesión e identifica su saldo inicial (`0 pasajes`). |
| **T2** | HU-03, HU-04, HU-05 | *"Necesitas cargar 3 pasajes para tus traslados de esta semana. Genera la orden de recarga y revisa en qué estado se encuentra tu pago hasta verificar que ya se reflejó en tu saldo."* | Genera la orden SPEI por 3 pasajes, consulta el estado del pago y confirma el saldo actualizado (`3 pasajes`). |
| **T3** | HU-06 | *"Planeas viajar hoy en una de las rutas disponibles del STU. Busca una salida con lugares disponibles, elige un asiento específico que te guste y completa tu reserva."* | Selecciona ruta y horario disponible, elige un asiento libre en el mapa de 36 lugares y confirma la reserva. |
| **T4** | HU-07, HU-09, HU-10 | *"Muestra el boleto que necesitarías enseñarle al conductor al subir al autobús. Después, imagina que te cambiaron tu horario de clase: intenta cambiar tu boleto a otra salida o cancelarlo para recuperar tu pasaje."* | Localiza y muestra su boleto QR y completa un cambio de salida o cancelación verificando el resultado/reembolso. |

---

## 5. Métricas de Evaluación de Experiencia de Usuario

1. **Tasa de éxito por tarea y global (%):**
   - `Éxito completo (E)`: completó el objetivo sin ayuda del facilitador (equivale a 100%).
   - `Éxito parcial (EP)`: completó con dificultad significativa, rodeos excesivos o pequeña aclaración (se reporta por separado y también en tasa combinada).
   - `Fracaso (F)`: abandonó o no logró completar el objetivo (0%).
2. **Tiempo empleado por tarea (segundos):** Media y rango por tarea (`T1` a `T4`) para identificar cuellos de botella.
3. **Número y frecuencia de errores / dificultades:** Conteo de errores de validación, clics erróneos, dudas de navegación o confusión de etiquetas.
4. **Nivel de satisfacción posterior (CSUQ abreviado, escala 1–7):** Promedio global y por dimensión (Utilidad del sistema, Calidad de la información y Calidad de la interfaz), dando continuidad directa a la métrica **CSUQ** utilizada desde el Sprint 1.

---

## 6. Instrumento de Satisfacción Posterior a la Prueba (CSUQ Abreviado — Escala 1 a 7)

*(1 = Totalmente en desacuerdo · 4 = Neutral · 7 = Totalmente de acuerdo)*

1. **Q1 (Facilidad de uso):** En general, estoy satisfecho(a) con lo fácil que es usar esta aplicación.
2. **Q2 (Eficiencia):** Pude completar las tareas y escenarios rápidamente usando esta aplicación.
3. **Q3 (Claridad de mensajes):** Los mensajes de error o avisos de la aplicación me ayudaron a saber cómo corregir problemas.
4. **Q4 (Organización de la información):** La información mostrada en pantalla (saldo, pagos, rutas, mapa de asientos y boleto QR) es clara y fácil de entender.
5. **Q5 (Interfaz visual):** La interfaz de la aplicación es agradable y resulta fácil encontrar las opciones que necesitaba.
6. **Q6 (Satisfacción global):** En general, estoy satisfecho(a) con la aplicación STU-BUAP y la usaría en mis traslados universitarios.

**Preguntas abiertas obligatorias:**
- **P7:** ¿Qué parte de la aplicación te resultó más confusa o difícil?
- **P8:** ¿Qué cambio o mejora te gustaría ver primero en la aplicación?
