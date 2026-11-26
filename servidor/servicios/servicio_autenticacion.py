"""Servicio de autenticación, registro y consulta de saldo STU (HU-01, HU-01.1, HU-02)."""

import bcrypt
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import candado_escritura_critica
from servidor.datos_iniciales import hashear_contrasena
from servidor.esquemas import (
    RespuestaAutenticacion,
    SolicitudIngreso,
    SolicitudRegistro,
    usuario_a_respuesta,
)
from servidor.eventos.bus_eventos import bus_eventos
from servidor.modelos.entidades import CorreoAlias, MovimientoSaldo, Usuario
from servidor.seguridad.autenticacion_jwt import crear_token_acceso
from servidor.validadores.credenciales import validar_formato_credenciales, validar_formato_registro


def evaluar_estado_saldo(pasajes_disponibles: int) -> dict:
    """Evalúa el saldo de pasajes replicando exactamente EvaluadorSaldo.kt (HU-02)."""
    pasajes = max(0, pasajes_disponibles)
    etiqueta = "1 viaje disponible" if pasajes == 1 else f"{pasajes} viajes disponibles"
    puede_reservar = pasajes >= 1
    requiere_recarga = pasajes == 0
    mensaje = (
        "Sin pasajes disponibles. Realiza una recarga para viajar"
        if requiere_recarga
        else "Saldo disponible para consultar rutas y reservar viajes"
    )
    return {
        "pasajesDisponibles": pasajes,
        "etiquetaSaldo": etiqueta,
        "puedeReservarViaje": puede_reservar,
        "requiereRecarga": requiere_recarga,
        "mensajeEstado": mensaje,
    }


async def iniciar_sesion(
    sesion: AsyncSession, solicitud: SolicitudIngreso
) -> tuple[int, RespuestaAutenticacion]:
    """Autentica al estudiante replicando reglas PF1-PF19 contra la base de datos."""
    formato = validar_formato_credenciales(
        correo=solicitud.correo,
        matricula=solicitud.matricula,
        contrasena=solicitud.contrasena,
        mensaje_campos_vacios="Completa tu correo, matrícula y contraseña para entrar",
    )
    if not formato.ok or formato.credenciales is None:
        return 400, RespuestaAutenticacion(
            ok=False,
            campoError=formato.campo_error,
            mensaje=formato.mensaje,
        )

    cred = formato.credenciales
    correo_minusculas = cred.correo.lower()

    subconsulta_alias = select(CorreoAlias.usuario_id).where(
        func.lower(CorreoAlias.correo) == correo_minusculas
    )
    consulta = select(Usuario).where(
        or_(
            Usuario.matricula == cred.matricula,
            func.lower(Usuario.correo) == correo_minusculas,
            Usuario.id.in_(subconsulta_alias),
        )
    )
    candidatos = (await sesion.execute(consulta)).scalars().all()

    if not candidatos:
        return 404, RespuestaAutenticacion(
            ok=False,
            campoError="registro",
            mensaje="Sin registro previo",
            puedeRegistrarse=True,
        )

    usuario_encontrado: Usuario | None = None
    correos_por_usuario: dict[int, set[str]] = {}
    for candidato in candidatos:
        alternos = (
            await sesion.execute(
                select(CorreoAlias.correo).where(CorreoAlias.usuario_id == candidato.id)
            )
        ).scalars().all()
        todos_correos = {candidato.correo.lower(), *(a.lower() for a in alternos)}
        correos_por_usuario[candidato.id] = todos_correos
        if candidato.matricula == cred.matricula and correo_minusculas in todos_correos:
            usuario_encontrado = candidato
            break

    if usuario_encontrado is None:
        usuario_encontrado = candidatos[0]

    correos_usuario = correos_por_usuario[usuario_encontrado.id]
    if correo_minusculas not in correos_usuario:
        return 401, RespuestaAutenticacion(
            ok=False,
            campoError="email",
            mensaje="El correo no coincide",
        )

    if usuario_encontrado.matricula != cred.matricula:
        return 401, RespuestaAutenticacion(
            ok=False,
            campoError="matricula",
            mensaje="La matrícula no coincide",
        )

    if not bcrypt.checkpw(
        cred.contrasena.encode("utf-8"),
        usuario_encontrado.hash_contrasena.encode("utf-8"),
    ):
        return 401, RespuestaAutenticacion(
            ok=False,
            campoError="password",
            mensaje="Contraseña incorrecta",
        )

    if usuario_encontrado.estado != "ACTIVO":
        return 403, RespuestaAutenticacion(
            ok=False,
            campoError="estado",
            mensaje="Tu cuenta se encuentra suspendida. Contacta al personal autorizado STU.",
        )

    token = crear_token_acceso(usuario_encontrado)
    return 200, RespuestaAutenticacion(
        ok=True,
        mensaje="¡Acceso concedido! Bienvenido al STU BUAP",
        token=token,
        usuario=usuario_a_respuesta(usuario_encontrado),
    )


async def registrar_estudiante(
    sesion: AsyncSession, solicitud: SolicitudRegistro
) -> tuple[int, RespuestaAutenticacion]:
    """Registra un nuevo estudiante validando BICEP/CORRECT y unicidad en BD (HU-01.1)."""
    formato = validar_formato_registro(
        correo=solicitud.correo,
        matricula=solicitud.matricula,
        contrasena=solicitud.contrasena,
        nombres=solicitud.nombres,
        apellidos=solicitud.apellidos,
    )
    if not formato.ok or formato.credenciales is None:
        return 400, RespuestaAutenticacion(
            ok=False,
            campoError=formato.campo_error,
            mensaje=formato.mensaje,
        )

    cred = formato.credenciales
    correo_minusculas = cred.correo.lower()
    paquete_evento = None

    async with candado_escritura_critica(sesion):
        existe_matricula = (
            await sesion.execute(select(Usuario.id).where(Usuario.matricula == cred.matricula))
        ).scalar_one_or_none()
        if existe_matricula is not None:
            return 409, RespuestaAutenticacion(
                ok=False,
                campoError="matricula",
                mensaje="La matrícula ya cuenta con un registro previo",
            )

        existe_correo_principal = (
            await sesion.execute(
                select(Usuario.id).where(func.lower(Usuario.correo) == correo_minusculas)
            )
        ).scalar_one_or_none()
        existe_correo_alias = (
            await sesion.execute(
                select(CorreoAlias.id).where(func.lower(CorreoAlias.correo) == correo_minusculas)
            )
        ).scalar_one_or_none()
        if existe_correo_principal is not None or existe_correo_alias is not None:
            return 409, RespuestaAutenticacion(
                ok=False,
                campoError="email",
                mensaje="El correo institucional ya está registrado",
            )

        nuevo = Usuario(
            matricula=cred.matricula,
            correo=cred.correo,
            nombres=formato.nombres or "Alumno",
            apellidos=formato.apellidos or f"BUAP {cred.matricula}",
            nombre=formato.nombre_completo or f"Alumno BUAP ({cred.matricula})",
            hash_contrasena=hashear_contrasena(cred.contrasena),
            pasajes_disponibles=0,
            rol="ESTUDIANTE",
            estado="ACTIVO",
        )
        sesion.add(nuevo)
        try:
            await sesion.flush()
            paquete_evento = await bus_eventos.registrar_evento(
                sesion,
                tipo="USUARIO_REGISTRADO",
                entidad_id=str(nuevo.id),
                matricula=nuevo.matricula,
                mensaje=f"Nuevo estudiante registrado: {nuevo.nombre} ({nuevo.matricula})",
                datos={"correo": nuevo.correo},
            )
            await sesion.commit()
        except IntegrityError:
            await sesion.rollback()
            return 409, RespuestaAutenticacion(
                ok=False,
                campoError="matricula",
                mensaje="La matrícula o correo ya cuenta con un registro previo",
            )

    if paquete_evento is not None:
        await bus_eventos.difundir(paquete_evento)

    token = crear_token_acceso(nuevo)
    return 201, RespuestaAutenticacion(
        ok=True,
        mensaje="Registro exitoso",
        token=token,
        usuario=usuario_a_respuesta(nuevo),
    )


async def obtener_perfil_con_movimientos(sesion: AsyncSession, usuario: Usuario) -> dict:
    """Devuelve el perfil del estudiante, su saldo evaluado (HU-02) y últimos movimientos."""
    movimientos = (
        await sesion.execute(
            select(MovimientoSaldo)
            .where(MovimientoSaldo.usuario_id == usuario.id)
            .order_by(MovimientoSaldo.id.desc())
            .limit(20)
        )
    ).scalars().all()

    return {
        "ok": True,
        "usuario": usuario_a_respuesta(usuario).model_dump(),
        "saldo": evaluar_estado_saldo(usuario.pasajes_disponibles),
        "movimientos": [
            {
                "id": mov.id,
                "tipo": mov.tipo,
                "variacion": mov.variacion,
                "saldoResultante": mov.saldo_resultante,
                "referenciaId": mov.referencia_id,
                "descripcion": mov.descripcion,
                "creadoEn": mov.creado_en.isoformat(),
            }
            for mov in movimientos
        ],
    }
