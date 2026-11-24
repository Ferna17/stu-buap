"""Servicio de autenticación, registro y consulta de saldo STU (HU-01, HU-01.1, HU-02)."""

import bcrypt
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import candado_escritura_critica
from app.events.event_bus import event_bus
from app.models.entities import CorreoAlias, MovimientoSaldo, Usuario
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, usuario_a_dto
from app.security.jwt_auth import crear_token_acceso
from app.seed import hashear_password
from app.validators.credenciales import validar_formato_credenciales, validar_formato_registro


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


async def iniciar_sesion(session: AsyncSession, req: LoginRequest) -> tuple[int, AuthResponse]:
    """Autentica al estudiante replicando reglas PF1-PF19 contra la BD real."""
    formato = validar_formato_credenciales(
        correo=req.correo,
        matricula=req.matricula,
        contrasena=req.contrasena,
        mensaje_campos_vacios="Completa tu correo, matrícula y contraseña para entrar",
    )
    if not formato.ok or formato.credenciales is None:
        return 400, AuthResponse(
            ok=False,
            campoError=formato.campo_error,
            mensaje=formato.mensaje,
        )

    cred = formato.credenciales
    correo_lower = cred.correo.lower()

    # Buscar coincidencia exacta o por correo/alias o matrícula
    alias_subq = select(CorreoAlias.usuario_id).where(func.lower(CorreoAlias.correo) == correo_lower)
    stmt = select(Usuario).where(
        or_(
            Usuario.matricula == cred.matricula,
            func.lower(Usuario.correo) == correo_lower,
            Usuario.id.in_(alias_subq),
        )
    )
    candidatos = (await session.execute(stmt)).scalars().all()

    if not candidatos:
        return 404, AuthResponse(
            ok=False,
            campoError="registro",
            mensaje="Sin registro previo",
            puedeRegistrarse=True,
        )

    # Priorizar coincidencia exacta de matrícula + correo
    usuario_encontrado: Usuario | None = None
    correos_por_usuario: dict[int, set[str]] = {}
    for cand in candidatos:
        aliases = (
            await session.execute(select(CorreoAlias.correo).where(CorreoAlias.usuario_id == cand.id))
        ).scalars().all()
        todos_correos = {cand.correo.lower(), *(a.lower() for a in aliases)}
        correos_por_usuario[cand.id] = todos_correos
        if cand.matricula == cred.matricula and correo_lower in todos_correos:
            usuario_encontrado = cand
            break

    if usuario_encontrado is None:
        usuario_encontrado = candidatos[0]

    correos_usuario = correos_por_usuario[usuario_encontrado.id]
    if correo_lower not in correos_usuario:
        return 401, AuthResponse(
            ok=False,
            campoError="email",
            mensaje="El correo no coincide",
        )

    if usuario_encontrado.matricula != cred.matricula:
        return 401, AuthResponse(
            ok=False,
            campoError="matricula",
            mensaje="La matrícula no coincide",
        )

    if not bcrypt.checkpw(
        cred.contrasena.encode("utf-8"),
        usuario_encontrado.password_hash.encode("utf-8"),
    ):
        return 401, AuthResponse(
            ok=False,
            campoError="password",
            mensaje="Contraseña incorrecta",
        )

    token = crear_token_acceso(usuario_encontrado)
    return 200, AuthResponse(
        ok=True,
        mensaje="¡Acceso concedido! Bienvenido al STU BUAP",
        token=token,
        usuario=usuario_a_dto(usuario_encontrado),
    )


async def registrar_estudiante(session: AsyncSession, req: RegisterRequest) -> tuple[int, AuthResponse]:
    """Registra un estudiante validando BICEP/CORRECT y unicidad en BD (HU-01.1)."""
    formato = validar_formato_registro(
        correo=req.correo,
        matricula=req.matricula,
        contrasena=req.contrasena,
        nombres=req.nombres,
        apellidos=req.apellidos,
    )
    if not formato.ok or formato.credenciales is None:
        return 400, AuthResponse(
            ok=False,
            campoError=formato.campo_error,
            mensaje=formato.mensaje,
        )

    cred = formato.credenciales
    correo_lower = cred.correo.lower()
    evento_payload = None

    async with candado_escritura_critica(session):
        existe_matricula = (
            await session.execute(select(Usuario.id).where(Usuario.matricula == cred.matricula))
        ).scalar_one_or_none()
        if existe_matricula is not None:
            return 409, AuthResponse(
                ok=False,
                campoError="matricula",
                mensaje="La matrícula ya cuenta con un registro previo",
            )

        existe_correo_principal = (
            await session.execute(select(Usuario.id).where(func.lower(Usuario.correo) == correo_lower))
        ).scalar_one_or_none()
        existe_correo_alias = (
            await session.execute(select(CorreoAlias.id).where(func.lower(CorreoAlias.correo) == correo_lower))
        ).scalar_one_or_none()
        if existe_correo_principal is not None or existe_correo_alias is not None:
            return 409, AuthResponse(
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
            password_hash=hashear_password(cred.contrasena),
            pasajes_disponibles=0,
            rol="ESTUDIANTE",
            estado="ACTIVO",
        )
        session.add(nuevo)
        try:
            await session.flush()
            evento_payload = await event_bus.registrar_y_publicar(
                session,
                tipo="USUARIO_REGISTRADO",
                entidad_id=str(nuevo.id),
                matricula=nuevo.matricula,
                mensaje=f"Nuevo estudiante registrado: {nuevo.nombre} ({nuevo.matricula})",
                datos={"correo": nuevo.correo},
            )
            await session.commit()
        except IntegrityError:
            await session.rollback()
            return 409, AuthResponse(
                ok=False,
                campoError="matricula",
                mensaje="La matrícula o correo ya cuenta con un registro previo",
            )

    if evento_payload is not None:
        await event_bus.difundir(evento_payload)

    token = crear_token_acceso(nuevo)
    return 201, AuthResponse(
        ok=True,
        mensaje="Registro exitoso",
        token=token,
        usuario=usuario_a_dto(nuevo),
    )


async def obtener_perfil_con_movimientos(session: AsyncSession, usuario: Usuario) -> dict:
    """Devuelve perfil, evaluación de saldo (HU-02) y últimos movimientos del ledger."""
    movs = (
        await session.execute(
            select(MovimientoSaldo)
            .where(MovimientoSaldo.usuario_id == usuario.id)
            .order_by(MovimientoSaldo.id.desc())
            .limit(20)
        )
    ).scalars().all()

    return {
        "ok": True,
        "usuario": usuario_a_dto(usuario).model_dump(),
        "saldo": evaluar_estado_saldo(usuario.pasajes_disponibles),
        "movimientos": [
            {
                "id": m.id,
                "tipo": m.tipo,
                "delta": m.delta,
                "saldoResultante": m.saldo_resultante,
                "referenciaId": m.referencia_id,
                "descripcion": m.descripcion,
                "creadoEn": m.creado_en.isoformat(),
            }
            for m in movs
        ],
    }
