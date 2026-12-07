"""Mismas escrituras, conflictos y acuses para ambas tecnologías.

Los roles se eligen una vez. En leaderless el receptor gestiona exclusivamente
su operación; el conjunto seleccionado almacena y confirma el quórum completo.
"""

from coordinacion.comun.protocolos import programar

from .almacenamiento import almacenar


class Escrituras:
    def __init__(self, nodo, modelo, replicas, carga):
        self.nodo, self.modelo, self.replicas, self.carga = nodo, modelo, replicas, carga
        self.roles = ()
        self.pendientes, self.acuses = {}, {}
        self.roles_ack = set()
        self.resultados = {}
        self.inicio_carga = None

    def iniciar_roles(self):
        self.nodo.registrar("inicio_seleccion_roles", "roles", "seleccion")
        cantidad = 1 if self.modelo == "lider_unico" else self.nodo.config.lideres
        self.nodo.seleccion.iniciar("roles", cantidad)

    def seleccion_terminada(self, sesion, elegidos):
        n = self.nodo
        n.registrar(
            "fin_seleccion", sesion, "seleccion", exito=elegidos is not None, elegidos=elegidos
        )
        if sesion == "roles":
            if elegidos is None:
                n.enviar("cliente", "SIN_ROLES", "roles", "roles", 1)
                return
            for destino in (*self.replicas, "cliente"):
                n.enviar(
                    destino,
                    "ESTABLECER",
                    "roles",
                    "roles",
                    1,
                    elegidos,
                    bits=128 + 32 * len(elegidos),
                )
            return
        if elegidos is None:
            n.enviar("cliente", "FALLO", sesion, "escritura", 2, "seleccion_agotada")
            return
        self.propagar(sesion, elegidos)

    def lanzar_carga(self):
        if self.inicio_carga is not None:
            return
        self.inicio_carga = self.nodo.timeline.now()
        for instante, escritura in self.carga:
            programar(
                self.nodo.timeline, self.inicio_carga + instante, self, "solicitar", (escritura,)
            )

    def solicitar(self, escritura):
        sesion = f"op:{escritura.identificador}"
        n = self.nodo
        # Rotación determinista, idéntica entre variantes; cualquier réplica recibe.
        destinos = self.replicas if self.modelo == "leaderless" else self.roles
        destino = destinos[escritura.identificador % len(destinos)]
        self.resultados[sesion] = dict(
            inicio_ps=n.timeline.now(), fin_ps=None, exito=False, receptor=destino, motivo=None
        )
        n.registrar("solicitud", sesion, "escritura", receptor=destino)
        n.enviar(
            destino,
            "SOLICITUD",
            sesion,
            "escritura",
            1,
            escritura,
            bits=128 + 96 + n.config.bits_valor,
        )

    def propagar(self, sesion, destinos):
        p = self.pendientes[sesion]
        p["destinos"] = tuple(destinos)
        self.acuses[sesion] = set()
        self.nodo.registrar("inicio_almacenamiento", sesion, "escritura", destinos=destinos)
        for destino in destinos:
            self.nodo.enviar(
                destino,
                "GUARDAR",
                sesion,
                "escritura",
                2,
                p["escritura"],
                bits=128 + 96 + self.nodo.config.bits_valor,
            )

    def recibir(self, src, msg):
        n, sesion, tipo = self.nodo, msg.sesion, msg.msg_type
        if tipo == "ESTABLECER":
            self.roles = tuple(msg.contenido)
            n.enviar(src, "ROL_ACK", sesion, "roles", msg.ronda + 1)
        elif tipo == "ROL_ACK":
            self.roles_ack.add(src)
            if self.roles_ack == set((*self.replicas, "cliente")):
                n.registrar("roles_establecidos", sesion, "roles", msg.ronda, roles=self.roles)
                n.enviar("cliente", "LISTO", sesion, "roles", msg.ronda + 1)
        elif tipo == "LISTO":
            self.lanzar_carga()
        elif tipo == "SIN_ROLES":
            for _, escritura in self.carga:
                self.resultados[f"op:{escritura.identificador}"] = dict(
                    inicio_ps=None,
                    fin_ps=n.timeline.now(),
                    exito=False,
                    receptor=None,
                    motivo="seleccion_roles_agotada",
                )
        elif tipo == "SOLICITUD":
            if self.modelo != "leaderless" and n.name not in self.roles:
                raise ValueError("Escritura enviada a un nodo sin rol")
            self.pendientes[sesion] = dict(escritura=msg.contenido, destinos=None)
            if self.modelo == "leaderless":
                n.registrar("inicio_seleccion", sesion, "seleccion")
                n.seleccion.iniciar(sesion, n.config.quorum)
            else:
                self.propagar(sesion, self.replicas)
        elif tipo == "GUARDAR":
            almacenar(n, msg.contenido)
            n.enviar(src, "ACK_ESCRITURA", sesion, "escritura", msg.ronda + 1)
        elif tipo == "ACK_ESCRITURA":
            p = self.pendientes[sesion]
            if src not in p["destinos"]:
                raise ValueError("Acuse ajeno al conjunto de escritura")
            self.acuses[sesion].add(src)
            if self.acuses[sesion] == set(p["destinos"]):
                n.enviar(
                    "cliente",
                    "CONFIRMAR",
                    sesion,
                    "escritura",
                    msg.ronda + 1,
                    p["destinos"],
                    bits=128 + 32 * len(p["destinos"]),
                )
        elif tipo in ("CONFIRMAR", "FALLO"):
            r = self.resultados[sesion]
            r.update(
                fin_ps=n.timeline.now(),
                exito=tipo == "CONFIRMAR",
                motivo=None if tipo == "CONFIRMAR" else msg.contenido,
                replicas=msg.contenido if tipo == "CONFIRMAR" else (),
            )
            n.registrar("finalizacion", sesion, "escritura", msg.ronda, exito=r["exito"])
        else:
            raise ValueError(f"Mensaje de escritura desconocido: {tipo}")
