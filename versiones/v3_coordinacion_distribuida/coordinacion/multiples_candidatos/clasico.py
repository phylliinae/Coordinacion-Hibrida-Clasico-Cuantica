"""Competencia de tickets aleatorios; el máximo único determina al candidato."""


def sortear(generador, configuracion):
    return int(generador.integers(0, 2**configuracion.bits_ticket))


def buscar_candidatos(informes):
    """Conserva todos los máximos para que un empate provoque otra ronda."""
    if not informes:
        return []
    maximo = max(informes.values())
    return [nombre for nombre, ticket in informes.items() if ticket == maximo]


DISPONIBLE = True


def ejecutar(seed=42, configuracion=None):
    """Ejecuta este modelo utilizando la red y los servicios comunes."""
    from ..comun.simulacion import ejecutar as simular

    return simular("classical_rank", seed, configuracion)
