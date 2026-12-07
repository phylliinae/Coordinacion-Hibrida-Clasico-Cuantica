"""Parámetros del experimento; todos los tiempos se expresan en picosegundos (ps)."""

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from importlib import import_module

MODOS_RECURSO_COMPARTIDO = ("w", "product", "dephased_w", "ghz")
MODOS_CUANTICOS = MODOS_RECURSO_COMPARTIDO + ("quantum_rank",)
MODOS_CONTROLES = ("classical_rank", "classical_coin") + MODOS_RECURSO_COMPARTIDO
MODOS = MODOS_CONTROLES + ("classical_single", "quantum_rank")
VELOCIDAD_REFERENCIA_FIBRA = 0.0002
VERSION_SEQUENCE = "1.3.1"

# Se conserva el esquema de los CSV para comparar las ejecuciones históricas.
COLUMNAS_CONFIGURACION = {
    "cantidad_nodos": "nodes",
    "distancia_m": "distance_m",
    "velocidad_fibra_m_ps": "light_speed_m_ps",
    "retardo_clasico_ps": "classical_delay_ps",
    "preparacion_ps": "preparation_ps",
    "probabilidad_generacion": "generation_success_probability",
    "atenuacion_db_m": "attenuation_db_m",
    "frecuencia_hz": "frequency_hz",
    "maximo_rondas": "max_rounds",
    "intervalo_rondas_ps": "round_interval_ps",
    "inicio_ps": "start_ps",
    "bits_ticket": "rank_bits",
}


@dataclass(frozen=True)
class Configuracion:
    """Datos de una ejecución. No cambian una vez iniciada la simulación."""

    cantidad_nodos: int = 3
    distancia_m: float = 1000
    velocidad_fibra_m_ps: float = VELOCIDAD_REFERENCIA_FIBRA
    retardo_clasico_ps: int = 5_000_000
    preparacion_ps: int = 1_000_000
    probabilidad_generacion: float = 1.0
    atenuacion_db_m: float = 0.0
    frecuencia_hz: float = 80_000_000
    maximo_rondas: int = 5
    intervalo_rondas_ps: int = 100_000_000
    inicio_ps: int = 0
    bits_ticket: int = 32

    def validar(self) -> None:
        """Rechaza valores inválidos y rondas que podrían solaparse."""
        for nombre, valor in asdict(self).items():
            if type(valor) not in (int, float) or not math.isfinite(valor):
                raise ValueError(f"{nombre}: debe ser un número finito")
        enteros = (
            "cantidad_nodos",
            "retardo_clasico_ps",
            "preparacion_ps",
            "maximo_rondas",
            "intervalo_rondas_ps",
            "inicio_ps",
            "bits_ticket",
        )
        for nombre in enteros:
            if type(getattr(self, nombre)) is not int:
                raise ValueError(f"{nombre}: debe ser un entero")
        if not 2 <= self.cantidad_nodos <= 6:
            raise ValueError("Se admiten de 2 a 6 nodos por el costo del estado cuántico completo")
        if (
            self.distancia_m <= 0
            or self.velocidad_fibra_m_ps <= 0
            or self.retardo_clasico_ps <= 0
            or self.preparacion_ps < 0
            or not 0 <= self.probabilidad_generacion <= 1
            or self.atenuacion_db_m < 0
            or not 0 < self.frecuencia_hz <= 1e12
            or not 1 <= self.maximo_rondas <= 100
            or self.inicio_ps < 0
            or not 1 <= self.bits_ticket <= 52
        ):
            raise ValueError("Hay parámetros físicos, probabilidades o límites fuera de rango")
        # El aviso DONE debe llegar antes de iniciar otra ronda.
        duracion = self.preparacion_ps + self.retardo_cuantico_ps + 4 * self.retardo_clasico_ps
        if self.intervalo_rondas_ps <= duracion + math.ceil(1e12 / self.frecuencia_hz):
            raise ValueError("El intervalo entre rondas no alcanza para completar todos los envíos")
        if self.retardo_clasico_ps < round(self.distancia_m / VELOCIDAD_REFERENCIA_FIBRA):
            raise ValueError("El retardo clásico no puede ser menor que el tiempo de propagación")

    def validar_modo(self, modo: str) -> None:
        """Incluye el turno completo o la serialización de todos los bits."""
        self.validar()
        if modo not in MODOS:
            raise ValueError(f"Modo desconocido: {modo}. Opciones: {MODOS}")
        if modo == "classical_single":
            duracion = (self.cantidad_nodos + 1) * self.retardo_clasico_ps
        elif modo == "quantum_rank":
            # Una ventana adicional cubre el redondeo del instante inicial.
            duracion = (
                self.bits_ticket * math.ceil(1e12 / self.frecuencia_hz)
                + self.retardo_cuantico_ps
                + 2 * self.retardo_clasico_ps
            )
        else:
            return
        if self.intervalo_rondas_ps <= duracion:
            raise ValueError("El intervalo entre rondas no alcanza para este modelo")

    @property
    def retardo_cuantico_ps(self) -> int:
        return round(self.distancia_m / self.velocidad_fibra_m_ps)

    @property
    def fin_ps(self) -> int:
        return self.inicio_ps + self.maximo_rondas * self.intervalo_rondas_ps + 1

    def como_datos(self) -> dict:
        """Exporta columnas compatibles con los resultados científicos guardados."""
        return {COLUMNAS_CONFIGURACION[nombre]: valor for nombre, valor in asdict(self).items()}


def cargar_modalidad(modo: str):
    """Selecciona la implementación de candidatura, sin crear clases adicionales."""
    if modo not in MODOS:
        raise ValueError(f"Modo desconocido: {modo}")
    modulos = {
        "w": "..candidato_unico.hibrido",
        "classical_rank": "..multiples_candidatos.clasico",
        "classical_single": "..candidato_unico.clasico",
        "quantum_rank": "..multiples_candidatos.hibrido",
    }
    return import_module(modulos.get(modo, "..controles"), __package__)


def buscar_candidatos(informes: Mapping[str, int], modo: str) -> list[str]:
    """Acceso común para pruebas y herramientas; la regla vive en su modalidad."""
    return cargar_modalidad(modo).buscar_candidatos(informes)


def cargar_modelo(caso: str, tecnologia: str):
    """Localiza una de las cuatro entradas, todas implementadas."""
    if caso not in ("candidato_unico", "multiples_candidatos"):
        raise ValueError(f"Caso desconocido: {caso}")
    if tecnologia not in ("clasico", "hibrido"):
        raise ValueError(f"Tecnología desconocida: {tecnologia}")
    return import_module(f"..{caso}.{tecnologia}", __package__)


def confirmaciones_coinciden(
    candidato: str | None, confirmaciones: Mapping[str, str], cantidad_nodos: int
) -> bool:
    """La aceptación requiere todas las confirmaciones y un valor común."""
    return (
        candidato is not None
        and len(confirmaciones) == cantidad_nodos
        and all(valor == candidato for valor in confirmaciones.values())
    )
