package mx.buap.stu.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.buap.stu.rutas.CAPACIDAD_AUTOBUS_STU
import mx.buap.stu.rutas.EstadoAsiento
import mx.buap.stu.rutas.EstadoSalida
import mx.buap.stu.rutas.SalidaAutobus
import mx.buap.stu.ui.theme.*

/**
 * Mapa visual vertical 2+2 e interactivo de los 36 asientos de pasajeros en tiempo real (9 filas x 4 asientos con pasillo central).
 */
@Composable
fun MapaAsientosAutobus(
    salida: SalidaAutobus,
    matriculaActual: String?,
    asientoSeleccionado: Int? = null,
    seleccionHabilitada: Boolean = false,
    onSeleccionarAsiento: (Int) -> Unit = {},
    modifier: Modifier = Modifier
) {
    val mapaAsientos = salida.obtenerMapaAsientos(matriculaActual)
    val filas = mapaAsientos.chunked(4)

    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, GrisBorde),
        colors = CardDefaults.cardColors(containerColor = Color.White)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                text = "Mapa de asientos de pasajeros ($CAPACIDAD_AUTOBUS_STU lugares)",
                fontSize = 15.sp,
                fontWeight = FontWeight.Bold,
                color = AzulOscuroStu
            )

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(8.dp))
                    .background(FondoAzulSuave)
                    .border(1.dp, BordeAzulSuave, RoundedCornerShape(8.dp))
                    .padding(horizontal = 12.dp, vertical = 8.dp)
            ) {
                Text(
                    text = "Ocupados: ${salida.totalOcupados} / $CAPACIDAD_AUTOBUS_STU • Disponibles: ${salida.totalDisponibles}",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = AzulOscuroStu,
                    modifier = Modifier.testTag("contador_asientos_vivo")
                )
            }

            // Leyenda cromática de estados en dos filas limpias
            Column(
                modifier = Modifier.fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(16.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Box(modifier = Modifier.weight(1f)) {
                        ElementoLeyendaAsiento(
                            etiqueta = "Disponible",
                            fondo = FondoAsientoDisponible,
                            borde = BordeAsientoDisponible
                        )
                    }
                    Box(modifier = Modifier.weight(1f)) {
                        ElementoLeyendaAsiento(
                            etiqueta = "Ocupado",
                            fondo = FondoAsientoOcupado,
                            borde = BordeAsientoOcupado
                        )
                    }
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(16.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Box(modifier = Modifier.weight(1f)) {
                        ElementoLeyendaAsiento(
                            etiqueta = "Seleccionado",
                            fondo = AzulStu,
                            borde = AzulOscuroStu
                        )
                    }
                    Box(modifier = Modifier.weight(1f)) {
                        ElementoLeyendaAsiento(
                            etiqueta = "Tu asiento",
                            fondo = AzulBuapAsiento,
                            borde = BordeAzulBuapAsiento
                        )
                    }
                }
            }

            if (seleccionHabilitada) {
                if (asientoSeleccionado != null) {
                    Text(
                        text = "Asiento elegido: #$asientoSeleccionado (toca de nuevo para quitar)",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = AzulOscuroStu,
                        modifier = Modifier.testTag("texto_asiento_elegido")
                    )
                } else {
                    Text(
                        text = "Toca un asiento disponible para elegirlo, o confirma para asignación automática.",
                        fontSize = 12.sp,
                        color = GrisTextoSecundario
                    )
                }
            } else {
                val miAsiento = matriculaActual?.let { salida.buscarAsientoDeMatricula(it) }
                val textoGuiaNoDisponible = when {
                    miAsiento != null -> "Ya tienes asignado el asiento #$miAsiento en esta salida."
                    salida.estadoActual == EstadoSalida.FINALIZADA ->
                        "Esta salida ya finalizó; elige otro horario disponible."
                    salida.estadoActual == EstadoSalida.PROXIMO ->
                        "Horario por confirmar; aún no admite reservaciones."
                    salida.estadoActual == EstadoSalida.LLENO ->
                        "Autobús lleno ($CAPACIDAD_AUTOBUS_STU de $CAPACIDAD_AUTOBUS_STU lugares ocupados)."
                    salida.estadoActual == EstadoSalida.CANCELADA ||
                        salida.estadoActual == EstadoSalida.SUSPENDIDA ->
                        "Salida no disponible por contingencia o suspensión."
                    else -> null
                }
                textoGuiaNoDisponible?.let { guia ->
                    Text(
                        text = guia,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        color = if (miAsiento != null) AzulOscuroStu else TextoError
                    )
                }
            }

            HorizontalDivider(color = GrisBorde)

            // Distribución 2+2 exclusiva de los 36 asientos de pasajeros (9 filas x 4 asientos)
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(FondoTarjetaStu)
                    .border(1.dp, GrisBorde, RoundedCornerShape(12.dp))
                    .padding(12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                filas.forEachIndexed { indiceFila, fila ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        fila.getOrNull(0)?.let { (numero, estado) ->
                            CeldaAsientoStu(
                                numeroAsiento = numero,
                                estado = estado,
                                seleccionado = asientoSeleccionado == numero,
                                habilitadoParaSeleccion = seleccionHabilitada,
                                onClick = { onSeleccionarAsiento(numero) },
                                modifier = Modifier.weight(1f)
                            )
                        }
                        fila.getOrNull(1)?.let { (numero, estado) ->
                            CeldaAsientoStu(
                                numeroAsiento = numero,
                                estado = estado,
                                seleccionado = asientoSeleccionado == numero,
                                habilitadoParaSeleccion = seleccionHabilitada,
                                onClick = { onSeleccionarAsiento(numero) },
                                modifier = Modifier.weight(1f)
                            )
                        }

                        Box(
                            modifier = Modifier.width(42.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = "F${indiceFila + 1}",
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Medium,
                                color = GrisTextoGuia,
                                textAlign = TextAlign.Center
                            )
                        }

                        fila.getOrNull(2)?.let { (numero, estado) ->
                            CeldaAsientoStu(
                                numeroAsiento = numero,
                                estado = estado,
                                seleccionado = asientoSeleccionado == numero,
                                habilitadoParaSeleccion = seleccionHabilitada,
                                onClick = { onSeleccionarAsiento(numero) },
                                modifier = Modifier.weight(1f)
                            )
                        }
                        fila.getOrNull(3)?.let { (numero, estado) ->
                            CeldaAsientoStu(
                                numeroAsiento = numero,
                                estado = estado,
                                seleccionado = asientoSeleccionado == numero,
                                habilitadoParaSeleccion = seleccionHabilitada,
                                onClick = { onSeleccionarAsiento(numero) },
                                modifier = Modifier.weight(1f)
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ElementoLeyendaAsiento(
    etiqueta: String,
    fondo: Color,
    borde: Color
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Box(
            modifier = Modifier
                .size(14.dp)
                .clip(RoundedCornerShape(4.dp))
                .background(fondo)
                .border(1.5.dp, borde, RoundedCornerShape(4.dp))
        )
        Text(
            text = etiqueta,
            fontSize = 12.sp,
            fontWeight = FontWeight.Medium,
            color = GrisTextoSubtitulo
        )
    }
}

@Composable
private fun CeldaAsientoStu(
    numeroAsiento: Int,
    estado: EstadoAsiento,
    seleccionado: Boolean,
    habilitadoParaSeleccion: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    val esSeleccionado = seleccionado && estado == EstadoAsiento.DISPONIBLE
    val fondo = when {
        esSeleccionado -> AzulStu
        estado == EstadoAsiento.DISPONIBLE -> FondoAsientoDisponible
        estado == EstadoAsiento.OCUPADO -> FondoAsientoOcupado
        else -> AzulBuapAsiento
    }
    val borde = when {
        esSeleccionado -> AzulOscuroStu
        estado == EstadoAsiento.DISPONIBLE -> BordeAsientoDisponible
        estado == EstadoAsiento.OCUPADO -> BordeAsientoOcupado
        else -> BordeAzulBuapAsiento
    }
    val grosorBorde = when {
        esSeleccionado || estado == EstadoAsiento.MI_ASIENTO -> 2.dp
        estado == EstadoAsiento.OCUPADO -> 1.5.dp
        else -> 1.dp
    }
    val colorTexto = when {
        esSeleccionado || estado == EstadoAsiento.MI_ASIENTO -> Color.White
        estado == EstadoAsiento.DISPONIBLE -> NegroEtiqueta
        else -> TextoError
    }

    val modificadorFinal = modifier
        .height(44.dp)
        .clip(RoundedCornerShape(8.dp))
        .background(fondo)
        .border(grosorBorde, borde, RoundedCornerShape(8.dp))
        .clickable(onClick = onClick)
        .testTag("asiento_$numeroAsiento")

    Column(
        modifier = modificadorFinal,
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Text(
            text = numeroAsiento.toString(),
            fontSize = 13.sp,
            fontWeight = FontWeight.Bold,
            color = colorTexto
        )
        if (estado == EstadoAsiento.MI_ASIENTO) {
            Text(
                text = "TÚ",
                fontSize = 8.sp,
                fontWeight = FontWeight.ExtraBold,
                color = Color.White,
                lineHeight = 9.sp
            )
        } else if (esSeleccionado) {
            Text(
                text = "SEL",
                fontSize = 8.sp,
                fontWeight = FontWeight.ExtraBold,
                color = Color.White,
                lineHeight = 9.sp
            )
        }
    }
}
