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


async def prueba_gestion_horarios_salidas_crear_activar_eliminar_y_titular_asiento(cliente):
    # 1. Crear nuevo horario 17:30 en CU-CU2
    r_crear = await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU-CU2", "horaSalida": "17:30", "anden": "Andén 9", "estadoBase": "DISPONIBLE"},
    )
    assert r_crear.status_code == 201
    nueva_id = r_crear.json()["salida"]["id"]
    assert r_crear.json()["salida"]["totalDisponibles"] == 36

    # 2. Reservar en el horario recién creado (asiento #1) y verificar titular en el mapa
    tok = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab = {"Authorization": f"Bearer {tok}"}
    r_res = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": nueva_id}, headers=cab)
    assert r_res.status_code == 201
    assert r_res.json()["boleto"]["asiento"] == 1

    det = await cliente.get(f"/api/v1/salidas/{nueva_id}?incluir_titulares=true")
    asiento_1 = det.json()["salida"]["mapaAsientos"][0]
    assert asiento_1["estado"] == "OCUPADO"
    assert asiento_1["titular"] == "202345678"

    # 3. Intentar eliminar salida que ya tiene boleto -> bloqueado (409)
    r_del_bloqueado = await cliente.delete(f"/api/v1/administracion/salidas/{nueva_id}")
    assert r_del_bloqueado.status_code == 409

    # 4. Activar salida PROXIMO (cu-cu2-proximo -> DISPONIBLE 18:15) y reservar en ella
    r_act = await cliente.put(
        "/api/v1/administracion/salidas/cu-cu2-proximo",
        json={"horaSalida": "18:15", "anden": "Andén 5", "estadoBase": "DISPONIBLE"},
    )
    assert r_act.status_code == 200
    assert r_act.json()["salida"]["estadoActual"] == "DISPONIBLE"

    r_res_act = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-proximo"}, headers=cab)
    assert r_res_act.status_code == 201

    # 5. Crear salida vacía y eliminarla limpiamente
    r_vacia = await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU2-CU", "horaSalida": "19:00", "anden": "Andén 2", "estadoBase": "DISPONIBLE"},
    )
    vacia_id = r_vacia.json()["salida"]["id"]
    r_del_ok = await cliente.delete(f"/api/v1/administracion/salidas/{vacia_id}")
    assert r_del_ok.status_code == 200
