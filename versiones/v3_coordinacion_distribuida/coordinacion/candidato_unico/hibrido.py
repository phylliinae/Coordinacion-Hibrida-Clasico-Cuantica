"""Candidatura mediante medición local del estado W, sin sorteo de tickets."""

import numpy as np


def buscar_candidatos(informes):
    """El participante con resultado uno es candidato; el protocolo valida su unicidad."""
    return [nombre for nombre, bit in informes.items() if bit == 1]


def sortear(generador, configuracion):
    raise RuntimeError("El modelo W obtiene el resultado de su registro cuántico, no de un sorteo")


def preparar_w(circuito, cantidad_nodos):
    """Distribuye una excitación mediante puertas unitarias; no selecciona un ganador."""
    from ..comun.recursos import rotar_y

    circuito.x(0)
    for i in range(cantidad_nodos - 1):
        theta = 2 * np.arccos(1 / np.sqrt(cantidad_nodos - i))
        rotar_y(circuito, i + 1, theta / 2)
        circuito.cx(i, i + 1)
        rotar_y(circuito, i + 1, -theta / 2)
        circuito.cx(i, i + 1)
        circuito.cx(i + 1, i)


DISPONIBLE = True


def ejecutar(seed=42, configuracion=None):
    """Ejecuta este modelo utilizando la red y los servicios comunes."""
    from ..comun.simulacion import ejecutar as simular

    return simular("w", seed, configuracion)
