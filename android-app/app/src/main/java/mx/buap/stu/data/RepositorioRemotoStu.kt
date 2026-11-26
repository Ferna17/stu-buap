package mx.buap.stu.data

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import mx.buap.stu.network.ClienteApiStu
import mx.buap.stu.network.ClienteTiempoRealStu
import mx.buap.stu.network.EstadoConexionServidor
import mx.buap.stu.network.EventoTiempoRealStu
import mx.buap.stu.network.GestorConfiguracionServidor
import mx.buap.stu.network.GestorSesionStu
import mx.buap.stu.network.ModoConexionStu
import mx.buap.stu.rutas.RutaStu
import mx.buap.stu.rutas.SalidaAutobus

enum class FaseConexionServidor {
    INACTIVO,
    CONECTANDO,
    CONECTADO,
    SIN_CONEXION
}

data class EstadoSaludConexion(
    val fase: FaseConexionServidor = FaseConexionServidor.INACTIVO,
    val mensaje: String = "",
    val latenciaMs: Long = 0,
    val urlActiva: String = ""
)

/**
 * Coordinador unificado de red, auto-conexión inicial, sesión JWT, WebSocket en vivo (/ws/ocupacion)
 * y respaldo local para pruebas offline.
 */
class ControladorRedStu(
    context: Context? = null
) {
    val configuracion = GestorConfiguracionServidor(context)
    val sesion = GestorSesionStu(context)

    val api = ClienteApiStu(
        proveedorUrlBase = { configuracion.urlBaseActual },
        proveedorToken = { sesion.tokenActual },
        proveedorDispositivoId = { configuracion.estado.value.dispositivoId },
        proveedorModelo = { configuracion.estado.value.modeloDispositivo }
    )

    val tiempoReal = ClienteTiempoRealStu(
        proveedorUrlBase = { configuracion.urlBaseActual },
        proveedorToken = { sesion.tokenActual },
        proveedorDispositivoId = { configuracion.estado.value.dispositivoId },
        proveedorModelo = { configuracion.estado.value.modeloDispositivo }
    )

    private val ambito = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    val estadoConexion: StateFlow<EstadoConexionServidor> = configuracion.estado
    val wsConectado: StateFlow<Boolean> = tiempoReal.conectado
    val eventosTiempoReal: SharedFlow<EventoTiempoRealStu> = tiempoReal.eventos

    private val _estadoSalud = MutableStateFlow(EstadoSaludConexion())
    val estadoSalud: StateFlow<EstadoSaludConexion> = _estadoSalud.asStateFlow()

    private val _rutasRemotas = MutableStateFlow(RepositorioSalidasMemoria.CATALOGO_RUTAS_OFICIAL)
    val rutasRemotas: StateFlow<List<RutaStu>> = _rutasRemotas.asStateFlow()

    private val _salidasRemotas = MutableStateFlow<List<SalidaAutobus>>(emptyList())
    val salidasRemotas: StateFlow<List<SalidaAutobus>> = _salidasRemotas.asStateFlow()

    private val _ordenesLocales = MutableStateFlow<List<OrdenPagoStu>>(emptyList())
    val ordenesLocales: StateFlow<List<OrdenPagoStu>> = _ordenesLocales.asStateFlow()

    private val _boletosLocales = MutableStateFlow<List<BoletoStu>>(emptyList())
    val boletosLocales: StateFlow<List<BoletoStu>> = _boletosLocales.asStateFlow()

    private var trabajoRefrescoWs: Job? = null
    @Volatile
    private var refrescoCatalogoPendiente = false
    private var trabajoAutoConexion: Job? = null

    val esModoServidor: Boolean
        get() = configuracion.esModoServidor

    init {
        ambito.launch {
            tiempoReal.eventos.collect { evento ->
                if (!esModoServidor || sesion.tokenActual.isNullOrBlank()) return@collect
                when {
                    evento.tipo.startsWith("BOLETO_") ||
                        evento.tipo.startsWith("SALIDA_") ||
                        evento.tipo.startsWith("RUTA_") ||
                        evento.tipo == "POLITICA_ACTUALIZADA" ||
                        evento.tipo == "WS_RECONECTADO" ||
                        evento.tipo == "DEMO_REINICIADA" -> {
                        programarRefrescoCatalogo()
                    }
                }
            }
        }

        if (esModoServidor) {
            iniciarAutoConexion()
        }
    }

    /**
     * Se conecta automáticamente al abrir la app probando la URL activa y los candidatos LAN/USB/Emulador.
     * Si el servidor aún no responde, reintenta en segundo plano cada 6 s hasta conectar.
     */
    fun iniciarAutoConexion(forzar: Boolean = false) {
        if (!esModoServidor) {
            trabajoAutoConexion?.cancel()
            _estadoSalud.value = EstadoSaludConexion(fase = FaseConexionServidor.INACTIVO)
            return
        }
        if (trabajoAutoConexion?.isActive == true && !forzar) return
        trabajoAutoConexion?.cancel()

        trabajoAutoConexion = ambito.launch {
            while (isActive && esModoServidor) {
                _estadoSalud.value = EstadoSaludConexion(
                    fase = FaseConexionServidor.CONECTANDO,
                    mensaje = "Conectando al servidor...",
                    urlActiva = configuracion.urlBaseActual
                )

                val candidatos = configuracion.obtenerCandidatosAutoConexion()
                var conectado = false
                var primerError = ""

                for (candidato in candidatos) {
                    val res = api.verificarSaludEnUrl(candidato, timeoutMs = 2500L)
                    if (res.ok) {
                        if (candidato != configuracion.urlBaseActual) {
                            configuracion.actualizarConfiguracion(ModoConexionStu.SERVIDOR_REMOTO, candidato)
                        }
                        _estadoSalud.value = EstadoSaludConexion(
                            fase = FaseConexionServidor.CONECTADO,
                            mensaje = res.mensaje,
                            latenciaMs = res.latenciaMs,
                            urlActiva = candidato
                        )
                        api.obtenerRutas().onSuccess { rutas ->
                            if (rutas.isNotEmpty()) _rutasRemotas.value = rutas
                        }
                        if (sesion.tieneSesionActiva) {
                            tiempoReal.conectar()
                            ambito.launch {
                                api.enviarLatidoDispositivo("Inicio STU")
                                refrescarRutasYSalidas(sesion.usuarioActual?.matricula)
                            }
                        }
                        conectado = true
                        break
                    } else if (primerError.isEmpty()) {
                        primerError = res.mensaje
                    }
                }

                if (conectado) {
                    break
                }

                _estadoSalud.value = EstadoSaludConexion(
                    fase = FaseConexionServidor.SIN_CONEXION,
                    mensaje = primerError.ifBlank { "No se encontró el servidor STU" },
                    urlActiva = configuracion.urlBaseActual
                )
                delay(6000L)
            }
        }
    }

    fun activarSesionAutenticada(tokenJwt: String?, usuario: UsuarioSTU) {
        sesion.iniciarSesion(tokenJwt, usuario)
        if (esModoServidor && !tokenJwt.isNullOrBlank()) {
            tiempoReal.conectar()
            ambito.launch {
                api.enviarLatidoDispositivo("Inicio STU")
                refrescarRutasYSalidas(usuario.matricula)
            }
        }
    }

    fun cerrarSesion() {
        tiempoReal.desconectar()
        sesion.cerrarSesion()
        _salidasRemotas.value = emptyList()
    }

    fun cambiarConfiguracion(modo: ModoConexionStu, urlBase: String) {
        val cambio = modo != configuracion.estado.value.modo ||
            GestorConfiguracionServidor.normalizarUrlBase(urlBase) != configuracion.urlBaseActual
        configuracion.actualizarConfiguracion(modo, urlBase)
        if (modo == ModoConexionStu.MEMORIA_LOCAL) {
            trabajoAutoConexion?.cancel()
            _estadoSalud.value = EstadoSaludConexion(fase = FaseConexionServidor.INACTIVO)
            tiempoReal.desconectar()
        } else {
            iniciarAutoConexion(forzar = true)
            if (cambio && !sesion.tokenActual.isNullOrBlank()) {
                tiempoReal.desconectar()
                tiempoReal.conectar()
            }
        }
    }

    suspend fun refrescarRutasYSalidas(matricula: String? = sesion.usuarioActual?.matricula): Result<Unit> =
        coroutineScope {
            val dRutas = async { api.obtenerRutas() }
            val dSalidas = async { api.obtenerSalidas(rutaId = null, matricula = matricula) }
            val resRutas = dRutas.await()
            val rutasOk = resRutas.getOrNull()
            if (rutasOk != null && rutasOk.isNotEmpty()) {
                _rutasRemotas.value = rutasOk
            }
            val resSalidas = dSalidas.await()
            val salidasOk = resSalidas.getOrNull()
            if (salidasOk != null) {
                _salidasRemotas.value = salidasOk
                Result.success(Unit)
            } else {
                Result.failure(
                    resSalidas.exceptionOrNull()
                        ?: resRutas.exceptionOrNull()
                        ?: IllegalStateException("No se pudo sincronizar rutas y salidas")
                )
            }
        }

    fun reportarPantalla(nombrePantalla: String) {
        if (!esModoServidor || sesion.tokenActual.isNullOrBlank()) return
        ambito.launch {
            api.enviarLatidoDispositivo(nombrePantalla)
        }
    }

    fun registrarOrdenLocal(orden: OrdenPagoStu) {
        _ordenesLocales.value = listOf(orden) + _ordenesLocales.value
    }

    fun registrarBoletoLocal(boleto: BoletoStu) {
        _boletosLocales.value = listOf(boleto) + _boletosLocales.value
    }

    private fun programarRefrescoCatalogo() {
        if (trabajoRefrescoWs?.isActive == true) {
            refrescoCatalogoPendiente = true
            return
        }
        trabajoRefrescoWs = ambito.launch {
            do {
                refrescoCatalogoPendiente = false
                refrescarRutasYSalidas()
            } while (isActive && refrescoCatalogoPendiente)
        }
    }
}
