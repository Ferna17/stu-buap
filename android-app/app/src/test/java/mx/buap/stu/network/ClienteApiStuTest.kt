package mx.buap.stu.network

import kotlinx.coroutines.runBlocking
import mx.buap.stu.rutas.EstadoAsiento
import mx.buap.stu.rutas.EstadoSalida
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class ClienteApiStuTest {

    private lateinit var servidorMock: MockWebServer
    private var tokenPrueba: String? = null
    private lateinit var cliente: ClienteApiStu

    @Before
    fun configurar() {
        servidorMock = MockWebServer()
        servidorMock.start()
        tokenPrueba = null
        cliente = ClienteApiStu(
            proveedorUrlBase = { servidorMock.url("/").toString().trimEnd('/') },
            proveedorToken = { tokenPrueba },
            proveedorDispositivoId = { "test-device-01" },
            proveedorModelo = { "JUnit Pixel" }
        )
    }

    @After
    fun cerrar() {
        servidorMock.shutdown()
    }

    @Test
    fun verificarSaludDevuelveOkYMetadatos() = runBlocking {
        servidorMock.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"ok":true,"servicio":"STU BUAP — API y Panel Operativo","version":"1.0.0"}""")
        )

        val res = cliente.verificarSalud()
        assertTrue(res.ok)
        assertEquals("1.0.0", res.version)
        assertTrue(res.latenciaMs >= 1L)

        val fallo = cliente.verificarSaludEnUrl("http://127.0.0.1:1", timeoutMs = 400L)
        assertFalse(fallo.ok)
        assertTrue(fallo.mensaje.isNotBlank())
    }

    @Test
    fun iniciarSesionExitosoYErrorSinRegistroPrevio() = runBlocking {
        servidorMock.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "ok": true,
                      "mensaje": "¡Acceso concedido! Bienvenido al STU BUAP",
                      "token": "jwt.token.prueba",
                      "usuario": {
                        "id": 1,
                        "correo": "mateo.morales@alumno.buap.mx",
                        "matricula": "202345678",
                        "nombres": "Mateo",
                        "apellidos": "Morales Vega",
                        "nombre": "Mateo Morales Vega",
                        "pasajesDisponibles": 10,
                        "rol": "ESTUDIANTE",
                        "estado": "ACTIVO"
                      }
                    }
                    """.trimIndent()
                )
        )

        val okResp = cliente.iniciarSesion("mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
        assertTrue(okResp.resultado.ok)
        assertEquals("jwt.token.prueba", okResp.token)
        assertEquals(10, okResp.resultado.usuario?.pasajesDisponibles)
        assertEquals("Mateo Morales Vega", okResp.resultado.usuario?.nombre)

        val peticion = servidorMock.takeRequest()
        assertEquals("test-device-01", peticion.getHeader("X-Dispositivo-Id"))
        assertEquals("JUnit Pixel", peticion.getHeader("X-Dispositivo-Modelo"))

        servidorMock.enqueue(
            MockResponse()
                .setResponseCode(404)
                .setBody("""{"ok":false,"campoError":"registro","mensaje":"Sin registro previo","puedeRegistrarse":true}""")
        )
        val noReg = cliente.iniciarSesion("nuevo@alumno.buap.mx", "202599999", "Clave1234")
        assertFalse(noReg.resultado.ok)
        assertTrue(noReg.resultado.puedeRegistrarse)
        assertEquals("registro", noReg.resultado.campoError)
    }

    @Test
    fun obtenerSalidasMapeaMapaAsientosYEstadosOperativos() = runBlocking {
        tokenPrueba = "jwt.estudiante"
        servidorMock.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "ok": true,
                      "salidas": [
                        {
                          "id": "cu-cu2-1430",
                          "rutaId": "CU-CU2",
                          "nombreRuta": "CU-CU2",
                          "horaSalida": "14:30",
                          "anden": "Andén 3",
                          "capacidad": 36,
                          "totalOcupados": 2,
                          "totalDisponibles": 34,
                          "estadoBase": "DISPONIBLE",
                          "estadoActual": "DISPONIBLE",
                          "miAsiento": 2,
                          "mapaAsientos": [
                            {"numero": 1, "estado": "OCUPADO"},
                            {"numero": 2, "estado": "MI_ASIENTO"},
                            {"numero": 3, "estado": "DISPONIBLE"}
                          ]
                        },
                        {
                          "id": "cu-cu2-cancelada",
                          "rutaId": "CU-CU2",
                          "nombreRuta": "CU-CU2",
                          "horaSalida": "19:00",
                          "anden": "Andén 1",
                          "capacidad": 36,
                          "totalOcupados": 0,
                          "totalDisponibles": 36,
                          "estadoBase": "CANCELADA",
                          "estadoActual": "CANCELADA",
                          "mapaAsientos": []
                        }
                      ]
                    }
                    """.trimIndent()
                )
        )

        val salidas = cliente.obtenerSalidas(rutaId = "CU-CU2", matricula = "202345678").getOrThrow()
        assertEquals(2, salidas.size)

        val primera = salidas[0]
        assertEquals(EstadoSalida.DISPONIBLE, primera.estadoActual)
        assertEquals(2, primera.buscarAsientoDeMatricula("202345678"))
        val mapa = primera.obtenerMapaAsientos("202345678")
        assertEquals(EstadoAsiento.OCUPADO, mapa[0].second)
        assertEquals(EstadoAsiento.MI_ASIENTO, mapa[1].second)
        assertEquals(EstadoAsiento.DISPONIBLE, mapa[2].second)

        assertEquals(EstadoSalida.CANCELADA, salidas[1].estadoActual)
    }

    @Test
    fun crearOrdenSpeiReservarBoletoYCancelarBoleto() = runBlocking {
        tokenPrueba = "jwt.estudiante"

        servidorMock.enqueue(
            MockResponse()
                .setResponseCode(201)
                .setBody(
                    """
                    {
                      "ok": true,
                      "mensaje": "Orden generada",
                      "orden": {
                        "id": "ord-1",
                        "cantidadPasajes": 5,
                        "precioUnitario": 5.0,
                        "montoTotal": 25.0,
                        "metodoPago": "SPEI",
                        "referenciaBancaria": "STU-ABCD123456",
                        "clabeDestino": "646180110400000123",
                        "estado": "PENDIENTE",
                        "instrucciones": "Transfiere $25.00 MXN"
                      }
                    }
                    """.trimIndent()
                )
        )
        val ordenRes = cliente.crearOrdenPago(5, "SPEI")
        assertTrue(ordenRes.ok)
        assertEquals("STU-ABCD123456", ordenRes.datos?.referenciaBancaria)
        assertEquals(25.0, ordenRes.datos?.montoTotal ?: 0.0, 0.01)
        servidorMock.takeRequest()

        servidorMock.enqueue(
            MockResponse()
                .setResponseCode(201)
                .setBody(
                    """
                    {
                      "ok": true,
                      "mensaje": "Salida confirmada. Tu asiento asignado es el 18 de 36.",
                      "pasajesDisponibles": 9,
                      "boleto": {
                        "id": "bol-1",
                        "matricula": "202345678",
                        "salidaId": "cu-cu2-1430",
                        "rutaId": "CU-CU2",
                        "nombreRuta": "CU-CU2",
                        "origen": "Ciudad Universitaria",
                        "destino": "CU2 Ecocampus Valsequillo",
                        "horaSalida": "14:30",
                        "anden": "Andén 3",
                        "asiento": 18,
                        "estado": "CONFIRMADO",
                        "versionQr": 1,
                        "codigoQr": "STU|bol-1|cu-cu2-1430|1|hmac",
                        "imagenQrBase64": "data:image/png;base64,iVBORw0KGgo="
                      }
                    }
                    """.trimIndent()
                )
        )
        val reservaRes = cliente.reservarBoleto("cu-cu2-1430", "202345678", asientoSolicitado = 25)
        assertTrue(reservaRes.resultado.ok)
        assertEquals(18, reservaRes.resultado.reserva?.asientoAsignado)
        assertEquals(9, reservaRes.pasajesDisponibles)
        assertNotNull(reservaRes.boleto?.codigoQr)
        val cuerpoReserva = servidorMock.takeRequest().body.readUtf8()
        assertTrue(cuerpoReserva.contains("\"asiento\":25"))

        servidorMock.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "ok": true,
                      "mensaje": "Boleto cancelado. Recuperaste 1 pasaje.",
                      "pasajesDisponibles": 10,
                      "boleto": {
                        "id": "bol-1",
                        "salidaId": "cu-cu2-1430",
                        "rutaId": "CU-CU2",
                        "nombreRuta": "CU-CU2",
                        "horaSalida": "14:30",
                        "anden": "Andén 3",
                        "asiento": null,
                        "estado": "CANCELADO",
                        "versionQr": 1
                      }
                    }
                    """.trimIndent()
                )
        )
        val cancelRes = cliente.cancelarBoleto("bol-1")
        assertTrue(cancelRes.ok)
        assertEquals("CANCELADO", cancelRes.datos?.estado)
        assertEquals(10, cancelRes.pasajesDisponibles)
    }

    @Test
    fun gestorSesionMantieneYLimpiarEstadoSinGuardarContrasena() {
        val gestor = GestorSesionStu()
        assertFalse(gestor.tieneSesionActiva)

        val usuario = mx.buap.stu.data.UsuarioSTU(
            correo = "mateo.morales@alumno.buap.mx",
            matricula = "202345678",
            contrasena = "",
            nombre = "Mateo Morales Vega",
            pasajesDisponibles = 10
        )
        gestor.iniciarSesion("jwt.token.activo", usuario)
        assertTrue(gestor.tieneSesionActiva)
        assertEquals("jwt.token.activo", gestor.tokenActual)

        gestor.actualizarSaldo(7)
        assertEquals(7, gestor.usuarioActual?.pasajesDisponibles)

        gestor.cerrarSesion()
        assertFalse(gestor.tieneSesionActiva)
        assertEquals(null, gestor.tokenActual)
        assertEquals(null, gestor.usuarioActual)
    }

    @Test
    fun reservarBoletoInterpretaError422EnArregloYMarca401SesionExpirada() = runBlocking {
        tokenPrueba = "jwt.estudiante"
        servidorMock.enqueue(
            MockResponse()
                .setResponseCode(422)
                .setBody("""{"detail":[{"loc":["body","asiento"],"msg":"Input should be greater than or equal to 1"}]}""")
        )
        val res422 = cliente.reservarBoleto("cu-cu2-1430", "202345678", asientoSolicitado = 0)
        assertFalse(res422.resultado.ok)
        assertFalse(res422.sesionExpirada)
        assertTrue(res422.resultado.mensaje.contains("greater than or equal to 1"))

        servidorMock.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"Token expirado"}"""))
        val res401 = cliente.reservarBoleto("cu-cu2-1430", "202345678", asientoSolicitado = 25)
        assertFalse(res401.resultado.ok)
        assertTrue(res401.sesionExpirada)
        assertEquals("Token expirado", res401.resultado.mensaje)
    }

    @Test
    fun extraerUrlDesdeTextoLimpiaMensajeDeWhatsAppYCloudflare() {
        val mensajeWhatsapp = "Hola profe, abra este link: https://stu-demo-buap.trycloudflare.com/panel gracias!"
        assertEquals(
            "https://stu-demo-buap.trycloudflare.com",
            GestorConfiguracionServidor.extraerUrlDesdeTexto(mensajeWhatsapp)
        )

        val sinEsquema = "Enlace temporal: prueba-buap.trycloudflare.com/salud"
        assertEquals(
            "https://prueba-buap.trycloudflare.com",
            GestorConfiguracionServidor.extraerUrlDesdeTexto(sinEsquema)
        )

        val ipLocal = "Servidor activo en 192.168.1.74:8000 listo"
        assertEquals(
            "http://192.168.1.74:8000",
            GestorConfiguracionServidor.extraerUrlDesdeTexto(ipLocal)
        )
    }

    @Test
    fun gestorConfiguracionConservaHistorialDeRedesEnCandidatosAutoConexion() {
        val gestor = GestorConfiguracionServidor(context = null)
        gestor.actualizarConfiguracion(ModoConexionStu.SERVIDOR_REMOTO, "http://192.168.1.50:8000")
        gestor.actualizarConfiguracion(ModoConexionStu.SERVIDOR_REMOTO, "http://10.20.30.40:8000")
        gestor.actualizarConfiguracion(ModoConexionStu.SERVIDOR_REMOTO, "https://tunel-buap.trycloudflare.com")

        val recientes = gestor.estado.value.urlsRecientes
        assertEquals("https://tunel-buap.trycloudflare.com", recientes[0])
        assertEquals("http://10.20.30.40:8000", recientes[1])
        assertEquals("http://192.168.1.50:8000", recientes[2])

        val candidatos = gestor.obtenerCandidatosAutoConexion()
        assertTrue(candidatos.contains("https://tunel-buap.trycloudflare.com"))
        assertTrue(candidatos.contains("http://10.20.30.40:8000"))
        assertTrue(candidatos.contains("http://192.168.1.50:8000"))
    }
}
