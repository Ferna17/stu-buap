"""Servicio de validación de códigos QR al abordar el autobús STU (HU-11)."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from servidor.base_datos import aplicar_bloqueo_fila, candado_escritura_critica
from servidor.eventos.bus_eventos import bus_eventos
from servidor.modelos.entidades import Boleto, Ruta, Salida, Usuario, ValidacionAbordaje
from servidor.seguridad.motor_qr import verificar_codigo_qr


async def validar_qr_abordaje(
    sesion: AsyncSession,
    codigo_qr: str,
    salida_id_esperada: str | None = None,
    operador: str = "Validador Terminal STU",
) -> tuple[int, dict]:
    """Valida firma, vigencia de versión y estado del boleto en un solo uso atómico (HU-11)."""
    ahora = datetime.now(timezone.utc)
    verificado = verificar_codigo_qr(codigo_qr)
    paquete_evento = None

    if not verificado.firma_valida or verificado.boleto_id is None or verificado.version_qr is None:
        async with candado_escritura_critica(sesion):
            sesion.add(
                ValidacionAbordaje(
                    boleto_id=None,
                    salida_id=salida_id_esperada,
                    operador=operador,
                    version_qr_presentada=None,
                    resultado="RECHAZADO_FIRMA_INVALIDA",
                    permitido=False,
                    mensaje=verificado.motivo_error or "Código QR no válido",
                )
            )
            paquete_evento = await bus_eventos.registrar_evento(
                sesion,
                tipo="ABORDAJE_RECHAZADO",
                mensaje=f"QR inválido o adulterado rechazado en abordaje ({verificado.motivo_error})",
                datos={"resultado": "RECHAZADO_FIRMA_INVALIDA"},
            )
            await sesion.commit()
        if paquete_evento:
            await bus_eventos.difundir(paquete_evento)
        return 400, {
            "ok": False,
            "permitido": False,
            "codigo": "RECHAZADO_FIRMA_INVALIDA",
            "mensaje": verificado.motivo_error or "El código QR no es válido.",
        }

    async with candado_escritura_critica(sesion):
        boleto = (
            await sesion.execute(
                aplicar_bloqueo_fila(select(Boleto).where(Boleto.id == verificado.boleto_id), sesion)
            )
        ).scalar_one_or_none()

        if boleto is None:
            sesion.add(
                ValidacionAbordaje(
                    boleto_id=verificado.boleto_id,
                    salida_id=salida_id_esperada or verificado.salida_id,
                    operador=operador,
                    version_qr_presentada=verificado.version_qr,
                    resultado="RECHAZADO_NO_ENCONTRADO",
                    permitido=False,
                    mensaje="El QR no corresponde a un boleto registrado.",
                )
            )
            paquete_evento = await bus_eventos.registrar_evento(
                sesion,
                tipo="ABORDAJE_RECHAZADO",
                entidad_id=verificado.boleto_id,
                mensaje="Abordaje rechazado: boleto inexistente.",
                datos={"resultado": "RECHAZADO_NO_ENCONTRADO"},
            )
            await sesion.commit()
            await bus_eventos.difundir(paquete_evento)
            return 404, {
                "ok": False,
                "permitido": False,
                "codigo": "RECHAZADO_NO_ENCONTRADO",
                "mensaje": "El código QR no corresponde a un boleto reconocido.",
            }

        usuario = await sesion.get(Usuario, boleto.usuario_id)
        salida = await sesion.get(Salida, boleto.salida_id)
        ruta = await sesion.get(Ruta, salida.ruta_id) if salida else None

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
        elif verificado.version_qr != boleto.version_qr or verificado.salida_id != boleto.salida_id:
            codigo_error = "RECHAZADO_QR_ANTERIOR_CAMBIADO"
            mensaje_error = (
                f"Este código QR (v{verificado.version_qr}) fue invalidado por cambio de horario; "
                f"el boleto vigente usa v{boleto.version_qr}."
            )
        elif salida_id_esperada and salida_id_esperada.strip() != boleto.salida_id:
            codigo_error = "RECHAZADO_SALIDA_INCORRECTA"
            mensaje_error = (
                f"El boleto corresponde a la salida {boleto.salida_id}, no a {salida_id_esperada.strip()}."
            )

        if codigo_error is not None:
            sesion.add(
                ValidacionAbordaje(
                    boleto_id=boleto.id,
                    salida_id=boleto.salida_id,
                    operador=operador,
                    version_qr_presentada=verificado.version_qr,
                    resultado=codigo_error,
                    permitido=False,
                    mensaje=mensaje_error or "Boleto rechazado",
                )
            )
            paquete_evento = await bus_eventos.registrar_evento(
                sesion,
                tipo="ABORDAJE_RECHAZADO",
                entidad_id=boleto.id,
                matricula=usuario.matricula if usuario else None,
                mensaje=f"Abordaje rechazado ({codigo_error}) para {usuario.matricula if usuario else boleto.id}",
                datos={"resultado": codigo_error, "versionQrPresentada": verificado.version_qr},
            )
            await sesion.commit()
            await bus_eventos.difundir(paquete_evento)
            return 409, {
                "ok": False,
                "permitido": False,
                "codigo": codigo_error,
                "mensaje": mensaje_error,
                "boletoId": boleto.id,
                "estadoActual": boleto.estado,
            }

        # Abordaje válido -> marcar UTILIZADO de forma atómica
        boleto.estado = "UTILIZADO"
        boleto.utilizado_en = ahora
        boleto.actualizado_en = ahora

        sesion.add(
            ValidacionAbordaje(
                boleto_id=boleto.id,
                salida_id=boleto.salida_id,
                operador=operador,
                version_qr_presentada=verificado.version_qr,
                resultado="APROBADO",
                permitido=True,
                mensaje="Abordaje autorizado",
            )
        )
        paquete_evento = await bus_eventos.registrar_evento(
            sesion,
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
        await sesion.commit()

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
                "versionQr": boleto.version_qr,
                "utilizadoEn": ahora.isoformat(),
            },
        }

    if paquete_evento is not None:
        await bus_eventos.difundir(paquete_evento)
    return 200, respuesta
