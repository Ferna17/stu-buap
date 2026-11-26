package mx.buap.stu.network

import com.google.gson.Gson
import com.google.gson.JsonArray
import com.google.gson.JsonElement
import com.google.gson.JsonObject
import com.google.gson.JsonParser
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import mx.buap.stu.data.BoletoStu
import mx.buap.stu.data.CatalogoPagosStu
import mx.buap.stu.data.MetodoPagoStu
import mx.buap.stu.data.MovimientoSaldoStu
import mx.buap.stu.data.OpcionesCambioStu
import mx.buap.stu.data.OrdenPagoStu
import mx.buap.stu.data.PrevisualizacionCancelacionStu
import mx.buap.stu.data.ResultadoLogin
import mx.buap.stu.data.ResultadoOperacionStu
import mx.buap.stu.data.ResultadoRegistro
import mx.buap.stu.data.UsuarioSTU
import mx.buap.stu.rutas.CAPACIDAD_AUTOBUS_STU
import mx.buap.stu.rutas.EstadoSalida
import mx.buap.stu.rutas.ReservaSalida
import mx.buap.stu.rutas.ResultadoReservaSalida
import mx.buap.stu.rutas.RutaStu
import mx.buap.stu.rutas.SalidaAutobus
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.URLEncoder
import java.net.UnknownHostException
import java.util.concurrent.TimeUnit

data class ResultadoSaludServidor(
    val ok: Boolean,
    val mensaje: String,
    val servicio: String = "",
    val version: String = "",
    val latenciaMs: Long = 0
)

data class ResultadoLoginRemoto(
    val resultado: ResultadoLogin,
    val token: String? = null
)

data class ResultadoPerfilRemoto(
    val ok: Boolean,
    val mensaje: String = "",
    val usuario: UsuarioSTU? = null,
    val movimientos: List<MovimientoSaldoStu> = emptyList(),
    val sesionExpirada: Boolean = false
)

data class ResultadoReservaRemota(
    val resultado: ResultadoReservaSalida,
    val boleto: BoletoStu? = null,
    val pasajesDisponibles: Int? = null,
    val sesionExpirada: Boolean = false
)

/**
 * Cliente REST HTTP/HTTPS para comunicarse con el servidor FastAPI del STU BUAP.
 * Libre de dependencias Android directas para permitir pruebas unitarias JVM con MockWebServer.
 */
class ClienteApiStu(
    private val proveedorUrlBase: () -> String,
    private val proveedorToken: () -> String?,
    private val proveedorDispositivoId: () -> String = { "android-stu-cliente" },
    private val proveedorModelo: () -> String = { "App Android STU" },
    private val clienteHttp: OkHttpClient = crearClienteHttpDefecto()
) {
    companion object {
        private val TIPO_JSON = "application/json; charset=utf-8".toMediaType()
        private val gson = Gson()

        fun crearClienteHttpDefecto(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .writeTimeout(15, TimeUnit.SECONDS)
            .build()
    }

    private data class RespuestaCruda(
        val codigo: Int,
        val cuerpo: String,
        val json: JsonObject?
    )

    private fun construirUrl(rutaRelativa: String): String {
        val base = proveedorUrlBase().trim().trimEnd('/')
        val ruta = if (rutaRelativa.startsWith("/")) rutaRelativa else "/$rutaRelativa"
        return "$base$ruta"
    }

    private fun codificarQuery(valor: String): String =
        URLEncoder.encode(valor, Charsets.UTF_8.name())

    private fun ejecutarPeticion(
        metodo: String,
        rutaRelativa: String,
        cuerpoJson: JsonObject? = null,
        incluirAuth: Boolean = true,
        urlBaseOverride: String? = null,
        clientePersonalizado: OkHttpClient? = null
    ): RespuestaCruda {
        val base = (urlBaseOverride ?: proveedorUrlBase()).trim().trimEnd('/')
        val ruta = if (rutaRelativa.startsWith("/")) rutaRelativa else "/$rutaRelativa"
        val constructor = Request.Builder()
            .url("$base$ruta")
            .header("Accept", "application/json")
            .header("X-Dispositivo-Id", proveedorDispositivoId())
            .header("X-Dispositivo-Modelo", proveedorModelo())

        if (incluirAuth) {
            proveedorToken()?.takeIf { it.isNotBlank() }?.let { token ->
                constructor.header("Authorization", "Bearer $token")
            }
        }

        val body = when (metodo) {
            "POST", "PUT", "PATCH" -> (cuerpoJson?.toString() ?: "{}").toRequestBody(TIPO_JSON)
            else -> null
        }

        constructor.method(metodo, body)

        val clienteUsado = clientePersonalizado ?: clienteHttp
        clienteUsado.newCall(constructor.build()).execute().use { respuesta ->
            val texto = respuesta.body?.string().orEmpty()
            val obj = runCatching {
                val parsed = JsonParser.parseString(texto)
                if (parsed.isJsonObject) parsed.asJsonObject else null
            }.getOrNull()
            return RespuestaCruda(
                codigo = respuesta.code,
                cuerpo = texto,
                json = obj
            )
        }
    }

    private fun traducirErrorRed(error: Throwable): String = when (error) {
        is SocketTimeoutException ->
            "El servidor tardó demasiado en responder. Verifica que esté encendido e intenta de nuevo."
        is ConnectException ->
            "No se pudo conectar al servidor. Revisa la IP/URL, el puerto 8000 o que tu servidor esté activo."
        is UnknownHostException ->
            "No se encontró la dirección del servidor. Verifica tu conexión o la URL configurada."
        is IllegalArgumentException ->
            "La dirección del servidor no tiene un formato válido (usa http://... o https://...)."
        is IOException ->
            "Error de comunicación con el servidor: ${error.message ?: "conexión interrumpida"}."
        else ->
            error.message ?: "Error inesperado al comunicarse con el servidor."
    }

    private fun extraerMensajeError(respuesta: RespuestaCruda, defecto: String): String {
        val json = respuesta.json
        val msg = json?.str("mensaje") ?: json?.str("detail") ?: run {
            val detalleLista = json?.arr("detail")
            val primero = detalleLista?.firstOrNull()?.takeIf { it.isJsonObject }?.asJsonObject
            primero?.str("msg")
        }
        if (!msg.isNullOrBlank()) return msg
        return when (respuesta.codigo) {
            401 -> "Tu sesión expiró o no está autorizada. Inicia sesión nuevamente."
            403 -> "No tienes permiso para realizar esta acción."
            429 -> "Demasiadas peticiones seguidas. Espera unos segundos e intenta de nuevo."
            in 500..599 -> "El servidor presentó un error interno (${respuesta.codigo})."
            else -> defecto
        }
    }

    suspend fun verificarSalud(): ResultadoSaludServidor =
        verificarSaludEnUrl(proveedorUrlBase(), timeoutMs = 6000L)

    suspend fun verificarSaludEnUrl(
        urlBasePrueba: String,
        timeoutMs: Long = 3500L
    ): ResultadoSaludServidor = withContext(Dispatchers.IO) {
        val t0 = System.nanoTime()
        try {
            val clienteRapido = clienteHttp.newBuilder()
                .connectTimeout(timeoutMs, TimeUnit.MILLISECONDS)
                .readTimeout(timeoutMs, TimeUnit.MILLISECONDS)
                .build()
            val resp = ejecutarPeticion(
                metodo = "GET",
                rutaRelativa = "/salud",
                incluirAuth = false,
                urlBaseOverride = urlBasePrueba,
                clientePersonalizado = clienteRapido
            )
            val latencia = ((System.nanoTime() - t0) / 1_000_000L).coerceAtLeast(1L)
            val json = resp.json
            val ok = resp.codigo in 200..299 && (json?.bool("ok") == true)
            if (ok) {
                val servicio = json.str("servicio").orEmpty()
                val version = json.str("version").orEmpty()
                ResultadoSaludServidor(
                    ok = true,
                    mensaje = "Conectado en $latencia ms • $servicio v$version",
                    servicio = servicio,
                    version = version,
                    latenciaMs = latencia
                )
            } else {
                ResultadoSaludServidor(
                    ok = false,
                    mensaje = "El servidor respondió con código HTTP ${resp.codigo}.",
                    latenciaMs = latencia
                )
            }
        } catch (t: Throwable) {
            ResultadoSaludServidor(
                ok = false,
                mensaje = traducirErrorRed(t)
            )
        }
    }

    suspend fun iniciarSesion(
        correo: String,
        matricula: String,
        contrasena: String
    ): ResultadoLoginRemoto = withContext(Dispatchers.IO) {
        try {
            val payload = JsonObject().apply {
                addProperty("correo", correo)
                addProperty("matricula", matricula)
                addProperty("contrasena", contrasena)
            }
            val resp = ejecutarPeticion("POST", "/api/v1/autenticacion/ingresar", payload, incluirAuth = false)
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val token = json.str("token")
                val usuario = parsearUsuario(json.obj("usuario"), contrasena)
                ResultadoLoginRemoto(
                    resultado = ResultadoLogin(
                        ok = true,
                        mensaje = json.str("mensaje") ?: "¡Acceso concedido! Bienvenido al STU BUAP",
                        usuario = usuario
                    ),
                    token = token
                )
            } else {
                ResultadoLoginRemoto(
                    resultado = ResultadoLogin(
                        ok = false,
                        campoError = json?.str("campoError"),
                        mensaje = extraerMensajeError(resp, "No se pudo iniciar sesión"),
                        puedeRegistrarse = json?.bool("puedeRegistrarse") == true
                    )
                )
            }
        } catch (t: Throwable) {
            ResultadoLoginRemoto(
                resultado = ResultadoLogin(
                    ok = false,
                    mensaje = traducirErrorRed(t)
                )
            )
        }
    }

    suspend fun registrarEstudiante(
        nombres: String,
        apellidos: String,
        correo: String,
        matricula: String,
        contrasena: String
    ): ResultadoRegistro = withContext(Dispatchers.IO) {
        try {
            val payload = JsonObject().apply {
                addProperty("nombres", nombres)
                addProperty("apellidos", apellidos)
                addProperty("correo", correo)
                addProperty("matricula", matricula)
                addProperty("contrasena", contrasena)
            }
            val resp = ejecutarPeticion("POST", "/api/v1/autenticacion/registrar", payload, incluirAuth = false)
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val usuario = parsearUsuario(json.obj("usuario"), contrasena)
                ResultadoRegistro(
                    ok = true,
                    mensaje = json.str("mensaje") ?: "Registro exitoso",
                    usuario = usuario
                )
            } else {
                ResultadoRegistro(
                    ok = false,
                    campoError = json?.str("campoError"),
                    mensaje = extraerMensajeError(resp, "No se pudo completar el registro")
                )
            }
        } catch (t: Throwable) {
            ResultadoRegistro(
                ok = false,
                mensaje = traducirErrorRed(t)
            )
        }
    }

    suspend fun obtenerPerfil(): ResultadoPerfilRemoto = withContext(Dispatchers.IO) {
        try {
            val resp = ejecutarPeticion("GET", "/api/v1/usuarios/perfil")
            val json = resp.json
            if (resp.codigo == 401) {
                return@withContext ResultadoPerfilRemoto(
                    ok = false,
                    mensaje = extraerMensajeError(resp, "Sesión expirada"),
                    sesionExpirada = true
                )
            }
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val usuario = parsearUsuario(json.obj("usuario"))
                val movimientos = json.arr("movimientos")?.mapNotNull { elem ->
                    if (!elem.isJsonObject) return@mapNotNull null
                    val m = elem.asJsonObject
                    MovimientoSaldoStu(
                        id = m.int("id") ?: 0,
                        tipo = m.str("tipo").orEmpty(),
                        variacion = m.int("variacion") ?: 0,
                        saldoResultante = m.int("saldoResultante") ?: 0,
                        referenciaId = m.str("referenciaId"),
                        descripcion = m.str("descripcion").orEmpty(),
                        creadoEn = m.str("creadoEn").orEmpty()
                    )
                }.orEmpty()
                ResultadoPerfilRemoto(
                    ok = usuario != null,
                    usuario = usuario,
                    movimientos = movimientos
                )
            } else {
                ResultadoPerfilRemoto(
                    ok = false,
                    mensaje = extraerMensajeError(resp, "No se pudo actualizar el perfil")
                )
            }
        } catch (t: Throwable) {
            ResultadoPerfilRemoto(
                ok = false,
                mensaje = traducirErrorRed(t)
            )
        }
    }

    suspend fun obtenerRutas(): Result<List<RutaStu>> = withContext(Dispatchers.IO) {
        try {
            val resp = ejecutarPeticion("GET", "/api/v1/rutas")
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val rutas = json.arr("rutas")?.mapNotNull { elem ->
                    if (!elem.isJsonObject) return@mapNotNull null
                    val r = elem.asJsonObject
                    val id = r.str("id") ?: return@mapNotNull null
                    RutaStu(
                        id = id,
                        nombre = r.str("nombre") ?: id,
                        origen = r.str("origen").orEmpty(),
                        destino = r.str("destino").orEmpty()
                    )
                }.orEmpty()
                Result.success(rutas)
            } else {
                Result.failure(IllegalStateException(extraerMensajeError(resp, "No se pudieron obtener las rutas")))
            }
        } catch (t: Throwable) {
            Result.failure(IllegalStateException(traducirErrorRed(t), t))
        }
    }

    suspend fun obtenerSalidas(
        rutaId: String? = null,
        matricula: String? = null
    ): Result<List<SalidaAutobus>> = withContext(Dispatchers.IO) {
        try {
            val params = mutableListOf("incluir_mapa=true")
            rutaId?.takeIf { it.isNotBlank() }?.let { params.add("ruta_id=${codificarQuery(it)}") }
            matricula?.takeIf { it.isNotBlank() }?.let { params.add("matricula=${codificarQuery(it)}") }
            val resp = ejecutarPeticion("GET", "/api/v1/salidas?${params.joinToString("&")}")
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val salidas = json.arr("salidas")?.mapNotNull { elem ->
                    if (!elem.isJsonObject) return@mapNotNull null
                    parsearSalida(elem.asJsonObject, matricula)
                }.orEmpty()
                Result.success(salidas)
            } else {
                Result.failure(IllegalStateException(extraerMensajeError(resp, "No se pudieron obtener las salidas")))
            }
        } catch (t: Throwable) {
            Result.failure(IllegalStateException(traducirErrorRed(t), t))
        }
    }

    suspend fun reservarBoleto(
        salidaId: String,
        matriculaActual: String,
        asientoSolicitado: Int? = null
    ): ResultadoReservaRemota = withContext(Dispatchers.IO) {
        try {
            val payload = JsonObject().apply {
                addProperty("salidaId", salidaId)
                if (asientoSolicitado != null) {
                    addProperty("asiento", asientoSolicitado)
                }
            }
            val resp = ejecutarPeticion("POST", "/api/v1/boletos/reservar", payload)
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val boletoObj = json.obj("boleto")
                val boleto = parsearBoleto(boletoObj)
                val matriculaBoleto = boletoObj?.str("matricula") ?: matriculaActual
                val reserva = boleto?.let {
                    ReservaSalida(
                        salidaId = it.salidaId,
                        nombreRuta = it.nombreRuta,
                        horaSalida = it.horaSalida,
                        anden = it.anden,
                        asientoAsignado = it.asiento ?: 0,
                        matriculaEstudiante = matriculaBoleto
                    )
                }
                ResultadoReservaRemota(
                    resultado = ResultadoReservaSalida(
                        ok = true,
                        mensaje = json.str("mensaje") ?: "Salida confirmada",
                        redirigirARecarga = false,
                        reserva = reserva
                    ),
                    boleto = boleto,
                    pasajesDisponibles = json.int("pasajesDisponibles")
                )
            } else {
                ResultadoReservaRemota(
                    resultado = ResultadoReservaSalida(
                        ok = false,
                        mensaje = extraerMensajeError(resp, "No se pudo confirmar la salida"),
                        redirigirARecarga = json?.bool("redirigirARecarga") == true
                    ),
                    sesionExpirada = resp.codigo == 401
                )
            }
        } catch (t: Throwable) {
            ResultadoReservaRemota(
                resultado = ResultadoReservaSalida(
                    ok = false,
                    mensaje = traducirErrorRed(t)
                )
            )
        }
    }

    suspend fun obtenerMetodosPago(): Result<CatalogoPagosStu> = withContext(Dispatchers.IO) {
        try {
            val resp = ejecutarPeticion("GET", "/api/v1/pagos/metodos")
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val metodos = json.arr("metodos")?.mapNotNull { elem ->
                    if (!elem.isJsonObject) return@mapNotNull null
                    val m = elem.asJsonObject
                    MetodoPagoStu(
                        id = m.str("id").orEmpty(),
                        nombre = m.str("nombre").orEmpty(),
                        disponible = m.bool("disponible") == true,
                        descripcion = m.str("descripcion").orEmpty()
                    )
                }.orEmpty()
                Result.success(
                    CatalogoPagosStu(
                        precioUnitario = json.dbl("precioUnitario") ?: 5.0,
                        maxPasajesRecarga = json.int("maxPasajesRecarga") ?: 20,
                        metodos = metodos
                    )
                )
            } else {
                Result.failure(IllegalStateException(extraerMensajeError(resp, "No se pudieron cargar los métodos de pago")))
            }
        } catch (t: Throwable) {
            Result.failure(IllegalStateException(traducirErrorRed(t), t))
        }
    }

    suspend fun crearOrdenPago(
        cantidadPasajes: Int,
        metodoPago: String = "SPEI"
    ): ResultadoOperacionStu<OrdenPagoStu> = withContext(Dispatchers.IO) {
        try {
            val payload = JsonObject().apply {
                addProperty("cantidadPasajes", cantidadPasajes)
                addProperty("metodoPago", metodoPago)
            }
            val resp = ejecutarPeticion("POST", "/api/v1/pagos/ordenes", payload)
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val orden = parsearOrdenPago(json.obj("orden"))
                ResultadoOperacionStu(
                    ok = orden != null,
                    mensaje = json.str("mensaje") ?: "Orden generada",
                    datos = orden
                )
            } else {
                ResultadoOperacionStu(
                    ok = false,
                    mensaje = extraerMensajeError(resp, "No se pudo generar la orden de recarga")
                )
            }
        } catch (t: Throwable) {
            ResultadoOperacionStu(ok = false, mensaje = traducirErrorRed(t))
        }
    }

    suspend fun listarOrdenesPago(): Result<List<OrdenPagoStu>> = withContext(Dispatchers.IO) {
        try {
            val resp = ejecutarPeticion("GET", "/api/v1/pagos/ordenes")
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val ordenes = json.arr("ordenes")?.mapNotNull { elem ->
                    if (!elem.isJsonObject) return@mapNotNull null
                    parsearOrdenPago(elem.asJsonObject)
                }.orEmpty()
                Result.success(ordenes)
            } else {
                Result.failure(IllegalStateException(extraerMensajeError(resp, "No se pudo consultar el historial de pagos")))
            }
        } catch (t: Throwable) {
            Result.failure(IllegalStateException(traducirErrorRed(t), t))
        }
    }

    suspend fun listarBoletos(): Result<List<BoletoStu>> = withContext(Dispatchers.IO) {
        try {
            val resp = ejecutarPeticion("GET", "/api/v1/boletos?incluir_qr=true")
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val boletos = json.arr("boletos")?.mapNotNull { elem ->
                    if (!elem.isJsonObject) return@mapNotNull null
                    parsearBoleto(elem.asJsonObject)
                }.orEmpty()
                Result.success(boletos)
            } else {
                Result.failure(IllegalStateException(extraerMensajeError(resp, "No se pudieron obtener tus boletos")))
            }
        } catch (t: Throwable) {
            Result.failure(IllegalStateException(traducirErrorRed(t), t))
        }
    }

    suspend fun obtenerOpcionesCambio(
        boletoId: String,
        matriculaActual: String?
    ): Result<OpcionesCambioStu> = withContext(Dispatchers.IO) {
        try {
            val resp = ejecutarPeticion("GET", "/api/v1/boletos/${codificarQuery(boletoId)}/opciones-cambio")
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                val alternativas = json.arr("salidasAlternativas")?.mapNotNull { elem ->
                    if (!elem.isJsonObject) return@mapNotNull null
                    parsearSalida(elem.asJsonObject, matriculaActual)
                }.orEmpty()
                Result.success(
                    OpcionesCambioStu(
                        elegible = json.bool("elegible") == true,
                        motivo = json.str("motivo").orEmpty(),
                        cambiosRestantes = json.int("cambiosRestantes") ?: 0,
                        salidasAlternativas = alternativas
                    )
                )
            } else {
                Result.failure(IllegalStateException(extraerMensajeError(resp, "No se pudieron consultar opciones de cambio")))
            }
        } catch (t: Throwable) {
            Result.failure(IllegalStateException(traducirErrorRed(t), t))
        }
    }

    suspend fun cambiarSalidaBoleto(
        boletoId: String,
        nuevaSalidaId: String
    ): ResultadoOperacionStu<BoletoStu> = withContext(Dispatchers.IO) {
        try {
            val payload = JsonObject().apply {
                addProperty("nuevaSalidaId", nuevaSalidaId)
            }
            val resp = ejecutarPeticion("POST", "/api/v1/boletos/${codificarQuery(boletoId)}/cambiar", payload)
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                ResultadoOperacionStu(
                    ok = true,
                    mensaje = json.str("mensaje") ?: "Horario modificado correctamente",
                    datos = parsearBoleto(json.obj("boleto"))
                )
            } else {
                ResultadoOperacionStu(
                    ok = false,
                    mensaje = extraerMensajeError(resp, "No se pudo cambiar la salida del boleto")
                )
            }
        } catch (t: Throwable) {
            ResultadoOperacionStu(ok = false, mensaje = traducirErrorRed(t))
        }
    }

    suspend fun previsualizarCancelacion(boletoId: String): Result<PrevisualizacionCancelacionStu> =
        withContext(Dispatchers.IO) {
            try {
                val resp = ejecutarPeticion(
                    "GET",
                    "/api/v1/boletos/${codificarQuery(boletoId)}/previsualizar-cancelacion"
                )
                val json = resp.json
                if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                    val consecuencias = json.arr("consecuencias")
                        ?.mapNotNull { it.takeIf { e -> e.isJsonPrimitive }?.asString }
                        .orEmpty()
                    Result.success(
                        PrevisualizacionCancelacionStu(
                            elegible = json.bool("elegible") == true,
                            motivo = json.str("motivo").orEmpty(),
                            minutosRestantesSalida = json.int("minutosRestantesSalida"),
                            minMinutosRequeridos = json.int("minMinutosRequeridos") ?: 30,
                            pasajesARecuperar = json.int("pasajesARecuperar") ?: 0,
                            consecuencias = consecuencias
                        )
                    )
                } else {
                    Result.failure(IllegalStateException(extraerMensajeError(resp, "No se pudo evaluar la cancelación")))
                }
            } catch (t: Throwable) {
                Result.failure(IllegalStateException(traducirErrorRed(t), t))
            }
        }

    suspend fun cancelarBoleto(
        boletoId: String,
        motivo: String = "Cancelación solicitada desde la app móvil"
    ): ResultadoOperacionStu<BoletoStu> = withContext(Dispatchers.IO) {
        try {
            val payload = JsonObject().apply {
                addProperty("motivo", motivo)
            }
            val resp = ejecutarPeticion("POST", "/api/v1/boletos/${codificarQuery(boletoId)}/cancelar", payload)
            val json = resp.json
            if (resp.codigo in 200..299 && json?.bool("ok") == true) {
                ResultadoOperacionStu(
                    ok = true,
                    mensaje = json.str("mensaje") ?: "Boleto cancelado",
                    datos = parsearBoleto(json.obj("boleto")),
                    pasajesDisponibles = json.int("pasajesDisponibles")
                )
            } else {
                ResultadoOperacionStu(
                    ok = false,
                    mensaje = extraerMensajeError(resp, "No se pudo cancelar el boleto")
                )
            }
        } catch (t: Throwable) {
            ResultadoOperacionStu(ok = false, mensaje = traducirErrorRed(t))
        }
    }

    suspend fun enviarLatidoDispositivo(pantallaActual: String) = withContext(Dispatchers.IO) {
        if (proveedorToken().isNullOrBlank()) return@withContext
        runCatching {
            val payload = JsonObject().apply {
                addProperty("dispositivoId", proveedorDispositivoId())
                addProperty("modelo", proveedorModelo())
                addProperty("pantallaActual", pantallaActual.take(80))
            }
            ejecutarPeticion("POST", "/api/v1/dispositivos/latido", payload)
        }
    }

    private fun parsearUsuario(obj: JsonObject?, contrasenaLocal: String = ""): UsuarioSTU? {
        if (obj == null) return null
        val correo = obj.str("correo") ?: return null
        val matricula = obj.str("matricula") ?: return null
        return UsuarioSTU(
            correo = correo,
            matricula = matricula,
            contrasena = contrasenaLocal,
            nombre = obj.str("nombre") ?: "Estudiante STU",
            pasajesDisponibles = obj.int("pasajesDisponibles") ?: 0,
            estado = obj.str("estado") ?: "ACTIVO"
        )
    }

    private fun parsearSalida(obj: JsonObject, matriculaActual: String?): SalidaAutobus? {
        val id = obj.str("id") ?: return null
        val rutaId = obj.str("rutaId") ?: return null
        val estadoTexto = obj.str("estadoActual") ?: obj.str("estadoBase") ?: "DISPONIBLE"
        val estadoBase = when (estadoTexto.uppercase()) {
            "PROXIMO" -> EstadoSalida.PROXIMO
            "LLENO" -> EstadoSalida.LLENO
            "FINALIZADA" -> EstadoSalida.FINALIZADA
            "CANCELADA" -> EstadoSalida.CANCELADA
            "SUSPENDIDA" -> EstadoSalida.SUSPENDIDA
            else -> EstadoSalida.DISPONIBLE
        }

        val ocupacion = linkedMapOf<Int, String>()
        val mapaJson = obj.arr("mapaAsientos")
        if (mapaJson != null) {
            val matriculaLimpia = matriculaActual?.trim()?.takeIf { it.isNotEmpty() } ?: "MI_ASIENTO"
            for (elem in mapaJson) {
                if (!elem.isJsonObject) continue
                val asiento = elem.asJsonObject
                val numero = asiento.int("numero") ?: continue
                if (numero !in 1..CAPACIDAD_AUTOBUS_STU) continue
                when (asiento.str("estado")?.uppercase()) {
                    "MI_ASIENTO" -> ocupacion[numero] = matriculaLimpia
                    "OCUPADO" -> ocupacion[numero] = "OCUPADO_$numero"
                }
            }
        } else {
            val totalOcupados = (obj.int("totalOcupados") ?: 0).coerceIn(0, CAPACIDAD_AUTOBUS_STU)
            val miAsiento = obj.int("miAsiento")
            val matriculaLimpia = matriculaActual?.trim()?.takeIf { it.isNotEmpty() } ?: "MI_ASIENTO"
            if (miAsiento != null && miAsiento in 1..CAPACIDAD_AUTOBUS_STU) {
                ocupacion[miAsiento] = matriculaLimpia
            }
            var agregados = ocupacion.size
            var num = 1
            while (agregados < totalOcupados && num <= CAPACIDAD_AUTOBUS_STU) {
                if (!ocupacion.containsKey(num)) {
                    ocupacion[num] = "OCUPADO_$num"
                    agregados++
                }
                num++
            }
        }

        return SalidaAutobus(
            id = id,
            rutaId = rutaId,
            nombreRuta = obj.str("nombreRuta") ?: rutaId,
            horaSalida = obj.str("horaSalida") ?: "",
            anden = obj.str("anden") ?: "",
            estadoBase = estadoBase,
            asientosOcupadosPorMatricula = ocupacion
        )
    }

    private fun parsearOrdenPago(obj: JsonObject?): OrdenPagoStu? {
        if (obj == null) return null
        val id = obj.str("id") ?: return null
        return OrdenPagoStu(
            id = id,
            cantidadPasajes = obj.int("cantidadPasajes") ?: 0,
            precioUnitario = obj.dbl("precioUnitario") ?: 5.0,
            montoTotal = obj.dbl("montoTotal") ?: 0.0,
            metodoPago = obj.str("metodoPago") ?: "SPEI",
            referenciaBancaria = obj.str("referenciaBancaria") ?: "",
            clabeDestino = obj.str("clabeDestino") ?: "",
            estado = obj.str("estado") ?: "PENDIENTE",
            motivoRechazo = obj.str("motivoRechazo"),
            instrucciones = obj.str("instrucciones").orEmpty(),
            creadoEn = obj.str("creadoEn").orEmpty(),
            confirmadoEn = obj.str("confirmadoEn")
        )
    }

    private fun parsearBoleto(obj: JsonObject?): BoletoStu? {
        if (obj == null) return null
        val id = obj.str("id") ?: return null
        return BoletoStu(
            id = id,
            salidaId = obj.str("salidaId") ?: "",
            rutaId = obj.str("rutaId") ?: "",
            nombreRuta = obj.str("nombreRuta") ?: "",
            origen = obj.str("origen").orEmpty(),
            destino = obj.str("destino").orEmpty(),
            horaSalida = obj.str("horaSalida") ?: "",
            anden = obj.str("anden") ?: "",
            asiento = obj.int("asiento"),
            estado = obj.str("estado") ?: "CONFIRMADO",
            versionQr = obj.int("versionQr") ?: 1,
            codigoQr = obj.str("codigoQr"),
            imagenQrBase64 = obj.str("imagenQrBase64"),
            cambiosRealizados = obj.int("cambiosRealizados") ?: 0,
            motivoCancelacion = obj.str("motivoCancelacion"),
            creadoEn = obj.str("creadoEn").orEmpty()
        )
    }

    private fun JsonObject.str(clave: String): String? {
        val elem: JsonElement = get(clave) ?: return null
        return if (elem.isJsonNull || !elem.isJsonPrimitive) null else elem.asString
    }

    private fun JsonObject.int(clave: String): Int? {
        val elem = get(clave) ?: return null
        return if (elem.isJsonNull || !elem.isJsonPrimitive) null else runCatching { elem.asInt }.getOrNull()
    }

    private fun JsonObject.dbl(clave: String): Double? {
        val elem = get(clave) ?: return null
        return if (elem.isJsonNull || !elem.isJsonPrimitive) null else runCatching { elem.asDouble }.getOrNull()
    }

    private fun JsonObject.bool(clave: String): Boolean? {
        val elem = get(clave) ?: return null
        return if (elem.isJsonNull || !elem.isJsonPrimitive) null else runCatching { elem.asBoolean }.getOrNull()
    }

    private fun JsonObject.obj(clave: String): JsonObject? {
        val elem = get(clave) ?: return null
        return if (elem.isJsonObject) elem.asJsonObject else null
    }

    private fun JsonObject.arr(clave: String): JsonArray? {
        val elem = get(clave) ?: return null
        return if (elem.isJsonArray) elem.asJsonArray else null
    }
}
