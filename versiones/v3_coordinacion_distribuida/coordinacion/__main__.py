"""Permite usar `python -m coordinacion` si el paquete está instalado."""

from .consola import principal

raise SystemExit(principal())
