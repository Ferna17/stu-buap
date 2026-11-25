package mx.buap.stu.data

import mx.buap.stu.rutas.SalidaAutobus

/**
 * Método de pago digital disponible en el servidor STU (SPEI o CoDi).
 */
data class MetodoPagoStu(
    val id: String,
    val nombre: String,
    val disponible: Boolean,
    val descripcion: String
)

/**
 * Catálogo y parámetros de recarga vigentes obtenidos desde /api/v1/pagos/metodos.
 */
data class CatalogoPagosStu(
    val precioUnitario: Double,
    val maxPasajesRecarga: Int,
    val metodos: List<MetodoPagoStu>
)

/**
 * Orden de pago digital (HU-03 / HU-04 / HU-05).
 */
data class OrdenPagoStu(
    val id: String,
    val cantidadPasajes: Int,
    val precioUnitario: Double,
    val montoTotal: Double,
    val metodoPago: String,
    val referenciaBancaria: String,
    val clabeDestino: String,
    val estado: String,
    val motivoRechazo: String? = null,
    val instrucciones: String = "",
    val creadoEn: String = "",
    val confirmadoEn: String? = null
)

/**
 * Boleto digital emitido con código QR HMAC-SHA256 (HU-07 a HU-11).
 */
data class BoletoStu(
    val id: String,
    val salidaId: String,
    val rutaId: String,
    val nombreRuta: String,
    val origen: String,
    val destino: String,
    val horaSalida: String,
    val anden: String,
    val asiento: Int?,
    val estado: String,
    val versionQr: Int,
    val codigoQr: String? = null,
    val imagenQrBase64: String? = null,
    val cambiosRealizados: Int = 0,
    val motivoCancelacion: String? = null,
    val creadoEn: String = ""
)

/**
 * Opciones elegibles para cambiar el horario de un boleto confirmado (HU-09).
 */
data class OpcionesCambioStu(
    val elegible: Boolean,
    val motivo: String,
    val cambiosRestantes: Int = 0,
    val salidasAlternativas: List<SalidaAutobus> = emptyList()
)

/**
 * Previsualización de consecuencias antes de cancelar un boleto (HU-10).
 */
data class PrevisualizacionCancelacionStu(
    val elegible: Boolean,
    val motivo: String,
    val minutosRestantesSalida: Int? = null,
    val minMinutosRequeridos: Int = 30,
    val pasajesARecuperar: Int = 0,
    val consecuencias: List<String> = emptyList()
)

/**
 * Movimiento en el libro mayor de saldo del estudiante.
 */
data class MovimientoSaldoStu(
    val id: Int,
    val tipo: String,
    val variacion: Int,
    val saldoResultante: Int,
    val referenciaId: String? = null,
    val descripcion: String = "",
    val creadoEn: String = ""
)

/**
 * Resultado genérico de operaciones remotas sobre pagos o boletos.
 */
data class ResultadoOperacionStu<T>(
    val ok: Boolean,
    val mensaje: String,
    val datos: T? = null,
    val pasajesDisponibles: Int? = null
)
