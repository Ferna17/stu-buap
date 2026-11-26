"""Limitador de tasa por ventana deslizante para frenar fuerza bruta y abuso de API (OWASP A04/A07)."""

from collections import defaultdict, deque
import time


class LimitadorPeticiones:
    """Controla la frecuencia máxima de peticiones por IP y categoría de ruta."""

    def __init__(self, max_claves: int = 5000) -> None:
        self._max_claves = max_claves
        self._registros: dict[str, deque[float]] = defaultdict(deque)
        self.activo: bool = True

    def reiniciar(self) -> None:
        """Limpia todos los contadores en memoria (útil entre pruebas)."""
        self._registros.clear()

    def _evitar_saturacion_memoria(self, corte: float) -> None:
        """Purga colas expiradas y limita el total de claves activas contra ataques de rotación de IP."""
        claves_vacias = []
        for k, q in self._registros.items():
            while q and q[0] <= corte:
                q.popleft()
            if not q:
                claves_vacias.append(k)
        for k in claves_vacias:
            del self._registros[k]
        while len(self._registros) >= self._max_claves:
            primera_clave = next(iter(self._registros))
            del self._registros[primera_clave]

    def verificar(self, clave: str, limite_por_minuto: int, ventana_segundos: int = 60) -> tuple[bool, int]:
        """Retorna (permitido, segundos_reintento) aplicando ventana deslizante."""
        if not self.activo or limite_por_minuto <= 0:
            return True, 0

        ahora = time.monotonic()
        corte = ahora - ventana_segundos
        if clave not in self._registros and len(self._registros) >= self._max_claves:
            self._evitar_saturacion_memoria(corte)

        cola = self._registros[clave]
        while cola and cola[0] <= corte:
            cola.popleft()

        if len(cola) >= limite_por_minuto:
            espera = max(1, int(ventana_segundos - (ahora - cola[0])) + 1)
            return False, espera

        cola.append(ahora)
        return True, 0


limitador_peticiones = LimitadorPeticiones()
