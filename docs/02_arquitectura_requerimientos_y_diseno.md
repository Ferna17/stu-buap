# Documentación de Requerimientos, Arquitectura, Diseño Técnico y Evolución de Interfaces — STU-BUAP

## 1. Requerimientos del Sistema (Estado Real Implementado)

### 1.1 Requerimientos Funcionales (RF)
- **RF-01 Autenticación Institucional:** Validar correo `@alumno.buap.mx` / `@correo.buap.mx`, matrícula de 9 dígitos (`!= 000000000`) y contraseña de 8–20 caracteres sin espacios, emitiendo token JWT.
- **RF-02 Auto-registro de Estudiantes:** Capturar `Nombre(s)`, `Apellidos`, correo, matrícula y contraseña; impedir duplicidad de matrícula o correo (incluyendo alias) y asignar saldo inicial `0` y estado `ACTIVO`.
- **RF-03 Consulta de Saldo y Libro Mayor:** Mostrar pasajes disponibles y registrar cada abono, consumo, reembolso o ajuste en `movimientos_saldo` con clave de idempotencia.
- **RF-04 Recarga Digital SPEI:** Generar órdenes de pago con referencia única y CLABE destino sin carga de imágenes, soportar conciliación bancaria idempotente y consulta de estados (`PENDIENTE`, `CONFIRMADO`, `RECHAZADO`).
- **RF-05 Rutas, Salidas y Mapa de 36 Asientos:** Administrar el catálogo oficial de **9 rutas BUAP** (`CU-CU2`, `CU2-CU`, `CU-Amalucan`, `CU-CAPU`, `CU-Cuautlancingo`, `CU-Maravillas`, `CU-San Ramón`, `CU-Héroes`, `CU-Tlaxcalancingo`), estados operativos (`DISPONIBLE`, `PROXIMO`, `LLENO`) y mapa visual 2+2 de 36 lugares con selección de asiento libre.
- **RF-06 Boletos QR, Cambios, Cancelación y Abordaje:** Emitir boletos QR firmados con HMAC-SHA256 y versión incremental (`version_qr`), permitir cambio de horario sin doble cobro, cancelación con devolución de pasaje bajo ventanas configurables y validación de abordaje único.
- **RF-07 Panel Operativo Web en Tiempo Real (`/panel`):** Proveer 6 vistas operativas (Métricas en vivo, Dispositivos conectados, Estudiantes y suspensiones, Pagos/SPEI y reportes CSV, Rutas/Horarios/Contingencias, Boletos/Validación QR y Políticas operativas).

### 1.2 Requerimientos No Funcionales (RNF) Verificados
- **RNF-01 Integridad ACID y Concurrencia:** Candados transaccionales y restricciones únicas en SQLite WAL (`uq_salida_asiento`, `uq_salida_matricula`, `ck_usuario_pasajes_no_negativos`) validados con pruebas concurrentes de 10 peticiones simultáneas.
- **RNF-02 Seguridad:** Contraseñas con `bcrypt`, tokens JWT firmados, códigos QR firmados con HMAC-SHA256, rate limiting HTTP `429`, límite de carga HTTP `413`, cabeceras de seguridad (CSP/XSS), protección contra CSV Formula Injection y bloqueo inmediato de cuentas suspendidas.
- **RNF-03 Compatibilidad Móvil:** Android 7.0 (API 24) hasta Android 17 (API 37), diseño responsivo (`safeDrawingPadding()` + scroll adaptable) probado en teléfonos y tablet.
- **RNF-04 Rendimiento de Pruebas y Respuesta:** 89 pruebas unitarias Android en `1.675 s` y respuesta de API local en milisegundos con actualizaciones push por WebSocket (`/ws/ocupacion`, `/ws/eventos`).

---

## 2. Arquitectura del Sistema (Cliente–Servidor Orientada a Eventos)

```mermaid
flowchart TB
    subgraph Android["Cliente Móvil Android (Kotlin + Jetpack Compose + MVVM)"]
        UI["7 Pantallas Compose\n(Ingreso, Registro, Inicio, Recarga,\nPagos, Rutas/Mapa 36, Boletos QR)"]
        VM["ViewModels + StateFlow\n(Ingreso, Registro, Inicio, Pagos, Rutas, Boletos)"]
        NET["ClienteApiStu + GestorSesionStu (JWT)\n+ ConfiguracionServidorStu"]
        UI --> VM --> NET
    end

    subgraph Web["Panel Operativo Web (/panel)"]
        PANEL["6 Vistas Modulares HTML/CSS/JS\n(Métricas, Rutas, Pagos, Boletos/QR,\nEstudiantes, Dispositivos)"]
    end

    subgraph Backend["Servidor-STU-BUAP (Python 3.13 + FastAPI)"]
        API["42 Endpoints REST /api/v1/*\n+ WebSockets /ws/eventos y /ws/ocupacion"]
        SEC["Seguridad: JWT, bcrypt, HMAC-SHA256 QR,\nRate Limit 429, Validadores BICEP/CORRECT"]
        SVC["Capa de Servicios ACID\n(Auth, Pagos, Rutas, Boletos, Abordaje)"]
        BUS["Bus de Eventos Pub/Sub +\nGestor de Dispositivos en Vivo"]
        API --> SEC --> SVC
        SVC --> BUS
        BUS -.-> API
    end

    DB[("Base de Datos SQLite WAL\n(SQLAlchemy 2.0 Async — 12 tablas ACID)")]

    NET <-->|"HTTPS / JSON + JWT + WS\n(LAN / Emulador / Cloudflare Tunnel)"| API
    PANEL <-->|"HTTP / JSON + WS Admin"| API
    SVC <--> DB
```

---

## 3. Modelo Entidad–Relación de la Base de Datos (`servidor/modelos/entidades.py`)

```mermaid
erDiagram
    USUARIOS ||--o{ CORREOS_ALIAS : "tiene alias"
    USUARIOS ||--o{ ORDENES_PAGO : "genera"
    USUARIOS ||--o{ MOVIMIENTOS_SALDO : "registra libro mayor"
    USUARIOS ||--o{ BOLETOS : "posee"
    RUTAS ||--o{ SALIDAS : "programa"
    SALIDAS ||--o{ BOLETOS : "atiende"
    SALIDAS ||--o{ OCUPACION_ASIENTOS : "bloquea 1..36"
    BOLETOS ||--o| OCUPACION_ASIENTOS : "ocupa"
    BOLETOS ||--o{ CAMBIOS_BOLETO : "registra rotación QR"
    BOLETOS ||--o{ VALIDACIONES_ABORDAJE : "audita escaneo"

    USUARIOS {
        int id PK
        string matricula UK
        string correo UK
        string nombre
        int pasajes_disponibles "CHECK >= 0"
        string rol
        string estado
    }
    ORDENES_PAGO {
        string id PK
        int usuario_id FK
        int cantidad_pasajes
        float monto_total
        string referencia_bancaria UK
        string estado
    }
    SALIDAS {
        string id PK
        string ruta_id FK
        string hora_salida
        string anden
        int capacidad "default 36"
        string estado_base
    }
    BOLETOS {
        string id PK
        int usuario_id FK
        string salida_id FK
        int asiento_actual
        string estado
        int version_qr
        int cambios_realizados
    }
    OCUPACION_ASIENTOS {
        int id PK
        string salida_id FK "UQ con numero_asiento y matricula"
        int numero_asiento "1..36"
        string matricula_titular
        string boleto_id FK
    }
```

*Tablas auxiliares adicionales:* `politicas_stu` (configuración operativa en vivo) y `eventos_sistema` (bitácora persistente para el Panel Operativo).

---

## 4. Diagrama de Secuencia — Flujo Crítico (Recarga SPEI → Reserva de Asiento → Abordaje QR)

```mermaid
sequenceDiagram
    actor Est as Estudiante (App Android)
    participant API as Servidor FastAPI (ACID)
    participant DB as SQLite WAL
    actor Op as Operador (/panel)

    Est->>API: POST /api/v1/pagos/ordenes (3 pasajes SPEI)
    API->>DB: Crea OrdenPago (PENDIENTE) + referencia única
    API-->>Est: Referencia SPEI y CLABE
    Op->>API: POST /api/v1/admin/pagos/conciliar (o Webhook bancario)
    API->>DB: Transacción ACID: Orden=CONFIRMADO + MovimientoSaldo(+3)
    API-->>Est: Evento WS + Saldo actualizado (3 pasajes)
    Est->>API: POST /api/v1/boletos/reservar (salida_id, asiento=12)
    API->>DB: Verifica saldo >= 1, inserta OcupacionAsiento(UQ), descuenta 1 pasaje, crea Boleto QR v1
    API-->>Est: Boleto digital + firma HMAC-SHA256
    Est->>Op: Muestra código QR al abordar
    Op->>API: POST /api/v1/admin/abordaje/validar (payload QR)
    API->>DB: Valida firma HMAC, versión QR y salida; marca Boleto=UTILIZADO
    API-->>Op: Abordaje PERMITIDO (bloquea reutilización)
```

---

## 5. Navegación Móvil y Evolución de Prototipos e Interfaces

```mermaid
flowchart LR
    ING["PantallaIngreso\n(HU-01)"] <--> REG["PantallaRegistro\n(HU-01.1 — 5 campos)"]
    ING -->|"JWT válido"| INI["PantallaInicioStu\n(HU-02 — Saldo y Menú)"]
    INI --> REC["PantallaRecargaPasajes\n(HU-03/04 SPEI)"]
    REC <--> PAG["PantallaEstadoPagos\n(HU-05)"]
    INI --> PAG
    INI --> RUT["PantallaRutasSalidas\n+ MapaAsientosAutobus 2+2\n(HU-06)"]
    RUT -->|"Sin saldo"| REC
    RUT -->|"Reserva exitosa"| BOL["PantallaMisBoletos\n(HU-07/09/10 QR + Cambio/Cancel)"]
    INI --> BOL
    INI -->|"Configuración"| CFG["DialogoConfiguracionServidor\n(LAN / Emulador / Túnel)"]
```

### Evolución Cronológica de Interfaces (Sprints 1 → 3 → MVP Final)
| Etapa | Interfaz / Prototipo | Cambios y Decisiones de Diseño |
| :--- | :--- | :--- |
| **Sprint 1 (Oct 2026)** | Prototipo de baja fidelidad en Figma (`Pantalla 1: Ingreso`) + validadores CLI en JS/Node. | Definición de identidad institucional BUAP (azul marino `#003B5C` / cian `#00A9E0`) y validación inicial de correo + matrícula. |
| **Sprint 2 (Nov 2026)** | Migración a **Android Jetpack Compose MVVM** (`PantallaIngreso`, `PantallaRegistro`, `PantallaPerfil` provisional). | Separación de flujo Login ↔ Registro (**Flujo B** con precarga de credenciales desde aviso PF18), captura de `Nombre(s)` y `Apellidos`, y migración de contraseña fija `DDMMAA` a contraseña segura de 8–20 caracteres. |
| **Sprint 3 (20 Nov 2026)** | `PantallaInicioStu` (HU-02) + `PantallaRutasSalidas` + `MapaAsientosAutobus` 2+2 de 36 lugares (HU-06). | Sustitución de pantalla provisional por Home oficial con 4 accesos + aviso de saldo `0`; menús desplegables compactos y leyenda visual de asientos en tiempo real. |
| **Cierre MVP (25–27 Nov 2026)** | Integración completa con servidor: `PantallaRecargaPasajes`, `PantallaEstadoPagos`, `PantallaMisBoletos` (QR + cambio/cancelación), `DialogoConfiguracionServidor` y **Panel Operativo Web (`/panel`) de 6 vistas**. | Eliminación de referencias técnicas (`HU-XX`) de la UI final para lenguaje amigable al usuario, selección interactiva de asiento específico y soporte de horarios en formato AM/PM. |
