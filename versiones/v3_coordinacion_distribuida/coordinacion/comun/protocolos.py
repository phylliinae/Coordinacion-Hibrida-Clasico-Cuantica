"""Participantes, fuente y mensajes del protocolo de elección."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field

from sequence.components.photon import Photon
from sequence.kernel.event import Event
from sequence.kernel.process import Process
from sequence.message import Message
from sequence.protocol import Protocol
from sequence.topology.node import Node

from .configuracion import MODOS_RECURSO_COMPARTIDO, confirmaciones_coinciden
from .recursos import RegistroLocal, preparar_recurso


def programar(timeline, time, owner, method, args=()):
    timeline.schedule(Event(time, Process(owner, method, list(args))))


class MensajeEleccion(Message):
    def __init__(self, tipo, dst, round_id, valor=None):
        super().__init__(tipo, "coordination_" + dst)
        self.round_id, self.value = (round_id, valor)


class ProtocoloBase(Protocol):
    """Punto común de envío y recepción; las subclases deciden cómo avanzar."""

    def __init__(self, owner, registrar_evento):
        super().__init__(owner, "coordination_" + owner.name)
        self.registrar_evento = registrar_evento
        owner.protocols.append(self)

    def registrar(self, evento, **kwargs):
        self.registrar_evento(self.owner.name, evento, **kwargs)

    def enviar(self, dst, tipo, round_id, valor=None):
        self.owner.send_message(dst, MensajeEleccion(tipo, dst, round_id, valor))
        self.registrar("classical_send", par=dst, round_id=round_id, valor=(tipo, valor))

    def received_message(self, src, msg):
        """Interfaz exigida por SeQUeNCe; por eso conserva el nombre en inglés."""
        self.registrar(
            "classical_receive", par=src, round_id=msg.round_id, valor=(msg.msg_type, msg.value)
        )
        self.procesar_mensaje(src, msg)
        return True

    @abstractmethod
    def procesar_mensaje(self, src, msg):
        """Define la reacción del participante o de la fuente a un mensaje."""
        raise NotImplementedError


class NodoParticipante(Node):
    """Entrega los fotones al protocolo asociado, sin depender del orden de una lista."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.protocolo_coordinacion: Participante | None = None

    def receive_qubit(self, src: str, qubit) -> None:
        """Conserva la firma de SeQUeNCe y entrega el fotón al protocolo local."""
        if self.protocolo_coordinacion is None:
            raise RuntimeError("El nodo no tiene un protocolo de coordinación asociado")
        if self.protocolo_coordinacion.modo == "quantum_rank":
            self.protocolo_coordinacion.modalidad.recibir_foton(
                self.protocolo_coordinacion, src, qubit
            )
            return
        if src != "source":
            raise ValueError("El fotón debe proceder de la fuente")
        self.protocolo_coordinacion.recibir_foton(qubit)


@dataclass
class EstadoRonda:
    registro: RegistroLocal | None = None
    disponibles: set[str] = field(default_factory=set)
    informes: dict[str, int] = field(default_factory=dict)
    confirmaciones: dict[str, str] = field(default_factory=dict)
    medido: bool = False
    evaluada: bool = False
    candidato: str | None = None
    bits_recibidos: dict[str, dict[int, int]] = field(default_factory=dict)


class Participante(ProtocoloBase):
    """Cada nodo avanza de forma independiente al recibir información suficiente."""

    def __init__(self, owner, miembros, modo, configuracion, registrar_evento, modalidad):
        super().__init__(owner, registrar_evento)
        owner.protocolo_coordinacion = self
        self.miembros, self.modo, self.configuracion = (tuple(miembros), modo, configuracion)
        self.modalidad = modalidad
        self.pares = tuple((nombre for nombre in miembros if nombre != owner.name))
        self.rondas: dict[int, EstadoRonda] = {}
        self.lider = self.reconocido_ps = self.ronda_final = None

    def estado_ronda(self, round_id: int) -> EstadoRonda:
        return self.rondas.setdefault(round_id, EstadoRonda())

    def difundir(self, tipo, round_id, valor=None):
        for par in self.pares:
            self.enviar(par, tipo, round_id, valor)

    def iniciar_ronda_clasica(self, round_id):
        self.registrar("retry_timer", round_id=round_id)
        if self.lider is not None:
            return
        self.registrar("classical_round", round_id=round_id)
        if self.modo == "classical_single":
            self.modalidad.iniciar_ronda(self, round_id)
        else:
            estado = self.estado_ronda(round_id)
            muestra = self.modalidad.sortear(self.owner.get_generator(), self.configuracion)
            self.registrar("local_sample", round_id=round_id, valor=muestra)
            estado.informes[self.owner.name] = muestra
            if self.modo == "quantum_rank":
                self.modalidad.enviar_muestra(self, round_id, muestra)
            else:
                self.difundir("REPORT", round_id, muestra)
            self.avanzar(round_id)
        if round_id + 1 < self.configuracion.maximo_rondas:
            programar(
                self.owner.timeline,
                self.owner.timeline.now() + self.configuracion.intervalo_rondas_ps,
                self,
                "iniciar_ronda_clasica",
                (round_id + 1,),
            )

    def recibir_foton(self, foton):
        round_id = foton.round_id
        foton.location = self.owner
        self.registrar(
            "photon_receive",
            round_id=round_id,
            par="source",
            clave=foton.quantum_state,
            token=foton.name,
        )
        if self.lider is not None:
            return
        estado = self.estado_ronda(round_id)
        if estado.registro is not None:
            raise RuntimeError("Se recibió dos veces el recurso de la misma ronda")
        estado.registro = RegistroLocal(self.owner, foton, self.registrar)
        estado.disponibles.add(self.owner.name)
        self.difundir("READY", round_id)
        self.avanzar(round_id)

    def procesar_mensaje(self, src, msg):
        if src not in self.pares:
            raise ValueError("El emisor no pertenece al grupo de participantes")
        if self.lider is not None:
            return
        if msg.msg_type == "TOKEN" and self.modo == "classical_single":
            self.modalidad.recibir_turno(self, src, msg.round_id, msg.value)
            return
        estado = self.estado_ronda(msg.round_id)
        if msg.msg_type == "READY":
            estado.disponibles.add(src)
        elif msg.msg_type == "REPORT":
            estado.informes[src] = msg.value
        elif msg.msg_type == "CONFIRM":
            estado.confirmaciones[src] = msg.value
        else:
            raise ValueError("Tipo de mensaje no admitido por el participante")
        self.avanzar(msg.round_id)

    def avanzar(self, round_id):
        """Conserva el orden: medir, evaluar informes y comprobar confirmaciones."""
        estado = self.estado_ronda(round_id)
        self._medir_si_corresponde(round_id, estado)
        if not self._evaluar_informes(round_id, estado):
            return
        self._aceptar_si_hay_acuerdo(round_id, estado)

    def _medir_si_corresponde(self, round_id: int, estado: EstadoRonda) -> None:
        # Sin registro propio o sin todos los READY, no se mide esta ronda.
        if (
            self.modo in MODOS_RECURSO_COMPARTIDO
            and (not estado.medido)
            and (estado.registro is not None)
            and (len(estado.disponibles) == self.configuracion.cantidad_nodos)
        ):
            estado.medido = True
            muestra = estado.registro.medir()
            estado.informes[self.owner.name] = muestra
            self.difundir("REPORT", round_id, muestra)

    def _evaluar_informes(self, round_id: int, estado: EstadoRonda) -> bool:
        if len(estado.informes) == self.configuracion.cantidad_nodos and (not estado.evaluada):
            estado.evaluada = True
            candidatos = self.modalidad.buscar_candidatos(estado.informes)
            if len(candidatos) != 1:
                self.registrar("invalid_candidates", round_id=round_id, valor=len(candidatos))
                return False
            estado.candidato = candidatos[0]
            estado.confirmaciones[self.owner.name] = estado.candidato
            self.difundir("CONFIRM", round_id, estado.candidato)
        return True

    def _aceptar_si_hay_acuerdo(self, round_id: int, estado: EstadoRonda) -> None:
        if confirmaciones_coinciden(
            estado.candidato, estado.confirmaciones, self.configuracion.cantidad_nodos
        ):
            self.lider = estado.candidato
            self.reconocido_ps = self.owner.timeline.now()
            self.ronda_final = round_id
            self.registrar("recognize", round_id=round_id, valor=self.lider)
            if self.modo in MODOS_RECURSO_COMPARTIDO:
                # DONE informa finalización; no revela a la fuente quién ganó.
                self.enviar("source", "DONE", round_id)


class FuenteCuantica(ProtocoloBase):
    def __init__(
        self,
        owner,
        destinos,
        modo,
        configuracion,
        registrar_evento,
        al_preparar: Callable[[int, list], None],
    ):
        super().__init__(owner, registrar_evento)
        self.destinos, self.modo, self.configuracion = (tuple(destinos), modo, configuracion)
        self.finalizados = set()
        self.al_preparar = al_preparar
        # Conservar los fotones mantiene vivas sus claves, incluso si se pierden.
        self.fotones_retenidos = []

    def procesar_mensaje(self, src, msg):
        if src not in self.destinos or msg.msg_type != "DONE":
            raise ValueError("La fuente solo admite DONE de sus destinatarios")
        self.finalizados.add(src)

    def intentar(self, round_id):
        self.registrar("retry_timer", round_id=round_id)
        if len(self.finalizados) == len(self.destinos):
            return
        self.registrar("generation_attempt", round_id=round_id)
        programar(
            self.owner.timeline,
            self.owner.timeline.now() + self.configuracion.preparacion_ps,
            self,
            "preparar",
            (round_id,),
        )
        if round_id + 1 < self.configuracion.maximo_rondas:
            programar(
                self.owner.timeline,
                self.owner.timeline.now() + self.configuracion.intervalo_rondas_ps,
                self,
                "intentar",
                (round_id + 1,),
            )

    def preparar(self, round_id):
        # Fallo agregado de la fuente; no representa un montaje físico Barrett–Kok.
        if self.owner.get_generator().random() >= self.configuracion.probabilidad_generacion:
            self.registrar("generation_failed", round_id=round_id)
            return
        administrador = self.owner.timeline.quantum_manager
        claves = [administrador.new() for _ in self.destinos]
        cantidad_puertas = preparar_recurso(administrador, claves, self.modo)
        self.registrar("resource_prepared", round_id=round_id, valor=cantidad_puertas)
        self.al_preparar(round_id, claves)
        for destino, clave in zip(self.destinos, claves):
            foton = Photon(
                f"r{round_id}:{destino}",
                self.owner.timeline,
                wavelength=1550,
                location=self.owner,
                quantum_state=clave,
                use_qm=True,
            )
            foton.round_id = round_id
            self.fotones_retenidos.append(foton)
            instante = self.owner.schedule_qubit(destino, self.owner.timeline.now())
            programar(self.owner.timeline, instante, self, "emitir", (destino, foton))

    def emitir(self, destino, foton):
        self.owner.send_qubit(destino, foton)
        self.registrar(
            "photon_send",
            par=destino,
            round_id=foton.round_id,
            clave=foton.quantum_state,
            token=foton.name,
        )
