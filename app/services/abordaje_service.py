"""Servicio de validación de QR al abordar el autobús STU (HU-11)."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import aplicar_bloqueo_fila, candado_escritura_critica
from app.events.event_bus import event_bus
from app.models.entities import Boleto, Ruta, Salida, Usuario, ValidacionAbordaje
from app.security.qr_engine import verificar_qr_token


async def validar_qr_abordaje(
    session: AsyncSession,
    qr_token: str,
    salida_id_esperada: str | None = None,
    operador: str = "Validador Terminal STU",
) -> tuple[int, dict]:
    """Valida firma, vigencia de versión y estado del boleto en un solo uso atómico (HU-11)."""
    ahora = datetime.now(timezone.utc)
    parseado = verificar_qr_token(qr_token)
    evento_payload = None

    if not parseado.valido_firma or parseado.boleto_id is None or parseado.qr_version is None:
        async with candado_escritura_critica(session):
            session.add(
                ValidacionAbordaje(
                    boleto_id=None,
                    salida_id=salida_id_esperada,
                    operador=operador,
                    qr_version_presentada=None,
                    resultado="RECHAZADO_FIRMA_INVALIDA",
                    permitido=False,
                    mensaje=parseado.motivo_error or "Código QR no válido",
                )
            )
            evento_payload = await event_bus.registrar_y_publicar(
                session,
                tipo="ABORDAJE_RECHAZADO",
                mensaje=f"QR inválido o adulterado rechazado en abordaje ({parseado.motivo_error})",
                datos={"resultado": "RECHAZADO_FIRMA_INVALIDA"},
            )
            await session.commit()
        if evento_payload:
            await event_bus.difundir(evento_payload)
        return 400, {
            "ok": False,
            "permitido": False,
            "codigo": "RECHAZADO_FIRMA_INVALIDA",
            "mensaje": parseado.motivo_error or "El código QR no es válido.",
        }

    async with candado_escritura_critica(session):
        boleto = (
            await session.execute(
                aplicar_bloqueo_fila(select(Boleto).where(Boleto.id == parseado.boleto_id), session)
            )
        ).scalar_one_or_none()

        if boleto is None:
            session.add(
                ValidacionAbordaje(
                    boleto_id=parseado.boleto_id,
                    salida_id=salida_id_esperada or parseado.salida_id,
                    operador=operador,
                    qr_version_presentada=parseado.qr_version,
                    resultado="RECHAZADO_NO_ENCONTRADO",
                    permitido=False,
                    mensaje="El QR no corresponde a un boleto registrado.",
                )
            )
            evento_payload = await event_bus.registrar_y_publicar(
                session,
                tipo="ABORDAJE_RECHAZADO",
                entidad_id=parseado.boleto_id,
                mensaje="Abordaje rechazado: boleto inexistente.",
                datos={"resultado": "RECHAZADO_NO_ENCONTRADO"},
            )
            await session.commit()
            await event_bus.difundir(evento_payload)
            return 404, {
                "ok": False,
                "permitido": False,
                "codigo": "RECHAZADO_NO_ENCONTRADO",
                "mensaje": "El código QR no corresponde a un boleto reconocido.",
            }

        usuario = await session.get(Usuario, boleto.usuario_id)
        salida = await session.get(Salida, boleto.salida_id)
        ruta = await session.get(Ruta, salida.ruta_id) if salida else None

        codigo_error = None
        mensaje_error = None

        if boleto.estado == "CANCELADO":
            codigo_error = "RECHAZADO_BOLETO_CANCELADO"
            mensaje_error = "Boleto cancelado: el QR fue revocado y el pasaje regresó al saldo."
        elif boleto.estado == "UTILIZADO":
            codigo_error = "RECHAZADO_BOLETO_UTILIZADO"
            mensaje_error = "Este boleto ya fue utilizado para abordar y no admite un segundo uso."
        elif boleto.estado == "EXPIRADO":
            codigo_error = "RECHAZADO_BOLETO_EXPIRADO"
            mensaje_error = "El boleto ha expirado."
        elif parseado.qr_version != boleto.qr_version or parseado.salida_id != boleto.salida_id:
            codigo_error = "RECHAZADO_QR_ANTERIOR_CAMBIADO"
            mensaje_error = (
                f"Este código QR (v{parseado.qr_version}) fue invalidado por cambio de horario; "
                f"el boleto vigente usa v{boleto.qr_version}."
            )
        elif salida_id_esperada and salida_id_esperada.strip() != boleto.salida_id:
            codigo_error = "RECHAZADO_SALIDA_INCORRECTA"
            mensaje_error = (
                f"El boleto corresponde a la salida {boleto.salida_id}, no a {salida_id_esperada.strip()}."
            )

        if codigo_error is not None:
            session.add(
                ValidacionAbordaje(
                    boleto_id=boleto.id,
                    salida_id=boleto.salida_id,
                    operador=operador,
                    qr_version_presentada=parseado.qr_version,
                    resultado=codigo_error,
                    permitido=False,
                    mensaje=mensaje_error or "Boleto rechazado",
                )
            )
            evento_payload = await event_bus.registrar_y_publicar(
                session,
                tipo="ABORDAJE_RECHAZADO",
                entidad_id=boleto.id,
                matricula=usuario.matricula if usuario else None,
                mensaje=f"Abordaje rechazado ({codigo_error}) para {usuario.matricula if usuario else boleto.id}",
                datos={"resultado": codigo_error, "qrVersionPresentada": parseado.qr_version},
            )
            await session.commit()
            await event_bus.difundir(evento_payload)
            return 409, {
                "ok": False,
                "permitido": False,
                "codigo": codigo_error,
                "mensaje": mensaje_error,
                "boletoId": boleto.id,
                "estadoActual": boleto.estado,
            }

        # Abordaje válido -> marcar UTILIZADO atómicamente
        boleto.estado = "UTILIZADO"
        boleto.utilizado_en = ahora
        boleto.actualizado_en = ahora

        session.add(
            ValidacionAbordaje(
                boleto_id=boleto.id,
                salida_id=boleto.salida_id,
                operador=operador,
                qr_version_presentada=parseado.qr_version,
                resultado="APROBADO",
                permitido=True,
                mensaje="Abordaje autorizado",
            )
        )
        evento_payload = await event_bus.registrar_y_publicar(
            session,
            tipo="ABORDAJE_APROBADO",
            entidad_id=boleto.id,
            matricula=usuario.matricula if usuario else None,
            mensaje=(
                f"Abordaje APROBADO: {usuario.nombre if usuario else boleto.usuario_id} "
                f"(asiento #{boleto.asiento_actual}, {salida.ruta_id if salida else ''})"
            ),
            datos={
                "boletoId": boleto.id,
                "salidaId": boleto.salida_id,
                "asiento": boleto.asiento_actual,
                "operador": operador,
            },
        )
        await session.commit()

        respuesta = {
            "ok": True,
            "permitido": True,
            "codigo": "APROBADO",
            "mensaje": "Boleto válido. Abordaje autorizado.",
            "detalle": {
                "boletoId": boleto.id,
                "matricula": usuario.matricula if usuario else None,
                "estudiante": usuario.nombre if usuario else None,
                "ruta": ruta.nombre if ruta else (salida.ruta_id if salida else None),
                "horaSalida": salida.hora_salida if salida else None,
                "anden": salida.anden if salida else None,
                "asiento": boleto.asiento_actual,
                "qrVersion": boleto.qr_version,
                "utilizadoEn": ahora.isoformat(),
            },
        }

    if evento_payload is not None:
        await event_bus.difundir(evento_payload)
    return 200, respuesta
