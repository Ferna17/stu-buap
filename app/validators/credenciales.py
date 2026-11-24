"""Validación institucional BICEP/CORRECT sincronizada con ValidadorCredenciales.kt."""

import re
import unicodedata
from dataclasses import dataclass

DOMINIOS_BUAP = ("alumno.buap.mx", "alm.buap.mx", "correo.buap.mx")
LONGITUD_MIN_PASSWORD = 8
LONGITUD_MAX_PASSWORD = 20
MENSAJE_PASSWORD_INVALIDA = "La contraseña debe tener entre 8 y 20 caracteres sin espacios"

_REGEX_USUARIO_EMAIL = re.compile(r"^[a-zA-Z0-9]+([._-][a-zA-Z0-9]+)*$")
_REGEX_SOLO_DIGITOS = re.compile(r"^\d+$")
_REGEX_SOLO_CEROS = re.compile(r"^0+$")
_REGEX_CONTROL = re.compile(r"[\r\n\x00]")
_REGEX_ESPACIOS_MULTIPLES = re.compile(r"\s+")


@dataclass(frozen=True)
class CredencialesNormalizadas:
    """Credenciales institucionales normalizadas tras validar formato."""

    correo: str
    matricula: str
    contrasena: str


@dataclass(frozen=True)
class ResultadoValidacion:
    """Resultado estructurado compatible con la app Android STU."""

    ok: bool
    campo_error: str | None = None
    mensaje: str = ""
    credenciales: CredencialesNormalizadas | None = None
    nombre_completo: str | None = None
    nombres: str | None = None
    apellidos: str | None = None


def contiene_control(valor: str) -> bool:
    """Detecta caracteres de control CRLF o null bytes."""
    return bool(_REGEX_CONTROL.search(valor))


def _es_nombre_propio_valido(texto: str) -> bool:
    """Valida letras Unicode separadas por espacios simples, guiones o apóstrofos."""
    if not texto:
        return False
    prev_separador = True
    for ch in texto:
        if unicodedata.category(ch).startswith("L"):
            prev_separador = False
        elif ch in (" ", "-", "'"):
            if prev_separador:
                return False
            prev_separador = True
        else:
            return False
    return not prev_separador


def validar_campo_nombre(
    valor: str,
    campo_error: str,
    mensaje_vacio: str,
    mensaje_longitud: str,
    mensaje_caracteres: str,
) -> tuple[bool, str, str | None]:
    """Valida y normaliza nombres o apellidos (2-50 caracteres alfabéticos)."""
    if contiene_control(valor):
        return False, "Entrada con caracteres de control no permitidos", None

    limpio = _REGEX_ESPACIOS_MULTIPLES.sub(" ", valor.strip())
    if not limpio:
        return False, mensaje_vacio, None
    if not (2 <= len(limpio) <= 50):
        return False, mensaje_longitud, None
    if not _es_nombre_propio_valido(limpio):
        return False, mensaje_caracteres, None
    return True, "", limpio


def validar_formato_credenciales(
    correo: str,
    matricula: str,
    contrasena: str,
    mensaje_campos_vacios: str,
) -> ResultadoValidacion:
    """Valida correo BUAP, matrícula (9 dígitos) y contraseña (8-20 chars sin espacios)."""
    if contiene_control(correo) or contiene_control(matricula) or contiene_control(contrasena):
        if contiene_control(matricula):
            campo = "matricula"
        elif contiene_control(correo):
            campo = "email"
        else:
            campo = "password"
        return ResultadoValidacion(
            ok=False,
            campo_error=campo,
            mensaje="Entrada con caracteres de control no permitidos",
        )

    email_limpio = correo.strip()
    matricula_limpia = matricula.strip()

    if not email_limpio or not matricula_limpia or not contrasena.strip():
        return ResultadoValidacion(ok=False, campo_error="todos", mensaje=mensaje_campos_vacios)

    if "@" not in email_limpio:
        return ResultadoValidacion(ok=False, campo_error="email", mensaje="Formato inválido de correo electrónico")

    partes = email_limpio.split("@")
    if len(partes) != 2:
        return ResultadoValidacion(ok=False, campo_error="email", mensaje="Formato de correo no permitido")

    usuario, dominio = partes
    if not usuario:
        return ResultadoValidacion(ok=False, campo_error="email", mensaje="Ingresa un usuario válido antes del @")
    if len(usuario) > 30:
        return ResultadoValidacion(
            ok=False,
            campo_error="email",
            mensaje="El correo excede el máximo de 30 caracteres antes del @",
        )
    if not _REGEX_USUARIO_EMAIL.match(usuario):
        return ResultadoValidacion(ok=False, campo_error="email", mensaje="El correo contiene caracteres no permitidos")
    if dominio.lower() not in DOMINIOS_BUAP:
        return ResultadoValidacion(ok=False, campo_error="email", mensaje="Usa un dominio institucional BUAP válido")

    if not _REGEX_SOLO_DIGITOS.match(matricula_limpia):
        return ResultadoValidacion(ok=False, campo_error="matricula", mensaje="La matrícula solo admite dígitos numéricos")
    if len(matricula_limpia) != 9:
        return ResultadoValidacion(ok=False, campo_error="matricula", mensaje="La matrícula debe tener exactamente 9 dígitos")
    if _REGEX_SOLO_CEROS.match(matricula_limpia):
        return ResultadoValidacion(
            ok=False,
            campo_error="matricula",
            mensaje="La matrícula no puede consistir únicamente en ceros",
        )

    if (
        " " in contrasena
        or any(ch.isspace() for ch in contrasena)
        or len(contrasena) < LONGITUD_MIN_PASSWORD
        or len(contrasena) > LONGITUD_MAX_PASSWORD
    ):
        return ResultadoValidacion(ok=False, campo_error="password", mensaje=MENSAJE_PASSWORD_INVALIDA)

    return ResultadoValidacion(
        ok=True,
        credenciales=CredencialesNormalizadas(
            correo=email_limpio,
            matricula=matricula_limpia,
            contrasena=contrasena,
        ),
    )


def validar_formato_registro(
    correo: str,
    matricula: str,
    contrasena: str,
    nombres: str | None = None,
    apellidos: str | None = None,
) -> ResultadoValidacion:
    """Valida formato completo para registro de nuevo estudiante (PR1 a PR16)."""
    requiere_nombre_completo = nombres is not None or apellidos is not None
    nombres_entrada = nombres or ""
    apellidos_entrada = apellidos or ""

    sin_control = (
        not contiene_control(nombres_entrada)
        and not contiene_control(apellidos_entrada)
        and not contiene_control(correo)
        and not contiene_control(matricula)
        and not contiene_control(contrasena)
    )

    if (
        requiere_nombre_completo
        and sin_control
        and not nombres_entrada.strip()
        and not apellidos_entrada.strip()
        and not correo.strip()
        and not matricula.strip()
        and not contrasena.strip()
    ):
        return ResultadoValidacion(
            ok=False,
            campo_error="todos",
            mensaje="Completa tu nombre, apellidos, correo, matrícula y contraseña para registrarte",
        )

    nombres_norm = None
    apellidos_norm = None
    nombre_completo = None

    if requiere_nombre_completo:
        ok_n, msg_n, nombres_norm = validar_campo_nombre(
            valor=nombres_entrada,
            campo_error="nombres",
            mensaje_vacio="Ingresa tu(s) nombre(s)",
            mensaje_longitud="El nombre debe tener entre 2 y 50 caracteres",
            mensaje_caracteres="El nombre solo admite letras y espacios",
        )
        if not ok_n:
            return ResultadoValidacion(ok=False, campo_error="nombres", mensaje=msg_n)

        ok_a, msg_a, apellidos_norm = validar_campo_nombre(
            valor=apellidos_entrada,
            campo_error="apellidos",
            mensaje_vacio="Ingresa tus apellidos",
            mensaje_longitud="Los apellidos deben tener entre 2 y 50 caracteres",
            mensaje_caracteres="Los apellidos solo admiten letras y espacios",
        )
        if not ok_a:
            return ResultadoValidacion(ok=False, campo_error="apellidos", mensaje=msg_a)

        nombre_completo = f"{nombres_norm} {apellidos_norm}"

    msg_vacio = (
        "Completa tu nombre, apellidos, correo, matrícula y contraseña para registrarte"
        if requiere_nombre_completo
        else "Completa tu correo, matrícula y contraseña para registrarte"
    )
    formato = validar_formato_credenciales(correo, matricula, contrasena, msg_vacio)
    if not formato.ok or formato.credenciales is None:
        return formato

    return ResultadoValidacion(
        ok=True,
        credenciales=formato.credenciales,
        nombre_completo=nombre_completo or f"Alumno BUAP ({formato.credenciales.matricula})",
        nombres=nombres_norm or "Alumno",
        apellidos=apellidos_norm or f"BUAP {formato.credenciales.matricula}",
    )
