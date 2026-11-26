package mx.buap.stu.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.buap.stu.ui.theme.*

/**
 * Logo circular institucional azul "STU" compartido por Ingreso y Registro.
 */
@Composable
fun LogoCircularStu() {
    Box(
        modifier = Modifier
            .size(72.dp)
            .clip(CircleShape)
            .background(AzulStu),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = "STU",
            color = Color.White,
            fontSize = 22.sp,
            fontWeight = FontWeight.Bold
        )
    }
}

/**
 * Banner de retroalimentación de validación (éxito o error) compartido por los formularios de autenticación.
 */
@Composable
fun BannerResultadoStu(
    esExito: Boolean,
    mensaje: String
) {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(if (esExito) FondoExito else FondoError)
            .padding(12.dp)
    ) {
        Text(
            text = mensaje,
            color = if (esExito) TextoExito else TextoError,
            fontSize = 13.sp,
            fontWeight = FontWeight.Medium
        )
    }
}
