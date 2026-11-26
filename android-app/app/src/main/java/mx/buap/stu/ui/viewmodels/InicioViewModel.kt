package mx.buap.stu.ui.viewmodels

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import mx.buap.stu.data.ControladorRedStu
import mx.buap.stu.data.RepositorioUsuario
import mx.buap.stu.data.UsuarioSTU
import mx.buap.stu.saldo.EstadoSaldoStu
import mx.buap.stu.saldo.EvaluadorSaldo
import mx.buap.stu.saldo.ResultadoSeleccionSalida

/**
 * Controlador MVVM para la pantalla principal del estudiante (HU-02: PantallaInicioStu).
 * Mantiene el estado reactivo del estudiante autenticado y sincroniza su saldo con memoria o servidor.
 */
class InicioViewModel(
    private val repositorio: RepositorioUsuario,
    private val controladorRed: ControladorRedStu? = null
) : ViewModel() {

    var usuarioActual by mutableStateOf<UsuarioSTU?>(null)
        private set

    var estadoSaldo by mutableStateOf<EstadoSaldoStu?>(null)
        private set

    var mostrarAvisoSinPasajes by mutableStateOf(false)
        private set

    var avisoModulo by mutableStateOf<String?>(null)
        private set

    var cargandoSaldo by mutableStateOf(false)
        private set

    var sesionExpiradaPorServidor by mutableStateOf(false)
        private set

    private var trabajoSaldo: Job? = null
    @Volatile
    private var saldoPendiente = false

    init {
        if (controladorRed?.esModoServidor == true && controladorRed.sesion.tieneSesionActiva) {
            controladorRed.sesion.usuarioActual?.let { cargarUsuario(it) }
        }
        if (controladorRed != null) {
            viewModelScope.launch {
                controladorRed.eventosTiempoReal.collect { evento ->
                    if (!controladorRed.esModoServidor || usuarioActual == null) return@collect
                    when (evento.tipo) {
                        "PAGO_CONFIRMADO",
                        "PAGO_RECHAZADO",
                        "CUENTA_ESTADO_ACTUALIZADO",
                        "ABORDAJE_APROBADO" -> {
                            evento.mensaje?.takeIf { it.isNotBlank() }?.let { avisoModulo = it }
                            actualizarSaldoDesdeServidor()
                        }
                        "BOLETO_RESERVADO",
                        "BOLETO_CAMBIADO",
                        "BOLETO_CANCELADO",
                        "SALIDA_CANCELADA_CONTINGENCIA",
                        "RUTA_ESTADO_ACTUALIZADO",
                        "WS_RECONECTADO",
                        "DEMO_REINICIADA" -> {
                            actualizarSaldoDesdeServidor()
                        }
                    }
                }
            }
        }
    }

    /**
     * Carga al estudiante autenticado y calcula el estado inicial de su saldo.
     */
    fun cargarUsuario(usuario: UsuarioSTU) {
        usuarioActual = usuario
        estadoSaldo = EvaluadorSaldo.evaluar(usuario)
        mostrarAvisoSinPasajes = false
        avisoModulo = null
    }

    /**
     * Consulta y refresca los datos y saldo actualizados del estudiante desde [repositorio] o servidor.
     */
    fun recargarSaldoDesdeRepositorio(matricula: String): EstadoSaldoStu? {
        if (controladorRed?.esModoServidor == true) {
            actualizarSaldoDesdeServidor()
            return estadoSaldo
        }

        val matriculaLimpia = matricula.trim()
        val usuarioEnRepo = usuarioActual
            ?.takeIf { it.matricula.trim() == matriculaLimpia }
            ?.let { repositorio.buscarPorCorreo(it.correo) }
            ?: repositorio.buscarPorMatricula(matriculaLimpia)

        if (usuarioEnRepo != null) {
            usuarioActual = usuarioEnRepo
            estadoSaldo = EvaluadorSaldo.evaluar(usuarioEnRepo)
        } else {
            usuarioActual = null
            estadoSaldo = null
        }
        return estadoSaldo
    }

    fun actualizarSaldoDesdeServidor() {
        val red = controladorRed ?: return
        if (!red.esModoServidor || red.sesion.tokenActual.isNullOrBlank()) return
        if (trabajoSaldo?.isActive == true) {
            saldoPendiente = true
            return
        }
        trabajoSaldo = viewModelScope.launch {
            cargandoSaldo = true
            try {
                do {
                    saldoPendiente = false
                    val resp = red.api.obtenerPerfil()
                    if (resp.ok && resp.usuario != null) {
                        val contrasenaPrevia = usuarioActual?.contrasena.orEmpty()
                        val usuarioSincronizado = resp.usuario.copy(contrasena = contrasenaPrevia)
                        usuarioActual = usuarioSincronizado
                        estadoSaldo = EvaluadorSaldo.evaluar(usuarioSincronizado)
                        red.sesion.actualizarUsuario(usuarioSincronizado)
                    } else if (!resp.ok && resp.mensaje.isNotBlank() && resp.sesionExpirada) {
                        limpiarSesion()
                        sesionExpiradaPorServidor = true
                    }
                } while (isActive && saldoPendiente)
            } finally {
                cargandoSaldo = false
            }
        }
    }

    fun aplicarNuevoSaldo(pasajesDisponibles: Int) {
        val actual = usuarioActual ?: return
        val actualizado = actual.copy(pasajesDisponibles = pasajesDisponibles.coerceAtLeast(0))
        usuarioActual = actualizado
        estadoSaldo = EvaluadorSaldo.evaluar(actualizado)
        controladorRed?.sesion?.actualizarSaldo(actualizado.pasajesDisponibles)
    }

    /**
     * Evalúa si el estudiante actual puede seleccionar una salida o requiere aviso de recarga.
     */
    fun intentarSeleccionarSalida(): ResultadoSeleccionSalida? {
        val usuario = usuarioActual ?: return null
        val resultado = EvaluadorSaldo.intentarSeleccionarSalida(usuario)
        if (resultado.redirigirARecarga) {
            mostrarAvisoSinPasajes = true
            avisoModulo = null
        } else {
            mostrarAvisoSinPasajes = false
        }
        return resultado
    }

    fun cerrarAvisoSinPasajes() {
        mostrarAvisoSinPasajes = false
    }

    fun mostrarAvisoModulo(mensaje: String) {
        mostrarAvisoSinPasajes = false
        avisoModulo = mensaje
    }

    fun limpiarSesion() {
        usuarioActual = null
        estadoSaldo = null
        mostrarAvisoSinPasajes = false
        avisoModulo = null
        controladorRed?.cerrarSesion()
    }

    fun consumirSesionExpirada() {
        sesionExpiradaPorServidor = false
    }

    class Factory(
        private val repositorio: RepositorioUsuario,
        private val controladorRed: ControladorRedStu? = null
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            if (modelClass.isAssignableFrom(InicioViewModel::class.java)) {
                return InicioViewModel(repositorio, controladorRed) as T
            }
            throw IllegalArgumentException("Clase ViewModel desconocida: ${modelClass.name}")
        }
    }
}
