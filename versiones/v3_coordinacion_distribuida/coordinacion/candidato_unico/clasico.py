"""Candidatura única por turno: selección uniforme sin comparar tickets.

Cada nodo que recibe un turno disponible se postula con probabilidad
1/restantes. El último garantiza la selección. El turno continúa, incluso
ocupado, para que todos puedan informar su resultado y confirmar al elegido.
"""

from ..controles import buscar_candidatos as buscar_candidatos

DISPONIBLE = True


def iniciar_ronda(participante, ronda):
    if participante.owner.name == participante.miembros[0]:
        recibir_turno(participante, None, ronda, True)


def recibir_turno(participante, emisor, ronda, disponible):
    indice = participante.miembros.index(participante.owner.name)
    anterior = participante.miembros[indice - 1] if indice else None
    if emisor != anterior or type(disponible) is not bool:
        raise ValueError("Turno inválido: se esperaba al participante anterior")
    estado = participante.estado_ronda(ronda)
    if participante.owner.name in estado.informes:
        raise ValueError("El participante ya utilizó su turno en esta ronda")
    restantes = len(participante.miembros) - indice
    elegido = int(disponible and participante.owner.get_generator().random() < 1 / restantes)
    estado.informes[participante.owner.name] = elegido
    participante.registrar("local_sample", round_id=ronda, valor=elegido)
    if restantes > 1:
        participante.enviar(
            participante.miembros[indice + 1], "TOKEN", ronda, disponible and not elegido
        )
    participante.difundir("REPORT", ronda, elegido)
    participante.avanzar(ronda)


def ejecutar(seed=42, configuracion=None):
    from ..comun.simulacion import ejecutar as simular

    return simular("classical_single", seed, configuracion)
