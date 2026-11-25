package mx.buap.stu.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.buap.stu.data.BoletoStu
import mx.buap.stu.data.UsuarioSTU
import mx.buap.stu.ui.theme.*
import mx.buap.stu.ui.viewmodels.BoletosViewModel

/**
 * Pantalla de Mis Boletos Digitales QR (HU-07 / HU-08), Cambio de Horario (HU-09) y Cancelación (HU-10).
 */
@Composable
fun PantallaMisBoletos(
    usuario: UsuarioSTU,
    viewModel: BoletosViewModel,
    onVolverInicio: () -> Unit,
    onIrARutas: () -> Unit
) {
    LaunchedEffect(Unit) {
        viewModel.cargarBoletos()
    }

    val clipboard = LocalClipboardManager.current
    var qrCopiadoId by remember { mutableStateOf<String?>(null) }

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
                titulo = "Mis boletos STU",
                subtitulo = "Código QR de abordaje, cambios y cancelación",
                onVolverInicio = onVolverInicio
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedButton(
                    onClick = { viewModel.cargarBoletos() },
                    enabled = !viewModel.cargando,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(50),
                    border = BorderStroke(1.dp, AzulStu)
                ) {
                    Text(
                        text = if (viewModel.cargando) "Actualizando..." else "Actualizar",
                        fontSize = 12.sp,
                        color = AzulOscuroStu,
                        fontWeight = FontWeight.SemiBold
                    )
                }
                Button(
                    onClick = onIrARutas,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(50),
                    colors = ButtonDefaults.buttonColors(containerColor = AzulStu)
                ) {
                    Text(
                        text = "Reservar salida",
                        fontSize = 12.sp,
                        color = Color.White,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }

            viewModel.mensajeEstado?.let { msg ->
                BannerResultadoStu(esExito = !viewModel.esError, mensaje = msg)
            }

            if (viewModel.boletos.isEmpty() && !viewModel.cargando) {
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
                            text = "No tienes boletos emitidos",
                            fontSize = 15.sp,
                            fontWeight = FontWeight.Bold,
                            color = AzulOscuroStu
                        )
                        Text(
                            text = "Entra a \"Rutas y salidas\", elige tu horario y confirma tu asiento para obtener tu código QR de abordaje.",
                            fontSize = 13.sp,
                            color = GrisTextoSecundario
                        )
                    }
                }
            }

            viewModel.boletos.forEach { boleto ->
                TarjetaBoletoStu(
                    boleto = boleto,
                    qrRecienCopiado = qrCopiadoId == boleto.id,
                    onCopiarQr = { codigo ->
                        clipboard.setText(AnnotatedString(codigo))
                        qrCopiadoId = boleto.id
                    },
                    onCambiarHorario = { viewModel.iniciarCambioHorario(boleto, usuario.matricula) },
                    onCancelarBoleto = { viewModel.iniciarCancelacion(boleto) }
                )
            }
        }
    }

    // Diálogo HU-09: Cambio de horario con rotación QR
    viewModel.boletoParaCambio?.let { boleto ->
        val opciones = viewModel.opcionesCambio
        AlertDialog(
            onDismissRequest = { viewModel.cerrarDialogoCambio() },
            containerColor = Color.White,
            shape = RoundedCornerShape(16.dp),
            title = {
                Text(
                    text = "Cambiar horario (${boleto.nombreRuta})",
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold,
                    color = AzulOscuroStu
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (opciones == null) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("Consultando salidas alternativas...", fontSize = 13.sp)
                        }
                    } else if (!opciones.elegible) {
                        BannerResultadoStu(esExito = false, mensaje = opciones.motivo)
                    } else if (opciones.salidasAlternativas.isEmpty()) {
                        BannerResultadoStu(
                            esExito = false,
                            mensaje = "No hay otros horarios disponibles en esta ruta por ahora."
                        )
                    } else {
                        Text(
                            text = "Cambios restantes: ${opciones.cambiosRestantes}. Al confirmar se invalidará el QR v${boleto.versionQr} y se emitirá uno nuevo.",
                            fontSize = 12.sp,
                            color = GrisTextoSecundario
                        )
                        opciones.salidasAlternativas.forEach { alt ->
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(10.dp))
                                    .background(FondoAzulSuave)
                                    .border(1.dp, BordeAzulSuave, RoundedCornerShape(10.dp))
                                    .clickable {
                                        viewModel.confirmarCambioHorario(alt.id, usuario.matricula)
                                    }
                                    .padding(12.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Column {
                                    Text(
                                        text = "${alt.horaSalida} • ${alt.anden}",
                                        fontSize = 13.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = AzulOscuroStu
                                    )
                                    Text(
                                        text = "${alt.totalDisponibles} lugares libres",
                                        fontSize = 11.sp,
                                        color = GrisTextoSecundario
                                    )
                                }
                                Text(
                                    text = "Elegir ›",
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = AzulStu
                                )
                            }
                        }
                    }
                }
            },
            confirmButton = {},
            dismissButton = {
                TextButton(onClick = { viewModel.cerrarDialogoCambio() }) {
                    Text("Cerrar", color = GrisTextoSecundario)
                }
            }
        )
    }

    // Diálogo HU-10: Previsualización y confirmación de cancelación
    viewModel.boletoParaCancelar?.let {
        val prev = viewModel.previsualizacionCancelacion
        AlertDialog(
            onDismissRequest = { viewModel.cerrarDialogoCancelacion() },
            containerColor = Color.White,
            shape = RoundedCornerShape(16.dp),
            title = {
                Text(
                    text = "Cancelar boleto",
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold,
                    color = TextoError
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (prev == null) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("Verificando política de cancelación...", fontSize = 13.sp)
                        }
                    } else if (!prev.elegible) {
                        BannerResultadoStu(esExito = false, mensaje = prev.motivo)
                    } else {
                        prev.consecuencias.forEach { punto ->
                            Text(
                                text = "• $punto",
                                fontSize = 12.sp,
                                color = NegroEtiqueta
                            )
                        }
                    }
                }
            },
            confirmButton = {
                if (prev?.elegible == true) {
                    Button(
                        onClick = { viewModel.confirmarCancelacion(usuario.matricula) },
                        shape = RoundedCornerShape(50),
                        colors = ButtonDefaults.buttonColors(containerColor = TextoError)
                    ) {
                        Text("Confirmar cancelación", color = Color.White, fontWeight = FontWeight.SemiBold)
                    }
                }
            },
            dismissButton = {
                TextButton(onClick = { viewModel.cerrarDialogoCancelacion() }) {
                    Text("Volver", color = GrisTextoSecundario)
                }
            }
        )
    }
}

@Composable
private fun TarjetaBoletoStu(
    boleto: BoletoStu,
    qrRecienCopiado: Boolean,
    onCopiarQr: (String) -> Unit,
    onCambiarHorario: () -> Unit,
    onCancelarBoleto: () -> Unit
) {
    val esConfirmado = boleto.estado.equals("CONFIRMADO", ignoreCase = true)
    val (fondoEstado, textoEstado) = when (boleto.estado.uppercase()) {
        "CONFIRMADO" -> FondoExito to TextoExito
        "UTILIZADO" -> FondoAzulSuave to AzulOscuroStu
        else -> FondoError to TextoError
    }

    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, if (esConfirmado) BordeAzulSuave else GrisBorde),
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
                    text = "${boleto.nombreRuta} • ${boleto.horaSalida}",
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Bold,
                    color = AzulOscuroStu
                )
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(50))
                        .background(fondoEstado)
                        .padding(horizontal = 10.dp, vertical = 4.dp)
                ) {
                    Text(
                        text = boleto.estado.uppercase(),
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold,
                        color = textoEstado
                    )
                }
            }

            if (boleto.origen.isNotBlank() || boleto.destino.isNotBlank()) {
                Text(
                    text = "${boleto.origen} → ${boleto.destino}",
                    fontSize = 12.sp,
                    color = GrisTextoSecundario
                )
            }

            val detalleAsiento = boleto.asiento?.let { "Asiento #$it" } ?: "Asiento liberado"
            Text(
                text = "${boleto.anden} • $detalleAsiento • QR v${boleto.versionQr}",
                fontSize = 13.sp,
                fontWeight = FontWeight.SemiBold,
                color = NegroEtiqueta
            )

            if (esConfirmado) {
                val bitmap = remember(boleto.imagenQrBase64) {
                    decodificarQrBase64AImagen(boleto.imagenQrBase64)
                }
                if (bitmap != null) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(FondoTarjetaStu)
                            .border(1.dp, GrisBorde, RoundedCornerShape(12.dp))
                            .padding(12.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Image(
                            bitmap = bitmap,
                            contentDescription = "Código QR de abordaje STU",
                            modifier = Modifier.size(190.dp)
                        )
                    }
                }

                boleto.codigoQr?.let { codigo ->
                    Text(
                        text = codigo,
                        fontSize = 10.sp,
                        fontFamily = FontFamily.Monospace,
                        color = GrisTextoSubtitulo
                    )
                    OutlinedButton(
                        onClick = { onCopiarQr(codigo) },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(50),
                        border = BorderStroke(1.dp, AzulStu)
                    ) {
                        Text(
                            text = if (qrRecienCopiado) "Código QR copiado ✓" else "Copiar código QR para validar",
                            fontSize = 12.sp,
                            color = AzulOscuroStu,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedButton(
                        onClick = onCambiarHorario,
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(50),
                        border = BorderStroke(1.dp, AzulOscuroStu)
                    ) {
                        Text("Cambiar horario", fontSize = 12.sp, color = AzulOscuroStu)
                    }
                    OutlinedButton(
                        onClick = onCancelarBoleto,
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(50),
                        border = BorderStroke(1.dp, TextoError)
                    ) {
                        Text("Cancelar", fontSize = 12.sp, color = TextoError)
                    }
                }
            } else {
                boleto.motivoCancelacion?.takeIf { it.isNotBlank() }?.let { motivo ->
                    Text(
                        text = "Motivo: $motivo",
                        fontSize = 12.sp,
                        color = TextoError
                    )
                }
            }
        }
    }
}
