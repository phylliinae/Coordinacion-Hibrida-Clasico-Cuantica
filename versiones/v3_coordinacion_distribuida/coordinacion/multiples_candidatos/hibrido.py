"""Tickets transmitidos bit a bit mediante fotones, siguiendo la v2.

Mantiene el máximo único y la confirmación del clásico. Cada bit viaja en
|0> o |1> y se mide en destino. No emplea entrelazamiento ni estado W.
Un ticket incompleto o un empate requiere una nueva ronda completa.
"""

import sys

from .clasico import buscar_candidatos as buscar_candidatos
from .clasico import sortear as sortear

DISPONIBLE = True


def enviar_muestra(participante, ronda, muestra):
    from ..comun.protocolos import programar

    for destino in participante.pares:
        for indice in range(participante.configuracion.bits_ticket):
            instante = participante.owner.schedule_qubit(destino, participante.owner.timeline.now())
            programar(
                participante.owner.timeline,
                instante,
                sys.modules[__name__],
                "emitir_bit",
                (participante, destino, ronda, indice),
            )


def emitir_bit(participante, destino, ronda, indice):
    from sequence.components.photon import Photon

    ticket = participante.estado_ronda(ronda).informes[participante.owner.name]
    bit = (ticket >> indice) & 1
    foton = Photon(
        f"r{ronda}:{participante.owner.name}:{destino}:{indice}",
        participante.owner.timeline,
        wavelength=1550,
        location=participante.owner,
        quantum_state=(complex(1 - bit), complex(bit)),
    )
    # Solo el encuadre es público; el valor se obtiene midiendo el estado.
    foton.round_id, foton.indice_bit = ronda, indice
    participante.owner.send_qubit(destino, foton)
    participante.registrar("photon_send", par=destino, round_id=ronda, token=foton.name)


def recibir_foton(participante, emisor, foton):
    from sequence.components.photon import Photon
    from sequence.utils.encoding import polarization

    if emisor not in participante.pares:
        raise ValueError("El fotón debe proceder de otro participante")
    ronda, indice = foton.round_id, foton.indice_bit
    if not 0 <= indice < participante.configuracion.bits_ticket:
        raise ValueError("Posición de bit fuera del ticket")
    foton.location = participante.owner
    participante.registrar("photon_receive", par=emisor, round_id=ronda, token=foton.name)
    if participante.lider is not None:
        return
    estado = participante.estado_ronda(ronda)
    bits = estado.bits_recibidos.setdefault(emisor, {})
    if indice in bits:
        raise ValueError("Bit duplicado en la misma ronda")
    bit = Photon.measure(polarization["bases"][0], foton, participante.owner.get_generator())
    bits[indice] = bit
    participante.registrar("measurement", par=emisor, round_id=ronda, token=foton.name, valor=bit)
    if len(bits) == participante.configuracion.bits_ticket:
        estado.informes[emisor] = sum(valor << posicion for posicion, valor in bits.items())
        participante.registrar(
            "ticket_receive", par=emisor, round_id=ronda, valor=estado.informes[emisor]
        )
        participante.avanzar(ronda)


def ejecutar(seed=42, configuracion=None):
    from ..comun.simulacion import ejecutar as simular

    return simular("quantum_rank", seed, configuracion)
