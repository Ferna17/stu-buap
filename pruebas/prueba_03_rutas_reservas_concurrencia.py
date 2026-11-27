"""Pruebas de rutas, mapa 36 asientos, validaciones HU-06 y concurrencia por el último asiento."""

import asyncio

from pruebas.conftest import obtener_token
from servidor.configuracion import configuracion


async def prueba_catalogo_rutas_y_reglas_hu06(cliente):
    rutas = await cliente.get("/api/v1/rutas")
    assert rutas.status_code == 200
    assert len(rutas.json()["rutas"]) == 9

    # Fernando tiene 0 pasajes -> solicita recarga
    tok_fernando = await obtener_token(cliente, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    r_sin_saldo = await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": "cu-cu2-1430"},
        headers={"Authorization": f"Bearer {tok_fernando}"},
    )
    assert r_sin_saldo.status_code == 400
    assert r_sin_saldo.json()["redirigirARecarga"] is True

    # Mateo tiene 10 pasajes -> salidas PROXIMO y LLENO bloqueadas
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    r_prox = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-proximo"}, headers=cab_mateo)
    assert r_prox.status_code == 400

    r_lleno = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1400"}, headers=cab_mateo)
    assert r_lleno.status_code == 409

    # Reserva válida en cu-cu2-1430 (asiento #18 porque 1..17 están ocupados)
    r_ok = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    assert r_ok.status_code == 201
    assert r_ok.json()["boleto"]["asiento"] == 18
    assert r_ok.json()["pasajesDisponibles"] == 9

    # Intento duplicado en la misma salida rechazado
    r_dup = await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    assert r_dup.status_code == 409


async def prueba_concurrencia_ultimo_asiento_sin_sobreventa(cliente):
    """5 estudiantes con saldo compiten simultáneamente por el único asiento libre (#36) en cu-cu2-1500."""
    apellidos_lista = ["Uno", "Dos", "Tres", "Cuatro", "Cinco"]
    tokens = []
    for indice, apellido in enumerate(apellidos_lista):
        matricula = f"20260000{indice}"
        correo = f"compite{indice}@alumno.buap.mx"
        reg = await cliente.post(
            "/api/v1/autenticacion/registrar",
            json={
                "nombres": "Estudiante",
                "apellidos": f"Prueba {apellido}",
                "correo": correo,
                "matricula": matricula,
                "contrasena": "ClavePrueba1",
            },
        )
        assert reg.status_code == 201
        tok = reg.json()["token"]
        orden_res = await cliente.post(
            "/api/v1/pagos/ordenes",
            json={"cantidadPasajes": 2, "metodoPago": "SPEI"},
            headers={"Authorization": f"Bearer {tok}"},
        )
        orden_id = orden_res.json()["orden"]["id"]
        await cliente.post(
            "/api/v1/pagos/webhook-bancario",
            json={"ordenId": orden_id, "estado": "CONFIRMADO"},
            headers={"X-Spei-Secret": configuracion.secreto_webhook_spei},
        )
        tokens.append(tok)

    respuestas = await asyncio.gather(
        *(
            cliente.post(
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

    for tok, res in zip(tokens, respuestas):
        perfil = await cliente.get("/api/v1/usuarios/perfil", headers={"Authorization": f"Bearer {tok}"})
        esperado = 1 if res.status_code == 201 else 2
        assert perfil.json()["usuario"]["pasajesDisponibles"] == esperado

    detalle = await cliente.get("/api/v1/salidas/cu-cu2-1500")
    assert detalle.json()["salida"]["totalOcupados"] == 36
    assert detalle.json()["salida"]["estadoActual"] == "LLENO"


async def prueba_reservar_asiento_especifico_y_concurrencia_mismo_asiento(cliente):
    """Permite elegir un asiento disponible específico, rechaza ocupados/fuera de rango y resiste carrera por el mismo asiento."""
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    tok_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}
    cab_jesus = {"Authorization": f"Bearer {tok_jesus}"}

    # 1. Reservar explícitamente el asiento #28 en cu-cu2-1430 (1..17 están ocupados)
    r_elegido = await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": "cu-cu2-1430", "asiento": 28},
        headers=cab_mateo,
    )
    assert r_elegido.status_code == 201
    assert r_elegido.json()["boleto"]["asiento"] == 28
    assert r_elegido.json()["pasajesDisponibles"] == 9

    # 2. Jesús intenta elegir ese mismo asiento #28 ya ocupado -> HTTP 409 y saldo intacto (3 pasajes)
    r_ocupado = await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": "cu-cu2-1430", "asiento": 28},
        headers=cab_jesus,
    )
    assert r_ocupado.status_code == 409
    saldo_jesus = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_jesus)).json()["usuario"][
        "pasajesDisponibles"
    ]
    assert saldo_jesus == 3

    # 3. Asientos fuera de rango: 37 -> 400 (capacidad 36), 0 -> 422 (validación de esquema)
    r_mayor = await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": "cu-cu2-1430", "asiento": 37},
        headers=cab_jesus,
    )
    assert r_mayor.status_code == 400

    r_cero = await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": "cu-cu2-1430", "asiento": 0},
        headers=cab_jesus,
    )
    assert r_cero.status_code == 422

    # 4. Dos estudiantes con saldo compiten simultáneamente por el asiento #30
    tokens_comp = []
    etiquetas = ["Uno", "Dos"]
    for indice, etiqueta in enumerate(etiquetas):
        reg = await cliente.post(
            "/api/v1/autenticacion/registrar",
            json={
                "nombres": "Aspirante",
                "apellidos": f"Asiento {etiqueta}",
                "correo": f"asientotres{indice}@alumno.buap.mx",
                "matricula": f"20269910{indice}",
                "contrasena": "ClavePrueba1",
            },
        )
        assert reg.status_code == 201
        tok = reg.json()["token"]
        orden_res = await cliente.post(
            "/api/v1/pagos/ordenes",
            json={"cantidadPasajes": 2, "metodoPago": "SPEI"},
            headers={"Authorization": f"Bearer {tok}"},
        )
        await cliente.post(
            "/api/v1/pagos/webhook-bancario",
            json={"ordenId": orden_res.json()["orden"]["id"], "estado": "CONFIRMADO"},
            headers={"X-Spei-Secret": configuracion.secreto_webhook_spei},
        )
        tokens_comp.append(tok)

    respuestas = await asyncio.gather(
        *(
            cliente.post(
                "/api/v1/boletos/reservar",
                json={"salidaId": "cu-cu2-1430", "asiento": 30},
                headers={"Authorization": f"Bearer {tok}"},
            )
            for tok in tokens_comp
        )
    )
    ganadores = [r for r in respuestas if r.status_code == 201]
    perdedores = [r for r in respuestas if r.status_code == 409]
    assert len(ganadores) == 1
    assert len(perdedores) == 1
    assert ganadores[0].json()["boleto"]["asiento"] == 30
