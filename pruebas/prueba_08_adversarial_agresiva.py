"""Batería adversarial agresiva (Red Team): condiciones de carrera, fraude financiero, fuzzing QR, CSV injection y DoS."""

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
from servidor.eventos.gestor_dispositivos import gestor_dispositivos
from servidor.seguridad.limitador_peticiones import LimitadorPeticiones


async def prueba_adv_01_cuenta_suspendida_bloqueada_en_login_y_ws(aplicacion_prueba, cliente):
    """Una cuenta SUSPENDIDA no debe poder iniciar sesión (HTTP 403), ni abrir WebSocket (1008)."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    token_jesus_previo = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")

    r_susp = await cliente.put(
        "/api/v1/administracion/estudiantes/202198765/estado",
        json={"estado": "SUSPENDIDO"},
        headers=cab_admin,
    )
    assert r_susp.status_code == 200

    # Login con credenciales correctas debe ser bloqueado con 403 y sin token
    r_login = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={
            "correo": "jesus.maldonado@alumno.buap.mx",
            "matricula": "202198765",
            "contrasena": "StuBuap2026",
        },
    )
    assert r_login.status_code == 403
    assert r_login.json()["ok"] is False
    assert r_login.json()["token"] is None

    # WebSocket /ws/ocupacion con token previo también debe ser rechazado
    with TestClient(aplicacion_prueba) as cliente_sincrono:
        with pytest.raises(WebSocketDisconnect) as err_ws:
            with cliente_sincrono.websocket_connect(f"/ws/ocupacion?token={token_jesus_previo}"):
                pass
        assert err_ws.value.code == 1008

    # Reactivar restaura login 200
    await cliente.put(
        "/api/v1/administracion/estudiantes/202198765/estado",
        json={"estado": "ACTIVO"},
        headers=cab_admin,
    )
    r_login_ok = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={
            "correo": "jesus.maldonado@alumno.buap.mx",
            "matricula": "202198765",
            "contrasena": "StuBuap2026",
        },
    )
    assert r_login_ok.status_code == 200
    assert r_login_ok.json()["token"]


async def prueba_adv_02_carrera_saldo_1_en_10_salidas_simultaneas(cliente):
    """Un estudiante con 1 solo pasaje dispara 10 reservas simultáneas en rutas distintas: máximo 1 boleto."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    r_reg = await cliente.post(
        "/api/v1/autenticacion/registrar",
        json={
            "nombres": "Atacante",
            "apellidos": "Carrera",
            "correo": "carrera.saldo@alumno.buap.mx",
            "matricula": "202699001",
            "contrasena": "ClaveCarrera1",
        },
    )
    assert r_reg.status_code == 201
    cab_atacante = {"Authorization": f"Bearer {r_reg.json()['token']}"}

    # Cargar exactamente 1 pasaje mediante orden SPEI + conciliación
    orden = (
        await cliente.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 1, "metodoPago": "SPEI"}, headers=cab_atacante)
    ).json()["orden"]
    r_conc = await cliente.post(
        "/api/v1/administracion/pagos/conciliar",
        json={"ordenId": orden["id"], "estado": "CONFIRMADO"},
        headers=cab_admin,
    )
    assert r_conc.status_code == 200 and r_conc.json()["pasajesDisponibles"] == 1

    salidas_disponibles = [
        "cu-cu2-1430",
        "cu-cu2-1500",
        "cu2-cu-1445",
        "cu-amalucan-1430",
        "cu-amalucan-1500",
        "cu-capu-1515",
        "cu-cuautlancingo-1530",
        "cu-maravillas-1545",
        "cu-san-ramon-1600",
        "cu-heroes-1615",
    ]
    respuestas = await asyncio.gather(
        *(cliente.post("/api/v1/boletos/reservar", json={"salidaId": sid}, headers=cab_atacante) for sid in salidas_disponibles)
    )

    exitos = [r for r in respuestas if r.status_code == 201]
    rechazos = [r for r in respuestas if r.status_code == 400]
    assert len(exitos) == 1
    assert len(rechazos) == 9
    assert all(r.json().get("redirigirARecarga") is True for r in rechazos)

    saldo_final = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_atacante)).json()["usuario"][
        "pasajesDisponibles"
    ]
    assert saldo_final == 0
    boletos = (await cliente.get("/api/v1/boletos", headers=cab_atacante)).json()["boletos"]
    assert len(boletos) == 1


async def prueba_adv_03_carrera_cambio_vs_cancelacion_simultanea(cliente):
    """6 cambios + 6 cancelaciones simultáneas sobre el mismo boleto no deben duplicar reembolso ni dejar doble asiento."""
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    res_b = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    assert res_b.status_code == 201
    boleto_id = res_b.json()["boleto"]["id"]

    peticiones = [
        *(
            cliente.post(f"/api/v1/boletos/{boleto_id}/cambiar", json={"nuevaSalidaId": "cu-cu2-1500"}, headers=cab_mateo)
            for _ in range(6)
        ),
        *(cliente.post(f"/api/v1/boletos/{boleto_id}/cancelar", headers=cab_mateo) for _ in range(6)),
    ]
    respuestas = await asyncio.gather(*peticiones)
    assert all(r.status_code in (200, 400, 409) for r in respuestas)

    saldo_final = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_mateo)).json()["usuario"][
        "pasajesDisponibles"
    ]
    boleto_final = (await cliente.get(f"/api/v1/boletos/{boleto_id}", headers=cab_mateo)).json()["boleto"]
    assert saldo_final in (9, 10)
    if boleto_final["estado"] == "CANCELADO":
        assert saldo_final == 10
        assert boleto_final["asiento"] is None
    else:
        assert boleto_final["estado"] == "CONFIRMADO"
        assert saldo_final == 9


async def prueba_adv_04_carrera_registro_colision_duplicados_y_mayusculas(cliente):
    """10 registros simultáneos con la misma matrícula y variación de mayúsculas/espacios solo crean 1 cuenta."""
    respuestas = await asyncio.gather(
        *(
            cliente.post(
                "/api/v1/autenticacion/registrar",
                json={
                    "nombres": "Ana",
                    "apellidos": "Duplicada",
                    "correo": f"  Ana.Duplicada{'A' if i % 2 else 'a'}@ALUMNO.BUAP.MX  "
                    if i == 0
                    else "ana.duplicadaa@alumno.buap.mx",
                    "matricula": " 202699002 ",
                    "contrasena": "ClaveValida99",
                },
            )
            for i in range(10)
        )
    )
    assert sum(1 for r in respuestas if r.status_code == 201) == 1
    assert sum(1 for r in respuestas if r.status_code == 409) == 9


async def prueba_adv_05_ataque_qr_downgrade_cruce_salida_y_fuzzing_masivo(cliente):
    """Rechaza QR anterior tras cambio de salida, QR de otra salida y 12 payloads hostiles."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    b1 = (await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)).json()[
        "boleto"
    ]
    qr_v1 = b1["codigoQr"]

    b2 = (
        await cliente.post(
            f"/api/v1/boletos/{b1['id']}/cambiar",
            json={"nuevaSalidaId": "cu-cu2-1500"},
            headers=cab_mateo,
        )
    ).json()["boleto"]
    qr_v2 = b2["codigoQr"]
    assert qr_v1 != qr_v2

    # 1. Downgrade con QR v1 debe fallar con 409 RECHAZADO_QR_ANTERIOR_CAMBIADO
    r_old = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_v1}, headers=cab_admin)
    assert r_old.status_code == 409
    assert r_old.json()["permitido"] is False
    assert r_old.json()["codigo"] == "RECHAZADO_QR_ANTERIOR_CAMBIADO"

    # 2. Usar QR v2 válido en el autobús equivocado falla con 409 RECHAZADO_SALIDA_INCORRECTA
    r_wrong_bus = await cliente.post(
        "/api/v1/abordaje/validar",
        json={"codigoQr": qr_v2, "salidaId": "cu-amalucan-1430"},
        headers=cab_admin,
    )
    assert r_wrong_bus.status_code == 409
    assert r_wrong_bus.json()["codigo"] == "RECHAZADO_SALIDA_INCORRECTA"

    # 3. Fuzzing masivo de códigos QR hostiles
    firma_mutada = qr_v2[:-1] + ("0" if qr_v2[-1] != "0" else "1")
    payloads_qr = [
        firma_mutada,
        f"STU1.{b1['id']}.cu-cu2-1500.0.{qr_v2.split('.')[-1]}",
        f"STU1.{b1['id']}.cu-cu2-1500.-2.{qr_v2.split('.')[-1]}",
        "STU1..cu-cu2-1500.2.abcdef",
        "STU1.id.salida.2.abcdef.extra",
        "STU1.id\x00.cu-cu2-1500.2.abcdef",
        "STU1.id\r\n.cu-cu2-1500.2.abcdef",
        "STU1." + ("A" * 300) + ".cu-cu2-1500.2.abcdef",
        "' OR 1=1 --",
        "<script>alert(1)</script>",
        "   ",
        "",
    ]
    for qr_malo in payloads_qr:
        r_fuzz = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_malo}, headers=cab_admin)
        assert r_fuzz.status_code in (400, 422), f"QR hostil inesperado ({r_fuzz.status_code}): {qr_malo!r}"
        if r_fuzz.status_code == 400:
            assert r_fuzz.json()["permitido"] is False


async def prueba_adv_06_abuso_financiero_spei_y_transicion_rechazado_a_confirmado(cliente):
    """Bloquea cantidades negativas/enormes, CoDi deshabilitado y prohíbe revivir una orden RECHAZADA."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_fernando = await obtener_token(cliente, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    cab_fernando = {"Authorization": f"Bearer {tok_fernando}"}

    entradas_invalidas = [
        {"cantidadPasajes": -5, "metodoPago": "SPEI"},
        {"cantidadPasajes": 0, "metodoPago": "SPEI"},
        {"cantidadPasajes": 21, "metodoPago": "SPEI"},
        {"cantidadPasajes": 999999, "metodoPago": "SPEI"},
        {"cantidadPasajes": 5, "metodoPago": "CODI"},
        {"cantidadPasajes": 5, "metodoPago": "GRATIS"},
        {"cantidadPasajes": 5, "metodoPago": "SPEI\r\nX-Inject: 1"},
    ]
    for payload in entradas_invalidas:
        r = await cliente.post("/api/v1/pagos/ordenes", json=payload, headers=cab_fernando)
        assert r.status_code in (400, 422)

    orden = (
        await cliente.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 5, "metodoPago": "SPEI"}, headers=cab_fernando)
    ).json()["orden"]

    r_rech = await cliente.post(
        "/api/v1/administracion/pagos/conciliar",
        json={"ordenId": orden["id"], "estado": "RECHAZADO", "motivoRechazo": "Fondos insuficientes"},
        headers=cab_admin,
    )
    assert r_rech.status_code == 200

    # Intentar forzar CONFIRMADO después de RECHAZADO debe responder 409 y mantener saldo 0
    r_revivir = await cliente.post(
        "/api/v1/administracion/pagos/conciliar",
        json={"ordenId": orden["id"], "estado": "CONFIRMADO"},
        headers=cab_admin,
    )
    assert r_revivir.status_code == 409
    r_hook_revivir = await cliente.post(
        "/api/v1/pagos/webhook-bancario",
        json={"ordenId": orden["id"], "estado": "CONFIRMADO"},
        headers={"X-Spei-Secret": configuracion.secreto_webhook_spei},
    )
    assert r_hook_revivir.status_code == 409

    saldo_f = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_fernando)).json()["usuario"]["pasajesDisponibles"]
    assert saldo_f == 0


async def prueba_adv_07_inyeccion_formula_csv_en_reportes(cliente):
    """Payloads =CMD, +1+1, @SUM en motivo de cancelación salen escapados con apóstrofe en el CSV."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    b = (await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)).json()[
        "boleto"
    ]
    payload_formula = "=CMD|' /C calc'!A0"
    r_canc = await cliente.post(
        f"/api/v1/boletos/{b['id']}/cancelar",
        json={"motivo": payload_formula},
        headers=cab_mateo,
    )
    assert r_canc.status_code == 200

    csv_resp = await cliente.get("/api/v1/administracion/reportes/boletos.csv", headers=cab_admin)
    assert csv_resp.status_code == 200
    assert f"'{payload_formula}" in csv_resp.text
    assert f",{payload_formula}" not in csv_resp.text


async def prueba_adv_08_inundacion_latidos_dispositivos_y_cap_limitador(cliente):
    """40 latidos con distintos IDs no saturan memoria por usuario; el limitador acota rotación de IPs."""
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    for i in range(40):
        r = await cliente.post(
            "/api/v1/dispositivos/latido",
            json={
                "dispositivoId": f"flood-dev-{i}",
                "modelo": f"<script>alert({i})</script> Pixel",
                "pantallaActual": "Inicio",
            },
            headers=cab_mateo,
        )
        assert r.status_code == 200

    resumen = gestor_dispositivos.obtener_resumen()
    sesiones_mateo = [d for d in resumen["dispositivos"] if d["matricula"] == "202345678"]
    assert len(sesiones_mateo) <= 5

    limitador_prueba = LimitadorPeticiones(max_claves=50)
    for i in range(200):
        permitido, _ = limitador_prueba.verificar(f"ip-atacante-{i}", limite_por_minuto=10)
        assert permitido is True
    assert len(limitador_prueba._registros) <= 50


async def prueba_adv_09_ws_ocupacion_aislamiento_y_fuzz_tokens(aplicacion_prueba, cliente):
    """/ws/ocupacion rechaza JWT alg:none/expirados/basura y jamás filtra eventos personales a otro alumno."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    tok_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")

    ahora = datetime.now(timezone.utc)
    token_exp = jwt.encode(
        {"sub": "1", "rol": "ESTUDIANTE", "iat": int((ahora - timedelta(hours=2)).timestamp()), "exp": int((ahora - timedelta(minutes=5)).timestamp())},
        configuracion.secreto_jwt,
        algorithm="HS256",
    )
    enc_none = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).decode().rstrip("=")
    pay_none = base64.urlsafe_b64encode(json.dumps({"sub": "1", "rol": "ESTUDIANTE", "iat": 1, "exp": 9999999999}).encode()).decode().rstrip("=")
    token_none = f"{enc_none}.{pay_none}."

    with TestClient(aplicacion_prueba) as cliente_sincrono:
        for tok_invalido in ("", "basura.jwt.malo", token_exp, token_none):
            with pytest.raises(WebSocketDisconnect) as err:
                with cliente_sincrono.websocket_connect(f"/ws/ocupacion?token={tok_invalido}"):
                    pass
            assert err.value.code == 1008

        modelo_gigante = "X" * 300
        with (
            cliente_sincrono.websocket_connect(
                f"/ws/ocupacion?token={tok_mateo}&dispositivo_id=m1&modelo={modelo_gigante}"
            ) as ws_mateo,
            cliente_sincrono.websocket_connect(f"/ws/ocupacion?token={tok_jesus}&dispositivo_id=j1") as ws_jesus,
        ):
            assert ws_mateo.receive_json()["tipo"] == "CONEXION_OCUPACION_ESTABLECIDA"
            assert ws_jesus.receive_json()["tipo"] == "CONEXION_OCUPACION_ESTABLECIDA"

            # Mateo reserva -> valida abordaje -> solo Mateo debe recibir ABORDAJE_APROBADO
            b = cliente_sincrono.post(
                "/api/v1/boletos/reservar",
                json={"salidaId": "cu-cu2-1430"},
                headers={"Authorization": f"Bearer {tok_mateo}"},
            ).json()["boleto"]
            assert ws_mateo.receive_json()["tipo"] == "BOLETO_RESERVADO"
            assert ws_jesus.receive_json()["tipo"] == "BOLETO_RESERVADO"

            r_abo = cliente_sincrono.post(
                "/api/v1/abordaje/validar",
                json={"codigoQr": b["codigoQr"]},
                headers=cab_admin,
            )
            assert r_abo.status_code == 200
            ev_m = ws_mateo.receive_json()
            assert ev_m["tipo"] == "ABORDAJE_APROBADO"

            # Otro evento público para verificar que Jesús no recibió ABORDAJE_APROBADO de Mateo
            cliente_sincrono.post(
                "/api/v1/boletos/reservar",
                json={"salidaId": "cu-cu2-1430"},
                headers={"Authorization": f"Bearer {tok_jesus}"},
            )
            ev_j = ws_jesus.receive_json()
            assert ev_j["tipo"] == "BOLETO_RESERVADO"


async def prueba_adv_10_escalacion_rutas_admin_y_contingencia_concurrente(cliente):
    """Estudiante es bloqueado en todas las rutas nuevas de admin; 8 contingencias simultáneas solo devuelven +1."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    tok_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}
    cab_jesus = {"Authorization": f"Bearer {tok_jesus}"}

    rutas_admin_nuevas = [
        ("POST", "/api/v1/administracion/rutas", {"id": "CU-Hack", "nombre": "H", "origen": "A", "destino": "B"}),
        ("PUT", "/api/v1/administracion/rutas/CU-CU2/estado", {"activa": False}),
        ("DELETE", "/api/v1/administracion/rutas/CU-CU2", None),
        ("POST", "/api/v1/administracion/salidas/cu-cu2-1430/cancelar-contingencia", {"motivo": "Hack"}),
        ("PUT", "/api/v1/administracion/estudiantes/202198765/estado", {"estado": "SUSPENDIDO"}),
        ("GET", "/api/v1/administracion/reportes/boletos.csv", None),
    ]
    for metodo, url, cuerpo in rutas_admin_nuevas:
        res = await cliente.request(metodo, url, json=cuerpo, headers=cab_mateo)
        assert res.status_code == 403, f"Estudiante escaló privilegios en {metodo} {url}"

    sal = (
        await cliente.post(
            "/api/v1/administracion/salidas",
            json={"rutaId": "CU-CU2", "horaSalida": "22:00", "anden": "Andén 9"},
            headers=cab_admin,
        )
    ).json()["salida"]

    await cliente.post("/api/v1/boletos/reservar", json={"salidaId": sal["id"]}, headers=cab_mateo)
    await cliente.post("/api/v1/boletos/reservar", json={"salidaId": sal["id"]}, headers=cab_jesus)

    # 8 cancelaciones por contingencia disparadas al mismo tiempo
    resultados_cont = await asyncio.gather(
        *(
            cliente.post(
                f"/api/v1/administracion/salidas/{sal['id']}/cancelar-contingencia",
                json={"motivo": "Tormenta eléctrica"},
                headers=cab_admin,
            )
            for _ in range(8)
        )
    )
    assert all(r.status_code == 200 for r in resultados_cont)
    assert sum(r.json()["pasajesReembolsados"] for r in resultados_cont) == 2

    saldo_m = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_mateo)).json()["usuario"]["pasajesDisponibles"]
    saldo_j = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_jesus)).json()["usuario"]["pasajesDisponibles"]
    assert saldo_m == 10
    assert saldo_j == 3
