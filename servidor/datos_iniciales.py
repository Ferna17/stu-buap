"""Carga inicial idempotente de usuarios, políticas, rutas y salidas STU BUAP."""

from datetime import datetime, timedelta, timezone

import bcrypt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.configuracion import configuracion
from servidor.modelos.entidades import (
    CorreoAlias,
    MovimientoSaldo,
    OcupacionAsiento,
    PoliticaStu,
    Ruta,
    Salida,
    Usuario,
)


def hashear_contrasena(contrasena_plana: str) -> str:
    """Genera un hash bcrypt seguro para contraseñas de 8 a 20 caracteres."""
    return bcrypt.hashpw(contrasena_plana.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


CATALOGO_RUTAS_OFICIAL = [
    ("CU-CU2", "CU-CU2", "Ciudad Universitaria", "CU2 Ecocampus Valsequillo"),
    ("CU2-CU", "CU2-CU", "CU2 Ecocampus Valsequillo", "Ciudad Universitaria"),
    ("CU-Amalucan", "CU-Amalucan", "Ciudad Universitaria", "Amalucan"),
    ("CU-CAPU", "CU-CAPU", "Ciudad Universitaria", "Terminal CAPU"),
    ("CU-Cuautlancingo", "CU-Cuautlancingo", "Ciudad Universitaria", "Cuautlancingo"),
    ("CU-Maravillas", "CU-Maravillas", "Ciudad Universitaria", "Maravillas"),
    ("CU-San Ramón", "CU-San Ramón", "Ciudad Universitaria", "San Ramón"),
    ("CU-Héroes", "CU-Héroes", "Ciudad Universitaria", "Los Héroes"),
    ("CU-Tlaxcalancingo", "CU-Tlaxcalancingo", "Ciudad Universitaria", "Tlaxcalancingo"),
]


async def cargar_datos_iniciales(sesion: AsyncSession, ahora_base: datetime | None = None) -> None:
    """Puebla la base de datos de forma idempotente si aún no tiene registros."""
    ahora = ahora_base or datetime.now(timezone.utc)

    # 1. Políticas operativas STU (registro único id = 1)
    politica = await sesion.get(PoliticaStu, 1)
    if politica is None:
        sesion.add(
            PoliticaStu(
                id=1,
                precio_pasaje=5.0,
                max_pasajes_recarga=20,
                min_minutos_cambio=15,
                min_minutos_cancelacion=30,
                max_cambios_por_boleto=2,
                cambio_misma_ruta_obligatorio=True,
                habilitar_spei=True,
                habilitar_codi=False,
            )
        )

    # 2. Usuarios institucionales iniciales
    existe_usuario = (await sesion.execute(select(Usuario.id).limit(1))).scalar_one_or_none()
    if existe_usuario is None:
        mateo = Usuario(
            matricula="202345678",
            correo="mateo.morales@alumno.buap.mx",
            nombres="Mateo",
            apellidos="Morales Vega",
            nombre="Mateo Morales Vega",
            hash_contrasena=hashear_contrasena("AccesoStu99"),
            pasajes_disponibles=10,
            rol="ESTUDIANTE",
            estado="ACTIVO",
        )
        fernando = Usuario(
            matricula="202112345",
            correo="fernando.hernandez@alumno.buap.mx",
            nombres="Fernando ",
            apellidos="Hernández",
            nombre="Fernando  Hernández ",
            hash_contrasena=hashear_contrasena("StuBuap2026"),
            pasajes_disponibles=0,
            rol="ESTUDIANTE",
            estado="ACTIVO",
        )
        jesus = Usuario(
            matricula="202198765",
            correo="jesus.maldonado@alumno.buap.mx",
            nombres="Jesús",
            apellidos="Maldonado Águila",
            nombre="Jesús Maldonado Águila",
            hash_contrasena=hashear_contrasena("StuBuap2026"),
            pasajes_disponibles=3,
            rol="ESTUDIANTE",
            estado="ACTIVO",
        )
        administrador = Usuario(
            matricula="999000111",
            correo="admin.stu@correo.buap.mx",
            nombres="Personal",
            apellidos="Autorizado STU",
            nombre="Personal Autorizado STU",
            hash_contrasena=hashear_contrasena(configuracion.contrasena_admin_inicial),
            pasajes_disponibles=0,
            rol="ADMIN",
            estado="ACTIVO",
        )
        sesion.add_all([mateo, fernando, jesus, administrador])
        await sesion.flush()

        # Alias institucional de Mateo sincronizado con RepositorioUsuario.kt
        sesion.add(
            CorreoAlias(
                usuario_id=mateo.id,
                correo="mateo.morales@correo.buap.mx",
            )
        )

        # Registro inicial en el libro mayor de pasajes
        sesion.add_all(
            [
                MovimientoSaldo(
                    usuario_id=mateo.id,
                    tipo="AJUSTE_ADMIN",
                    variacion=10,
                    saldo_resultante=10,
                    referencia_id="INICIAL-MATEO",
                    clave_idempotencia="inicial:mateo",
                    descripcion="Saldo inicial de padrón STU",
                ),
                MovimientoSaldo(
                    usuario_id=jesus.id,
                    tipo="AJUSTE_ADMIN",
                    variacion=3,
                    saldo_resultante=3,
                    referencia_id="INICIAL-JESUS",
                    clave_idempotencia="inicial:jesus",
                    descripcion="Saldo inicial de padrón STU",
                ),
            ]
        )

    # 3. Rutas oficiales BUAP
    existe_ruta = (await sesion.execute(select(Ruta.id).limit(1))).scalar_one_or_none()
    if existe_ruta is None:
        for ruta_id, nombre, origen, destino in CATALOGO_RUTAS_OFICIAL:
            sesion.add(
                Ruta(id=ruta_id, nombre=nombre, origen=origen, destino=destino, activa=True)
            )
        await sesion.flush()

    # 4. Salidas programadas y ocupación inicial de 36 asientos
    existe_salida = (await sesion.execute(select(Salida.id).limit(1))).scalar_one_or_none()
    if existe_salida is None:
        salidas_definidas = [
            # Ruta CU-CU2
            ("cu-cu2-1430", "CU-CU2", "14:30", 120, "Andén 3", "DISPONIBLE", 17, "20201"),
            ("cu-cu2-1500", "CU-CU2", "15:00", 180, "Andén 3", "DISPONIBLE", 35, "20202"),
            ("cu-cu2-1400", "CU-CU2", "14:00", 60, "Andén 3", "LLENO", 36, "20203"),
            ("cu-cu2-proximo", "CU-CU2", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
            # Ruta CU2-CU
            ("cu2-cu-1445", "CU2-CU", "14:45", 135, "Andén 1", "DISPONIBLE", 12, "20204"),
            ("cu2-cu-proximo", "CU2-CU", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
            # Ruta CU-Amalucan
            ("cu-amalucan-1430", "CU-Amalucan", "14:30", 120, "Andén 3", "DISPONIBLE", 17, "20205"),
            ("cu-amalucan-1500", "CU-Amalucan", "15:00", 180, "Andén 3", "DISPONIBLE", 35, "20206"),
            ("cu-amalucan-1400", "CU-Amalucan", "14:00", 60, "Andén 3", "LLENO", 36, "20207"),
            ("cu-amalucan-proximo", "CU-Amalucan", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
            # Ruta CU-CAPU
            ("cu-capu-1515", "CU-CAPU", "15:15", 165, "Andén 2", "DISPONIBLE", 9, "20208"),
            ("cu-capu-proximo", "CU-CAPU", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
            # Ruta CU-Cuautlancingo
            ("cu-cuautlancingo-1530", "CU-Cuautlancingo", "15:30", 190, "Andén 4", "DISPONIBLE", 21, "20209"),
            ("cu-cuautlancingo-proximo", "CU-Cuautlancingo", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
            # Ruta CU-Maravillas
            ("cu-maravillas-1545", "CU-Maravillas", "15:45", 205, "Andén 5", "DISPONIBLE", 14, "20210"),
            ("cu-maravillas-proximo", "CU-Maravillas", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
            # Ruta CU-San Ramón
            ("cu-san-ramon-1600", "CU-San Ramón", "16:00", 220, "Andén 6", "DISPONIBLE", 24, "20211"),
            ("cu-san-ramon-proximo", "CU-San Ramón", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
            # Ruta CU-Héroes
            ("cu-heroes-1615", "CU-Héroes", "16:15", 235, "Andén 7", "DISPONIBLE", 6, "20212"),
            ("cu-heroes-proximo", "CU-Héroes", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
            # Ruta CU-Tlaxcalancingo
            ("cu-tlaxcalancingo-1630", "CU-Tlaxcalancingo", "16:30", 250, "Andén 8", "DISPONIBLE", 30, "20213"),
            ("cu-tlaxcalancingo-proximo", "CU-Tlaxcalancingo", "Hora por confirmar", None, "Andén por asignar", "PROXIMO", 0, ""),
        ]

        salidas_por_ocupar = []
        for s_id, r_id, hora_texto, minutos_futuro, anden, estado, ocupados, prefijo in salidas_definidas:
            fecha_hora = ahora + timedelta(minutes=minutos_futuro) if minutos_futuro is not None else None
            sesion.add(
                Salida(
                    id=s_id,
                    ruta_id=r_id,
                    hora_salida=hora_texto,
                    fecha_hora_salida=fecha_hora,
                    anden=anden,
                    capacidad=36,
                    estado_base=estado,
                )
            )
            salidas_por_ocupar.append((s_id, ocupados, prefijo))

        await sesion.flush()

        for s_id, ocupados, prefijo in salidas_por_ocupar:
            for num_asiento in range(1, ocupados + 1):
                sesion.add(
                    OcupacionAsiento(
                        salida_id=s_id,
                        numero_asiento=num_asiento,
                        matricula_titular=f"{prefijo}{1000 + num_asiento}",
                        boleto_id=None,
                    )
                )

    await sesion.commit()
