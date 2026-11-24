"""Pruebas de rutas, mapa 36 asientos, validaciones HU-06 y carrera de concurrencia por el último asiento."""

import asyncio

from app.config import settings
from tests.conftest import obtener_token


async def test_catalogo_rutas_y_reglas_hu06(client):
    rutas = await client.get("/api/v1/rutas")
    assert rutas.status_code == 200
    assert len(rutas.json()["rutas"]) == 9

    # Fernando tiene 0 pasajes -> debe pedir recarga
    tok_fernando = await obtener_token(client, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    r_sin_saldo = await client.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": "cu-cu2-1430"},
        headers={"Authorization": f"Bearer {tok_fernando}"},
    )
    assert r_sin_saldo.status_code == 400
    assert r_sin_saldo.json()["redirigirARecarga"] is True

    # Mateo tiene 10 pasajes -> salida PROXIMO y LLENO bloqueadas
    tok_mateo = await obtener_token(client, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    h_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    r_prox = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-proximo"}, headers=h_mateo)
    assert r_prox.status_code == 400

    r_lleno = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1400"}, headers=h_mateo)
    assert r_lleno.status_code == 409

    # Reserva válida en cu-cu2-1430 (asiento #18 porque 1..17 están ocupados)
    r_ok = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=h_mateo)
    assert r_ok.status_code == 201
    assert r_ok.json()["boleto"]["asiento"] == 18
    assert r_ok.json()["pasajesDisponibles"] == 9

    # Intento duplicado en la misma salida rechazado
    r_dup = await client.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=h_mateo)
    assert r_dup.status_code == 409


async def test_concurrencia_ultimo_asiento_sin_overbooking(client):
    """5 estudiantes con saldo compiten simultáneamente por el único asiento libre (#36) en cu-cu2-1500."""
    apellidos_lista = ["Uno", "Dos", "Tres", "Cuatro", "Cinco"]
    tokens = []
    for idx, apellido in enumerate(apellidos_lista):
        mat = f"20260000{idx}"
        correo = f"compite{idx}@alumno.buap.mx"
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "nombres": "Estudiante",
                "apellidos": f"Prueba {apellido}",
                "correo": correo,
                "matricula": mat,
                "contrasena": "ClavePrueba1",
            },
        )
        assert reg.status_code == 201
        tok = reg.json()["token"]
        # Recargar 2 pasajes vía SPEI para cada competidor
        ord_res = await client.post(
            "/api/v1/pagos/ordenes",
            json={"cantidadPasajes": 2, "metodoPago": "SPEI"},
            headers={"Authorization": f"Bearer {tok}"},
        )
        oid = ord_res.json()["orden"]["id"]
        await client.post(
            "/api/v1/pagos/webhook-bancario",
            json={"ordenId": oid, "estado": "CONFIRMADO"},
            headers={"X-Spei-Secret": settings.spei_webhook_secret},
        )
        tokens.append(tok)

    # Disparo concurrente sobre cu-cu2-1500 (35 de 36 asientos ocupados)
    respuestas = await asyncio.gather(
        *(
            client.post(
                "/api/v1/boletos/reservar",
                json={"salidaId": "cu-cu2-1500"},
                headers={"Authorization": f"Bearer {tok}"},
            )
            for tok in tokens
        )
    )

    ganadores = [r for r in respuestas if r.status_code == 201]
    perdedores = [r for r in respuestas if r.status_code == 409]
    assert len(ganadores) == 1
    assert len(perdedores) == 4
    assert ganadores[0].json()["boleto"]["asiento"] == 36
    assert ganadores[0].json()["pasajesDisponibles"] == 1

    # Verificar que ninguno de los perdedores sufrió descuento de saldo
    for tok, res in zip(tokens, respuestas):
        me = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {tok}"})
        esperado = 1 if res.status_code == 201 else 2
        assert me.json()["usuario"]["pasajesDisponibles"] == esperado

    # Confirmar que la salida quedó exactamente 36/36 LLENO
    det = await client.get("/api/v1/salidas/cu-cu2-1500")
    assert det.json()["salida"]["totalOcupados"] == 36
    assert det.json()["salida"]["estadoActual"] == "LLENO"
