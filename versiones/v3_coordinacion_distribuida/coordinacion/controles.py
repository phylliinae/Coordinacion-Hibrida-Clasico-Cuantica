"""Controles experimentales: monedas, producto, W desfasado y GHZ.

No son nuevas modalidades de coordinación. Permiten comprobar qué ocurre al
cambiar el recurso manteniendo la regla de aceptar exactamente un resultado uno.
"""


def sortear(generador, configuracion):
    return int(generador.random() < 1 / configuracion.cantidad_nodos)


def buscar_candidatos(informes):
    return [nombre for nombre, bit in informes.items() if bit == 1]
