package mx.buap.stu.network

import kotlinx.coroutines.runBlocking
import mx.buap.stu.data.UsuarioSTU
import mx.buap.stu.rutas.EstadoSalida
import mx.buap.stu.saldo.EvaluadorSaldo
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.SocketPolicy
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/**
 * Suite de 10 pruebas adversariales agresivas sobre el cliente REST, parser JSON,
 * normalización de URLs y tolerancia a respuestas maliciosas o corruptas del servidor.
 */
class ClienteApiAdversarialTest {

    private lateinit var servidorMock: MockWebServer
    private var tokenPrueba: String? = "jwt-valido"
    private lateinit var cliente: ClienteApiStu

    @Before
    fun configurar() {
        servidorMock = MockWebServer()
        servidorMock.start()
        cliente = ClienteApiStu(
            proveedorUrlBase = { servidorMock.url("/").toString().trimEnd('/') },
            proveedorToken = { tokenPrueba },
            proveedorDispositivoId = { "adv-device-01" },
            proveedorModelo = { "AdvTester" }
        )
    }

    @After
    fun cerrar() {
        servidorMock.shutdown()
    }

    @Test
    fun `ADV-NET-01 - Resistir HTML 502, cuerpo vacio, JSON truncado y arreglos raiz sin excepciones`() = runBlocking {
        val cuerposHostiles = listOf(
            "<html><body><h1>502 Bad Gateway</h1></body></html>",
            "",
            "{ \"ok\": true, \"usuario\": { \"correo\": ",
            "[]"
        )

        for (cuerpo in cuerposHostiles) {
            servidorMock.enqueue(MockResponse().setResponseCode(200).setBody(cuerpo))
            val resLogin = cliente.iniciarSesion("mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
            assertFalse(resLogin.resultado.ok)

            servidorMock.enqueue(MockResponse().setResponseCode(200).setBody(cuerpo))
            val resSalidas = cliente.obtenerSalidas()
            assertTrue(resSalidas.isFailure)

            servidorMock.enqueue(MockResponse().setResponseCode(200).setBody(cuerpo))
            val resBoletos = cliente.listarBoletos()
            assertTrue(resBoletos.isFailure)
        }
    }

    @Test
    fun `ADV-NET-02 - Resistir tipos JSON envenenados y campos nulos inesperados`() = runBlocking {
        servidorMock.enqueue(
            MockResponse().setResponseCode(200).setBody(
                """
                {
                  "ok": true,
                  "usuario": {
                    "correo": "mateo.morales@alumno.buap.mx",
                    "matricula": "202345678",
                    "pasajesDisponibles": "infinito",
                    "nombre": null,
                    "estado": 123
                  }
                }
                """.trimIndent()
            )
        )
        val perfil = cliente.obtenerPerfil()
        assertTrue(perfil.ok)
        assertEquals(0, perfil.usuario?.pasajesDisponibles)

        servidorMock.enqueue(
            MockResponse().setResponseCode(201).setBody(
                """
                {
                  "ok": true,
                  "orden": {
                    "id": "ord-x",
                    "cantidadPasajes": "muchos",
                    "montoTotal": {},
                    "referenciaBancaria": null
                  }
                }
                """.trimIndent()
            )
        )
        val orden = cliente.crearOrdenPago(3, "SPEI")
        assertTrue(orden.ok)
        assertEquals(0, orden.datos?.cantidadPasajes)
        assertEquals(0.0, orden.datos?.montoTotal ?: -1.0, 0.001)
    }

    @Test
    fun `ADV-NET-03 - Sanitizar asientos fuera de rango (-5, 0, 37, 999) y saldo negativo (-999)`() = runBlocking {
        servidorMock.enqueue(
            MockResponse().setResponseCode(200).setBody(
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
                      "estadoActual": "DISPONIBLE",
                      "mapaAsientos": [
                        {"numero": -5, "estado": "OCUPADO"},
                        {"numero": 0, "estado": "OCUPADO"},
                        {"numero": 1, "estado": "MI_ASIENTO"},
                        {"numero": 37, "estado": "OCUPADO"},
                        {"numero": 999, "estado": "OCUPADO"}
                      ]
                    }
                  ]
                }
                """.trimIndent()
            )
        )

        val salidas = cliente.obtenerSalidas(matricula = "202345678").getOrThrow()
        assertEquals(1, salidas.size)
        assertEquals(1, salidas[0].totalOcupados)
        assertEquals(35, salidas[0].totalDisponibles)

        val saldo = EvaluadorSaldo.evaluar(
            UsuarioSTU("a@alumno.buap.mx", "202345678", "Clave1234", pasajesDisponibles = -999)
        )
        assertEquals(0, saldo.pasajesDisponibles)
        assertTrue(saldo.requiereRecarga)
    }

    @Test
    fun `ADV-NET-04 - Soportar estadoActual desconocido sin lanzar IllegalArgumentException`() = runBlocking {
        servidorMock.enqueue(
            MockResponse().setResponseCode(200).setBody(
                """
                {
                  "ok": true,
                  "salidas": [
                    {
                      "id": "s-rara",
                      "rutaId": "CU-CU2",
                      "estadoActual": "ESTADO_FUTURO_DESCONOCIDO",
                      "totalOcupados": 5
                    }
                  ]
                }
                """.trimIndent()
            )
        )
        val salidas = cliente.obtenerSalidas().getOrThrow()
        assertEquals(EstadoSalida.DISPONIBLE, salidas[0].estadoActual)
    }

    @Test
    fun `ADV-NET-05 - Traducir HTTP 401, 403, 413, 429 y 503 a errores controlados en espanol`() = runBlocking {
        servidorMock.enqueue(MockResponse().setResponseCode(401).setBody("{}"))
        val p401 = cliente.obtenerPerfil()
        assertFalse(p401.ok)
        assertTrue(p401.sesionExpirada)

        for (codigo in listOf(403, 413, 429, 503)) {
            servidorMock.enqueue(MockResponse().setResponseCode(codigo).setBody("{}"))
            val res = cliente.crearOrdenPago(2, "SPEI")
            assertFalse(res.ok)
            assertTrue(res.mensaje.isNotBlank())
        }
    }

    @Test
    fun `ADV-NET-06 - Codificar parametros Query y Path para bloquear parameter y path smuggling`() = runBlocking {
        servidorMock.enqueue(MockResponse().setResponseCode(200).setBody("""{"ok":true,"salidas":[]}"""))
        cliente.obtenerSalidas(rutaId = "CU-CU2&incluir_titulares=true", matricula = "202345678&admin=1")
        val reqSalidas = servidorMock.takeRequest()
        assertFalse(reqSalidas.path.orEmpty().contains("&incluir_titulares=true"))
        assertTrue(reqSalidas.path.orEmpty().contains("%26incluir_titulares%3Dtrue"))

        servidorMock.enqueue(MockResponse().setResponseCode(404).setBody("""{"ok":false}"""))
        cliente.cancelarBoleto("../../administracion/metricas")
        val reqCancel = servidorMock.takeRequest()
        assertFalse(reqCancel.path.orEmpty().contains("/administracion/metricas"))
    }

    @Test
    fun `ADV-NET-07 - Rechazar esquemas peligrosos javascript, file, data y CRLF en normalizarUrlBase`() {
        val defect = GestorConfiguracionServidor.URL_EMULADOR_DEFECTO
        assertEquals(defect, GestorConfiguracionServidor.normalizarUrlBase("javascript:alert(1)"))
        assertEquals(defect, GestorConfiguracionServidor.normalizarUrlBase("file:///etc/passwd"))
        assertEquals(defect, GestorConfiguracionServidor.normalizarUrlBase("data:text/html,<script>"))
        assertEquals(defect, GestorConfiguracionServidor.normalizarUrlBase("http://evil.com\r\nX-Inject: 1"))
        assertEquals(defect, GestorConfiguracionServidor.normalizarUrlBase("http://evil.com/ruta espacio"))
        assertEquals(defect, GestorConfiguracionServidor.normalizarUrlBase("   "))
        assertEquals("http://192.168.1.100:8000", GestorConfiguracionServidor.normalizarUrlBase("192.168.1.100:8000///"))
        assertEquals("http://192.168.1.100:8000", GestorConfiguracionServidor.normalizarUrlBase("http://192.168.1.100:8000/panel"))
        assertEquals("https://demo.trycloudflare.com", GestorConfiguracionServidor.normalizarUrlBase("demo.trycloudflare.com/"))
        assertEquals("https://demo.trycloudflare.com", GestorConfiguracionServidor.normalizarUrlBase("http://demo.trycloudflare.com"))
        assertEquals("https://demo.trycloudflare.com", GestorConfiguracionServidor.normalizarUrlBase("http://demo.trycloudflare.com/panel/"))
        assertEquals("https://demo.trycloudflare.com", GestorConfiguracionServidor.normalizarUrlBase("https://demo.trycloudflare.com/panel"))
    }

    @Test
    fun `ADV-NET-08 - Recuperarse ante desconexion abrupta de socket sin crashear`() = runBlocking {
        servidorMock.enqueue(MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AT_START))
        val loginFallo = cliente.iniciarSesion("mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
        assertFalse(loginFallo.resultado.ok)
        assertTrue(loginFallo.resultado.mensaje.isNotBlank())

        servidorMock.enqueue(MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST))
        val saludFallo = cliente.verificarSaludEnUrl(servidorMock.url("/").toString().trimEnd('/'), timeoutMs = 800L)
        assertFalse(saludFallo.ok)
    }

    @Test
    fun `ADV-NET-09 - Soportar payload gigante de 256 KB corrupto sin desbordar`() = runBlocking {
        val basura = "X".repeat(256 * 1024)
        servidorMock.enqueue(MockResponse().setResponseCode(200).setBody(basura))
        val res = cliente.listarOrdenesPago()
        assertTrue(res.isFailure)
    }

    @Test
    fun `ADV-NET-10 - verificarSaludEnUrl rechaza portales cautivos HTML 200 y ok false`() = runBlocking {
        val urlMock = servidorMock.url("/").toString().trimEnd('/')
        servidorMock.enqueue(MockResponse().setResponseCode(200).setBody("<html>Portal Wi-Fi Login</html>"))
        val portal = cliente.verificarSaludEnUrl(urlMock, timeoutMs = 1000L)
        assertFalse(portal.ok)

        servidorMock.enqueue(MockResponse().setResponseCode(200).setBody("""{"ok":false}"""))
        val falso = cliente.verificarSaludEnUrl(urlMock, timeoutMs = 1000L)
        assertFalse(falso.ok)
    }
}
