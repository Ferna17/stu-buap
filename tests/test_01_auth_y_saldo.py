"""Pruebas de autenticación BICEP/CORRECT, registro y saldo (HU-01, HU-01.1, HU-02)."""


async def test_login_exitoso_principal_y_alias(client):
    r1 = await client.post(
        "/api/v1/auth/login",
        json={"correo": "mateo.morales@alumno.buap.mx", "matricula": "202345678", "contrasena": "AccesoStu99"},
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["ok"] is True
    assert body1["token"]
    assert body1["usuario"]["pasajesDisponibles"] == 10

    # Alias @correo.buap.mx vinculado a la misma matrícula
    r2 = await client.post(
        "/api/v1/auth/login",
        json={"correo": "mateo.morales@correo.buap.mx", "matricula": "202345678", "contrasena": "AccesoStu99"},
    )
    assert r2.status_code == 200
    assert r2.json()["ok"] is True


async def test_login_errores_pf15_pf18_y_seguridad_control(client):
    # PF15: Contraseña incorrecta
    r_pass = await client.post(
        "/api/v1/auth/login",
        json={"correo": "mateo.morales@alumno.buap.mx", "matricula": "202345678", "contrasena": "Incorrecta9"},
    )
    assert r_pass.status_code == 401
    assert r_pass.json()["campoError"] == "password"

    # PF18: Sin registro previo
    r_no_reg = await client.post(
        "/api/v1/auth/login",
        json={"correo": "nuevo.alumno@alumno.buap.mx", "matricula": "202599999", "contrasena": "ClaveValida1"},
    )
    assert r_no_reg.status_code == 404
    assert r_no_reg.json()["puedeRegistrarse"] is True

    # Inyección CRLF bloqueada
    r_ctrl = await client.post(
        "/api/v1/auth/login",
        json={"correo": "mateo\r\n@alumno.buap.mx", "matricula": "202345678", "contrasena": "AccesoStu99"},
    )
    assert r_ctrl.status_code == 400
    assert r_ctrl.json()["campoError"] == "email"


async def test_registro_nuevo_estudiante_y_bloqueo_duplicados(client):
    r_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "nombres": "Ana Sofía",
            "apellidos": "López Pérez",
            "correo": "ana.lopez@alumno.buap.mx",
            "matricula": "202501234",
            "contrasena": "ClaveSegura26",
        },
    )
    assert r_reg.status_code == 201
    data = r_reg.json()
    assert data["ok"] is True
    assert data["usuario"]["pasajesDisponibles"] == 0
    assert data["usuario"]["estado"] == "ACTIVO"
    assert data["usuario"]["nombre"] == "Ana Sofía López Pérez"

    # Consultar perfil autenticado (HU-02 saldo en cero)
    me = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {data['token']}"})
    assert me.status_code == 200
    assert me.json()["saldo"]["requiereRecarga"] is True
    assert me.json()["saldo"]["puedeReservarViaje"] is False

    # PR10: Matrícula duplicada
    r_dup_mat = await client.post(
        "/api/v1/auth/register",
        json={
            "nombres": "Otro",
            "apellidos": "Alumno",
            "correo": "otro.correo@alumno.buap.mx",
            "matricula": "202501234",
            "contrasena": "ClaveSegura26",
        },
    )
    assert r_dup_mat.status_code == 409
    assert r_dup_mat.json()["campoError"] == "matricula"

    # PR11: Correo duplicado
    r_dup_mail = await client.post(
        "/api/v1/auth/register",
        json={
            "nombres": "Otro",
            "apellidos": "Alumno",
            "correo": "ana.lopez@alumno.buap.mx",
            "matricula": "202509999",
            "contrasena": "ClaveSegura26",
        },
    )
    assert r_dup_mail.status_code == 409
    assert r_dup_mail.json()["campoError"] == "email"
