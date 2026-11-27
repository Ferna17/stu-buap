"""Pruebas funcionales del ciclo de vida de rutas, contingencias, dispositivos en vivo, suspensión y CSV."""

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from pruebas.conftest import obtener_cabeceras_admin, obtener_token
from servidor.configuracion import configuracion


async def prueba_01_ciclo_vida_rutas_crear_suspender_bloquear_reactivar(cliente):
    """Crear ruta nueva, suspenderla bloquea app de estudiantes, pero admin la ve y la reactiva."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    # 1. Crear ruta nueva
    r_crear = await cliente.post(
        "/api/v1/administracion/rutas",
        json={
            "id": "CU-Valsequillo",
            "nombre": "CU -> Valsequillo",
            "origen": "Ciudad Universitaria",
            "destino": "Campus Valsequillo",
        },
        headers=cab_admin,
    )
    assert r_crear.status_code == 201
    assert r_crear.json()["ruta"]["activa"] is True

    # 2. Agregar un horario en esa ruta
    r_sal = await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU-Valsequillo", "horaSalida": "16:30", "anden": "Andén 7"},
        headers=cab_admin,
    )
    assert r_sal.status_code == 201
    salida_nueva_id = r_sal.json()["salida"]["id"]

    # 3. Suspender la ruta nueva
    r_susp = await cliente.put(
        "/api/v1/administracion/rutas/CU-Valsequillo/estado",
        json={"activa": False, "reembolsarBoletosActivos": True, "motivo": "Mantenimiento vial"},
        headers=cab_admin,
    )
    assert r_susp.status_code == 200
    assert r_susp.json()["ruta"]["activa"] is False

    # Desaparece del catálogo y salidas públicas del estudiante
    rutas_pub = (await cliente.get("/api/v1/rutas")).json()["rutas"]
    assert all(r["id"] != "CU-Valsequillo" for r in rutas_pub)
    salidas_pub = (await cliente.get("/api/v1/salidas?ruta_id=CU-Valsequillo")).json()["salidas"]
    assert salidas_pub == []

    # Bloquea reservación directa en esa ruta suspendida
    r_res_bloq = await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": salida_nueva_id},
        headers=cab_mateo,
    )
    assert r_res_bloq.status_code == 400

    # También bloquea cambio de horario hacia la ruta suspendida (cuando se permite cambio entre rutas)
    await cliente.put(
        "/api/v1/administracion/politicas",
        json={"cambio_misma_ruta_obligatorio": False},
        headers=cab_admin,
    )
    b_cu = (
        await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    ).json()["boleto"]
    r_cam_bloq = await cliente.post(
        f"/api/v1/boletos/{b_cu['id']}/cambiar",
        json={"nuevaSalidaId": salida_nueva_id},
        headers=cab_mateo,
    )
    assert r_cam_bloq.status_code == 400

    # Sigue visible en administración
    rutas_admin = (await cliente.get("/api/v1/administracion/rutas", headers=cab_admin)).json()["rutas"]
    objetivo = next(r for r in rutas_admin if r["id"] == "CU-Valsequillo")
    assert objetivo["activa"] is False

    # 4. Reactivar y comprobar que vuelve a aceptar reservas
    r_reac = await cliente.put(
        "/api/v1/administracion/rutas/CU-Valsequillo/estado",
        json={"activa": True, "reembolsarBoletosActivos": False},
        headers=cab_admin,
    )
    assert r_reac.status_code == 200
    assert r_reac.json()["ruta"]["activa"] is True

    r_res_ok = await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": salida_nueva_id},
        headers=cab_mateo,
    )
    assert r_res_ok.status_code == 201


async def prueba_02_contingencia_cancela_boletos_y_devuelve_pasaje_idempotente(cliente):
    """Cancelar una salida por contingencia o suspender ruta devuelve +1 pasaje atómicamente."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    tok_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}
    cab_jesus = {"Authorization": f"Bearer {tok_jesus}"}

    # Crear horario limpio en CU-CU2 y reservar 1 boleto de Mateo (saldo 10->9) y 1 de Jesús (saldo 3->2)
    r_sal = await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU-CU2", "horaSalida": "19:30", "anden": "Andén 4"},
        headers=cab_admin,
    )
    salida_id = r_sal.json()["salida"]["id"]

    b_m = (await cliente.post("/api/v1/boletos/reservar", json={"salidaId": salida_id}, headers=cab_mateo)).json()[
        "boleto"
    ]
    b_j = (await cliente.post("/api/v1/boletos/reservar", json={"salidaId": salida_id}, headers=cab_jesus)).json()[
        "boleto"
    ]

    # Cancelación por contingencia STU
    r_cont = await cliente.post(
        f"/api/v1/administracion/salidas/{salida_id}/cancelar-contingencia",
        json={"motivo": "Falla mecánica en autobús #14"},
        headers=cab_admin,
    )
    assert r_cont.status_code == 200
    assert r_cont.json()["boletosCancelados"] == 2
    assert r_cont.json()["pasajesReembolsados"] == 2
    assert r_cont.json()["salida"]["estadoActual"] == "CANCELADA"
    assert r_cont.json()["salida"]["totalOcupados"] == 0

    # Verificar saldos restaurados (+1) y boletos cancelados
    saldo_m = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_mateo)).json()["usuario"]["pasajesDisponibles"]
    saldo_j = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_jesus)).json()["usuario"]["pasajesDisponibles"]
    assert saldo_m == 10
    assert saldo_j == 3
    assert (await cliente.get(f"/api/v1/boletos/{b_m['id']}", headers=cab_mateo)).json()["boleto"]["estado"] == "CANCELADO"
    assert (await cliente.get(f"/api/v1/boletos/{b_j['id']}", headers=cab_jesus)).json()["boleto"]["estado"] == "CANCELADO"

    # Reintentar cancelación por contingencia no debe duplicar el reembolso
    r_cont_dup = await cliente.post(
        f"/api/v1/administracion/salidas/{salida_id}/cancelar-contingencia",
        json={"motivo": "Reintento"},
        headers=cab_admin,
    )
    assert r_cont_dup.status_code == 200
    assert r_cont_dup.json()["pasajesReembolsados"] == 0
    saldo_m_despues = (await cliente.get("/api/v1/usuarios/perfil", headers=cab_mateo)).json()["usuario"][
        "pasajesDisponibles"
    ]
    assert saldo_m_despues == 10

    # Ahora probar suspensión de ruta entera con un boleto CONFIRMADO en CU2-CU
    b_cu2 = (await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu2-cu-1445"}, headers=cab_mateo)).json()[
        "boleto"
    ]
    r_susp_cu2 = await cliente.put(
        "/api/v1/administracion/rutas/CU2-CU/estado",
        json={"activa": False, "reembolsarBoletosActivos": True, "motivo": "Cierre vial temporal"},
        headers=cab_admin,
    )
    assert r_susp_cu2.status_code == 200
    assert r_susp_cu2.json()["boletosCancelados"] >= 1
    assert r_susp_cu2.json()["pasajesReembolsados"] >= 1
    assert (await cliente.get(f"/api/v1/boletos/{b_cu2['id']}", headers=cab_mateo)).json()["boleto"][
        "estado"
    ] == "CANCELADO"
    assert (await cliente.get("/api/v1/usuarios/perfil", headers=cab_mateo)).json()["usuario"][
        "pasajesDisponibles"
    ] == 10


async def prueba_03_eliminar_ruta_bloquea_con_historial_y_permite_ruta_limpia(cliente):
    """No se puede borrar físicamente una ruta con historial de boletos (409), pero sí una ruta sin uso (200)."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    await cliente.post(
        "/api/v1/boletos/reservar",
        json={"salidaId": "cu-cu2-1430"},
        headers={"Authorization": f"Bearer {tok_mateo}"},
    )

    r_del_hist = await cliente.delete("/api/v1/administracion/rutas/CU-CU2", headers=cab_admin)
    assert r_del_hist.status_code == 409

    # Ruta nueva sin boletos históricos sí puede eliminarse
    await cliente.post(
        "/api/v1/administracion/rutas",
        json={"id": "CU-Temporal", "nombre": "CU -> Temporal", "origen": "CU", "destino": "Temporal"},
        headers=cab_admin,
    )
    await cliente.post(
        "/api/v1/administracion/salidas",
        json={"rutaId": "CU-Temporal", "horaSalida": "21:00", "anden": "Andén 9"},
        headers=cab_admin,
    )
    r_del_ok = await cliente.delete("/api/v1/administracion/rutas/CU-Temporal", headers=cab_admin)
    assert r_del_ok.status_code == 200


async def prueba_04_monitor_dispositivos_en_vivo_y_ws_ocupacion_sin_pii(aplicacion_prueba, cliente):
    """Registra en vivo apps en /ws/ocupacion, paneles en /ws/eventos y latidos HTTP sin filtrar matrículas."""
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    tok_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    tok_admin = await obtener_token(
        cliente, "admin.stu@correo.buap.mx", "999000111", configuracion.contrasena_admin_inicial
    )
    cab_admin = {"Authorization": f"Bearer {tok_admin}"}

    # Latido HTTP de dispositivo Android simulando entrar vía Cloudflare Tunnel
    r_latido = await cliente.post(
        "/api/v1/dispositivos/latido",
        json={"dispositivoId": "android-jesus-01", "modelo": "Redmi Note 13", "pantallaActual": "Rutas"},
        headers={"Authorization": f"Bearer {tok_jesus}", "CF-Connecting-IP": "187.190.10.22"},
    )
    assert r_latido.status_code == 200

    with TestClient(aplicacion_prueba) as cliente_sincrono:
        # /ws/ocupacion rechaza conexiones sin token válido
        with pytest.raises(WebSocketDisconnect) as err:
            with cliente_sincrono.websocket_connect("/ws/ocupacion"):
                pass
        assert err.value.code == 1008

        with cliente_sincrono.websocket_connect(
            f"/ws/ocupacion?token={tok_mateo}&dispositivo_id=android-mateo-01&modelo=Pixel%208"
        ) as ws_estudiante:
            saludo_est = ws_estudiante.receive_json()
            assert saludo_est["tipo"] == "CONEXION_OCUPACION_ESTABLECIDA"

            with cliente_sincrono.websocket_connect(
                f"/ws/eventos?token={tok_admin}&dispositivo_id=panel-web-01"
            ) as ws_admin:
                saludo_adm = ws_admin.receive_json()
                assert saludo_adm["tipo"] == "CONEXION_ESTABLECIDA"

                # Consultar dispositivos conectados ahora: 2 estudiantes + 1 panel = 3
                res_disp = cliente_sincrono.get("/api/v1/administracion/dispositivos", headers=cab_admin)
                assert res_disp.status_code == 200
                datos_disp = res_disp.json()
                assert datos_disp["totalConectados"] == 3
                assert datos_disp["estudiantesConectados"] == 2
                assert datos_disp["panelesConectados"] == 1
                disp_jesus = next(d for d in datos_disp["dispositivos"] if d["dispositivoId"] == "android-jesus-01")
                assert disp_jesus["red"] == "Internet (Cloudflare)"
                assert disp_jesus["modelo"] == "Redmi Note 13"

                # Al reservar Mateo un boleto, /ws/ocupacion recibe evento de disponibilidad SIN matrícula
                r_res = cliente_sincrono.post(
                    "/api/v1/boletos/reservar",
                    json={"salidaId": "cu-cu2-1430"},
                    headers={"Authorization": f"Bearer {tok_mateo}"},
                )
                assert r_res.status_code == 201

                ev_ocup = ws_estudiante.receive_json()
                while ev_ocup.get("tipo") == "LATIDO":
                    ev_ocup = ws_estudiante.receive_json()
                assert ev_ocup["tipo"] == "BOLETO_RESERVADO"
                assert "matricula" not in ev_ocup
                assert "202345678" not in str(ev_ocup)
                assert ev_ocup["datos"]["salidaId"] == "cu-cu2-1430"


async def prueba_05_suspension_y_reactivacion_cuenta_estudiante(cliente):
    """Suspender una cuenta bloquea inmediatamente su JWT (401) y reactivarla devuelve acceso (200)."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")
    cab_jesus = {"Authorization": f"Bearer {tok_jesus}"}

    assert (await cliente.get("/api/v1/usuarios/perfil", headers=cab_jesus)).status_code == 200

    r_susp = await cliente.put(
        "/api/v1/administracion/estudiantes/202198765/estado",
        json={"estado": "SUSPENDIDO"},
        headers=cab_admin,
    )
    assert r_susp.status_code == 200
    assert r_susp.json()["estudiante"]["estado"] == "SUSPENDIDO"

    # El token previo queda rechazado inmediatamente
    assert (await cliente.get("/api/v1/usuarios/perfil", headers=cab_jesus)).status_code == 401

    # Reactivar cuenta
    r_reac = await cliente.put(
        "/api/v1/administracion/estudiantes/202198765/estado",
        json={"estado": "ACTIVO"},
        headers=cab_admin,
    )
    assert r_reac.status_code == 200
    assert (await cliente.get("/api/v1/usuarios/perfil", headers=cab_jesus)).status_code == 200


async def prueba_06_reportes_csv_y_eliminacion_endpoints_suplantacion(cliente):
    """Valida descarga CSV y que los endpoints donde el servidor actuaba por el estudiante ya no existen."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    cab_mateo = {"Authorization": f"Bearer {tok_mateo}"}

    await cliente.post("/api/v1/boletos/reservar", json={"salidaId": "cu-cu2-1430"}, headers=cab_mateo)
    await cliente.post("/api/v1/pagos/ordenes", json={"cantidadPasajes": 4, "metodoPago": "SPEI"}, headers=cab_mateo)

    csv_pagos = await cliente.get("/api/v1/administracion/reportes/pagos.csv", headers=cab_admin)
    assert csv_pagos.status_code == 200
    assert "text/csv" in csv_pagos.headers["content-type"]
    assert "202345678" in csv_pagos.text

    csv_boletos = await cliente.get("/api/v1/administracion/reportes/boletos.csv", headers=cab_admin)
    assert csv_boletos.status_code == 200
    assert "text/csv" in csv_boletos.headers["content-type"]
    assert "202345678" in csv_boletos.text

    # Verificar separación de roles: los antiguos endpoints de suplantación deben responder 404 o 405
    rutas_eliminadas = [
        ("POST", "/api/v1/administracion/simular/reserva", {"matricula": "202345678", "salidaId": "cu-cu2-1430"}),
        ("POST", "/api/v1/administracion/simular/orden-pago", {"matricula": "202345678", "cantidadPasajes": 2}),
        ("POST", "/api/v1/administracion/boletos/cualquiera/cambiar", {"nuevaSalidaId": "cu-cu2-1500"}),
        ("POST", "/api/v1/administracion/boletos/cualquiera/cancelar", {"motivo": "Prueba"}),
        ("GET", "/api/v1/administracion/boletos/cualquiera/opciones-cambio", None),
        ("GET", "/api/v1/administracion/boletos/cualquiera/previsualizar-cancelacion", None),
    ]
    for metodo, url, cuerpo in rutas_eliminadas:
        res = await cliente.request(metodo, url, json=cuerpo, headers=cab_admin)
        assert res.status_code in (404, 405), f"Ruta eliminada aún activa: {metodo} {url} ({res.status_code})"

    # Verificar además que el Panel HTML ya no tiene formularios para reservar por el alumno ni etiquetas HU-
    res_panel = await cliente.get("/panel")
    assert res_panel.status_code == 200
    assert "HU-" not in res_panel.text
    assert "btn-reservar" not in res_panel.text
    assert "btn-crear-pago" not in res_panel.text
    assert "onclick=" not in res_panel.text.lower()


async def prueba_07_eventos_personales_ws_ocupacion_solo_llegan_al_titular(aplicacion_prueba, cliente):
    """PAGO_CONFIRMADO y ABORDAJE_APROBADO por /ws/ocupacion solo se envían al dueño de la matrícula."""
    cab_admin = await obtener_cabeceras_admin(cliente)
    tok_mateo = await obtener_token(cliente, "mateo.morales@alumno.buap.mx", "202345678", "AccesoStu99")
    tok_jesus = await obtener_token(cliente, "jesus.maldonado@alumno.buap.mx", "202198765", "StuBuap2026")

    with TestClient(aplicacion_prueba) as cliente_sincrono:
        with (
            cliente_sincrono.websocket_connect(f"/ws/ocupacion?token={tok_mateo}") as ws_mateo,
            cliente_sincrono.websocket_connect(f"/ws/ocupacion?token={tok_jesus}") as ws_jesus,
        ):
            assert ws_mateo.receive_json()["tipo"] == "CONEXION_OCUPACION_ESTABLECIDA"
            assert ws_jesus.receive_json()["tipo"] == "CONEXION_OCUPACION_ESTABLECIDA"

            # Mateo crea orden SPEI y admin la concilia -> solo Mateo debe recibir PAGO_CONFIRMADO
            res_orden = cliente_sincrono.post(
                "/api/v1/pagos/ordenes",
                json={"cantidadPasajes": 2, "metodoPago": "SPEI"},
                headers={"Authorization": f"Bearer {tok_mateo}"},
            )
            assert res_orden.status_code == 201
            orden_id = res_orden.json()["orden"]["id"]

            res_conc = cliente_sincrono.post(
                "/api/v1/administracion/pagos/conciliar",
                json={"ordenId": orden_id, "estado": "CONFIRMADO"},
                headers=cab_admin,
            )
            assert res_conc.status_code == 200

            ev_mateo = ws_mateo.receive_json()
            while ev_mateo.get("tipo") == "LATIDO":
                ev_mateo = ws_mateo.receive_json()
            assert ev_mateo["tipo"] == "PAGO_CONFIRMADO"
            assert ev_mateo["datos"]["saldoActual"] == 12

            # Jesús hace una reserva pública para verificar que su cola no tenía el PAGO_CONFIRMADO de Mateo
            res_j = cliente_sincrono.post(
                "/api/v1/boletos/reservar",
                json={"salidaId": "cu-cu2-1430"},
                headers={"Authorization": f"Bearer {tok_jesus}"},
            )
            assert res_j.status_code == 201
            ev_jesus = ws_jesus.receive_json()
            while ev_jesus.get("tipo") == "LATIDO":
                ev_jesus = ws_jesus.receive_json()
            assert ev_jesus["tipo"] == "BOLETO_RESERVADO"
            assert "matricula" not in ev_jesus
