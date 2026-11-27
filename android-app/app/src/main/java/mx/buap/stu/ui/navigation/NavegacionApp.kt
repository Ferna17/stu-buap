package mx.buap.stu.ui.navigation

import androidx.compose.animation.AnimatedContentTransitionScope
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.tooling.preview.Preview
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import mx.buap.stu.data.ControladorRedStu
import mx.buap.stu.data.FaseConexionServidor
import mx.buap.stu.data.RepositorioSalidas
import mx.buap.stu.data.RepositorioSalidasMemoria
import mx.buap.stu.data.RepositorioUsuario
import mx.buap.stu.data.RepositorioUsuarioMemoria
import mx.buap.stu.ui.screens.DialogoConfiguracionServidor
import mx.buap.stu.ui.screens.PantallaEstadoPagos
import mx.buap.stu.ui.screens.PantallaIngreso
import mx.buap.stu.ui.screens.PantallaInicioStu
import mx.buap.stu.ui.screens.PantallaMisBoletos
import mx.buap.stu.ui.screens.PantallaRecargaPasajes
import mx.buap.stu.ui.screens.PantallaRegistro
import mx.buap.stu.ui.screens.PantallaRutasSalidas
import mx.buap.stu.ui.theme.TemaStu
import mx.buap.stu.ui.viewmodels.BoletosViewModel
import mx.buap.stu.ui.viewmodels.IngresoViewModel
import mx.buap.stu.ui.viewmodels.InicioViewModel
import mx.buap.stu.ui.viewmodels.PagosViewModel
import mx.buap.stu.ui.viewmodels.RegistroViewModel
import mx.buap.stu.ui.viewmodels.RutasViewModel

object DestinosStu {
    const val INGRESO = "ingreso"
    const val REGISTRO = "registro"
    const val INICIO = "inicio"
    const val RUTAS = "rutas"
    const val RECARGA = "recarga"
    const val PAGOS = "pagos"
    const val BOLETOS = "boletos"
}

private data class DatosRegistroIniciales(
    val correo: String = "",
    val matricula: String = "",
    val contrasena: String = ""
)

/**
 * Grafo central de navegación con Navigation Compose.
 * Conecta Ingreso, Registro, Inicio STU, Recarga SPEI, Estado de Pagos, Rutas y Mis Boletos QR.
 */
@Composable
fun NavegacionApp(
    repositorio: RepositorioUsuario,
    repositorioSalidas: RepositorioSalidas = remember { RepositorioSalidasMemoria() },
    controladorRed: ControladorRedStu? = null
) {
    val navController = rememberNavController()
    var datosPrecargadosRegistro by remember { mutableStateOf(DatosRegistroIniciales()) }
    var mostrarDialogoServidor by remember { mutableStateOf(false) }

    val ingresoViewModel: IngresoViewModel = viewModel(
        factory = IngresoViewModel.Factory(repositorio, controladorRed)
    )
    val inicioViewModel: InicioViewModel = viewModel(
        factory = InicioViewModel.Factory(repositorio, controladorRed)
    )
    val pagosViewModel: PagosViewModel = viewModel(
        factory = PagosViewModel.Factory(
            controladorRed = controladorRed,
            onSaldoActualizado = { nuevoSaldo -> inicioViewModel.aplicarNuevoSaldo(nuevoSaldo) }
        )
    )
    val boletosViewModel: BoletosViewModel = viewModel(
        factory = BoletosViewModel.Factory(
            controladorRed = controladorRed,
            onSaldoActualizado = { nuevoSaldo -> inicioViewModel.aplicarNuevoSaldo(nuevoSaldo) }
        )
    )

    val destinoInicial = remember(controladorRed) {
        if (controladorRed?.esModoServidor == true && controladorRed.sesion.tieneSesionActiva) {
            DestinosStu.INICIO
        } else {
            DestinosStu.INGRESO
        }
    }

    LaunchedEffect(inicioViewModel.sesionExpiradaPorServidor) {
        if (inicioViewModel.sesionExpiradaPorServidor) {
            inicioViewModel.consumirSesionExpirada()
            navController.navigate(DestinosStu.INGRESO) {
                popUpTo(0) { inclusive = true }
            }
        }
    }

    NavHost(
        navController = navController,
        startDestination = destinoInicial
    ) {
        composable(
            route = DestinosStu.INGRESO,
            enterTransition = {
                slideIntoContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Right,
                    animationSpec = tween(350)
                ) + fadeIn(animationSpec = tween(350))
            },
            exitTransition = {
                slideOutOfContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Left,
                    animationSpec = tween(350)
                ) + fadeOut(animationSpec = tween(350))
            },
            popEnterTransition = {
                slideIntoContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Right,
                    animationSpec = tween(350)
                ) + fadeIn(animationSpec = tween(350))
            },
            popExitTransition = {
                slideOutOfContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Left,
                    animationSpec = tween(350)
                ) + fadeOut(animationSpec = tween(350))
            }
        ) {
            PantallaIngreso(
                viewModel = ingresoViewModel,
                onLoginExitoso = { usuario ->
                    inicioViewModel.cargarUsuario(usuario)
                    inicioViewModel.recargarSaldoDesdeRepositorio(usuario.matricula)
                    navController.navigate(DestinosStu.INICIO) {
                        popUpTo(DestinosStu.INGRESO) { inclusive = true }
                    }
                },
                onIrARegistro = { precargar ->
                    ingresoViewModel.limpiarErrorPrevio()
                    datosPrecargadosRegistro = if (precargar) {
                        DatosRegistroIniciales(
                            correo = ingresoViewModel.correo,
                            matricula = ingresoViewModel.matricula,
                            contrasena = ingresoViewModel.contrasena
                        )
                    } else {
                        DatosRegistroIniciales()
                    }
                    navController.navigate(DestinosStu.REGISTRO) {
                        launchSingleTop = true
                    }
                },
                controladorRed = controladorRed,
                onAbrirConfigServidor = if (controladorRed != null) {
                    { mostrarDialogoServidor = true }
                } else {
                    null
                }
            )
        }

        composable(
            route = DestinosStu.REGISTRO,
            enterTransition = {
                slideIntoContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Left,
                    animationSpec = tween(350)
                ) + fadeIn(animationSpec = tween(350))
            },
            exitTransition = {
                slideOutOfContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Right,
                    animationSpec = tween(350)
                ) + fadeOut(animationSpec = tween(350))
            },
            popEnterTransition = {
                slideIntoContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Left,
                    animationSpec = tween(350)
                ) + fadeIn(animationSpec = tween(350))
            },
            popExitTransition = {
                slideOutOfContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Right,
                    animationSpec = tween(350)
                ) + fadeOut(animationSpec = tween(350))
            }
        ) {
            val registroViewModel: RegistroViewModel = viewModel(
                factory = RegistroViewModel.Factory(repositorio, controladorRed)
            )

            LaunchedEffect(datosPrecargadosRegistro) {
                registroViewModel.precargarDatos(
                    correoInicial = datosPrecargadosRegistro.correo,
                    matriculaInicial = datosPrecargadosRegistro.matricula,
                    contrasenaInicial = datosPrecargadosRegistro.contrasena
                )
            }

            PantallaRegistro(
                viewModel = registroViewModel,
                onRegistroExitoso = { nuevoUsuario ->
                    datosPrecargadosRegistro = DatosRegistroIniciales()
                    ingresoViewModel.aplicarRegistroExitoso(nuevoUsuario)
                    navController.popBackStack(DestinosStu.INGRESO, inclusive = false)
                },
                onVolverALogin = {
                    datosPrecargadosRegistro = DatosRegistroIniciales()
                    val regresoALogin = navController.popBackStack(
                        DestinosStu.INGRESO,
                        inclusive = false
                    )
                    if (!regresoALogin) {
                        navController.navigate(DestinosStu.INGRESO) {
                            launchSingleTop = true
                        }
                    }
                },
                controladorRed = controladorRed,
                onAbrirConfigServidor = if (controladorRed != null) {
                    { mostrarDialogoServidor = true }
                } else {
                    null
                }
            )
        }

        composable(
            route = DestinosStu.INICIO,
            enterTransition = {
                slideIntoContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Up,
                    animationSpec = tween(350)
                ) + fadeIn(animationSpec = tween(350))
            },
            exitTransition = {
                slideOutOfContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Down,
                    animationSpec = tween(350)
                ) + fadeOut(animationSpec = tween(350))
            }
        ) {
            val estadoSalud = controladorRed?.estadoSalud?.collectAsState()?.value

            LaunchedEffect(Unit) {
                controladorRed?.reportarPantalla("Inicio STU")
                inicioViewModel.actualizarSaldoDesdeServidor()
            }

            LaunchedEffect(estadoSalud?.fase) {
                if (estadoSalud?.fase == FaseConexionServidor.CONECTADO) {
                    controladorRed.reportarPantalla("Inicio STU")
                    inicioViewModel.actualizarSaldoDesdeServidor()
                }
            }

            PantallaInicioStu(
                viewModel = inicioViewModel,
                onIrARecargar = {
                    navController.navigate(DestinosStu.RECARGA) {
                        launchSingleTop = true
                    }
                },
                onIrAEstadoPagos = {
                    navController.navigate(DestinosStu.PAGOS) {
                        launchSingleTop = true
                    }
                },
                onIrARutas = {
                    navController.navigate(DestinosStu.RUTAS) {
                        launchSingleTop = true
                    }
                },
                onIrABoletos = {
                    navController.navigate(DestinosStu.BOLETOS) {
                        launchSingleTop = true
                    }
                },
                onCerrarSesion = {
                    inicioViewModel.limpiarSesion()
                    navController.navigate(DestinosStu.INGRESO) {
                        popUpTo(0) { inclusive = true }
                    }
                },
                controladorRed = controladorRed,
                onAbrirConfigServidor = if (controladorRed != null) {
                    { mostrarDialogoServidor = true }
                } else {
                    null
                }
            )
        }

        composable(
            route = DestinosStu.RUTAS,
            enterTransition = {
                slideIntoContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Left,
                    animationSpec = tween(350)
                ) + fadeIn(animationSpec = tween(350))
            },
            exitTransition = {
                slideOutOfContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Right,
                    animationSpec = tween(350)
                ) + fadeOut(animationSpec = tween(350))
            },
            popEnterTransition = {
                slideIntoContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Left,
                    animationSpec = tween(350)
                ) + fadeIn(animationSpec = tween(350))
            },
            popExitTransition = {
                slideOutOfContainer(
                    towards = AnimatedContentTransitionScope.SlideDirection.Right,
                    animationSpec = tween(350)
                ) + fadeOut(animationSpec = tween(350))
            }
        ) {
            val usuarioActual = inicioViewModel.usuarioActual
            if (usuarioActual != null) {
                LaunchedEffect(Unit) {
                    controladorRed?.reportarPantalla("Rutas y Asientos")
                }
                val rutasViewModel: RutasViewModel = viewModel(
                    factory = RutasViewModel.Factory(
                        repositorioSalidas = repositorioSalidas,
                        controladorRed = controladorRed,
                        onSaldoActualizado = { nuevoSaldo -> inicioViewModel.aplicarNuevoSaldo(nuevoSaldo) }
                    )
                )
                PantallaRutasSalidas(
                    usuario = usuarioActual,
                    viewModel = rutasViewModel,
                    onVolverInicio = {
                        navController.popBackStack(DestinosStu.INICIO, inclusive = false)
                    },
                    onIrARecargar = {
                        navController.navigate(DestinosStu.RECARGA) {
                            launchSingleTop = true
                        }
                    },
                    onVerMisBoletos = if (controladorRed?.esModoServidor == true) {
                        {
                            navController.navigate(DestinosStu.BOLETOS) {
                                launchSingleTop = true
                            }
                        }
                    } else {
                        null
                    }
                )
            }
        }

        composable(route = DestinosStu.RECARGA) {
            val usuarioActual = inicioViewModel.usuarioActual
            if (usuarioActual != null) {
                LaunchedEffect(Unit) {
                    controladorRed?.reportarPantalla("Recargar Pasajes SPEI")
                }
                PantallaRecargaPasajes(
                    usuario = usuarioActual,
                    viewModel = pagosViewModel,
                    onVolverInicio = {
                        navController.popBackStack(DestinosStu.INICIO, inclusive = false)
                    },
                    onIrAEstadoPagos = {
                        navController.navigate(DestinosStu.PAGOS) {
                            launchSingleTop = true
                        }
                    }
                )
            }
        }

        composable(route = DestinosStu.PAGOS) {
            val usuarioActual = inicioViewModel.usuarioActual
            if (usuarioActual != null) {
                LaunchedEffect(Unit) {
                    controladorRed?.reportarPantalla("Estado de Pagos")
                }
                PantallaEstadoPagos(
                    usuario = usuarioActual,
                    viewModel = pagosViewModel,
                    onVolverInicio = {
                        navController.popBackStack(DestinosStu.INICIO, inclusive = false)
                    },
                    onIrARecargar = {
                        navController.navigate(DestinosStu.RECARGA) {
                            launchSingleTop = true
                        }
                    }
                )
            }
        }

        composable(route = DestinosStu.BOLETOS) {
            val usuarioActual = inicioViewModel.usuarioActual
            if (usuarioActual != null) {
                LaunchedEffect(Unit) {
                    controladorRed?.reportarPantalla("Mis Boletos QR")
                }
                PantallaMisBoletos(
                    usuario = usuarioActual,
                    viewModel = boletosViewModel,
                    onVolverInicio = {
                        navController.popBackStack(DestinosStu.INICIO, inclusive = false)
                    },
                    onIrARutas = {
                        navController.navigate(DestinosStu.RUTAS) {
                            launchSingleTop = true
                        }
                    }
                )
            }
        }
    }

    if (mostrarDialogoServidor && controladorRed != null) {
        DialogoConfiguracionServidor(
            controladorRed = controladorRed,
            onCerrar = { mostrarDialogoServidor = false }
        )
    }
}

@Preview(name = "Flujo Completo Interactivo STU (Login <-> Registro <-> Inicio)", showBackground = true, showSystemUi = true)
@Composable
fun VistaPreviaFlujoCompletoAuth() {
    TemaStu {
        val repo = RepositorioUsuarioMemoria()
        NavegacionApp(repositorio = repo)
    }
}
