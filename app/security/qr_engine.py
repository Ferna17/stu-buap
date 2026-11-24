"""Motor criptográfico HMAC-SHA256 para emisión, rotación (HU-09) y validación (HU-11) de boletos QR."""

import base64
import hashlib
import hmac
import io
from dataclasses import dataclass

import qrcode

from app.config import settings


@dataclass(frozen=True)
class PayloadQrParseado:
    """Componentes verificados de un token QR STU."""

    valido_firma: bool
    boleto_id: str | None = None
    salida_id: str | None = None
    qr_version: int | None = None
    motivo_error: str | None = None


def generar_qr_token(boleto_id: str, salida_id: str, qr_version: int) -> str:
    """Emite un token compacto firmado con HMAC-SHA256 ligado a boleto, salida y versión."""
    mensaje = f"STU1|{boleto_id}|{salida_id}|{qr_version}".encode("utf-8")
    firma = hmac.new(settings.qr_hmac_secret.encode("utf-8"), mensaje, hashlib.sha256).hexdigest()[:24]
    return f"STU1.{boleto_id}.{salida_id}.{qr_version}.{firma}"


def verificar_qr_token(qr_token: str) -> PayloadQrParseado:
    """Valida estructura y firma criptográfica en tiempo constante."""
    token_limpio = (qr_token or "").strip()
    partes = token_limpio.split(".")
    if len(partes) != 5 or partes[0] != "STU1":
        return PayloadQrParseado(valido_firma=False, motivo_error="Formato de código QR no reconocido")

    _, boleto_id, salida_id, version_str, firma_recibida = partes
    if not boleto_id or not salida_id or not version_str.isdigit():
        return PayloadQrParseado(valido_firma=False, motivo_error="Datos del código QR corruptos")

    qr_version = int(version_str)
    esperado = generar_qr_token(boleto_id, salida_id, qr_version).split(".")[4]
    if not hmac.compare_digest(firma_recibida, esperado):
        return PayloadQrParseado(valido_firma=False, motivo_error="Firma criptográfica del QR inválida")

    return PayloadQrParseado(
        valido_firma=True,
        boleto_id=boleto_id,
        salida_id=salida_id,
        qr_version=qr_version,
    )


def generar_qr_base64_png(qr_token: str) -> str:
    """Genera imagen PNG en Base64 (Data URI) para mostrar el QR en Android y Dashboard."""
    qr = qrcode.QRCode(version=None, box_size=6, border=2)
    qr.add_data(qr_token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#003B5C", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"
