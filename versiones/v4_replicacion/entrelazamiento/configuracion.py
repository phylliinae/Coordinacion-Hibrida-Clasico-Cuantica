"""Parámetros explícitos: tiempos virtuales en picosegundos."""

import math
from dataclasses import asdict, dataclass

from .almacenamiento import Escritura, crear_carga

__all__ = ["Configuracion", "Escritura", "crear_carga"]
MODELOS = ("lider_unico", "multilider", "leaderless")


@dataclass(frozen=True)
class Configuracion:
    nodos: int = 5
    quorum: int = 3
    lideres: int = 2
    distancia_m: float = 1000
    velocidad_m_ps: float = 0.0002
    tasa_clasica_bps: float = 80e6
    frecuencia_fotones_hz: float = 80e6
    atenuacion_db_m: float = 0
    probabilidad_generacion: float = 1
    preparacion_ps: int = 1_000_000
    medicion_ps: int = 100_000
    sorteo_ps: int = 100_000
    espera_intento_ps: int = 1_000_000_000
    maximo_intentos: int = 3
    bits_valor: int = 32

    def validar(self):
        for nombre, valor in asdict(self).items():
            if type(valor) not in (int, float) or not math.isfinite(valor):
                raise ValueError(f"{nombre}: se requiere número finito")
        for nombre in (
            "nodos",
            "quorum",
            "lideres",
            "preparacion_ps",
            "medicion_ps",
            "sorteo_ps",
            "espera_intento_ps",
            "maximo_intentos",
            "bits_valor",
        ):
            if type(getattr(self, nombre)) is not int:
                raise ValueError(f"{nombre}: se requiere entero")
        if not 3 <= self.nodos <= 6:
            raise ValueError("Se admiten 3..6 nodos por el costo del vector de estado")
        if not self.nodos // 2 < self.quorum < self.nodos:
            raise ValueError("El quórum debe ser mayoría estricta y menor que N")
        if not 2 <= self.lideres < self.nodos:
            raise ValueError("Multilíder requiere 2..N-1 roles activos")
        if not 0 <= self.probabilidad_generacion <= 1 or self.atenuacion_db_m < 0:
            raise ValueError("Probabilidad o atenuación fuera de rango")
        if any(
            getattr(self, n) <= 0
            for n in (
                "distancia_m",
                "velocidad_m_ps",
                "tasa_clasica_bps",
                "frecuencia_fotones_hz",
                "preparacion_ps",
                "medicion_ps",
                "sorteo_ps",
                "espera_intento_ps",
            )
        ):
            raise ValueError("Los tiempos, distancias y tasas deben ser positivos")
        if not 1 <= self.maximo_intentos <= 20 or self.bits_valor not in (8, 16, 32, 64):
            raise ValueError("Presupuesto o tamaño de valor no admitido")
        if self.propagacion_ps < 1:
            raise ValueError("Propagación menor que la resolución temporal")

    @property
    def propagacion_ps(self):
        return round(self.distancia_m / self.velocidad_m_ps)
