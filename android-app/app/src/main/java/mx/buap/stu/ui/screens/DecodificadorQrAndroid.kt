package mx.buap.stu.ui.screens

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap

/**
 * Decodifica una cadena Data URL (`data:image/png;base64,...`) o Base64 puro en [ImageBitmap] para Compose.
 */
fun decodificarQrBase64AImagen(imagenBase64: String?): ImageBitmap? {
    val crudo = imagenBase64?.trim()?.takeIf { it.isNotEmpty() } ?: return null
    val limpio = crudo.substringAfter("base64,", crudo)
    return runCatching {
        val bytes = Base64.decode(limpio, Base64.DEFAULT)
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
    }.getOrNull()
}
