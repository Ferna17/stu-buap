"""Pruebas de validación QR al abordar (HU-11), rechazo de QRs obsoletos y Dashboard en vivo."""

from tests.conftest import obtener_token


async def test_validacion_abordaje_qr_hu11_y_rechazos_exactos(client):
    tok_mateo = await obtener_token(client, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    h_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    tok_admin = await obtener_token(client, "admin.stu@correo.buap.mx", "999000111", "AdminStu2026")
    h_admin = {"Authorization": f"Bearer {tok_admin}"}

    # 1. Reservar y guardar QR v1
    r_res = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=h_mateo)
    boleto_id = r_res.json()["boleto"]["id"]
    qr_v1 = r_res.json()["boleto"]["qrToken"]

    # 2. Cambiar de horario (HU-09) -> genera QR v2 e invalida QR v1
    r_cam = await client.post(
        f"/api/v1/boletos/{boleto_id}/cambiar",
        json={"nuevaSalidaId": "cu-cu2-1500"},
        headers=h_mateo,
    )
    qr_v2 = r_cam.json()["boleto"]["qrToken"]

    # Intentar abordar con QR v1 viejo -> RECHAZADO_QR_ANTERIOR_CAMBIADO
    v_viejo = await client.post("/api/v1/abordaje/validar", json={"qrToken": qr_v1}, headers=h_admin)
    assert v_viejo.status_code == 409
    assert v_viejo.json()["codigo"] == "RECHAZADO_QR_ANTERIOR_CAMBIADO"
    assert v_viejo.json()["permitido"] is False

    # Abordar con QR v2 vigente -> APROBADO
    v_ok = await client.post("/api/v1/abordaje/validar", json={"qrToken": qr_v2}, headers=h_admin)
    assert v_ok.status_code == 200
    assert v_ok.json()["permitido"] is True
    assert v_ok.json()["codigo"] == "APROBADO"

    # Re-escanear QR v2 -> RECHAZADO_BOLETO_UTILIZADO (un solo uso)
    v_reuso = await client.post("/api/v1/abordaje/validar", json={"qrToken": qr_v2}, headers=h_admin)
    assert v_reuso.status_code == 409
    assert v_reuso.json()["codigo"] == "RECHAZADO_BOLETO_UTILIZADO"

    # 3. Otro boleto cancelado (HU-10) -> RECHAZADO_BOLETO_CANCELADO
    r_res2 = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=h_mateo)
    b2_id = r_res2.json()["boleto"]["id"]
    qr_b2 = r_res2.json()["boleto"]["qrToken"]
    await client.post(f"/api/v1/boletos/{b2_id}/cancelar", headers=h_mateo)

    v_canc = await client.post("/api/v1/abordaje/validar", json={"qrToken": qr_b2}, headers=h_admin)
    assert v_canc.status_code == 409
    assert v_canc.json()["codigo"] == "RECHAZADO_BOLETO_CANCELADO"

    # 4. QR adulterado -> RECHAZADO_FIRMA_INVALIDA
    v_fake = await client.post(
        "/api/v1/abordaje/validar",
        json={"qrToken": qr_v2[:-4] + "ffff"},
        headers=h_admin,
    )
    assert v_fake.status_code == 400
    assert v_fake.json()["codigo"] == "RECHAZADO_FIRMA_INVALIDA"


async def test_dashboard_html_y_metricas_en_vivo(client):
    r_dash = await client.get("/dashboard")
    assert r_dash.status_code == 200
    assert "STU BUAP" in r_dash.text

    r_health = await client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["ok"] is True

    r_met = await client.get("/api/v1/admin/metricas")
    assert r_met.status_code == 200
    assert "kpis" in r_met.json()
    assert "politicas" in r_met.json()


async def test_reiniciar_demo_restaura_estado_inicial(client):
    tok = await obtener_token(client, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    h = {"Authorization": f"Bearer {tok}"}

    # Reservar un boleto (saldo 10 -> 9, cu-cu2-1430 pasa a 18/36)
    res_r = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=h)
    assert res_r.status_code == 201
    assert res_r.json()["pasajesDisponibles"] == 9

    # Reiniciar demo en 1 clic
    r_reset = await client.post("/api/v1/admin/demo/reiniciar")
    assert r_reset.status_code == 200
    assert r_reset.json()["ok"] is True

    # Verificar restauración limpia (Mateo vuelve a 10 pasajes y 0 boletos, cu-cu2-1430 a 17/36)
    tok2 = await obtener_token(client, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    me = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {tok2}"})
    assert me.json()["usuario"]["pasajesDisponibles"] == 10

    det = await client.get("/api/v1/salidas/cu-cu2-1430")
    assert det.json()["salida"]["totalOcupados"] == 17
