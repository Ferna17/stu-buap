package mx.buap.stu.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.buap.stu.data.UsuarioSTU
import mx.buap.stu.saldo.EvaluadorSaldo
import mx.buap.stu.ui.theme.*
import mx.buap.stu.ui.viewmodels.PagosViewModel
import java.util.Locale

/**
 * Pantalla de Estado de Mis Pagos en vivo (HU-05).
 */
@Composable
fun PantallaEstadoPagos(
    usuario: UsuarioSTU,
    viewModel: PagosViewModel,
    onVolverInicio: () -> Unit,
    onIrARecargar: () -> Unit
) {
    LaunchedEffect(Unit) {
        viewModel.cargarHistorialPagos()
    }

    val estadoSaldo = EvaluadorSaldo.evaluar(usuario)

    Column(
        modifier = Modifier
            .fillMaxSize()
            .safeDrawingPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 18.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Column(
            modifier = Modifier
                .widthIn(max = 480.dp)
                .fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            EncabezadoModuloStu(
                titulo = "Estado de mis pagos",
                subtitulo = "Conciliación automática SPEI • Saldo: ${estadoSaldo.etiquetaSaldo}",
                onVolverInicio = onVolverInicio
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedButton(
                    onClick = { viewModel.cargarHistorialPagos() },
                    enabled = !viewModel.cargando,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(50),
                    border = BorderStroke(1.dp, AzulStu)
                ) {
                    Text(
                        text = if (viewModel.cargando) "Actualizando..." else "Actualizar estado",
                        fontSize = 12.sp,
                        color = AzulOscuroStu,
                        fontWeight = FontWeight.SemiBold
                    )
                }
                Button(
                    onClick = onIrARecargar,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(50),
                    colors = ButtonDefaults.buttonColors(containerColor = AzulStu)
                ) {
                    Text(
                        text = "+ Nueva recarga",
                        fontSize = 12.sp,
                        color = Color.White,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }

            viewModel.mensajeError?.let { error ->
                BannerResultadoStu(esExito = false, mensaje = error)
            }

            if (viewModel.ordenesHistorial.isEmpty() && !viewModel.cargando) {
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, GrisBorde),
                    colors = CardDefaults.cardColors(containerColor = Color.White)
                ) {
                    Column(
                        modifier = Modifier.padding(20.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Text(
                            text = "Aún no tienes órdenes de recarga",
                            fontSize = 15.sp,
                            fontWeight = FontWeight.Bold,
                            color = AzulOscuroStu
                        )
                        Text(
                            text = "Genera una orden SPEI en \"Recargar pasajes\" y apruébala desde el Panel Operativo para verla reflejada aquí.",
                            fontSize = 13.sp,
                            color = GrisTextoSecundario
                        )
                    }
                }
            }

            viewModel.ordenesHistorial.forEach { orden ->
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, GrisBorde),
                    colors = CardDefaults.cardColors(containerColor = Color.White)
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = orden.referenciaBancaria,
                                fontSize = 14.sp,
                                fontFamily = FontFamily.Monospace,
                                fontWeight = FontWeight.Bold,
                                color = AzulOscuroStu
                            )
                            EtiquetaEstadoPagoStu(estado = orden.estado)
                        }

                        Text(
                            text = "${orden.cantidadPasajes} pasajes • $${String.format(Locale.US, "%.2f", orden.montoTotal)} MXN (${orden.metodoPago})",
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = NegroEtiqueta
                        )

                        if (orden.estado == "PENDIENTE") {
                            Text(
                                text = "CLABE: ${orden.clabeDestino} • Esperando conciliación del banco/panel.",
                                fontSize = 11.sp,
                                color = GrisTextoSecundario
                            )
                        }

                        orden.motivoRechazo?.takeIf { it.isNotBlank() }?.let { motivo ->
                            Text(
                                text = "Motivo de rechazo: $motivo",
                                fontSize = 12.sp,
                                color = TextoError,
                                fontWeight = FontWeight.Medium
                            )
                        }
                    }
                }
            }
        }
    }
}
