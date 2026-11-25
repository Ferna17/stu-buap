package mx.buap.stu.network

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import mx.buap.stu.data.UsuarioSTU

/**
 * Mantiene el token JWT vigente y el usuario autenticado en la sesión activa.
 */
class GestorSesionStu {
    private val _token = MutableStateFlow<String?>(null)
    val token: StateFlow<String?> = _token.asStateFlow()

    private val _usuario = MutableStateFlow<UsuarioSTU?>(null)
    val usuario: StateFlow<UsuarioSTU?> = _usuario.asStateFlow()

    val tokenActual: String?
        get() = _token.value

    val usuarioActual: UsuarioSTU?
        get() = _usuario.value

    fun iniciarSesion(tokenJwt: String?, usuarioAutenticado: UsuarioSTU) {
        _token.value = tokenJwt?.takeIf { it.isNotBlank() }
        _usuario.value = usuarioAutenticado
    }

    fun actualizarUsuario(usuarioActualizado: UsuarioSTU) {
        _usuario.value = usuarioActualizado
    }

    fun actualizarSaldo(pasajesDisponibles: Int) {
        val actual = _usuario.value ?: return
        _usuario.value = actual.copy(pasajesDisponibles = pasajesDisponibles.coerceAtLeast(0))
    }

    fun cerrarSesion() {
        _token.value = null
        _usuario.value = null
    }
}
