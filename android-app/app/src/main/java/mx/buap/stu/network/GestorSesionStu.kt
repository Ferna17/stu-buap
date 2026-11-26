package mx.buap.stu.network

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import mx.buap.stu.data.UsuarioSTU

/**
 * Mantiene y persiste de forma local el token JWT vigente y los metadatos públicos del estudiante
 * (sin almacenar nunca la contraseña en disco). Cuando [context] es nulo opera solo en RAM.
 */
class GestorSesionStu(context: Context? = null) {
    companion object {
        private const val NOMBRE_PREFS = "stu_buap_sesion"
        private const val CLAVE_TOKEN = "jwt_token"
        private const val CLAVE_CORREO = "usuario_correo"
        private const val CLAVE_MATRICULA = "usuario_matricula"
        private const val CLAVE_NOMBRE = "usuario_nombre"
        private const val CLAVE_PASAJES = "usuario_pasajes"
        private const val CLAVE_ESTADO = "usuario_estado"
    }

    private val preferencias: SharedPreferences? =
        context?.applicationContext?.getSharedPreferences(NOMBRE_PREFS, Context.MODE_PRIVATE)

    private val _token = MutableStateFlow<String?>(null)
    val token: StateFlow<String?> = _token.asStateFlow()

    private val _usuario = MutableStateFlow<UsuarioSTU?>(null)
    val usuario: StateFlow<UsuarioSTU?> = _usuario.asStateFlow()

    init {
        val tokenGuardado = preferencias?.getString(CLAVE_TOKEN, null)?.takeIf { it.isNotBlank() }
        val correoGuardado = preferencias?.getString(CLAVE_CORREO, null)?.takeIf { it.isNotBlank() }
        val matriculaGuardada = preferencias?.getString(CLAVE_MATRICULA, null)?.takeIf { it.isNotBlank() }
        if (tokenGuardado != null && correoGuardado != null && matriculaGuardada != null) {
            _token.value = tokenGuardado
            _usuario.value = UsuarioSTU(
                correo = correoGuardado,
                matricula = matriculaGuardada,
                contrasena = "",
                nombre = preferencias.getString(CLAVE_NOMBRE, null).orEmpty().ifBlank { "Estudiante STU" },
                pasajesDisponibles = preferencias.getInt(CLAVE_PASAJES, 0).coerceAtLeast(0),
                estado = preferencias.getString(CLAVE_ESTADO, "ACTIVO").orEmpty().ifBlank { "ACTIVO" }
            )
        }
    }

    val tokenActual: String?
        get() = _token.value

    val usuarioActual: UsuarioSTU?
        get() = _usuario.value

    val tieneSesionActiva: Boolean
        get() = !_token.value.isNullOrBlank() && _usuario.value != null

    fun iniciarSesion(tokenJwt: String?, usuarioAutenticado: UsuarioSTU) {
        val tokenLimpio = tokenJwt?.takeIf { it.isNotBlank() }
        _token.value = tokenLimpio
        _usuario.value = usuarioAutenticado
        if (tokenLimpio != null) {
            guardarEnPreferencias(tokenLimpio, usuarioAutenticado)
        } else {
            preferencias?.edit()?.clear()?.apply()
        }
    }

    fun actualizarUsuario(usuarioActualizado: UsuarioSTU) {
        _usuario.value = usuarioActualizado
        val tokenVigente = _token.value
        if (!tokenVigente.isNullOrBlank()) {
            guardarEnPreferencias(tokenVigente, usuarioActualizado)
        }
    }

    fun actualizarSaldo(pasajesDisponibles: Int) {
        val actual = _usuario.value ?: return
        val actualizado = actual.copy(pasajesDisponibles = pasajesDisponibles.coerceAtLeast(0))
        _usuario.value = actualizado
        val tokenVigente = _token.value
        if (!tokenVigente.isNullOrBlank()) {
            preferencias?.edit()?.putInt(CLAVE_PASAJES, actualizado.pasajesDisponibles)?.apply()
        }
    }

    fun cerrarSesion() {
        _token.value = null
        _usuario.value = null
        preferencias?.edit()?.clear()?.apply()
    }

    private fun guardarEnPreferencias(tokenJwt: String, usuario: UsuarioSTU) {
        preferencias?.edit()
            ?.putString(CLAVE_TOKEN, tokenJwt)
            ?.putString(CLAVE_CORREO, usuario.correo)
            ?.putString(CLAVE_MATRICULA, usuario.matricula)
            ?.putString(CLAVE_NOMBRE, usuario.nombre)
            ?.putInt(CLAVE_PASAJES, usuario.pasajesDisponibles.coerceAtLeast(0))
            ?.putString(CLAVE_ESTADO, usuario.estado)
            ?.apply()
    }
}
