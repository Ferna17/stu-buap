package mx.buap.stu.ui.viewmodels

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.launch
import mx.buap.stu.auth.ResultadoFormato
import mx.buap.stu.auth.ValidadorCredenciales
import mx.buap.stu.auth.ValidadorLogin
import mx.buap.stu.data.ControladorRedStu
import mx.buap.stu.data.RepositorioUsuario
import mx.buap.stu.data.ResultadoLogin
import mx.buap.stu.data.UsuarioSTU

/**
 * ViewModel para la pantalla de Ingreso (Login HU-01).
 * Implementa el patrón MVVM separando el estado y la lógica de validación de la interfaz gráfica Compose.
 */
class IngresoViewModel(
    private val repositorio: RepositorioUsuario,
    private val controladorRed: ControladorRedStu? = null
) : ViewModel() {

    var correo by mutableStateOf("")
        private set

    var matricula by mutableStateOf("")
        private set

    var contrasena by mutableStateOf("")
        private set

    var resultado by mutableStateOf<ResultadoLogin?>(null)
        private set

    var cargando by mutableStateOf(false)
        private set

    private val metricas = MedidorMetricasCaptura()

    val tiempoRespuestaMs: String
        get() = metricas.tiempoRespuestaMs

    val tiempoCapturaSeg: String
        get() = metricas.tiempoCapturaSeg

    val erroresDetectados: Int
        get() = metricas.erroresDetectados

    fun iniciarTemporizador() {
        metricas.iniciarTemporizador()
    }

    fun actualizarCorreo(nuevo: String) {
        iniciarTemporizador()
        correo = nuevo
    }

    fun actualizarMatricula(nueva: String) {
        iniciarTemporizador()
        matricula = nueva
    }

    fun actualizarContrasena(nueva: String) {
        iniciarTemporizador()
        contrasena = nueva
    }

    /**
     * Limpia mensajes o errores residuales de intentos previos de inicio de sesión.
     */
    fun limpiarErrorPrevio() {
        if (resultado?.ok == false) {
            resultado = null
        }
    }

    /**
     * Precarga los datos del nuevo estudiante registrado y activa el aviso de éxito (Flujo B).
     */
    fun aplicarRegistroExitoso(usuario: UsuarioSTU) {
        correo = usuario.correo
        matricula = usuario.matricula
        contrasena = usuario.contrasena
        resultado = ResultadoLogin(
            ok = true,
            mensaje = "¡Registro exitoso! Ya puedes ingresar al STU con tu cuenta.",
            usuario = usuario
        )
    }

    fun ejecutarLogin(onLoginExitoso: (UsuarioSTU) -> Unit) {
        if (controladorRed?.esModoServidor == true) {
            if (cargando) return
            val t0 = System.nanoTime()
            val formato = ValidadorCredenciales.validarFormato(
                correo = correo,
                matricula = matricula,
                contrasena = contrasena,
                mensajeCamposVacios = "Completa tu correo, matrícula y contraseña para entrar"
            )
            if (formato is ResultadoFormato.Invalido) {
                metricas.registrarResultado(t0, System.nanoTime(), false)
                resultado = ResultadoLogin(
                    ok = false,
                    campoError = formato.campoError,
                    mensaje = formato.mensaje
                )
                return
            }

            cargando = true
            resultado = null
            viewModelScope.launch {
                val resp = controladorRed.api.iniciarSesion(
                    correo = correo.trim(),
                    matricula = matricula.trim(),
                    contrasena = contrasena
                )
                val t1 = System.nanoTime()
                metricas.registrarResultado(
                    t0,
                    t1,
                    resp.resultado.ok && resp.resultado.usuario != null
                )
                cargando = false
                resultado = resp.resultado
                if (resp.resultado.ok && resp.resultado.usuario != null) {
                    controladorRed.activarSesionAutenticada(resp.token, resp.resultado.usuario)
                    onLoginExitoso(resp.resultado.usuario)
                }
            }
            return
        }

        val respuesta = metricas.medir(esExitoso = { it.ok && it.usuario != null }) {
            ValidadorLogin.validarLogin(
                correo = correo.trim(),
                matricula = matricula.trim(),
                contrasena = contrasena,
                baseDeDatos = repositorio.obtenerPadron()
            )
        }
        resultado = respuesta

        if (respuesta.ok && respuesta.usuario != null) {
            onLoginExitoso(respuesta.usuario)
        }
    }

    class Factory(
        private val repositorio: RepositorioUsuario,
        private val controladorRed: ControladorRedStu? = null
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            if (modelClass.isAssignableFrom(IngresoViewModel::class.java)) {
                return IngresoViewModel(repositorio, controladorRed) as T
            }
            throw IllegalArgumentException("Clase ViewModel desconocida: ${modelClass.name}")
        }
    }
}
