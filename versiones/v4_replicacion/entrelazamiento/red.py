"""Enlaces nativos de SeQUeNCe; serialización clásica por enlace dirigido."""

import math

from coordinacion.comun.protocolos import programar
from sequence.message import Message
from sequence.topology.node import Node


class Mensaje(Message):
    def __init__(self, tipo, sesion, fase, ronda, contenido):
        super().__init__(tipo, None)
        self.sesion, self.fase, self.ronda = sesion, fase, ronda
        self.contenido = contenido


class Nodo(Node):
    def __init__(self, nombre, timeline, config, semilla, eventos):
        super().__init__(nombre, timeline, seed=semilla)
        self.config, self.eventos = config, eventos
        self.libre = {}
        self.seleccion = None
        self.escrituras = None
        self.fuente = None
        self.almacen, self.historial = {}, {}
        # Reutiliza almacenar() de v4 sin copiar las reglas de conflicto.
        self.transporte = self

    def registrar(self, evento, sesion, fase, ronda=0, **datos):
        self.eventos.append(
            dict(
                tiempo_ps=self.timeline.now(),
                nodo=self.name,
                evento=evento,
                sesion=sesion,
                fase=fase,
                ronda=ronda,
                **datos,
            )
        )

    def anotar(self, evento, valor):
        self.registrar(evento, f"op:{valor}", "escritura")

    def enviar(self, destino, tipo, sesion, fase, ronda, contenido=None, bits=128):
        mensaje = Mensaje(tipo, sesion, fase, ronda, contenido)
        if destino == self.name:
            # Un paso local no cuenta como mensaje ni ronda de comunicación.
            mensaje.ronda = max(0, ronda - 1)
            programar(
                self.timeline, self.timeline.now(), self, "receive_message", (self.name, mensaje)
            )
            return
        fin = max(self.timeline.now(), self.libre.get(destino, 0)) + math.ceil(
            bits * 1e12 / self.config.tasa_clasica_bps
        )
        self.libre[destino] = fin
        programar(self.timeline, fin, self, "emitir", (destino, mensaje, bits))

    def emitir(self, destino, mensaje, bits):
        self.registrar(
            "mensaje",
            mensaje.sesion,
            mensaje.fase,
            mensaje.ronda,
            destino=destino,
            tipo=mensaje.msg_type,
            bits=bits,
        )
        self.send_message(destino, mensaje)

    def receive_message(self, src, msg):
        self.registrar("recepcion", msg.sesion, msg.fase, msg.ronda, emisor=src, tipo=msg.msg_type)
        if msg.msg_type == "GENERAR":
            self.fuente.recibir(src, msg)
        elif msg.fase == "seleccion":
            self.seleccion.recibir(src, msg)
        else:
            self.escrituras.recibir(src, msg)

    def receive_qubit(self, src, qubit):
        qubit.location = self
        self.seleccion.recibir_foton(qubit)
