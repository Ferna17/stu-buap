package mx.buap.stu.network

import android.content.Context
import android.content.SharedPreferences
import android.os.Build
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import mx.buap.stu.BuildConfig
import java.util.UUID

/**
 * Modo de operación de la aplicación móvil STU BUAP.
 */
enum class ModoConexionStu {
    SERVIDOR_REMOTO,
    MEMORIA_LOCAL
}

/**
 * Estado observable de la configuración de conectividad hacia el backend FastAPI.
 */
data class EstadoConexionServidor(
    val modo: ModoConexionStu,
    val urlBase: String,
    val dispositivoId: String,
    val modeloDispositivo: String,
    val urlsRecientes: List<String> = emptyList()
)

/**
 * Administra y persiste el servidor activo (Wi-Fi LAN, Emulador, USB, Cloudflare HTTPS o Memoria local)
 * junto con el historial reciente de redes (casa, universidad, túnel Cloudflare) para reconexión ágil.
 * Cuando [context] es nulo (previews y pruebas unitarias/UI offline), inicia en [ModoConexionStu.MEMORIA_LOCAL].
 */
class GestorConfiguracionServidor(
    context: Context? = null
) {
    companion object {
        private const val NOMBRE_PREFS = "stu_buap_conexion"
        private const val CLAVE_MODO = "modo_conexion"
        private const val CLAVE_URL = "url_base_servidor"
        private const val CLAVE_URLS_RECIENTES = "urls_recientes_servidor"
        private const val CLAVE_DISPOSITIVO_ID = "dispositivo_id"
        private const val MAX_URLS_RECIENTES = 5

        const val URL_EMULADOR_DEFECTO = "http://10.0.2.2:8000"
        const val URL_USB_REVERSE = "http://127.0.0.1:8000"

        private val REGEX_ESQUEMA = Regex("^([a-zA-Z][a-zA-Z0-9+.-]*):.*")
        private val REGEX_HOST_PUERTO = Regex("^[a-zA-Z0-9.-]+:\\d+(/.*)?$")
        private val REGEX_URL_EN_TEXTO = Regex("""https?://[^\s<>"')]+""", RegexOption.IGNORE_CASE)
        private val REGEX_CLOUDFLARE_SIN_ESQUEMA = Regex("""[a-zA-Z0-9-]+\.trycloudflare\.com(?:/[^\s<>"')]*)?""", RegexOption.IGNORE_CASE)
        private val REGEX_IPV4_PUERTO = Regex("""\b\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}\b""")
        private val SUFIJOS_RUTA_PANEL = listOf("/panel", "/dashboard", "/salud", "/docs")

        val URL_LAN_COMPILADA: String = normalizarUrlBase(BuildConfig.URL_SERVIDOR_DEFECTO)
        val URL_WIFI_EJEMPLO: String = URL_LAN_COMPILADA

        /**
         * Extrae y normaliza una URL de servidor desde texto pegado (por ejemplo, un mensaje de WhatsApp
         * con el enlace de Cloudflare Tunnel o la salida de iniciar_red_local.bat).
         */
        fun extraerUrlDesdeTexto(textoCrudo: String): String? {
            val texto = textoCrudo.trim()
            if (texto.isEmpty()) return null
            val candidato = REGEX_URL_EN_TEXTO.find(texto)?.value
                ?: REGEX_CLOUDFLARE_SIN_ESQUEMA.find(texto)?.value
                ?: REGEX_IPV4_PUERTO.find(texto)?.value
                ?: texto.lineSequence().firstOrNull { it.isNotBlank() }?.trim()
                ?: return null
            val limpia = candidato.trimEnd('.', ',', ';', ')', ']')
            val normalizada = normalizarUrlBase(limpia)
            return if (limpia.isNotBlank() && (normalizada != URL_EMULADOR_DEFECTO || limpia.contains("10.0.2.2"))) {
                normalizada
            } else {
                null
            }
        }

        private fun quitarSufijosPanel(url: String): String {
            var resultado = url.trimEnd('/')
            for (sufijo in SUFIJOS_RUTA_PANEL) {
                if (resultado.endsWith(sufijo, ignoreCase = true)) {
                    resultado = resultado.dropLast(sufijo.length).trimEnd('/')
                }
            }
            return resultado
        }

        fun normalizarUrlBase(urlCruda: String): String {
            val limpia = urlCruda.trim().trimEnd('/')
            if (limpia.isEmpty() || limpia.any { it.isWhitespace() || it == '\u0000' }) {
                return URL_EMULADOR_DEFECTO
            }
            val conEsquema = when {
                limpia.startsWith("http://", ignoreCase = true) ||
                    limpia.startsWith("https://", ignoreCase = true) -> {
                    val resto = limpia.substringAfter("://")
                    if (resto.isBlank() || resto.startsWith("/")) return URL_EMULADOR_DEFECTO
                    if (limpia.startsWith("http://", ignoreCase = true) &&
                        resto.contains("trycloudflare.com", ignoreCase = true)
                    ) {
                        "https://$resto"
                    } else {
                        limpia
                    }
                }
                REGEX_ESQUEMA.matches(limpia) && !REGEX_HOST_PUERTO.matches(limpia) -> {
                    return URL_EMULADOR_DEFECTO
                }
                limpia.contains("trycloudflare.com", ignoreCase = true) -> "https://$limpia"
                else -> "http://$limpia"
            }
            return quitarSufijosPanel(conEsquema)
        }

        fun esEmuladorAndroid(): Boolean {
            return try {
                val fingerprint = (Build.FINGERPRINT ?: "").lowercase()
                val model = (Build.MODEL ?: "").lowercase()
                val product = (Build.PRODUCT ?: "").lowercase()
                val manufacturer = (Build.MANUFACTURER ?: "").lowercase()
                val hardware = (Build.HARDWARE ?: "").lowercase()
                fingerprint.startsWith("generic") ||
                    fingerprint.startsWith("unknown") ||
                    model.contains("google_sdk") ||
                    model.contains("emulator") ||
                    model.contains("android sdk built for") ||
                    manufacturer.contains("genymotion") ||
                    product.contains("sdk_gphone") ||
                    product.contains("emulator") ||
                    hardware.contains("goldfish") ||
                    hardware.contains("ranchu")
            } catch (_: Throwable) {
                false
            }
        }

        fun resolverUrlInicialPorDefecto(): String {
            return when {
                URL_LAN_COMPILADA.startsWith("https://", ignoreCase = true) -> URL_LAN_COMPILADA
                esEmuladorAndroid() -> URL_EMULADOR_DEFECTO
                else -> URL_LAN_COMPILADA
            }
        }

        fun construirModeloSeguro(): String {
            return try {
                val fabricante = (Build.MANUFACTURER ?: "").trim()
                val modelo = (Build.MODEL ?: "").trim()
                when {
                    fabricante.isNotEmpty() && modelo.isNotEmpty() -> {
                        if (modelo.startsWith(fabricante, ignoreCase = true)) modelo else "$fabricante $modelo"
                    }
                    modelo.isNotEmpty() -> modelo
                    else -> "Android STU"
                }.take(100)
            } catch (_: Throwable) {
                "Android STU"
            }
        }
    }

    private val preferencias: SharedPreferences? =
        context?.applicationContext?.getSharedPreferences(NOMBRE_PREFS, Context.MODE_PRIVATE)

    private val _estado: MutableStateFlow<EstadoConexionServidor>

    init {
        val modoInicial = if (preferencias == null) {
            ModoConexionStu.MEMORIA_LOCAL
        } else {
            val guardado = preferencias.getString(CLAVE_MODO, ModoConexionStu.SERVIDOR_REMOTO.name)
            runCatching { ModoConexionStu.valueOf(guardado ?: ModoConexionStu.SERVIDOR_REMOTO.name) }
                .getOrDefault(ModoConexionStu.SERVIDOR_REMOTO)
        }

        val urlDefectoDispositivo = resolverUrlInicialPorDefecto()
        val urlGuardada = preferencias?.getString(CLAVE_URL, null)
        val urlInicial = if (urlGuardada.isNullOrBlank()) {
            urlDefectoDispositivo
        } else {
            normalizarUrlBase(urlGuardada).also { corregida ->
                if (corregida != urlGuardada) {
                    preferencias.edit().putString(CLAVE_URL, corregida).apply()
                }
            }
        }

        val dispId = preferencias?.getString(CLAVE_DISPOSITIVO_ID, null)
            ?.takeIf { it.isNotBlank() }
            ?: "android-${UUID.randomUUID().toString().take(12)}".also { nuevoId ->
                preferencias?.edit()?.putString(CLAVE_DISPOSITIVO_ID, nuevoId)?.apply()
            }

        val recientesGuardadas = preferencias?.getString(CLAVE_URLS_RECIENTES, null)
            ?.split("\n")
            ?.map { it.trim() }
            ?.filter { it.isNotBlank() }
            ?.distinct()
            ?.take(MAX_URLS_RECIENTES)
            ?: emptyList()

        _estado = MutableStateFlow(
            EstadoConexionServidor(
                modo = modoInicial,
                urlBase = urlInicial,
                dispositivoId = dispId,
                modeloDispositivo = construirModeloSeguro(),
                urlsRecientes = recientesGuardadas
            )
        )
    }

    val estado: StateFlow<EstadoConexionServidor> = _estado.asStateFlow()

    val esModoServidor: Boolean
        get() = _estado.value.modo == ModoConexionStu.SERVIDOR_REMOTO

    val urlBaseActual: String
        get() = _estado.value.urlBase

    /**
     * Lista deduplicada de URLs candidatas en orden de prioridad para auto-conectar al abrir la app
     * (incluye redes guardadas recientemente: casa, universidad y enlaces Cloudflare previos).
     */
    fun obtenerCandidatosAutoConexion(): List<String> {
        val ordenados = linkedSetOf<String>()
        ordenados.add(urlBaseActual)
        _estado.value.urlsRecientes.forEach { ordenados.add(it) }
        ordenados.add(URL_LAN_COMPILADA)
        if (esEmuladorAndroid()) {
            ordenados.add(URL_EMULADOR_DEFECTO)
            ordenados.add(URL_USB_REVERSE)
        } else {
            ordenados.add(URL_USB_REVERSE)
            ordenados.add(URL_EMULADOR_DEFECTO)
        }
        return ordenados.filter { it.isNotBlank() }
    }

    fun actualizarConfiguracion(modo: ModoConexionStu, urlBase: String) {
        val urlNormalizada = normalizarUrlBase(urlBase)
        val nuevasRecientes = if (modo == ModoConexionStu.SERVIDOR_REMOTO) {
            (listOf(urlNormalizada) + _estado.value.urlsRecientes)
                .distinct()
                .take(MAX_URLS_RECIENTES)
        } else {
            _estado.value.urlsRecientes
        }
        preferencias?.edit()
            ?.putString(CLAVE_MODO, modo.name)
            ?.putString(CLAVE_URL, urlNormalizada)
            ?.putString(CLAVE_URLS_RECIENTES, nuevasRecientes.joinToString("\n"))
            ?.apply()
        _estado.value = _estado.value.copy(
            modo = modo,
            urlBase = urlNormalizada,
            urlsRecientes = nuevasRecientes
        )
    }
}
