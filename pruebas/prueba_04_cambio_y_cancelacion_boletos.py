"""Pruebas de cambio de horario/salida (HU-09) y cancelación con recuperación de pasaje (HU-10)."""

from pruebas.conftest import obtener_cabeceras_admin, obtener_token


async def prueba_cambio_horario_hu09_libera_asiento_y_rota_qr_sin_doble_cobro(cliente):
    tok = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cabeceras = {"Authorization": f"Bearer {tok}"}

    # 1. Reservar en cu-cu2-1430 (asiento #18, saldo 10 -> 9)
    res_r = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cabeceras)
    assert res_r.status_code == 201
    boleto = res_r.json()["boleto"]
    boleto_id = boleto["id"]
    qr_v1 = boleto["codigoQr"]
    assert boleto["asiento"] == 18
    assert boleto["versionQr"] == 1

    # 2. Consultar salidas alternativas permitidas (HU-09 Criterio 1)
    res_ops = await cliente.get(f"/api/v1/boletos/{boleto_id}/opciones-cambio", headers=cabeceras)
    assert res_ops.status_code == 200
    assert res_ops.json()["elegible"] is True
    ids_alt = [s["id"] for s in res_ops.json()["salidasAlternativas"]]
    assert "cu-cu2-1500" in ids_alt
    assert "cu-cu2-1400" not in ids_alt

    # 3. Cambiar a cu-cu2-1500 (HU-09 Criterio 2 y 4)
    res_cambio = await cliente.post(
        f"/api/v1/boletos/{boleto_id}/cambiar",
        json={"nuevaSalidaId": "cu-cu2-1500"},
        headers=cabeceras,
    )
    assert res_cambio.status_code == 200
    cuerpo = res_cambio.json()["boleto"]
    assert cuerpo["salidaId"] == "cu-cu2-1500"
    assert cuerpo["asiento"] == 36
    assert cuerpo["versionQr"] == 2
    assert cuerpo["codigoQr"] != qr_v1

    # Verificar que el saldo siguió en 9 (sin doble cobro)
    perfil = await cliente.get("/api/v1/usuarios/perfil", headers=cabeceras)
    assert perfil.json()["usuario"]["pasajesDisponibles"] == 9

    # Verificar que el asiento #18 en cu-cu2-1430 quedó libre nuevamente
    det_origen = await cliente.get("/api/v1/salidas/cu-cu2-1430")
    assert det_origen.json()["salida"]["totalOcupados"] == 17
    asiento_18 = next(a for a in det_origen.json()["salida"]["mapaAsientos"] if a["numero"] == 18)
    assert asiento_18["estado"] == "DISPONIBLE"


async def prueba_cancelacion_boleto_hu10_previsualiza_libera_y_recupera_pasaje(cliente):
    tok = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    cabeceras = {"Authorization": f"Bearer {tok}"}

    # Reservar el último asiento (#36) en cu-cu2-1500 (saldo 3 -> 2)
    res_r = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1500"}, headers=cabeceras)
    assert res_r.status_code == 201
    boleto_id = res_r.json()["boleto"]["id"]

    # Salida quedó LLENO (36/36)
    det_lleno = await cliente.get("/api/v1/salidas/cu-cu2-1500")
    assert det_lleno.json()["salida"]["estadoActual"] == "LLENO"

    # Previsualizar consecuencias (HU-10 Criterio 1)
    prev = await cliente.get(f"/api/v1/boletos/{boleto_id}/previsualizar-cancelacion", headers=cabeceras)
    assert prev.status_code == 200
    assert prev.json()["elegible"] is True
    assert prev.json()["pasajesARecuperar"] == 1

    # Confirmar cancelación (HU-10 Criterio 2)
    canc = await cliente.post(
        f"/api/v1/boletos/{boleto_id}/cancelar",
        json={"motivo": "Cambio de horario de clase"},
        headers=cabeceras,
    )
    assert canc.status_code == 200
    assert canc.json()["boleto"]["estado"] == "CANCELADO"
    assert canc.json()["pasajesDisponibles"] == 3

    # Salida cu-cu2-1500 vuelve a DISPONIBLE (35/36)
    det_libre = await cliente.get("/api/v1/salidas/cu-cu2-1500")
    assert det_libre.json()["salida"]["estadoActual"] == "DISPONIBLE"
    assert det_libre.json()["salida"]["totalOcupados"] == 35

    # Doble cancelación rechazada sin acreditar otro pasaje
    canc2 = await cliente.post(f"/api/v1/boletos/{boleto_id}/cancelar", headers=cabeceras)
    assert canc2.status_code == 409
    perfil = await cliente.get("/api/v1/usuarios/perfil", headers=cabeceras)
    assert perfil.json()["usuario"]["pasajesDisponibles"] == 3


async def prueba_politicas_ventana_tiempo_bloquean_cambio_y_cancelacion(cliente):
    cab_admin = await obtener_cabeceras_admin(cliente)
    r_pol = await cliente.put(
        "/api/v1/administracion/politicas",
        json={"min_minutos_cambio": 500, "min_minutos_cancelacion": 500},
        headers=cab_admin,
    )
    assert r_pol.status_code == 200

    tok = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cabeceras = {"Authorization": f"Bearer {tok}"}

    res_r = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cabeceras)
    boleto_id = res_r.json()["boleto"]["id"]

    r_cambio = await cliente.post(
        f"/api/v1/boletos/{boleto_id}/cambiar",
        json={"nuevaSalidaId": "cu-cu2-1500"},
        headers=cabeceras,
    )
    assert r_cambio.status_code == 400

    r_cancel = await cliente.post(f"/api/v1/boletos/{boleto_id}/cancelar", headers=cabeceras)
    assert r_cancel.status_code == 400

    det = await cliente.get(f"/api/v1/boletos/{boleto_id}", headers=cabeceras)
    assert det.json()["boleto"]["estado"] == "CONFIRMADO"
