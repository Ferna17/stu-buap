package mx.buap.stu.ui.viewmodels

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.launch
import mx.buap.stu.data.CatalogoPagosStu
import mx.buap.stu.data.ControladorRedStu
import mx.buap.stu.data.MetodoPagoStu
import mx.buap.stu.data.OrdenPagoStu
import java.util.UUID

/**
 * ViewModel para Recarga de Pasajes SPEI (HU-03 / HU-04) y Estado de Pagos (HU-05).
 */
class PagosViewModel(
    private val controladorRed: ControladorRedStu? = null,
    private val onSaldoActualizado: (Int) -> Unit = {}
) : ViewModel() {

    var catalogo by mutableStateOf(
        CatalogoPagosStu(
            precioUnitario = 5.0,
            maxPasajesRecarga = 20,
            metodos = listOf(
                MetodoPagoStu(
                    id = "SPEI",
                    nombre = "Transferencia bancaria SPEI",
                    disponible = true,
                    descripcion = "Pago interbancario con referencia única sin subir capturas."
                ),
                MetodoPagoStu(
                    id = "CODI",
                    nombre = "CoDi (Cobro Digital)",
                    disponible = false,
                    descripcion = "Pospuesto en la primera fase MVP; utiliza transferencia SPEI."
                )
            )
        )
    )
        private set

    var cantidadTexto by mutableStateOf("5")
        private set

    var metodoSeleccionado by mutableStateOf("SPEI")
        private set

    var ordenGenerada by mutableStateOf<OrdenPagoStu?>(null)
        private set

    var ordenesHistorial by mutableStateOf<List<OrdenPagoStu>>(emptyList())
        private set

    var cargando by mutableStateOf(false)
        private set

    var mensajeError by mutableStateOf<String?>(null)
        private set

    var mensajeExito by mutableStateOf<String?>(null)
        private set

    val cantidadSeleccionada: Int?
        get() = cantidadTexto.trim().toIntOrNull()

    val montoEstimado: Double
        get() = ((cantidadSeleccionada ?: 0).coerceAtLeast(0)) * catalogo.precioUnitario

    init {
        if (controladorRed != null) {
            viewModelScope.launch {
                controladorRed.eventosTiempoReal.collect { evento ->
                    if (!controladorRed.esModoServidor) return@collect
                    when (evento.tipo) {
                        "PAGO_CREADO",
                        "PAGO_CONFIRMADO",
                        "PAGO_RECHAZADO" -> {
                            cargarHistorialPagos()
                            controladorRed.api.obtenerPerfil().usuario?.let {
                                onSaldoActualizado(it.pasajesDisponibles)
                            }
                        }
                        "POLITICA_ACTUALIZADA",
                        "DEMO_REINICIADA",
                        "WS_RECONECTADO" -> {
                            cargarMetodosPago()
                            cargarHistorialPagos()
                        }
                    }
                }
            }
        }
    }

    fun actualizarCantidad(valor: String) {
        if (valor.isEmpty() || valor.all { it.isDigit() }) {
            cantidadTexto = valor.take(3)
            mensajeError = null
        }
    }

    fun seleccionarCantidadRapida(cantidad: Int) {
        cantidadTexto = cantidad.toString()
        mensajeError = null
    }

    fun seleccionarMetodo(metodoId: String) {
        metodoSeleccionado = metodoId
        mensajeError = null
    }

    fun cargarMetodosPago() {
        val red = controladorRed ?: return
        if (!red.esModoServidor) return
        viewModelScope.launch {
            red.api.obtenerMetodosPago().onSuccess { cat ->
                catalogo = cat
            }
        }
    }

    fun generarOrdenRecarga() {
        val cantidad = cantidadSeleccionada
        if (cantidad == null || cantidad < 1) {
            mensajeError = "Ingresa una cantidad entera positiva de al menos 1 pasaje."
            return
        }
        if (cantidad > catalogo.maxPasajesRecarga) {
            mensajeError = "La recarga máxima permitida es de ${catalogo.maxPasajesRecarga} pasajes por operación."
            return
        }

        val red = controladorRed
        if (red == null || !red.esModoServidor) {
            val ordenLocal = OrdenPagoStu(
                id = UUID.randomUUID().toString(),
                cantidadPasajes = cantidad,
                precioUnitario = catalogo.precioUnitario,
                montoTotal = cantidad * catalogo.precioUnitario,
                metodoPago = metodoSeleccionado,
                referenciaBancaria = "STU-${UUID.randomUUID().toString().replace("-", "").take(10).uppercase()}",
                clabeDestino = "646180110400000123",
                estado = "PENDIENTE",
                instrucciones = "Orden generada en modo local (para conciliación real conecta el servidor FastAPI)."
            )
            ordenGenerada = ordenLocal
            red?.registrarOrdenLocal(ordenLocal)
            ordenesHistorial = listOf(ordenLocal) + ordenesHistorial
            mensajeError = null
            mensajeExito = "Orden SPEI generada en modo local."
            return
        }

        if (cargando) return
        cargando = true
        mensajeError = null
        mensajeExito = null
        viewModelScope.launch {
            val res = red.api.crearOrdenPago(cantidad, metodoSeleccionado)
            cargando = false
            if (res.ok && res.datos != null) {
                ordenGenerada = res.datos
                mensajeExito = res.mensaje
                cargarHistorialPagos()
            } else {
                mensajeError = res.mensaje
            }
        }
    }

    fun cargarHistorialPagos() {
        val red = controladorRed
        if (red == null || !red.esModoServidor) {
            ordenesHistorial = red?.ordenesLocales?.value ?: ordenesHistorial
            return
        }
        viewModelScope.launch {
            cargando = true
            mensajeError = null
            val res = red.api.listarOrdenesPago()
            cargando = false
            res.onSuccess { lista ->
                ordenesHistorial = lista
                val ordenActual = ordenGenerada
                if (ordenActual != null) {
                    ordenGenerada = lista.firstOrNull { it.id == ordenActual.id } ?: ordenActual
                }
            }.onFailure { err ->
                mensajeError = err.message ?: "No se pudo consultar el historial de pagos"
            }
        }
    }

    class Factory(
        private val controladorRed: ControladorRedStu? = null,
        private val onSaldoActualizado: (Int) -> Unit = {}
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            if (modelClass.isAssignableFrom(PagosViewModel::class.java)) {
                return PagosViewModel(controladorRed, onSaldoActualizado) as T
            }
            throw IllegalArgumentException("Clase ViewModel desconocida: ${modelClass.name}")
        }
    }
}
