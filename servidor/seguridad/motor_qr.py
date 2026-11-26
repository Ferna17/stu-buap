"""Motor criptográfico HMAC-SHA256 para emisión, rotación (HU-09) y validación (HU-11) de boletos QR."""

import base64
from functools import lru_cache
import hashlib
import hmac
import io
from dataclasses import dataclass

import qrcode

from servidor.configuracion import configuracion


@dataclass(frozen=True)
class DatosQrVerificados:
    """Componentes verificados de un código QR institucional STU."""

    firma_valida: bool
    boleto_id: str | None = None
    salida_id: str | None = None
    version_qr: int | None = None
    motivo_error: str | None = None


def generar_codigo_qr(boleto_id: str, salida_id: str, version_qr: int) -> str:
    """Emite un código QR compacto firmado con HMAC-SHA256 ligado al boleto, salida y versión."""
    mensaje = f"STU1|{boleto_id}|{salida_id}|{version_qr}".encode("utf-8")
    firma = hmac.new(configuracion.secreto_qr_hmac.encode("utf-8"), mensaje, hashlib.sha256).hexdigest()[:24]
    return f"STU1.{boleto_id}.{salida_id}.{version_qr}.{firma}"


def verificar_codigo_qr(codigo_qr: str) -> DatosQrVerificados:
    """Valida estructura y firma criptográfica en tiempo constante contra falsificaciones."""
    texto_limpio = (codigo_qr or "").strip()
    partes = texto_limpio.split(".")
    if len(partes) != 5 or partes[0] != "STU1":
        return DatosQrVerificados(firma_valida=False, motivo_error="Formato de código QR no reconocido")

    _, boleto_id, salida_id, version_texto, firma_recibida = partes
    if not boleto_id or not salida_id or not version_texto.isdigit():
        return DatosQrVerificados(firma_valida=False, motivo_error="Datos del código QR corruptos")

    version_qr = int(version_texto)
    firma_esperada = generar_codigo_qr(boleto_id, salida_id, version_qr).split(".")[4]
    if not hmac.compare_digest(firma_recibida, firma_esperada):
        return DatosQrVerificados(firma_valida=False, motivo_error="Firma criptográfica del QR inválida")

    return DatosQrVerificados(
        firma_valida=True,
        boleto_id=boleto_id,
        salida_id=salida_id,
        version_qr=version_qr,
    )


@lru_cache(maxsize=512)
def generar_imagen_qr_base64(codigo_qr: str) -> str:
    """Genera la imagen PNG del QR en Base64 para mostrarla en Android y en el Panel Web."""
    codigo = qrcode.QRCode(version=None, box_size=6, border=2)
    codigo.add_data(codigo_qr)
    codigo.make(fit=True)
    imagen = codigo.make_image(fill_color="#003B5C", back_color="white")
    memoria = io.BytesIO()
    imagen.save(memoria, format="PNG")
    texto_base64 = base64.b64encode(memoria.getvalue()).decode("ascii")
    return f"data:image/png;base64,{texto_base64}"
