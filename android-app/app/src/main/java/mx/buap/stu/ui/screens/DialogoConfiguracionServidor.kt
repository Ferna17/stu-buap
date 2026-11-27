package mx.buap.stu.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.launch
import mx.buap.stu.data.ControladorRedStu
import mx.buap.stu.data.EstadoSaludConexion
import mx.buap.stu.data.FaseConexionServidor
import mx.buap.stu.network.EstadoConexionServidor
import mx.buap.stu.network.GestorConfiguracionServidor
import mx.buap.stu.network.ModoConexionStu
import mx.buap.stu.network.ResultadoSaludServidor
import mx.buap.stu.ui.theme.*

/**
 * Píldora compacta que muestra el modo actual de servidor (Conectando / Conectado / En vivo / Local) y abre el selector.
 */
@Composable
fun InsigniaServidorStu(
    estadoConexion: EstadoConexionServidor,
    wsConectado: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    estadoSalud: EstadoSaludConexion? = null
) {
    val esRemoto = estadoConexion.modo == ModoConexionStu.SERVIDOR_REMOTO
    val hostCorto = acortarUrl(estadoConexion.urlBase)
    val fase = estadoSalud?.fase ?: FaseConexionServidor.INACTIVO

    val textoEstado = when {
        !esRemoto -> "Modo local (memoria) • Configurar"
        wsConectado -> "Servidor en vivo • $hostCorto"
        fase == FaseConexionServidor.CONECTADO ->
            "Conectado (${estadoSalud?.latenciaMs ?: 1} ms) • $hostCorto"
        fase == FaseConexionServidor.CONECTANDO ->
            "Conectando a $hostCorto..."
        fase == FaseConexionServidor.SIN_CONEXION ->
            "Sin conexión • $hostCorto"
        else -> "Servidor: $hostCorto"
    }
    val fondo = when {
        !esRemoto -> FondoTarjetaStu
        wsConectado || fase == FaseConexionServidor.CONECTADO -> FondoExito
        fase == FaseConexionServidor.SIN_CONEXION -> FondoErrorSuave
        else -> FondoAzulSuave
    }
    val punto = when {
        !esRemoto -> GrisTextoSecundario
        wsConectado || fase == FaseConexionServidor.CONECTADO -> TextoExito
        fase == FaseConexionServidor.SIN_CONEXION -> TextoError
        else -> AzulStu
    }
    val colorTexto = when {
        !esRemoto -> GrisTextoSubtitulo
        wsConectado || fase == FaseConexionServidor.CONECTADO -> TextoExito
        fase == FaseConexionServidor.SIN_CONEXION -> TextoError
        else -> AzulOscuroStu
    }

    Row(
        modifier = modifier
            .clip(RoundedCornerShape(50))
            .background(fondo)
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 7.dp)
            .testTag("insignia_config_servidor"),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        if (esRemoto && fase == FaseConexionServidor.CONECTANDO && !wsConectado) {
            CircularProgressIndicator(
                modifier = Modifier.size(10.dp),
                strokeWidth = 1.5.dp,
                color = AzulStu
            )
        } else {
            Box(
                modifier = Modifier
                    .size(8.dp)
                    .clip(CircleShape)
                    .background(punto)
            )
        }
        Text(
            text = textoEstado,
            fontSize = 11.sp,
            fontWeight = FontWeight.SemiBold,
            color = colorTexto,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f, fill = false)
        )
        Text(
            text = "Cambiar",
            fontSize = 11.sp,
            fontWeight = FontWeight.Bold,
            color = AzulStu
        )
    }
}

private fun acortarUrl(url: String): String =
    url.removePrefix("https://").removePrefix("http://").trimEnd('/')

/**
 * Diálogo modal para alternar entre Servidor FastAPI (Wi-Fi, Emulador, USB, Cloudflare) y Modo Local.
 */
@Composable
fun DialogoConfiguracionServidor(
    controladorRed: ControladorRedStu,
    onCerrar: () -> Unit
) {
    val estadoActual by controladorRed.estadoConexion.collectAsState()
    var modoSeleccionado by remember(estadoActual) { mutableStateOf(estadoActual.modo) }
    var urlTexto by remember(estadoActual) { mutableStateOf(estadoActual.urlBase) }
    var probando by remember { mutableStateOf(false) }
    var resultadoPrueba by remember { mutableStateOf<ResultadoSaludServidor?>(null) }
    var avisoPegado by remember { mutableStateOf<String?>(null) }
    val portapapeles = LocalClipboardManager.current
    val ambito = rememberCoroutineScope()

    AlertDialog(
        onDismissRequest = onCerrar,
        containerColor = Color.White,
        shape = RoundedCornerShape(16.dp),
        title = {
            Text(
                text = "Conexión con Servidor STU",
                fontSize = 17.sp,
                fontWeight = FontWeight.Bold,
                color = AzulOscuroStu
            )
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    text = "Elige cómo quieres probar la aplicación:",
                    fontSize = 12.sp,
                    color = GrisTextoSecundario
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    FilterChip(
                        selected = modoSeleccionado == ModoConexionStu.SERVIDOR_REMOTO,
                        onClick = { modoSeleccionado = ModoConexionStu.SERVIDOR_REMOTO },
                        label = { Text("Servidor FastAPI", fontSize = 12.sp) },
                        modifier = Modifier.weight(1f)
                    )
                    FilterChip(
                        selected = modoSeleccionado == ModoConexionStu.MEMORIA_LOCAL,
                        onClick = {
                            modoSeleccionado = ModoConexionStu.MEMORIA_LOCAL
                            resultadoPrueba = null
                        },
                        label = { Text("Memoria local", fontSize = 12.sp) },
                        modifier = Modifier.weight(1f)
                    )
                }

                if (modoSeleccionado == ModoConexionStu.SERVIDOR_REMOTO) {
                    Text(
                        text = "Accesos rápidos:",
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = GrisTextoSubtitulo
                    )
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        AssistChip(
                            onClick = {
                                val textoPegado = portapapeles.getText()?.text.orEmpty()
                                val extraida = GestorConfiguracionServidor.extraerUrlDesdeTexto(textoPegado)
                                if (extraida != null) {
                                    urlTexto = extraida
                                    resultadoPrueba = null
                                    avisoPegado = "Enlace detectado y pegado: ${acortarUrl(extraida)}"
                                } else {
                                    avisoPegado = "No se encontró una IP o enlace Cloudflare en el portapapeles."
                                }
                            },
                            label = { Text("Pegar enlace", fontSize = 11.sp, fontWeight = FontWeight.Bold) }
                        )
                        AssistChip(
                            onClick = { urlTexto = GestorConfiguracionServidor.URL_LAN_COMPILADA; avisoPegado = null },
                            label = { Text("Wi-Fi LAN", fontSize = 11.sp) }
                        )
                        AssistChip(
                            onClick = { urlTexto = GestorConfiguracionServidor.URL_EMULADOR_DEFECTO; avisoPegado = null },
                            label = { Text("Emulador", fontSize = 11.sp) }
                        )
                        AssistChip(
                            onClick = { urlTexto = GestorConfiguracionServidor.URL_USB_REVERSE; avisoPegado = null },
                            label = { Text("USB adb", fontSize = 11.sp) }
                        )
                    }

                    if (estadoActual.urlsRecientes.isNotEmpty()) {
                        Text(
                            text = "Redes guardadas (casa / universidad / túnel):",
                            fontSize = 11.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = GrisTextoSubtitulo
                        )
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            estadoActual.urlsRecientes.forEach { urlReciente ->
                                AssistChip(
                                    onClick = {
                                        urlTexto = urlReciente
                                        resultadoPrueba = null
                                        avisoPegado = null
                                    },
                                    label = {
                                        Text(
                                            text = acortarUrl(urlReciente),
                                            fontSize = 10.sp,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                    }
                                )
                            }
                        }
                    }

                    OutlinedTextField(
                        value = urlTexto,
                        onValueChange = {
                            urlTexto = it
                            resultadoPrueba = null
                            avisoPegado = null
                        },
                        label = { Text("Dirección del servidor", fontSize = 12.sp) },
                        placeholder = { Text("http://192.168.1.XX:8000 o https://...trycloudflare.com", fontSize = 12.sp) },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(8.dp)
                    )

                    avisoPegado?.let { nota ->
                        Text(
                            text = nota,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Medium,
                            color = AzulOscuroStu
                        )
                    }

                    Text(
                        text = "• Wi-Fi (casa/BUAP): ejecuta iniciar_red_local.bat y pega la IPv4.\n" +
                            "• Túnel Cloudflare: copia el enlace https://...trycloudflare.com y toca 'Pegar enlace' (la primera conexión TLS puede tardar 2–4 s).",
                        fontSize = 11.sp,
                        color = GrisTextoSecundario,
                        lineHeight = 15.sp
                    )

                    OutlinedButton(
                        onClick = {
                            controladorRed.cambiarConfiguracion(ModoConexionStu.SERVIDOR_REMOTO, urlTexto)
                            probando = true
                            resultadoPrueba = null
                            ambito.launch {
                                val res = controladorRed.api.verificarSalud()
                                resultadoPrueba = res
                                probando = false
                            }
                        },
                        enabled = !probando,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(50),
                        border = BorderStroke(1.dp, AzulStu)
                    ) {
                        if (probando) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(16.dp),
                                strokeWidth = 2.dp,
                                color = AzulStu
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("Probando conexión...", fontSize = 12.sp, color = AzulOscuroStu)
                        } else {
                            Text("Probar conexión (/salud)", fontSize = 12.sp, color = AzulOscuroStu)
                        }
                    }

                    resultadoPrueba?.let { res ->
                        BannerResultadoStu(esExito = res.ok, mensaje = res.mensaje)
                    }
                } else {
                    BannerResultadoStu(
                        esExito = true,
                        mensaje = "El modo local funciona sin servidor ni internet usando datos en memoria."
                    )
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    controladorRed.cambiarConfiguracion(modoSeleccionado, urlTexto)
                    onCerrar()
                },
                shape = RoundedCornerShape(50),
                colors = ButtonDefaults.buttonColors(containerColor = AzulStu)
            ) {
                Text("Guardar", color = Color.White, fontWeight = FontWeight.SemiBold)
            }
        },
        dismissButton = {
            TextButton(onClick = onCerrar) {
                Text("Cancelar", color = GrisTextoSecundario)
            }
        }
    )
}
