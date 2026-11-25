package mx.buap.stu.data

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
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

/**
 * Coordinador unificado de red, sesión JWT, WebSocket en vivo (/ws/ocupacion)
 * y respaldo local para pruebas offline.
 */
class ControladorRedStu(
    context: Context? = null
) {
    val configuracion = GestorConfiguracionServidor(context)
    val sesion = GestorSesionStu()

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

    private val _rutasRemotas = MutableStateFlow(RepositorioSalidasMemoria.CATALOGO_RUTAS_OFICIAL)
    val rutasRemotas: StateFlow<List<RutaStu>> = _rutasRemotas.asStateFlow()

    private val _salidasRemotas = MutableStateFlow<List<SalidaAutobus>>(emptyList())
    val salidasRemotas: StateFlow<List<SalidaAutobus>> = _salidasRemotas.asStateFlow()

    private val _ordenesLocales = MutableStateFlow<List<OrdenPagoStu>>(emptyList())
    val ordenesLocales: StateFlow<List<OrdenPagoStu>> = _ordenesLocales.asStateFlow()

    private val _boletosLocales = MutableStateFlow<List<BoletoStu>>(emptyList())
    val boletosLocales: StateFlow<List<BoletoStu>> = _boletosLocales.asStateFlow()

    private var trabajoRefrescoWs: Job? = null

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
                        evento.tipo == "DEMO_REINICIADA" -> {
                        programarRefrescoCatalogo()
                    }
                }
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
            tiempoReal.desconectar()
        } else if (cambio && !sesion.tokenActual.isNullOrBlank()) {
            tiempoReal.desconectar()
            tiempoReal.conectar()
        }
    }

    suspend fun refrescarRutasYSalidas(matricula: String? = sesion.usuarioActual?.matricula): Result<Unit> {
        val resRutas = api.obtenerRutas()
        val rutasOk = resRutas.getOrNull()
        if (rutasOk != null && rutasOk.isNotEmpty()) {
            _rutasRemotas.value = rutasOk
        }
        val resSalidas = api.obtenerSalidas(rutaId = null, matricula = matricula)
        val salidasOk = resSalidas.getOrNull()
        if (salidasOk != null) {
            _salidasRemotas.value = salidasOk
            return Result.success(Unit)
        }
        return Result.failure(
            resSalidas.exceptionOrNull()
                ?: resRutas.exceptionOrNull()
                ?: IllegalStateException("No se pudo sincronizar rutas y salidas")
        )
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
        if (trabajoRefrescoWs?.isActive == true) return
        trabajoRefrescoWs = ambito.launch {
            delay(250L)
            refrescarRutasYSalidas()
        }
    }
}
