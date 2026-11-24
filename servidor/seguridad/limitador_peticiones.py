"""Limitador de tasa por ventana deslizante para frenar fuerza bruta y abuso de API (OWASP A04/A07)."""

from collections import defaultdict, deque
import time


class LimitadorPeticiones:
    """Controla la frecuencia máxima de peticiones por IP y categoría de ruta."""

    def __init__(self) -> None:
        self._registros: dict[str, deque[float]] = defaultdict(deque)
        self.activo: bool = True

    def reiniciar(self) -> None:
        """Limpia todos los contadores en memoria (útil entre pruebas)."""
        self._registros.clear()

    def verificar(self, clave: str, limite_por_minuto: int, ventana_segundos: int = 60) -> tuple[bool, int]:
        """Retorna (permitido, segundos_reintento) aplicando ventana deslizante."""
        if not self.activo or limite_por_minuto <= 0:
            return True, 0

        ahora = time.monotonic()
        cola = self._registros[clave]
        corte = ahora - ventana_segundos
        while cola and cola[0] <= corte:
            cola.popleft()

        if len(cola) >= limite_por_minuto:
            espera = max(1, int(ventana_segundos - (ahora - cola[0])) + 1)
            return False, espera

        cola.append(ahora)
        return True, 0


limitador_peticiones = LimitadorPeticiones()
