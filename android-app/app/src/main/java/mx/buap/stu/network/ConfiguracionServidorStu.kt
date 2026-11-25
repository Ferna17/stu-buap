package mx.buap.stu.network

import android.content.Context
import android.content.SharedPreferences
import android.os.Build
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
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
    val modeloDispositivo: String
)

/**
 * Administra y persiste el servidor activo (Wi-Fi LAN, Emulador, USB, Cloudflare HTTPS o Memoria local).
 * Cuando [context] es nulo (previews y pruebas unitarias/UI offline), inicia en [ModoConexionStu.MEMORIA_LOCAL].
 */
class GestorConfiguracionServidor(
    context: Context? = null
) {
    companion object {
        private const val NOMBRE_PREFS = "stu_buap_conexion"
        private const val CLAVE_MODO = "modo_conexion"
        private const val CLAVE_URL = "url_base_servidor"
        private const val CLAVE_DISPOSITIVO_ID = "dispositivo_id"

        const val URL_EMULADOR_DEFECTO = "http://10.0.2.2:8000"
        const val URL_USB_REVERSE = "http://127.0.0.1:8000"
        const val URL_WIFI_EJEMPLO = "http://192.168.1.100:8000"

        fun normalizarUrlBase(urlCruda: String): String {
            val limpia = urlCruda.trim().trimEnd('/')
            if (limpia.isEmpty()) return URL_EMULADOR_DEFECTO
            return if (
                limpia.startsWith("http://", ignoreCase = true) ||
                limpia.startsWith("https://", ignoreCase = true)
            ) {
                limpia
            } else if (limpia.contains("trycloudflare.com", ignoreCase = true)) {
                "https://$limpia"
            } else {
                "http://$limpia"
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

        val urlInicial = preferencias?.getString(CLAVE_URL, URL_EMULADOR_DEFECTO)
            ?.let { normalizarUrlBase(it) }
            ?: URL_EMULADOR_DEFECTO

        val dispId = preferencias?.getString(CLAVE_DISPOSITIVO_ID, null)
            ?.takeIf { it.isNotBlank() }
            ?: "android-${UUID.randomUUID().toString().take(12)}".also { nuevoId ->
                preferencias?.edit()?.putString(CLAVE_DISPOSITIVO_ID, nuevoId)?.apply()
            }

        _estado = MutableStateFlow(
            EstadoConexionServidor(
                modo = modoInicial,
                urlBase = urlInicial,
                dispositivoId = dispId,
                modeloDispositivo = construirModeloSeguro()
            )
        )
    }

    val estado: StateFlow<EstadoConexionServidor> = _estado.asStateFlow()

    val esModoServidor: Boolean
        get() = _estado.value.modo == ModoConexionStu.SERVIDOR_REMOTO

    val urlBaseActual: String
        get() = _estado.value.urlBase

    fun actualizarConfiguracion(modo: ModoConexionStu, urlBase: String) {
        val urlNormalizada = normalizarUrlBase(urlBase)
        preferencias?.edit()
            ?.putString(CLAVE_MODO, modo.name)
            ?.putString(CLAVE_URL, urlNormalizada)
            ?.apply()
        _estado.value = _estado.value.copy(
            modo = modo,
            urlBase = urlNormalizada
        )
    }
}
