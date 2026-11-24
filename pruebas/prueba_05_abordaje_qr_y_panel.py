"""Pruebas de validación QR al abordar (HU-11), Panel Operativo y reinicio de demostración."""

from pruebas.conftest import obtener_token


async def prueba_validacion_abordaje_qr_hu11_y_rechazos_exactos(cliente):
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    tok_admin = await obtener_token(cliente, "admin.stu@correo.buap.mx", "999000111", "AdminStu2026")
    cab_admin = {"Authorization": f"Bearer {tok_admin}"}

    # 1. Reservar y guardar QR v1
    r_res = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    boleto_id = r_res.json()["boleto"]["id"]
    qr_v1 = r_res.json()["boleto"]["codigoQr"]

    # 2. Cambiar de horario (HU-09) -> genera QR v2 e invalida QR v1
    r_cam = await cliente.post(
        f"/api/v1/boletos/{boleto_id}/cambiar",
        json={"nuevaSalidaId": "cu-cu2-1500"},
        headers=cab_mateo,
    )
    qr_v2 = r_cam.json()["boleto"]["codigoQr"]

    # Intentar abordar con QR v1 viejo -> RECHAZADO_QR_ANTERIOR_CAMBIADO
    v_viejo = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_v1}, headers=cab_admin)
    assert v_viejo.status_code == 409
    assert v_viejo.json()["codigo"] == "RECHAZADO_QR_ANTERIOR_CAMBIADO"
    assert v_viejo.json()["permitido"] is False

    # Abordar con QR v2 vigente -> APROBADO
    v_ok = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_v2}, headers=cab_admin)
    assert v_ok.status_code == 200
    assert v_ok.json()["permitido"] is True
    assert v_ok.json()["codigo"] == "APROBADO"

    # Re-escanear QR v2 -> RECHAZADO_BOLETO_UTILIZADO
    v_reuso = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_v2}, headers=cab_admin)
    assert v_reuso.status_code == 409
    assert v_reuso.json()["codigo"] == "RECHAZADO_BOLETO_UTILIZADO"

    # 3. Otro boleto cancelado (HU-10) -> RECHAZADO_BOLETO_CANCELADO
    r_res2 = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    b2_id = r_res2.json()["boleto"]["id"]
    qr_b2 = r_res2.json()["boleto"]["codigoQr"]
    await cliente.post(f"/api/v1/boletos/{b2_id}/cancelar", headers=cab_mateo)

    v_canc = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_b2}, headers=cab_admin)
    assert v_canc.status_code == 409
    assert v_canc.json()["codigo"] == "RECHAZADO_BOLETO_CANCELADO"

    # 4. QR adulterado -> RECHAZADO_FIRMA_INVALIDA
    v_falso = await cliente.post(
        "/api/v1/abordaje/validar",
        json={"codigoQr": qr_v2[:-4] + "ffff"},
        headers=cab_admin,
    )
    assert v_falso.status_code == 400
    assert v_falso.json()["codigo"] == "RECHAZADO_FIRMA_INVALIDA"


async def prueba_panel_html_y_metricas_en_vivo(cliente):
    r_panel = await cliente.get("/panel")
    assert r_panel.status_code == 200
    assert "STU BUAP" in r_panel.text
    assert "HU-" not in r_panel.text

    r_salud = await cliente.get("/salud")
    assert r_salud.status_code == 200
    assert r_salud.json()["ok"] is True

    r_met = await cliente.get("/api/v1/administracion/metricas")
    assert r_met.status_code == 200
    assert "indicadores" in r_met.json()
    assert "politicas" in r_met.json()


async def prueba_reiniciar_demo_restaura_estado_inicial(cliente):
    tok = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab = {"Authorization": f"Bearer {tok}"}

    res_r = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab)
    assert res_r.status_code == 201
    assert res_r.json()["pasajesDisponibles"] == 9

    r_reset = await cliente.post("/api/v1/administracion/demo/reiniciar")
    assert r_reset.status_code == 200
    assert r_reset.json()["ok"] is True

    tok2 = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    perfil = await cliente.get("/api/v1/usuarios/perfil", headers={"Authorization": f"Bearer {tok2}"})
    assert perfil.json()["usuario"]["pasajesDisponibles"] == 10

    det = await cliente.get("/api/v1/salidas/cu-cu2-1430")
    assert det.json()["salida"]["totalOcupados"] == 17
