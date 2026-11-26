package mx.buap.stu

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import mx.buap.stu.data.ControladorRedStu
import mx.buap.stu.data.RepositorioSalidasMemoria
import mx.buap.stu.data.RepositorioUsuarioMemoria
import mx.buap.stu.ui.navigation.NavegacionApp
import mx.buap.stu.ui.theme.TemaStu

class MainActivity : ComponentActivity() {

    private val repositorioUsuario = RepositorioUsuarioMemoria()
    private val repositorioSalidas = RepositorioSalidasMemoria()
    private lateinit var controladorRed: ControladorRedStu

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        controladorRed = ControladorRedStu(applicationContext)
        setContent {
            TemaStu {
                NavegacionApp(
                    repositorio = repositorioUsuario,
                    repositorioSalidas = repositorioSalidas,
                    controladorRed = controladorRed
                )
            }
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        if (::controladorRed.isInitialized && isFinishing) {
            controladorRed.tiempoReal.desconectar()
        }
    }
}
