"""Pruebas de recarga SPEI sin imágenes e idempotencia ante webhooks duplicados (HU-03 a HU-05)."""

import asyncio

from pruebas.conftest import obtener_token
from servidor.configuracion import configuracion


async def prueba_flujo_recarga_spei_y_rechazo_cantidades_invalidas(cliente):
    token = await obtener_token(cliente, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    cabeceras = {"Authorization": f"Bearer {token}"}

    # HU-03: Rechazar 0 pasajes
    r0 = await cliente.post(
        "/api/v1/pagos/ordenes", json={"cantidadPasajes": 0, "metodoPago": "SPEI"}, headers=cabeceras
    )
    assert r0.status_code == 400

    # HU-04: CoDi deshabilitado por política inicial MVP
    r_codi = await cliente.post(
        "/api/v1/pagos/ordenes", json={"cantidadPasajes": 2, "metodoPago": "CODI"}, headers=cabeceras
    )
    assert r_codi.status_code == 400

    # Crear orden SPEI válida -> queda PENDIENTE sin acreditar saldo aún (HU-05 Criterio 1)
    r_orden = await cliente.post(
        "/api/v1/pagos/ordenes", json={"cantidadPasajes": 4, "metodoPago": "SPEI"}, headers=cabeceras
    )
    assert r_orden.status_code == 201
    orden = r_orden.json()["orden"]
    assert orden["estado"] == "PENDIENTE"
    assert orden["montoTotal"] == 20.0

    perfil_antes = await cliente.get("/api/v1/usuarios/perfil", headers=cabeceras)
    assert perfil_antes.json()["usuario"]["pasajesDisponibles"] == 0

    # Confirmar vía webhook bancario autorizado
    r_hook = await cliente.post(
        "/api/v1/pagos/webhook-bancario",
        json={"ordenId": orden["id"], "estado": "CONFIRMADO"},
        headers={"X-Spei-Secret": configuracion.secreto_webhook_spei},
    )
    assert r_hook.status_code == 200
    assert r_hook.json()["pasajesDisponibles"] == 4


async def prueba_idempotencia_webhook_duplicado_concurrente(cliente):
    token = await obtener_token(cliente, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    cabeceras = {"Authorization": f"Bearer {token}"}

    r_orden = await cliente.post(
        "/api/v1/pagos/ordenes", json={"cantidadPasajes": 5, "metodoPago": "SPEI"}, headers=cabeceras
    )
    orden_id = r_orden.json()["orden"]["id"]

    async def disparar_webhook():
        return await cliente.post(
            "/api/v1/pagos/webhook-bancario",
            json={"ordenId": orden_id, "estado": "CONFIRMADO"},
            headers={"X-Spei-Secret": configuracion.secreto_webhook_spei},
        )

    # Reenviar 5 veces el mismo webhook simultáneamente
    respuestas = await asyncio.gather(*(disparar_webhook() for _ in range(5)))
    assert all(r.status_code == 200 for r in respuestas)

    # El saldo debe acreditarse exactamente UNA vez (+5)
    perfil_despues = await cliente.get("/api/v1/usuarios/perfil", headers=cabeceras)
    assert perfil_despues.json()["usuario"]["pasajesDisponibles"] == 5
