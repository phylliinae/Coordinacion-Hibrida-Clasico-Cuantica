"""Selección sin reemplazo: mismo contrato, sorteo clásico o mediciones de W.

La fuente no interpreta resultados. Cada participante deduce el ganador de
los REPORT recibidos. El gestor temporal reúne confirmaciones coincidentes.
"""

from coordinacion.comun.protocolos import programar
from coordinacion.comun.recursos import RegistroLocal, diagnosticar, preparar_recurso
from sequence.components.photon import Photon


class FuenteW:
    def __init__(self, nodo):
        self.nodo = nodo
        self.libre = 0
        self.fotones = []  # mantener claves incluso cuando el canal pierde fotones

    def recibir(self, emisor, msg):
        inicio = max(self.libre, self.nodo.timeline.now())
        self.libre = inicio + self.nodo.config.preparacion_ps
        self.nodo.registrar(
            "preparacion_programada",
            msg.sesion,
            "seleccion",
            msg.ronda,
            espera_ps=inicio - self.nodo.timeline.now(),
            duracion_ps=self.nodo.config.preparacion_ps,
        )
        programar(self.nodo.timeline, self.libre, self, "preparar", (msg,))

    def preparar(self, msg):
        n = self.nodo
        if n.get_generator().random() >= n.config.probabilidad_generacion:
            n.registrar("generacion_fallida", msg.sesion, "seleccion", msg.ronda)
            return
        candidatos = msg.contenido["candidatos"]
        qm = n.timeline.quantum_manager
        claves = [qm.new() for _ in candidatos]
        puertas = preparar_recurso(qm, claves, "w")
        diagnostico = diagnosticar(qm.get(claves[0]).state, len(claves))
        if not diagnostico["pure_genuine_entanglement"] or diagnostico["w_fidelity"] < 1 - 1e-9:
            raise AssertionError("El recurso generado no es W entrelazado")
        n.registrar(
            "w_preparado",
            msg.sesion,
            "seleccion",
            msg.ronda,
            tamano=len(claves),
            puertas=puertas,
            **diagnostico,
        )
        for destino, clave in zip(candidatos, claves):
            foton = Photon(
                f"{msg.sesion}:{destino}",
                n.timeline,
                wavelength=1550,
                location=n,
                quantum_state=clave,
                use_qm=True,
            )
            foton.round_id = msg.sesion
            foton.ronda = msg.ronda + 1
            self.fotones.append(foton)
            momento = n.schedule_qubit(destino, n.timeline.now())
            programar(n.timeline, momento, self, "emitir", (destino, foton))

    def emitir(self, destino, foton):
        n = self.nodo
        n.registrar("foton_emitido", foton.round_id, "seleccion", foton.ronda, destino=destino)
        n.send_qubit(destino, foton)


class Selector:
    def __init__(self, nodo, tecnologia, replicas, al_terminar):
        self.nodo, self.tecnologia = nodo, tecnologia
        self.replicas, self.al_terminar = replicas, al_terminar
        self.gestiones, self.locales = {}, {}

    def iniciar(self, sesion, cantidad):
        if sesion in self.gestiones:
            raise ValueError("Sesión de selección repetida")
        self.gestiones[sesion] = dict(
            elegidos=[], cantidad=cantidad, intento=0, fin=False, confirmaciones={}
        )
        self.intentar(sesion)

    def intentar(self, sesion):
        g = self.gestiones[sesion]
        candidatos = tuple(x for x in self.replicas if x not in g["elegidos"])
        clave = f"{sesion}/p{len(g['elegidos'])}/i{g['intento']}"
        g.update(clave=clave, candidatos=candidatos, confirmaciones={})
        contenido = dict(candidatos=candidatos, gestor=self.nodo.name, sesion=sesion)
        self.nodo.registrar("intento", clave, "seleccion", candidatos=candidatos)
        for destino in candidatos:
            self.nodo.enviar(destino, "INICIO", clave, "seleccion", 1, contenido)
        if self.tecnologia == "hibrido":
            self.nodo.enviar("fuente", "GENERAR", clave, "seleccion", 1, contenido)
        else:
            programar(
                self.nodo.timeline,
                self.nodo.timeline.now() + self.nodo.config.sorteo_ps,
                self,
                "sortear",
                (clave, contenido),
            )
        programar(
            self.nodo.timeline,
            self.nodo.timeline.now() + self.nodo.config.espera_intento_ps,
            self,
            "vencer",
            (sesion, clave),
        )

    def sortear(self, clave, contenido):
        candidatos = contenido["candidatos"]
        ganador = candidatos[int(self.nodo.get_generator().integers(len(candidatos)))]
        self.nodo.registrar("sorteo", clave, "seleccion", duracion_ps=self.nodo.config.sorteo_ps)
        for destino in candidatos:
            self.nodo.enviar(destino, "PROPUESTA", clave, "seleccion", 1, ganador)

    def vencer(self, sesion, clave):
        g = self.gestiones[sesion]
        if g["fin"] or g["clave"] != clave:
            return
        self.nodo.registrar("intento_agotado", clave, "seleccion")
        g["intento"] += 1
        if g["intento"] < self.nodo.config.maximo_intentos:
            self.intentar(sesion)
        else:
            g["fin"] = True
            self.al_terminar(sesion, None)

    def estado(self, clave):
        return self.locales.setdefault(
            clave,
            dict(
                inicio=None,
                registro=None,
                ready={},
                informes={},
                midiendo=False,
                confirmado=False,
                anunciado=False,
                propuesta=None,
                ronda=0,
            ),
        )

    def recibir_foton(self, foton):
        e = self.estado(foton.round_id)
        if e["registro"] is not None:
            raise AssertionError("Subsistema duplicado")
        e["registro"] = RegistroLocal(self.nodo, foton, lambda evento, **kw: None)
        e["ronda"] = max(e["ronda"], foton.ronda)
        self.nodo.registrar("foton_recibido", foton.round_id, "seleccion", foton.ronda)
        self.avanzar(foton.round_id)

    def recibir(self, src, msg):
        if msg.msg_type == "CONFIRM":
            sesion = msg.sesion.split("/p")[0]
            g = self.gestiones.get(sesion)
            if g is None or g["fin"] or g["clave"] != msg.sesion:
                return  # respuesta tardía de intento descartado
            if src not in g["candidatos"] or msg.contenido not in g["candidatos"]:
                raise ValueError("Confirmación inválida")
            g["confirmaciones"][src] = msg.contenido
            if len(g["confirmaciones"]) == len(g["candidatos"]):
                valores = set(g["confirmaciones"].values())
                if len(valores) != 1:
                    raise AssertionError("Selecciones discordantes")
                elegido = valores.pop()
                g["elegidos"].append(elegido)
                self.nodo.registrar(
                    "seleccionado", msg.sesion, "seleccion", msg.ronda, elegido=elegido
                )
                if len(g["elegidos"]) == g["cantidad"]:
                    g["fin"] = True
                    self.al_terminar(sesion, tuple(g["elegidos"]))
                else:
                    g["intento"] = 0
                    self.intentar(sesion)
            return
        e = self.estado(msg.sesion)
        e["ronda"] = max(e["ronda"], msg.ronda)
        if msg.msg_type == "INICIO":
            e["inicio"] = msg.contenido
            if src != e["inicio"]["gestor"] or self.nodo.name not in e["inicio"]["candidatos"]:
                raise ValueError("Inicio de selección inválido")
        elif msg.msg_type == "READY":
            e["ready"][src] = msg.ronda
        elif msg.msg_type == "REPORT":
            e["informes"][src] = msg.contenido
        elif msg.msg_type == "PROPUESTA":
            e["propuesta"] = (src, msg.contenido)
        else:
            raise ValueError("Mensaje de selección desconocido")
        self.avanzar(msg.sesion)

    def avanzar(self, clave):
        e = self.estado(clave)
        if e["inicio"] is None or e["confirmado"]:
            return
        candidatos, gestor = e["inicio"]["candidatos"], e["inicio"]["gestor"]
        if self.tecnologia == "clasico":
            if e["propuesta"] is None:
                return
            src, ganador = e["propuesta"]
            if src != gestor or ganador not in candidatos:
                raise ValueError("Sorteo inválido")
        else:
            if e["registro"] is not None and not e["anunciado"]:
                e["anunciado"] = True
                for destino in candidatos:
                    self.nodo.enviar(destino, "READY", clave, "seleccion", e["ronda"] + 1)
            if set(e["ready"]) == set(candidatos) and e["registro"] and not e["midiendo"]:
                e["midiendo"] = True
                programar(
                    self.nodo.timeline,
                    self.nodo.timeline.now() + self.nodo.config.medicion_ps,
                    self,
                    "medir",
                    (clave, max(e["ready"].values())),
                )
            if set(e["informes"]) != set(candidatos):
                return
            ganadores = [n for n, bit in e["informes"].items() if bit == 1]
            if len(ganadores) != 1:
                raise AssertionError("W no produjo exactamente una excitación")
            ganador = ganadores[0]
        e["confirmado"] = True
        self.nodo.enviar(gestor, "CONFIRM", clave, "seleccion", e["ronda"] + 1, ganador)

    def medir(self, clave, ronda):
        e = self.estado(clave)
        bit = e["registro"].medir()
        self.nodo.registrar(
            "medicion", clave, "seleccion", ronda, bit=bit, duracion_ps=self.nodo.config.medicion_ps
        )
        for destino in e["inicio"]["candidatos"]:
            self.nodo.enviar(destino, "REPORT", clave, "seleccion", ronda + 1, bit)
