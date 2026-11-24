"""Paquete principal del Servidor STU BUAP."""

import os

# Compatibilidad con Windows Application Control cuando extensiones Cython opcionales no están firmadas
os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")
