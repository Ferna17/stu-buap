"""Pruebas de autenticación BICEP/CORRECT, registro y saldo (HU-01, HU-01.1, HU-02)."""


async def prueba_ingreso_exitoso_principal_y_alias(cliente):
    r1 = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": "mateo.morales@alumno.buap.mx", "matricula": "202345678", "contrasena": "AccesoStu99"},
    )
    assert r1.status_code == 200
    cuerpo = r1.json()
    assert cuerpo["ok"] is True
    assert cuerpo["token"]
    assert cuerpo["usuario"]["pasajesDisponibles"] == 10

    # Alias institucional @correo.buap.mx ligado a la misma matrícula
    r2 = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": "mateo.morales@correo.buap.mx", "matricula": "202345678", "contrasena": "AccesoStu99"},
    )
    assert r2.status_code == 200
    assert r2.json()["ok"] is True


async def prueba_ingreso_errores_pf15_pf18_y_caracteres_control(cliente):
    # PF15: Contraseña incorrecta
    r_pass = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": "mateo.morales@alumno.buap.mx", "matricula": "202345678", "contrasena": "Incorrecta9"},
    )
    assert r_pass.status_code == 401
    assert r_pass.json()["campoError"] == "password"

    # PF18: Sin registro previo
    r_no_reg = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": "nuevo.alumno@alumno.buap.mx", "matricula": "202599999", "contrasena": "ClaveValida1"},
    )
    assert r_no_reg.status_code == 404
    assert r_no_reg.json()["puedeRegistrarse"] is True

    # Inyección CRLF bloqueada
    r_ctrl = await cliente.post(
        "/api/v1/autenticacion/ingresar",
        json={"correo": "mateo\r\n@alumno.buap.mx", "matricula": "202345678", "contrasena": "AccesoStu99"},
    )
    assert r_ctrl.status_code == 400
    assert r_ctrl.json()["campoError"] == "email"


async def prueba_registro_nuevo_estudiante_y_bloqueo_duplicados(cliente):
    r_reg = await cliente.post(
        "/api/v1/autenticacion/registrar",
        json={
            "nombres": "Ana Sofía",
            "apellidos": "López Pérez",
            "correo": "ana.lopez@alumno.buap.mx",
            "matricula": "202501234",
            "contrasena": "ClaveSegura26",
        },
    )
    assert r_reg.status_code == 201
    datos = r_reg.json()
    assert datos["ok"] is True
    assert datos["usuario"]["pasajesDisponibles"] == 0
    assert datos["usuario"]["estado"] == "ACTIVO"
    assert datos["usuario"]["nombre"] == "Ana Sofía López Pérez"

    # Consultar perfil autenticado (HU-02 saldo en cero)
    perfil = await cliente.get(
        "/api/v1/usuarios/perfil", headers={"Authorization": f"Bearer {datos['token']}"}
    )
    assert perfil.status_code == 200
    assert perfil.json()["saldo"]["requiereRecarga"] is True
    assert perfil.json()["saldo"]["puedeReservarViaje"] is False

    # PR10: Matrícula duplicada
    r_dup_mat = await cliente.post(
        "/api/v1/autenticacion/registrar",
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
    r_dup_correo = await cliente.post(
        "/api/v1/autenticacion/registrar",
        json={
            "nombres": "Otro",
            "apellidos": "Alumno",
            "correo": "ana.lopez@alumno.buap.mx",
            "matricula": "202509999",
            "contrasena": "ClaveSegura26",
        },
    )
    assert r_dup_correo.status_code == 409
    assert r_dup_correo.json()["campoError"] == "email"


def prueba_url_sqlite_relativa_se_resuelve_en_raiz_proyecto():
    """Garantiza que './stu_buap.db' apunte siempre a la raíz del proyecto aunque arranque desde otra carpeta."""
    from servidor.configuracion import _RAIZ_PROYECTO, _normalizar_url_base_datos

    esperada = (_RAIZ_PROYECTO / "stu_buap.db").resolve().as_posix()
    resuelta = _normalizar_url_base_datos("sqlite+aiosqlite:///./stu_buap.db")
    assert resuelta == f"sqlite+aiosqlite:///{esperada}"
    assert _normalizar_url_base_datos("sqlite+aiosqlite:///:memory:") == "sqlite+aiosqlite:///:memory:"
    assert _normalizar_url_base_datos("postgresql+asyncpg://user:pass@host/db") == "postgresql+asyncpg://user:pass@host/db"
