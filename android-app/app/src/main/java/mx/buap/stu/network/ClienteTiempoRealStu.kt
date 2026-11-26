package mx.buap.stu.network

import com.google.gson.JsonParser
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

data class EventoTiempoRealStu(
    val tipo: String,
    val mensaje: String? = null,
    val fechaHora: String? = null
)

/**
 * Cliente WebSocket hacia /ws/ocupacion para recibir actualizaciones en vivo de rutas,
 * mapa de 36 asientos, conciliación de pagos y validación de abordaje QR.
 */
class ClienteTiempoRealStu(
    private val proveedorUrlBase: () -> String,
    private val proveedorToken: () -> String?,
    private val proveedorDispositivoId: () -> String,
    private val proveedorModelo: () -> String
) {
    private val ambito = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val clienteWs = OkHttpClient.Builder()
        .pingInterval(15, TimeUnit.SECONDS)
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .build()

    private val _conectado = MutableStateFlow(false)
    val conectado: StateFlow<Boolean> = _conectado.asStateFlow()

    private val _eventos = MutableSharedFlow<EventoTiempoRealStu>(extraBufferCapacity = 32)
    val eventos: SharedFlow<EventoTiempoRealStu> = _eventos.asSharedFlow()

    @Volatile
    private var activo = false

    @Volatile
    private var socketActual: WebSocket? = null

    private var trabajoReconexion: Job? = null
    private var intentoReconexion = 0

    fun conectar() {
        val token = proveedorToken()?.takeIf { it.isNotBlank() } ?: return
        if (activo && socketActual != null) return
        activo = true
        intentoReconexion = 0
        abrirSocket(token)
    }

    fun desconectar() {
        activo = false
        trabajoReconexion?.cancel()
        trabajoReconexion = null
        socketActual?.close(1000, "Cierre de sesión")
        socketActual = null
        _conectado.value = false
    }

    private fun construirUrlWs(token: String): String? {
        val base = proveedorUrlBase().trim().trimEnd('/')
        val wsBase = when {
            base.startsWith("https://", ignoreCase = true) -> "wss://${base.substring(8)}"
            base.startsWith("http://", ignoreCase = true) -> "ws://${base.substring(7)}"
            else -> return null
        }
        val t = URLEncoder.encode(token, Charsets.UTF_8.name())
        val d = URLEncoder.encode(proveedorDispositivoId(), Charsets.UTF_8.name())
        val m = URLEncoder.encode(proveedorModelo(), Charsets.UTF_8.name())
        return "$wsBase/ws/ocupacion?token=$t&dispositivo_id=$d&modelo=$m"
    }

    private fun abrirSocket(token: String) {
        val url = construirUrlWs(token) ?: return
        socketActual?.cancel()

        val peticion = Request.Builder()
            .url(url)
            .header("X-Dispositivo-Id", proveedorDispositivoId())
            .header("X-Dispositivo-Modelo", proveedorModelo())
            .build()

        socketActual = clienteWs.newWebSocket(
            peticion,
            object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: Response) {
                    intentoReconexion = 0
                    _conectado.value = true
                    _eventos.tryEmit(EventoTiempoRealStu(tipo = "WS_RECONECTADO"))
                }

                override fun onMessage(webSocket: WebSocket, text: String) {
                    runCatching {
                        val obj = JsonParser.parseString(text).asJsonObject
                        val tipo = obj.get("tipo")?.takeIf { it.isJsonPrimitive }?.asString ?: return@runCatching
                        if (tipo == "LATIDO") return@runCatching
                        val mensaje = obj.get("mensaje")?.takeIf { it.isJsonPrimitive }?.asString
                        val fechaHora = obj.get("fechaHora")?.takeIf { it.isJsonPrimitive }?.asString
                        _eventos.tryEmit(
                            EventoTiempoRealStu(
                                tipo = tipo,
                                mensaje = mensaje,
                                fechaHora = fechaHora
                            )
                        )
                    }
                }

                override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                    _conectado.value = false
                    socketActual = null
                    if (activo && code != 1008) {
                        programarReconexion()
                    }
                }

                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                    _conectado.value = false
                    socketActual = null
                    if (activo) {
                        programarReconexion()
                    }
                }
            }
        )
    }

    private fun programarReconexion() {
        if (!activo || trabajoReconexion?.isActive == true) return
        trabajoReconexion = ambito.launch {
            val esperaSeg = (1L shl intentoReconexion.coerceAtMost(3)).coerceAtMost(8L)
            intentoReconexion++
            delay(esperaSeg * 1000L)
            if (isActive && activo) {
                val token = proveedorToken()?.takeIf { it.isNotBlank() }
                if (token != null) {
                    abrirSocket(token)
                }
            }
        }
    }
}
