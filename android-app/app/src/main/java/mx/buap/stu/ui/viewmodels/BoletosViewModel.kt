package mx.buap.stu.ui.viewmodels

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.launch
import mx.buap.stu.data.BoletoStu
import mx.buap.stu.data.ControladorRedStu
import mx.buap.stu.data.OpcionesCambioStu
import mx.buap.stu.data.PrevisualizacionCancelacionStu

/**
 * ViewModel para Mis Boletos QR (HU-07 / HU-08), Cambio de Horario (HU-09) y Cancelación (HU-10).
 */
class BoletosViewModel(
    private val controladorRed: ControladorRedStu? = null,
    private val onSaldoActualizado: (Int) -> Unit = {}
) : ViewModel() {

    var boletos by mutableStateOf<List<BoletoStu>>(emptyList())
        private set

    var cargando by mutableStateOf(false)
        private set

    var mensajeEstado by mutableStateOf<String?>(null)
        private set

    var esError by mutableStateOf(false)
        private set

    var boletoParaCambio by mutableStateOf<BoletoStu?>(null)
        private set

    var opcionesCambio by mutableStateOf<OpcionesCambioStu?>(null)
        private set

    var boletoParaCancelar by mutableStateOf<BoletoStu?>(null)
        private set

    var previsualizacionCancelacion by mutableStateOf<PrevisualizacionCancelacionStu?>(null)
        private set

    init {
        if (controladorRed != null) {
            viewModelScope.launch {
                controladorRed.eventosTiempoReal.collect { evento ->
                    if (!controladorRed.esModoServidor) return@collect
                    when (evento.tipo) {
                        "ABORDAJE_APROBADO",
                        "BOLETO_RESERVADO",
                        "BOLETO_CAMBIADO",
                        "BOLETO_CANCELADO",
                        "SALIDA_CANCELADA_CONTINGENCIA",
                        "RUTA_ESTADO_ACTUALIZADO",
                        "WS_RECONECTADO",
                        "DEMO_REINICIADA" -> {
                            cargarBoletos()
                            controladorRed.api.obtenerPerfil().usuario?.let {
                                onSaldoActualizado(it.pasajesDisponibles)
                            }
                        }
                    }
                }
            }
        }
    }

    fun cargarBoletos() {
        val red = controladorRed
        if (red == null || !red.esModoServidor) {
            boletos = red?.boletosLocales?.value ?: emptyList()
            return
        }
        viewModelScope.launch {
            cargando = true
            val res = red.api.listarBoletos()
            cargando = false
            res.onSuccess { lista ->
                boletos = lista
            }.onFailure { err ->
                mensajeEstado = err.message ?: "No se pudieron cargar tus boletos"
                esError = true
            }
        }
    }

    fun iniciarCambioHorario(boleto: BoletoStu, matriculaActual: String?) {
        val red = controladorRed ?: return
        if (!red.esModoServidor) {
            mensajeEstado = "El cambio de horario con rotación QR requiere conexión al servidor FastAPI."
            esError = true
            return
        }
        boletoParaCambio = boleto
        opcionesCambio = null
        cargando = true
        viewModelScope.launch {
            val res = red.api.obtenerOpcionesCambio(boleto.id, matriculaActual)
            cargando = false
            res.onSuccess { opciones ->
                opcionesCambio = opciones
            }.onFailure { err ->
                boletoParaCambio = null
                mensajeEstado = err.message ?: "No se pudieron consultar opciones de cambio"
                esError = true
            }
        }
    }

    fun confirmarCambioHorario(nuevaSalidaId: String, matriculaActual: String?) {
        val red = controladorRed ?: return
        val boleto = boletoParaCambio ?: return
        if (!red.esModoServidor) return
        cargando = true
        viewModelScope.launch {
            val res = red.api.cambiarSalidaBoleto(boleto.id, nuevaSalidaId)
            cargando = false
            boletoParaCambio = null
            opcionesCambio = null
            mensajeEstado = res.mensaje
            esError = !res.ok
            if (res.ok) {
                cargarBoletos()
                red.refrescarRutasYSalidas(matriculaActual)
            }
        }
    }

    fun cerrarDialogoCambio() {
        boletoParaCambio = null
        opcionesCambio = null
    }

    fun iniciarCancelacion(boleto: BoletoStu) {
        val red = controladorRed ?: return
        if (!red.esModoServidor) {
            mensajeEstado = "La cancelación y devolución de pasajes requiere conexión al servidor FastAPI."
            esError = true
            return
        }
        boletoParaCancelar = boleto
        previsualizacionCancelacion = null
        cargando = true
        viewModelScope.launch {
            val res = red.api.previsualizarCancelacion(boleto.id)
            cargando = false
            res.onSuccess { prev ->
                previsualizacionCancelacion = prev
            }.onFailure { err ->
                boletoParaCancelar = null
                mensajeEstado = err.message ?: "No se pudo evaluar la cancelación"
                esError = true
            }
        }
    }

    fun confirmarCancelacion(matriculaActual: String?) {
        val red = controladorRed ?: return
        val boleto = boletoParaCancelar ?: return
        if (!red.esModoServidor) return
        cargando = true
        viewModelScope.launch {
            val res = red.api.cancelarBoleto(boleto.id)
            cargando = false
            boletoParaCancelar = null
            previsualizacionCancelacion = null
            mensajeEstado = res.mensaje
            esError = !res.ok
            if (res.ok) {
                res.pasajesDisponibles?.let { onSaldoActualizado(it) }
                cargarBoletos()
                red.refrescarRutasYSalidas(matriculaActual)
            }
        }
    }

    fun cerrarDialogoCancelacion() {
        boletoParaCancelar = null
        previsualizacionCancelacion = null
    }

    class Factory(
        private val controladorRed: ControladorRedStu? = null,
        private val onSaldoActualizado: (Int) -> Unit = {}
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            if (modelClass.isAssignableFrom(BoletosViewModel::class.java)) {
                return BoletosViewModel(controladorRed, onSaldoActualizado) as T
            }
            throw IllegalArgumentException("Clase ViewModel desconocida: ${modelClass.name}")
        }
    }
}
