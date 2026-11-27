"""Pruebas de validación QR al abordar, Panel Operativo, reinicio y gestión de horarios."""

from pruebas.conftest import obtener_cabeceras_admin, obtener_token


async def prueba_validacion_abordaje_qr_hu11_y_rechazos_exactos(cliente):
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}
    cab_admin = await obtener_cabeceras_admin(cliente)

    r_res = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    boleto_id = r_res.json()["boleto"]["id"]
    qr_v1 = r_res.json()["boleto"]["codigoQr"]

    r_cam = await cliente.post(
        f"/api/v1/boletos/{boleto_id}/cambiar",
        json={"nuevaSalidaId": "cu-cu2-1500"},
        headers=cab_mateo,
    )
    qr_v2 = r_cam.json()["boleto"]["codigoQr"]

    v_viejo = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_v1}, headers=cab_admin)
    assert v_viejo.status_code == 409
    assert v_viejo.json()["codigo"] == "RECHAZADO_QR_ANTERIOR_CAMBIADO"
    assert v_viejo.json()["permitido"] is False

    v_ok = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_v2}, headers=cab_admin)
    assert v_ok.status_code == 200
    assert v_ok.json()["permitido"] is True
    assert v_ok.json()["codigo"] == "APROBADO"

    v_reuso = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_v2}, headers=cab_admin)
    assert v_reuso.status_code == 409
    assert v_reuso.json()["codigo"] == "RECHAZADO_BOLETO_UTILIZADO"

    r_res2 = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    b2_id = r_res2.json()["boleto"]["id"]
    qr_b2 = r_res2.json()["boleto"]["codigoQr"]
    await cliente.post(f"/api/v1/boletos/{b2_id}/cancelar", headers=cab_mateo)

    v_canc = await cliente.post("/api/v1/abordaje/validar", json={"codigoQr": qr_b2}, headers=cab_admin)
    assert v_canc.status_code == 409
    assert v_canc.json()["codigo"] == "RECHAZADO_BOLETO_CANCELADO"

    v_falso = await cliente.post(
        "/api/v1/abordaje/validar",
        json={"codigoQr": qr_v2[:-4] + "ffff"},
        headers=cab_admin,
    )
    assert v_falso.status_code == 400
    assert v_falso.json()["codigo"] == "RECHAZADO_FIRMA_INVALIDA"


async def prueba_panel_html_y_metricas_en_vivo(cliente):
    cab_admin = await obtener_cabeceras_admin(cliente)

    r_panel = await cliente.get("/panel")
    assert r_panel.status_code == 200
    assert "STU BUAP" in r_panel.text
    assert "HU-" not in r_panel.text

    r_salud = await cliente.get("/salud")
    assert r_salud.status_code == 200
    assert r_salud.json()["ok"] is True

    r_met = await cliente.get("/api/v1/administracion/metricas", headers=cab_admin)
    assert r_met.status_code == 200
    assert "indicadores" in r_met.json()
    assert "politicas" in r_met.json()


async def prueba_reiniciar_demo_restaura_estado_inicial(cliente):
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab = {"Authorization": f"Bearer {tok}"}

    res_r = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab)
    assert res_r.status_code == 201
    assert res_r.json()["pasajesDisponibles"] == 9

    r_reset = await cliente.post("/api/v1/administracion/demo/reiniciar", headers=cab_admin)
    assert r_reset.status_code == 200
    assert r_reset.json()["ok"] is True

    tok2 = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    perfil = await cliente.get("/api/v1/usuarios/perfil", headers={"Authorization": f"Bearer {tok2}"})
    assert perfil.json()["usuario"]["pasajesDisponibles"] == 10

    det = await cliente.get("/api/v1/salidas/cu-cu2-1430")
    assert det.json()["salida"]["totalOcupados"] == 17


async def prueba_gestion_horarios_salidas_crear_activar_eliminar_y_titular_asiento(cliente):
    cab_admin = await obtener_cabeceras_admin(cliente)

    r_crear = await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU-CU2", "horaSalida": "17:30", "anden": "Andén 9", "estadoBase": "DISPONIBLE"},
        headers=cab_admin,
    )
    assert r_crear.status_code == 201
    nueva_id = r_crear.json()["salida"]["id"]
    assert r_crear.json()["salida"]["totalDisponibles"] == 36

    tok = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab = {"Authorization": f"Bearer {tok}"}
    r_res = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": nueva_id}, headers=cab)
    assert r_res.status_code == 201
    assert r_res.json()["boleto"]["asiento"] == 1

    det = await cliente.get(f"/api/v1/salidas/{nueva_id}?incluir_titulares=true", headers=cab_admin)
    asiento_1 = det.json()["salida"]["mapaAsientos"][0]
    assert asiento_1["estado"] == "OCUPADO"
    assert asiento_1["titular"] == "202345678"

    r_del_bloqueado = await cliente.delete(f"/api/v1/administracion/salidas/{nueva_id}", headers=cab_admin)
    assert r_del_bloqueado.status_code == 409

    r_act = await cliente.put(
        "/api/v1/administracion/salidas/cu-cu2-proximo",
        json={"horaSalida": "18:15", "anden": "Andén 5", "estadoBase": "DISPONIBLE"},
        headers=cab_admin,
    )
    assert r_act.status_code == 200
    assert r_act.json()["salida"]["estadoActual"] == "DISPONIBLE"

    r_res_act = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-proximo"}, headers=cab)
    assert r_res_act.status_code == 201

    r_vacia = await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU2-CU", "horaSalida": "19:00", "anden": "Andén 2", "estadoBase": "DISPONIBLE"},
        headers=cab_admin,
    )
    vacia_id = r_vacia.json()["salida"]["id"]
    r_del_ok = await cliente.delete(f"/api/v1/administracion/salidas/{vacia_id}", headers=cab_admin)
    assert r_del_ok.status_code == 200


async def prueba_crear_y_editar_horario_solo_con_fecha_hora_am_pm_y_reservar_asiento(cliente):
    """Permite crear y editar un horario enviando únicamente fechaHoraSalida, formateándolo en AM/PM."""
    from datetime import datetime, timedelta, timezone

    cab_admin = await obtener_cabeceras_admin(cliente)
    futura_1 = (datetime.now(timezone.utc) + timedelta(hours=3)).replace(second=0, microsecond=0)

    r_crear = await cliente.post(
        "/api/v1/administracion/salidas",
        json={
            "rutaId": "CU-CU2",
            "anden": "Andén 6",
            "estadoBase": "DISPONIBLE",
            "fechaHoraSalida": futura_1.isoformat(),
        },
        headers=cab_admin,
    )
    assert r_crear.status_code == 201
    salida_nueva = r_crear.json()["salida"]
    assert "a. m." in salida_nueva["horaSalida"] or "p. m." in salida_nueva["horaSalida"]

    futura_2 = futura_1 + timedelta(hours=2)
    r_editar = await cliente.put(
        f"/api/v1/administracion/salidas/{salida_nueva['id']}",
        json={
            "anden": "Andén 7",
            "estadoBase": "DISPONIBLE",
            "fechaHoraSalida": futura_2.isoformat(),
        },
        headers=cab_admin,
    )
    assert r_editar.status_code == 200
    salida_editada = r_editar.json()["salida"]
    assert salida_editada["anden"] == "Andén 7"
    assert salida_editada["horaSalida"] != salida_nueva["horaSalida"]
    assert "a. m." in salida_editada["horaSalida"] or "p. m." in salida_editada["horaSalida"]

    tok = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    r_res = await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": salida_nueva["id"], "asiento": 12},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r_res.status_code == 201
    assert r_res.json()["boleto"]["asiento"] == 12


async def prueba_panel_sin_cache_obsoleta_y_alta_horario_payload_navegador(cliente):
    """Verifica cabeceras anti-caché, versionado ?v= en estáticos y creación desde el payload JS."""
    from datetime import datetime, timedelta, timezone

    r_panel = await cliente.get("/panel")
    assert r_panel.status_code == 200
    assert "no-store" in r_panel.headers.get("cache-control", "")
    assert "/estaticos/js/principal_panel.js?v=" in r_panel.text
    assert "/estaticos/js/vista_rutas.js?v=" in r_panel.text
    assert "campo-nueva-hora" not in r_panel.text

    r_js = await cliente.get("/estaticos/js/principal_panel.js")
    assert r_js.status_code == 200
    assert "no-cache" in r_js.headers.get("cache-control", "")
    assert "campo-nueva-hora" not in r_js.text

    cab_admin = await obtener_cabeceras_admin(cliente)
    futura_iso_z = (
        (datetime.now(timezone.utc) + timedelta(hours=4))
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    r_crear = await cliente.post(
        "/api/v1/administracion/salidas",
        json={
            "rutaId": "CU-CU2",
            "horaSalida": None,
            "anden": "Andén 3",
            "estadoBase": "DISPONIBLE",
            "fechaHoraSalida": futura_iso_z,
        },
        headers=cab_admin,
    )
    assert r_crear.status_code == 201
    salida = r_crear.json()["salida"]
    assert r_crear.json()["ok"] is True
    assert "a. m." in salida["horaSalida"] or "p. m." in salida["horaSalida"]
