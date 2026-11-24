"""Pruebas de recarga SPEI sin imágenes e idempotencia ante webhooks duplicados (HU-03 a HU-05)."""

import asyncio

from app.config import settings
from tests.conftest import obtener_token


async def test_flujo_recarga_spei_y_rechazo_cantidades_invalidas(client):
    token = await obtener_token(client, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    headers = {"Authorization": f"Bearer {token}"}

    # HU-03: Rechazar 0 pasajes o exceso
    r0 = await client.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 0, "metodoPago": "SPEI"}, headers=headers)
    assert r0.status_code == 400

    # HU-04: CoDi deshabilitado por política MVP inicial
    rcodi = await client.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 2, "metodoPago": "CODI"}, headers=headers)
    assert rcodi.status_code == 400

    # Crear orden SPEI válida -> queda PENDIENTE sin acreditar saldo aún (HU-05 Criterio 1)
    r_orden = await client.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 4, "metodoPago": "SPEI"}, headers=headers)
    assert r_orden.status_code == 201
    orden = r_orden.json()["orden"]
    assert orden["estado"] == "PENDIENTE"
    assert orden["montoTotal"] == 20.0

    me_antes = await client.get("/api/v1/users/me", headers=headers)
    assert me_antes.json()["usuario"]["pasajesDisponibles"] == 0

    # Confirmar vía webhook bancario con secreto válido
    r_hook = await client.post(
        "/api/v1/pagos/webhook-bancario",
        json={"ordenId": orden["id"], "estado": "CONFIRMADO"},
        headers={"X-Spei-Secret": settings.spei_webhook_secret},
    )
    assert r_hook.status_code == 200
    assert r_hook.json()["pasajesDisponibles"] == 4


async def test_idempotencia_webhook_duplicado_concurrente(client):
    token = await obtener_token(client, "fernando.hernandez@alumno.buap.mx", "202112345", "StuBuap2026")
    headers = {"Authorization": f"Bearer {token}"}

    r_orden = await client.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 5, "metodoPago": "SPEI"}, headers=headers)
    orden_id = r_orden.json()["orden"]["id"]

    async def disparar_webhook():
        return await client.post(
            "/api/v1/pagos/webhook-bancario",
            json={"ordenId": orden_id, "estado": "CONFIRMADO"},
            headers={"X-Spei-Secret": settings.spei_webhook_secret},
        )

    # Reenviar 5 veces el mismo webhook simultáneamente
    respuestas = await asyncio.gather(*(disparar_webhook() for _ in range(5)))
    assert all(r.status_code == 200 for r in respuestas)

    # El saldo debe incrementarse exactamente UNA vez (+5)
    me_despues = await client.get("/api/v1/users/me", headers=headers)
    assert me_despues.json()["usuario"]["pasajesDisponibles"] == 5
