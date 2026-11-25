package mx.buap.stu.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.buap.stu.data.UsuarioSTU
import mx.buap.stu.saldo.EvaluadorSaldo
import mx.buap.stu.ui.theme.*
import mx.buap.stu.ui.viewmodels.PagosViewModel
import java.util.Locale

/**
 * Pantalla de Recarga Digital SPEI / CoDi sin comprobantes (HU-03 / HU-04).
 */
@Composable
fun PantallaRecargaPasajes(
    usuario: UsuarioSTU,
    viewModel: PagosViewModel,
    onVolverInicio: () -> Unit,
    onIrAEstadoPagos: () -> Unit
) {
    LaunchedEffect(Unit) {
        viewModel.cargarMetodosPago()
    }

    val estadoSaldo = EvaluadorSaldo.evaluar(usuario)
    val clipboard = LocalClipboardManager.current
    var referenciaCopiada by remember { mutableStateOf(false) }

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
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            EncabezadoModuloStu(
                titulo = "Recargar pasajes STU",
                subtitulo = "Pago digital sin comprobantes (SPEI)",
                onVolverInicio = onVolverInicio
            )

            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                border = BorderStroke(1.dp, BordeAzulSuave),
                colors = CardDefaults.cardColors(containerColor = FondoAzulSuave)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(16.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column {
                        Text(
                            text = "Saldo actual",
                            fontSize = 12.sp,
                            color = GrisTextoSecundario
                        )
                        Text(
                            text = estadoSaldo.etiquetaSaldo,
                            fontSize = 18.sp,
                            fontWeight = FontWeight.Bold,
                            color = AzulOscuroStu
                        )
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        Text(
                            text = "Tarifa oficial",
                            fontSize = 12.sp,
                            color = GrisTextoSecundario
                        )
                        Text(
                            text = "$${String.format(Locale.US, "%.2f", viewModel.catalogo.precioUnitario)} MXN",
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = AzulStu
                        )
                    }
                }
            }

            Card(
                modifier = Modifier.fillMaxWidth(),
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
                        text = "1. Cantidad de pasajes (máx. ${viewModel.catalogo.maxPasajesRecarga})",
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Bold,
                        color = NegroEtiqueta
                    )

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        listOf(1, 2, 5, 10).forEach { cant ->
                            val seleccionado = viewModel.cantidadSeleccionada == cant
                            FilterChip(
                                selected = seleccionado,
                                onClick = { viewModel.seleccionarCantidadRapida(cant) },
                                label = { Text("$cant", fontWeight = FontWeight.Bold) },
                                modifier = Modifier.weight(1f)
                            )
                        }
                    }

                    OutlinedTextField(
                        value = viewModel.cantidadTexto,
                        onValueChange = { viewModel.actualizarCantidad(it) },
                        label = { Text("Otra cantidad entera", fontSize = 12.sp) },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(8.dp)
                    )

                    Text(
                        text = "Total a pagar: $${String.format(Locale.US, "%.2f", viewModel.montoEstimado)} MXN",
                        fontSize = 16.sp,
                        fontWeight = FontWeight.Bold,
                        color = AzulOscuroStu
                    )

                    HorizontalDivider(color = GrisBorde)

                    Text(
                        text = "2. Método de pago digital",
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Bold,
                        color = NegroEtiqueta
                    )

                    viewModel.catalogo.metodos.forEach { metodo ->
                        val activo = metodo.disponible
                        val elegido = viewModel.metodoSeleccionado == metodo.id
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .background(
                                    when {
                                        !activo -> FondoTarjetaStu
                                        elegido -> FondoAzulSuave
                                        else -> Color.White
                                    }
                                )
                                .border(
                                    width = if (elegido) 1.5.dp else 1.dp,
                                    color = if (elegido) AzulStu else GrisBorde,
                                    shape = RoundedCornerShape(10.dp)
                                )
                                .clickable(enabled = activo) { viewModel.seleccionarMetodo(metodo.id) }
                                .padding(12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = metodo.nombre,
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = if (activo) AzulOscuroStu else GrisTextoSecundario
                                )
                                Text(
                                    text = metodo.descripcion,
                                    fontSize = 11.sp,
                                    color = GrisTextoSecundario
                                )
                            }
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = if (!activo) "Pronto" else if (elegido) "✓" else "Elegir",
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold,
                                color = if (activo) AzulStu else GrisTextoGuia
                            )
                        }
                    }

                    Button(
                        onClick = {
                            referenciaCopiada = false
                            viewModel.generarOrdenRecarga()
                        },
                        enabled = !viewModel.cargando,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(48.dp)
                            .testTag("btn_generar_orden_spei"),
                        shape = RoundedCornerShape(50),
                        colors = ButtonDefaults.buttonColors(containerColor = AzulStu)
                    ) {
                        if (viewModel.cargando) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(18.dp),
                                strokeWidth = 2.dp,
                                color = Color.White
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                        }
                        Text(
                            text = "Generar orden y referencia SPEI",
                            color = Color.White,
                            fontSize = 14.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }
            }

            viewModel.mensajeError?.let { error ->
                BannerResultadoStu(esExito = false, mensaje = error)
            }

            viewModel.ordenGenerada?.let { orden ->
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.5.dp, BordeAzulBuapAsiento),
                    colors = CardDefaults.cardColors(containerColor = Color.White)
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = "Orden SPEI generada",
                                fontSize = 15.sp,
                                fontWeight = FontWeight.Bold,
                                color = AzulOscuroStu
                            )
                            EtiquetaEstadoPagoStu(estado = orden.estado)
                        }

                        Text(
                            text = "CLABE destino: ${orden.clabeDestino}",
                            fontSize = 13.sp,
                            fontFamily = FontFamily.Monospace,
                            fontWeight = FontWeight.Bold,
                            color = NegroEtiqueta
                        )

                        Text(
                            text = "Referencia única: ${orden.referenciaBancaria}",
                            fontSize = 14.sp,
                            fontFamily = FontFamily.Monospace,
                            fontWeight = FontWeight.Bold,
                            color = AzulStu
                        )

                        Text(
                            text = "Monto exacto: $${String.format(Locale.US, "%.2f", orden.montoTotal)} MXN (${orden.cantidadPasajes} pasajes)",
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = NegroEtiqueta
                        )

                        if (orden.instrucciones.isNotBlank()) {
                            Text(
                                text = orden.instrucciones,
                                fontSize = 12.sp,
                                color = GrisTextoSubtitulo
                            )
                        }

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            OutlinedButton(
                                onClick = {
                                    clipboard.setText(AnnotatedString(orden.referenciaBancaria))
                                    referenciaCopiada = true
                                },
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(50),
                                border = BorderStroke(1.dp, AzulStu)
                            ) {
                                Text(
                                    text = if (referenciaCopiada) "Copiada ✓" else "Copiar ref.",
                                    fontSize = 12.sp,
                                    color = AzulOscuroStu
                                )
                            }
                            Button(
                                onClick = onIrAEstadoPagos,
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(50),
                                colors = ButtonDefaults.buttonColors(containerColor = AzulOscuroStu)
                            ) {
                                Text(
                                    text = "Ver mis pagos",
                                    fontSize = 12.sp,
                                    color = Color.White
                                )
                            }
                        }
                    }
                }
            }

            OutlinedButton(
                onClick = onIrAEstadoPagos,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(46.dp),
                shape = RoundedCornerShape(50),
                border = BorderStroke(1.5.dp, AzulStu)
            ) {
                Text(
                    text = "Consultar estado de mis pagos",
                    color = AzulOscuroStu,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold
                )
            }
        }
    }
}

@Composable
fun EncabezadoModuloStu(
    titulo: String,
    subtitulo: String,
    onVolverInicio: () -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        LogoCircularStu()
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = titulo,
                fontSize = 18.sp,
                fontWeight = FontWeight.Bold,
                color = AzulOscuroStu
            )
            Text(
                text = subtitulo,
                fontSize = 12.sp,
                color = GrisTextoSecundario
            )
        }
        Button(
            onClick = onVolverInicio,
            modifier = Modifier.height(40.dp),
            shape = RoundedCornerShape(10.dp),
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 0.dp),
            colors = ButtonDefaults.buttonColors(containerColor = AzulStu)
        ) {
            Text(
                text = "Volver",
                color = Color.White,
                fontSize = 13.sp,
                fontWeight = FontWeight.SemiBold
            )
        }
    }
}

@Composable
fun EtiquetaEstadoPagoStu(estado: String) {
    val (fondo, texto) = when (estado.uppercase()) {
        "CONFIRMADO" -> FondoExito to TextoExito
        "RECHAZADO" -> FondoError to TextoError
        else -> FondoEstadoProximo to TextoEstadoProximo
    }
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(50))
            .background(fondo)
            .padding(horizontal = 10.dp, vertical = 4.dp)
    ) {
        Text(
            text = estado.uppercase(),
            fontSize = 10.sp,
            fontWeight = FontWeight.Bold,
            color = texto
        )
    }
}
