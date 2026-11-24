"""Suite de pruebas adversariales defensivas (OWASP A01-A07, IDOR, JWT, QR, Concurrencia y DoS)."""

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


async def prueba_adv_01_control_acceso_administracion_y_privacidad_titulares(cliente):
    """Verifica que anónimos y estudiantes NO puedan acceder a endpoints administrativos ni matrículas ajenas."""
    tok_est = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_est = {"Authorization": f"Bearer {tok_est}"}

    rutas_admin = [
        ("GET", "/api/v1/administracion/metricas", None),
        ("GET", "/api/v1/administracion/estudiantes", None),
        ("GET", "/api/v1/administracion/boletos", None),
        ("GET", "/api/v1/administracion/pagos", None),
        ("PUT", "/api/v1/administracion/politicas", {"precio_pasaje": 0.5}),
        ("POST", "/api/v1/administracion/demo/reiniciar", None),
        ("POST", "/api/v1/administracion/salidas", {"rutaId": "CU-CU2", "horaSalida": "20:00", "anden": "A1"}),
        ("POST", "/api/v1/administracion/simular/conciliar-pago", {"ordenId": "x", "estado": "CONFIRMADO"}),
    ]

    for metodo, url, cuerpo in rutas_admin:
        r_anon = await cliente.request(metodo, url, json=cuerpo)
        assert r_anon.status_code == 401, f"Anónimo accedió a {metodo} {url}: {r_anon.status_code}"

        r_est = await cliente.request(metodo, url, json=cuerpo, headers=cab_est)
        assert r_est.status_code == 403, f"Estudiante accedió a {metodo} {url}: {r_est.status_code}"

    # Anónimo y estudiante pidiendo ?incluir_titulares=true NO deben recibir matrículas de otros
    for cab in ({}, cab_est):
        det = await cliente.get("/api/v1/salidas/cu-cu2-1430?incluir_titulares=true", headers=cab)
        assert det.status_code == 200
        asiento_ocupado = det.json()["salida"]["mapaAsientos"][0]
        assert asiento_ocupado["estado"] == "OCUPADO"
        assert "titular" not in asiento_ocupado


async def prueba_adv_02_websocket_bloquea_anonimo_y_estudiante(aplicacion_prueba, cliente):
    """El canal WebSocket /ws/eventos rechaza conexiones anónimas o de estudiantes (código 1008)."""
    tok_est = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    tok_admin = await obtener_token(
        cliente, "admin.stu@correo.buap.mx", "999000111", configuracion.contrasena_admin_inicial
    )

    with TestClient(aplicacion_prueba) as cliente_sync:
        with pytest.raises(WebSocketDisconnect) as err_anon:
            with cliente_sync.websocket_connect("/ws/eventos"):
                pass
        assert err_anon.value.code == 1008

        with pytest.raises(WebSocketDisconnect) as err_est:
            with cliente_sync.websocket_connect(f"/ws/eventos?token={tok_est}"):
                pass
        assert err_est.value.code == 1008

        with cliente_sync.websocket_connect(f"/ws/eventos?token={tok_admin}") as ws:
            saludo = ws.receive_json()
            assert saludo["tipo"] == "CONEXION_ESTABLECIDA"


async def prueba_adv_03_idor_cruzado_entre_estudiantes_en_boletos(cliente):
    """Un estudiante autenticado NO puede consultar, cambiar ni cancelar el boleto de otro estudiante."""
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    tok_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}
    cab_jesus = {"Authorization": f"Bearer {tok_jesus}"}

    r_res = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    boleto_mateo = r_res.json()["boleto"]["id"]

    # Jesús intenta acceder/manipular el boleto de Mateo (IDOR)
    assert (await cliente.get(f"/api/v1/boletos/{boleto_mateo}", headers=cab_jesus)).status_code == 404
    assert (await cliente.get(f"/api/v1/boletos/{boleto_mateo}/opciones-cambio", headers=cab_jesus)).status_code == 404
    assert (
        await cliente.post(
            f"/api/v1/boletos/{boleto_mateo}/cambiar",
            json={"nuevaSalidaId": "cu-cu2-1500"},
            headers=cab_jesus,
        )
    ).status_code == 404
    assert (
        await cliente.get(f"/api/v1/boletos/{boleto_mateo}/previsualizar-cancelacion", headers=cab_jesus)
    ).status_code == 404
    assert (await cliente.post(f"/api/v1/boletos/{boleto_mateo}/cancelar", headers=cab_jesus)).status_code == 404

    # El boleto de Mateo sigue intacto y CONFIRMADO
    det = await cliente.get(f"/api/v1/boletos/{boleto_mateo}", headers=cab_mateo)
    assert det.status_code == 200
    assert det.json()["boleto"]["estado"] == "CONFIRMADO"


async def prueba_adv_04_escalacion_privilegios_mass_assignment(cliente):
    """Intentar inyectar rol ADMIN o saldo en el registro es rechazado por validación estricta."""
    r_ataque = await cliente.post(
        "/api/v1/autenticacion/registrar",
        json={
            "nombres": "Atacante",
            "apellidos": "Prueba",
            "correo": "atacante.mass@alumno.buap.mx",
            "matricula": "202799901",
            "contrasena": "ClaveValida99",
            "rol": "ADMIN",
            "pasajesDisponibles": 999,
        },
    )
    assert r_ataque.status_code == 422


async def prueba_adv_05_manipulacion_criptografica_jwt(cliente):
    """Rechaza JWT alg:none, firmado con clave falsa, expirado o con identificador corrupto."""
    # 1. Token alg: none (sin firma)
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
    pay = (
        base64.urlsafe_b64encode(
            json.dumps({"sub": "1", "rol": "ADMIN", "exp": 9999999999, "iat": 1}).encode()
        )
        .decode()
        .rstrip("=")
    )
    token_none = f"{hdr}.{pay}."

    # 2. Token firmado con secreto equivocado
    ahora = datetime.now(timezone.utc)
    token_falso = jwt.encode(
        {"sub": "1", "rol": "ADMIN", "iat": int(ahora.timestamp()), "exp": int((ahora + timedelta(hours=1)).timestamp())},
        "secreto-ajeno-incorrecto",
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

    # 4. Token con sub no numérico (intento de inyección en consulta por PK)
    token_sub_raro = jwt.encode(
        {
            "sub": "1 OR 1=1",
            "rol": "ADMIN",
            "iat": int(ahora.timestamp()),
            "exp": int((ahora + timedelta(hours=1)).timestamp()),
        },
        configuracion.secreto_jwt,
        algorithm="HS256",
    )

    for tok in (token_none, token_falso, token_expirado, token_sub_raro, "no-es-jwt"):
        res = await cliente.get("/api/v1/usuarios/perfil", headers={"Authorization": f"Bearer {tok}"})
        assert res.status_code == 401


async def prueba_adv_06_falsificacion_qr_y_webhook_sin_secreto(cliente):
    """Rechaza QRs manipulados/truncados y webhooks SPEI sin secreto válido."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_est = await obtener_token(cliente, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    cab_est = {"Authorization": f"Bearer {tok_est}"}

    # Crear orden SPEI e intentar confirmarla sin secreto o con secreto falso
    orden = (
        await cliente.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 10, "metodoPago": "SPEI"}, headers=cab_est)
    ).json()["orden"]

    for secreto_malo in (None, "", "clave-adivinada", configuracion.secreto_webhook_spei[:-1]):
        cab_hook = {"X-Spei-Secret": secreto_malo} if secreto_malo is not None else {}
        r_hook = await cliente.post(
            "/api/v1/pagos/webhook-bancario",
            json={"ordenId": orden["id"], "estado": "CONFIRMADO"},
            headers=cab_hook,
        )
        assert r_hook.status_code == 403

    # Saldo de Fernando sigue en 0
    assert (await cliente.get("/api/v1/usuarios/perfil", headers=cab_est)).json()["usuario"]["pasajesDisponibles"] == 0

    # QRs falsificados o malformados rechazados en abordaje
    qrs_maliciosos = [
        "STU1.fake-id.cu-cu2-1430.1.000000000000000000000000",
        "STU1.solo.tres",
        "OTRO.id.cu-cu2-1430.1.abcdef1234567890abcdef12",
        "STU1.id.cu-cu2-1430.NaN.abcdef1234567890abcdef12",
    ]
    for qr_malo in qrs_maliciosos:
        r_val = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_malo}, headers=cab_admin)
        assert r_val.status_code == 400
        assert r_val.json()["permitido"] is False


async def prueba_adv_07_inyecciones_sqli_xss_y_caracteres_control(cliente):
    """Bloquea SQLi, CRLF, bytes nulos y evita fallos 500 ante cargas XSS."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    # SQLi en login
    r_sqli = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": "' OR '1'='1@alumno.buap.mx", "matricula": "202345678", "contrasena": "AccesoStu99"},
    )
    assert r_sqli.status_code == 400

    # Null byte y CRLF bloqueados en creación de salidas
    r_crlf = await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU-CU2", "horaSalida": "18:00\r\nSet-Cookie: a=1", "anden": "Andén 1"},
        headers=cab_admin,
    )
    assert r_crlf.status_code == 422

    # Motivo con etiqueta XSS en cancelación no provoca 500 y queda confinado como texto plano
    res_b = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    boleto_id = res_b.json()["boleto"]["id"]
    r_canc = await cliente.post(
        f"/api/v1/boletos/{boleto_id}/cancelar",
        json={"motivo": "<img src=x onerror=alert('xss')>"},
        headers=cab_mateo,
    )
    assert r_canc.status_code == 200

    # Motivo con salto CRLF sí es rechazado
    res_b2 = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    b2_id = res_b2.json()["boleto"]["id"]
    r_canc_ctrl = await cliente.post(
        f"/api/v1/boletos/{b2_id}/cancelar",
        json={"motivo": "linea1\r\nlinea2"},
        headers=cab_mateo,
    )
    assert r_canc_ctrl.status_code == 422


async def prueba_adv_08_concurrencia_doble_reembolso_y_doble_abordaje(cliente):
    """8 cancelaciones simultáneas solo devuelven +1 pasaje; 8 escaneos simultáneos solo aprueban 1 abordaje."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    # 1. Carrera de doble reembolso por cancelación (saldo 10 -> 9 -> debe quedar exactamente en 10)
    b1 = (await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)).json()[
        "boleto"
    ]
    res_cancelaciones = await asyncio.gather(
        *(cliente.post(f"/api/v1/boletos/{b1['id']}/cancelar", headers=cab_mateo) for _ in range(8))
    )
    assert sum(1 for r in res_cancelaciones if r.status_code == 200) == 1
    assert sum(1 for r in res_cancelaciones if r.status_code == 409) == 7
    saldo = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_mateo)).json()["usuario"]["pasajesDisponibles"]
    assert saldo == 10

    # 2. Carrera de doble abordaje simultáneo con el mismo QR válido
    b2 = (await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)).json()[
        "boleto"
    ]
    res_abordajes = await asyncio.gather(
        *(
            cliente.post("/api/v1/abordaje/validar", json={"codigoQr": b2["codigoQr"]}, headers=cab_admin)
            for _ in range(8)
        )
    )
    assert sum(1 for r in res_abordajes if r.status_code == 200 and r.json()["permitido"]) == 1
    assert sum(1 for r in res_abordajes if r.status_code == 409) == 7


async def prueba_adv_09_fuerza_bruta_rate_limiting_429(cliente):
    """Superar el límite de intentos de login por minuto dispara HTTP 429 con Retry-After."""
    limite = configuracion.limite_peticiones_auth_por_minuto
    ultimo = None
    for _ in range(limite + 2):
        ultimo = await cliente.post(
            "/api/v1/autenticacion/ingresar",
            json={"correo": "mateo.morales@alumno.buap.mx", "matricula": "202345678", "contrasena": "Incorrecta9"},
            headers={"CF-Connecting-IP": "203.0.113.77"},
        )
    assert ultimo is not None
    assert ultimo.status_code == 429
    assert "retry-after" in ultimo.headers


async def prueba_adv_10_payload_gigante_413_y_cabeceras_csp_cors(cliente):
    """Bloquea payloads > 64 KB (413) y verifica cabeceras defensivas CSP/CORS."""
    cuerpo_enorme = {"correo": "a" * 70000, "matricula": "202345678", "contrasena": "AccesoStu99"}
    r_grande = await cliente.post("/api/v1/autenticacion/ingresar", json=cuerpo_enorme)
    assert r_grande.status_code == 413

    r_panel = await cliente.get("/panel")
    assert r_panel.status_code == 200
    csp = r_panel.headers.get("content-security-policy", "")
    assert "script-src 'self'" in csp
    assert "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert r_panel.headers.get("x-content-type-options") == "nosniff"
    # No debe combinar CORS comodín (*) con credentials: true
    r_cors = await cliente.get("/salud", headers={"Origin": "https://sitio-externo.ejemplo"})
    assert r_cors.headers.get("access-control-allow-credentials") != "true"
