"""Pruebas de cambio de horario/salida (HU-09) y cancelación con recuperación de pasaje (HU-10)."""

from tests.conftest import obtener_token


async def test_cambio_horario_hu09_libera_asiento_y_rota_qr_sin_doble_cobro(client):
    tok = await obtener_token(client, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    headers = {"Authorization": f"Bearer {tok}"}

    # 1. Reservar en cu-cu2-1430 (asiento #18, saldo 10 -> 9)
    res_r = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=headers)
    assert res_r.status_code == 201
    boleto = res_r.json()["boleto"]
    boleto_id = boleto["id"]
    qr_v1 = boleto["qrToken"]
    assert boleto["asiento"] == 18
    assert boleto["qrVersion"] == 1

    # 2. Consultar salidas alternativas permitidas (HU-09 Criterio 1)
    res_ops = await client.get(f"/api/v1/boletos/{boleto_id}/opciones-cambio", headers=headers)
    assert res_ops.status_code == 200
    assert res_ops.json()["elegible"] is True
    ids_alt = [s["id"] for s in res_ops.json()["salidasAlternativas"]]
    assert "cu-cu2-1500" in ids_alt
    assert "cu-cu2-1400" not in ids_alt  # Llena

    # 3. Cambiar a cu-cu2-1500 (HU-09 Criterio 2 y 4)
    res_cambio = await client.post(
        f"/api/v1/boletos/{boleto_id}/cambiar",
        json={"nuevaSalidaId": "cu-cu2-1500"},
        headers=headers,
    )
    assert res_cambio.status_code == 200
    c_body = res_cambio.json()["boleto"]
    assert c_body["salidaId"] == "cu-cu2-1500"
    assert c_body["asiento"] == 36
    assert c_body["qrVersion"] == 2
    assert c_body["qrToken"] != qr_v1

    # Verificar que el saldo siguió en 9 (sin doble cobro)
    me = await client.get("/api/v1/users/me", headers=headers)
    assert me.json()["usuario"]["pasajesDisponibles"] == 9

    # Verificar que el asiento #18 en cu-cu2-1430 quedó libre nuevamente
    det_origen = await client.get("/api/v1/salidas/cu-cu2-1430")
    assert det_origen.json()["salida"]["totalOcupados"] == 17
    asiento_18 = next(a for a in det_origen.json()["salida"]["mapaAsientos"] if a["numero"] == 18)
    assert asiento_18["estado"] == "DISPONIBLE"


async def test_cancelacion_boleto_hu10_previsualiza_libera_y_recupera_pasaje(client):
    tok = await obtener_token(client, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    headers = {"Authorization": f"Bearer {tok}"}

    # Reservar el último asiento (#36) en cu-cu2-1500 (saldo 3 -> 2)
    res_r = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1500"}, headers=headers)
    assert res_r.status_code == 201
    boleto_id = res_r.json()["boleto"]["id"]

    # Salida quedó LLENO (36/36)
    det_lleno = await client.get("/api/v1/salidas/cu-cu2-1500")
    assert det_lleno.json()["salida"]["estadoActual"] == "LLENO"

    # Previsualizar consecuencias (HU-10 Criterio 1)
    prev = await client.get(f"/api/v1/boletos/{boleto_id}/previsualizar-cancelacion", headers=headers)
    assert prev.status_code == 200
    assert prev.json()["elegible"] is True
    assert prev.json()["pasajesARecuperar"] == 1

    # Confirmar cancelación (HU-10 Criterio 2)
    canc = await client.post(
        f"/api/v1/boletos/{boleto_id}/cancelar",
        json={"motivo": "Cambio de horario de clase"},
        headers=headers,
    )
    assert canc.status_code == 200
    assert canc.json()["boleto"]["estado"] == "CANCELADO"
    assert canc.json()["pasajesDisponibles"] == 3  # Pasaje recuperado

    # Salida cu-cu2-1500 vuelve a DISPONIBLE (35/36)
    det_libre = await client.get("/api/v1/salidas/cu-cu2-1500")
    assert det_libre.json()["salida"]["estadoActual"] == "DISPONIBLE"
    assert det_libre.json()["salida"]["totalOcupados"] == 35

    # Doble cancelación rechazada sin acreditar otro pasaje
    canc2 = await client.post(f"/api/v1/boletos/{boleto_id}/cancelar", headers=headers)
    assert canc2.status_code == 409
    me = await client.get("/api/v1/users/me", headers=headers)
    assert me.json()["usuario"]["pasajesDisponibles"] == 3


async def test_politicas_ventana_tiempo_bloquean_cambio_y_cancelacion(client):
    # Subir exigencia de anticipación a 500 minutos (> 120 min restantes de cu-cu2-1430)
    r_pol = await client.put(
        "/api/v1/admin/politicas",
        json={"min_minutos_cambio": 500, "min_minutos_cancelacion": 500},
    )
    assert r_pol.status_code == 200

    tok = await obtener_token(client, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    headers = {"Authorization": f"Bearer {tok}"}

    res_r = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=headers)
    boleto_id = res_r.json()["boleto"]["id"]

    r_cambio = await client.post(
        f"/api/v1/boletos/{boleto_id}/cambiar",
        json={"nuevaSalidaId": "cu-cu2-1500"},
        headers=headers,
    )
    assert r_cambio.status_code == 400

    r_cancel = await client.post(f"/api/v1/boletos/{boleto_id}/cancelar", headers=headers)
    assert r_cancel.status_code == 400
    # El boleto conserva su estado CONFIRMADO
    det = await client.get(f"/api/v1/boletos/{boleto_id}", headers=headers)
    assert det.json()["boleto"]["estado"] == "CONFIRMADO"
