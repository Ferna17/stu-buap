"""Pruebas de seguridad y ataques simulados para verificar defensas antes de publicar en Internet."""

import asyncio
import base64
from datetime import datetime, timedelta, timezone
import json

import jwt
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from pruebas.conftest import obtener_cabeceras_admin, obtener_token
from servidor.configuracion import configuracion


async def prueba_seguridad_01_bloqueo_administracion_y_privacidad_asientos(cliente):
    """Comprueba que visitantes anónimos y estudiantes no accedan a rutas de administración ni a matrículas ajenas."""
    token_estudiante = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cabecera_estudiante = {"Authorization": f"Bearer {token_estudiante}"}

    rutas_protegidas = [
        ("GET", "/api/v1/administracion/metricas", None),
        ("GET", "/api/v1/administracion/estudiantes", None),
        ("GET", "/api/v1/administracion/boletos", None),
        ("GET", "/api/v1/administracion/pagos", None),
        ("GET", "/api/v1/administracion/rutas", None),
        ("GET", "/api/v1/administracion/dispositivos", None),
        ("GET", "/api/v1/administracion/reportes/pagos.csv", None),
        ("PUT", "/api/v1/administracion/politicas", {"precio_pasaje": 0.5}),
        ("POST", "/api/v1/administracion/demo/reiniciar", None),
        ("POST", "/api/v1/administracion/salidas", {"rutaId": "CU-CU2", "horaSalida": "20:00", "anden": "A1"}),
        ("POST", "/api/v1/administracion/pagos/conciliar", {"ordenId": "x", "estado": "CONFIRMADO"}),
    ]

    for metodo, url, cuerpo in rutas_protegidas:
        res_anonimo = await cliente.request(metodo, url, json=cuerpo)
        assert res_anonimo.status_code == 401, f"Anónimo accedió a {metodo} {url}: {res_anonimo.status_code}"

        res_estudiante = await cliente.request(metodo, url, json=cuerpo, headers=cabecera_estudiante)
        assert res_estudiante.status_code == 403, f"Estudiante accedió a {metodo} {url}: {res_estudiante.status_code}"

    # Anónimos y estudiantes que pidan incluir_titulares=true NO deben ver matrículas de otros alumnos
    for cabecera in ({}, cabecera_estudiante):
        detalle = await cliente.get("/api/v1/salidas/cu-cu2-1430?incluir_titulares=true", headers=cabecera)
        assert detalle.status_code == 200
        asiento_ocupado = detalle.json()["salida"]["mapaAsientos"][0]
        assert asiento_ocupado["estado"] == "OCUPADO"
        assert "titular" not in asiento_ocupado


async def prueba_seguridad_02_canal_tiempo_real_bloquea_sin_permiso(aplicacion_prueba, cliente):
    """El canal WebSocket /ws/eventos rechaza conexiones sin sesión o de estudiantes (código 1008)."""
    token_estudiante = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    token_admin = await obtener_token(
        cliente, "admin.stu@correo.buap.mx", "999000111", configuracion.contrasena_admin_inicial
    )

    with TestClient(aplicacion_prueba) as cliente_sincrono:
        with pytest.raises(WebSocketDisconnect) as error_anonimo:
            with cliente_sincrono.websocket_connect("/ws/eventos"):
                pass
        assert error_anonimo.value.code == 1008

        with pytest.raises(WebSocketDisconnect) as error_estudiante:
            with cliente_sincrono.websocket_connect(f"/ws/eventos?token={token_estudiante}"):
                pass
        assert error_estudiante.value.code == 1008

        with cliente_sincrono.websocket_connect(f"/ws/eventos?token={token_admin}") as canal:
            saludo = canal.receive_json()
            assert saludo["tipo"] == "CONEXION_ESTABLECIDA"


async def prueba_seguridad_03_proteccion_boletos_entre_estudiantes(cliente):
    """Un estudiante NO puede consultar, cambiar de horario ni cancelar el boleto de otro compañero."""
    token_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    token_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    cabecera_mateo = {"Authorization": f"Bearer {token_mateo}"}
    cabecera_jesus = {"Authorization": f"Bearer {token_jesus}"}

    reserva = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cabecera_mateo)
    boleto_mateo = reserva.json()["boleto"]["id"]

    # Jesús intenta ver o modificar el boleto de Mateo -> el servidor responde 404 en todo
    assert (await cliente.get(f"/api/v1/boletos/{boleto_mateo}", headers=cabecera_jesus)).status_code == 404
    assert (await cliente.get(f"/api/v1/boletos/{boleto_mateo}/opciones-cambio", headers=cabecera_jesus)).status_code == 404
    assert (
        await cliente.post(
            f"/api/v1/boletos/{boleto_mateo}/cambiar",
            json={"nuevaSalidaId": "cu-cu2-1500"},
            headers=cabecera_jesus,
        )
    ).status_code == 404
    assert (
        await cliente.get(f"/api/v1/boletos/{boleto_mateo}/previsualizar-cancelacion", headers=cabecera_jesus)
    ).status_code == 404
    assert (await cliente.post(f"/api/v1/boletos/{boleto_mateo}/cancelar", headers=cabecera_jesus)).status_code == 404

    # El boleto de Mateo sigue intacto y CONFIRMADO
    detalle = await cliente.get(f"/api/v1/boletos/{boleto_mateo}", headers=cabecera_mateo)
    assert detalle.status_code == 200
    assert detalle.json()["boleto"]["estado"] == "CONFIRMADO"


async def prueba_seguridad_04_bloqueo_campos_extra_privilegios(cliente):
    """Intentar enviar rol ADMIN o pasajes gratis durante el registro es rechazado (HTTP 422)."""
    respuesta = await cliente.post(
        "/api/v1/autenticacion/registrar",
        json={
            "nombres": "Atacante",
            "apellidos": "Prueba",
            "correo": "atacante.extra@alumno.buap.mx",
            "matricula": "202799901",
            "contrasena": "ClaveValida99",
            "rol": "ADMIN",
            "pasajesDisponibles": 999,
        },
    )
    assert respuesta.status_code == 422


async def prueba_seguridad_05_rechazo_tokens_jwt_alterados(cliente):
    """Rechaza tokens JWT sin firma, firmados con otra clave, expirados o con identificador alterado."""
    # 1. Token sin firma criptográfica (alg: none)
    encabezado_b64 = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
    carga_b64 = (
        base64.urlsafe_b64encode(
            json.dumps({"sub": "1", "rol": "ADMIN", "exp": 9999999999, "iat": 1}).encode()
        )
        .decode()
        .rstrip("=")
    )
    token_sin_firma = f"{encabezado_b64}.{carga_b64}."

    # 2. Token firmado con clave falsa (de 32+ bytes para evitar avisos de longitud)
    ahora = datetime.now(timezone.utc)
    token_clave_falsa = jwt.encode(
        {"sub": "1", "rol": "ADMIN", "iat": int(ahora.timestamp()), "exp": int((ahora + timedelta(hours=1)).timestamp())},
        "clave-falsa-ajena-para-prueba-de-seguridad-32bytes",
        algorithm="HS256",
    )

    # 3. Token expirado
    token_expirado = jwt.encode(
        {
            "sub": "1",
            "rol": "ESTUDIANTE",
            "iat": int((ahora - timedelta(hours=3)).timestamp()),
            "exp": int((ahora - timedelta(hours=1)).timestamp()),
        },
        configuracion.secreto_jwt,
        algorithm="HS256",
    )

    # 4. Token con texto SQL en lugar de identificador numérico
    token_id_invalido = jwt.encode(
        {
            "sub": "1 OR 1=1",
            "rol": "ADMIN",
            "iat": int(ahora.timestamp()),
            "exp": int((ahora + timedelta(hours=1)).timestamp()),
        },
        configuracion.secreto_jwt,
        algorithm="HS256",
    )

    for token_malo in (token_sin_firma, token_clave_falsa, token_expirado, token_id_invalido, "texto-invalido"):
        res = await cliente.get("/api/v1/usuarios/perfil", headers={"Authorization": f"Bearer {token_malo}"})
        assert res.status_code == 401


async def prueba_seguridad_06_rechazo_qr_falsificados_y_webhook_sin_clave(cliente):
    """Bloquea códigos QR inventados/incompletos y notificaciones bancarias SPEI sin clave secreta válida."""
    cabecera_admin = await obtener_cabeceras_admin(cliente)
    token_est = await obtener_token(cliente, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    cabecera_est = {"Authorization": f"Bearer {token_est}"}

    orden = (
        await cliente.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 10, "metodoPago": "SPEI"}, headers=cabecera_est)
    ).json()["orden"]

    for clave_invalida in (None, "", "clave-adivinada", configuracion.secreto_webhook_spei[:-1]):
        cab_webhook = {"X-Spei-Secret": clave_invalida} if clave_invalida is not None else {}
        res_hook = await cliente.post(
            "/api/v1/pagos/webhook-bancario",
            json={"ordenId": orden["id"], "estado": "CONFIRMADO"},
            headers=cab_webhook,
        )
        assert res_hook.status_code == 403

    # El saldo de Fernando sigue en 0
    assert (await cliente.get("/api/v1/usuarios/perfil", headers=cabecera_est)).json()["usuario"]["pasajesDisponibles"] == 0

    # Códigos QR falsificados o mal estructurados son rechazados
    codigos_falsos = [
        "STU1.id-falso.cu-cu2-1430.1.000000000000000000000000",
        "STU1.solo.tres",
        "OTRO.id.cu-cu2-1430.1.abcdef1234567890abcdef12",
        "STU1.id.cu-cu2-1430.NaN.abcdef1234567890abcdef12",
    ]
    for qr_falso in codigos_falsos:
        res_val = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_falso}, headers=cabecera_admin)
        assert res_val.status_code == 400
        assert res_val.json()["permitido"] is False


async def prueba_seguridad_07_bloqueo_inyeccion_sql_y_caracteres_control(cliente):
    """Bloquea intentos de inyección SQL, saltos de línea CRLF y maneja textos HTML sin errores 500."""
    cabecera_admin = await obtener_cabeceras_admin(cliente)
    token_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cabecera_mateo = {"Authorization": f"Bearer {token_mateo}"}

    # Intento de inyección SQL en correo
    res_sqli = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": "' OR '1'='1@alumno.buap.mx", "matricula": "202345678", "contrasena": "AccesoStu99"},
    )
    assert res_sqli.status_code == 400

    # Salto CRLF rechazado al crear horarios
    res_crlf = await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU-CU2", "horaSalida": "18:00\r\nSet-Cookie: a=1", "anden": "Andén 1"},
        headers=cabecera_admin,
    )
    assert res_crlf.status_code == 422

    # Etiqueta HTML/JS en motivo de cancelación se guarda como texto plano sin romper el servidor
    res_b1 = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cabecera_mateo)
    boleto_id = res_b1.json()["boleto"]["id"]
    res_canc = await cliente.post(
        f"/api/v1/boletos/{boleto_id}/cancelar",
        json={"motivo": "<img src=x onerror=alert('prueba')>"},
        headers=cabecera_mateo,
    )
    assert res_canc.status_code == 200

    # Salto CRLF en motivo de cancelación sí se bloquea
    res_b2 = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cabecera_mateo)
    boleto_id_2 = res_b2.json()["boleto"]["id"]
    res_canc_ctrl = await cliente.post(
        f"/api/v1/boletos/{boleto_id_2}/cancelar",
        json={"motivo": "linea1\r\nlinea2"},
        headers=cabecera_mateo,
    )
    assert res_canc_ctrl.status_code == 422


async def prueba_seguridad_08_concurrencia_doble_reembolso_y_doble_abordaje(cliente):
    """8 cancelaciones al mismo tiempo solo devuelven +1 pasaje; 8 escaneos al mismo tiempo solo aprueban 1 abordaje."""
    cabecera_admin = await obtener_cabeceras_admin(cliente)
    token_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cabecera_mateo = {"Authorization": f"Bearer {token_mateo}"}

    # 1. Intento de multiplicar saldo cancelando 8 veces simultáneamente el mismo boleto
    boleto_1 = (
        await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cabecera_mateo)
    ).json()["boleto"]
    cancelaciones = await asyncio.gather(
        *(cliente.post(f"/api/v1/boletos/{boleto_1['id']}/cancelar", headers=cabecera_mateo) for _ in range(8))
    )
    assert sum(1 for r in cancelaciones if r.status_code == 200) == 1
    assert sum(1 for r in cancelaciones if r.status_code == 409) == 7
    saldo_actual = (await cliente.get("/api/v1/usuarios/perfil", headers=cabecera_mateo)).json()["usuario"][
        "pasajesDisponibles"
    ]
    assert saldo_actual == 10

    # 2. Intento de abordar 8 personas a la vez con el mismo QR válido
    boleto_2 = (
        await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cabecera_mateo)
    ).json()["boleto"]
    abordajes = await asyncio.gather(
        *(
            cliente.post("/api/v1/abordaje/validar", json={"codigoQr": boleto_2["codigoQr"]}, headers=cabecera_admin)
            for _ in range(8)
        )
    )
    assert sum(1 for r in abordajes if r.status_code == 200 and r.json()["permitido"]) == 1
    assert sum(1 for r in abordajes if r.status_code == 409) == 7


async def prueba_seguridad_09_fuerza_bruta_limite_peticiones_429(cliente):
    """Superar el máximo de intentos de inicio de sesión por minuto bloquea con HTTP 429."""
    limite = configuracion.limite_peticiones_auth_por_minuto
    ultima_respuesta = None
    for _ in range(limite + 2):
        ultima_respuesta = await cliente.post(
            "/api/v1/autenticacion/ingresar",
            json={"correo": "mateo.morales@alumno.buap.mx", "matricula": "202345678", "contrasena": "Incorrecta9"},
            headers={"CF-Connecting-IP": "203.0.113.77"},
        )
    assert ultima_respuesta is not None
    assert ultima_respuesta.status_code == 429
    assert "retry-after" in ultima_respuesta.headers


async def prueba_seguridad_10_peticion_gigante_413_y_cabeceras_seguridad(cliente):
    """Bloquea peticiones mayores a 64 KB (HTTP 413) y valida las cabeceras de seguridad CSP y CORS."""
    cuerpo_enorme = {"correo": "a" * 70000, "matricula": "202345678", "contrasena": "AccesoStu99"}
    res_grande = await cliente.post("/api/v1/autenticacion/ingresar", json=cuerpo_enorme)
    assert res_grande.status_code == 413

    res_panel = await cliente.get("/panel")
    assert res_panel.status_code == 200
    politica_csp = res_panel.headers.get("content-security-policy", "")
    assert "script-src 'self'" in politica_csp
    assert "unsafe-inline" not in politica_csp.split("script-src")[1].split(";")[0]
    assert res_panel.headers.get("x-content-type-options") == "nosniff"

    res_cors = await cliente.get("/salud", headers={"Origin": "https://sitio-externo.ejemplo"})
    assert res_cors.headers.get("access-control-allow-credentials") != "true"
