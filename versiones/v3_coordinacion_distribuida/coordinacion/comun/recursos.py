"""Preparación de recursos y comprobaciones independientes del protocolo."""

from itertools import combinations

import numpy as np


def rotar_y(circuito, objetivo, theta):
    """Construye una rotación RY con las puertas disponibles en SeQUeNCe 1.3.1."""
    circuito.sdg(objetivo)
    circuito.h(objetivo)
    circuito.phase(objetivo, theta)
    circuito.h(objetivo)
    circuito.s(objetivo)


def crear_circuito(n, tipo):
    from sequence.components.circuit import Circuit

    circuito = Circuit(n)
    if tipo == "w":
        from ..candidato_unico.hibrido import preparar_w

        preparar_w(circuito, n)
    elif tipo == "ghz":
        circuito.h(0)
        for i in range(1, n):
            circuito.cx(0, i)
    elif tipo == "product":
        for i in range(n):
            rotar_y(circuito, i, 2 * np.arcsin(1 / np.sqrt(n)))
    else:
        raise ValueError("W desfasado requiere una matriz de densidad explícita")
    return circuito


def preparar_recurso(administrador, claves, tipo):
    if tipo == "dephased_w":
        administrador.set(claves, estado_recurso(len(claves), tipo))
        return 0
    circuito = crear_circuito(len(claves), tipo)
    administrador.run_circuit(circuito, claves)
    return len(circuito.gates)


def vector_w(n):
    vector = np.zeros(2**n, dtype=complex)
    for i in range(n):
        vector[1 << i] = 1 / np.sqrt(n)
    return vector


def estado_recurso(n, tipo):
    if not 2 <= n <= 6:
        raise ValueError("El recurso admite de 2 a 6 cúbits")
    if tipo == "w":
        return vector_w(n)
    if tipo == "dephased_w":
        return np.diag(np.abs(vector_w(n)) ** 2).astype(complex)
    if tipo == "product":
        local = np.array([np.sqrt(1 - 1 / n), np.sqrt(1 / n)], dtype=complex)
        estado = np.array([1], dtype=complex)
        for _ in range(n):
            estado = np.kron(estado, local)
        return estado
    if tipo == "ghz":
        estado = np.zeros(2**n, dtype=complex)
        estado[0] = estado[-1] = 1 / np.sqrt(2)
        return estado
    raise ValueError(f"Recurso desconocido: {tipo}")


def matriz_densidad(estado):
    estado = np.asarray(estado, dtype=complex)
    return np.outer(estado, estado.conj()) if estado.ndim == 1 else estado


def diagnosticar(estado, n):
    """Comprueba todas las biparticiones únicas.

    Para estados puros, el entrelazamiento en todos los cortes permite concluir
    entrelazamiento multipartito genuino. En estados mixtos no basta.
    """
    rho = matriz_densidad(estado)
    objetivo = vector_w(n)
    negatividades = []
    for tamano in range(1, n):
        # Mantener el primer cúbit en un lado evita contar dos veces un corte.
        for otros in combinations(range(1, n), tamano - 1):
            subconjunto = (0,) + otros
            ejes = list(range(2 * n))
            for i in subconjunto:
                ejes[i], ejes[n + i] = (ejes[n + i], ejes[i])
            transpuesta_parcial = rho.reshape((2,) * (2 * n)).transpose(ejes).reshape(rho.shape)
            autovalores = np.linalg.eigvalsh(transpuesta_parcial)
            negatividades.append(float(-autovalores[autovalores < -1e-10].sum()))
    pureza = float(np.trace(rho @ rho).real)
    fidelidad = float((objetivo.conj() @ rho @ objetivo).real)
    return dict(
        trace=float(np.trace(rho).real),
        purity=pureza,
        w_fidelity=fidelidad,
        min_cut_negativity=min(negatividades),
        all_cuts_entangled=min(negatividades) > 1e-09,
        pure_genuine_entanglement=abs(pureza - 1) < 1e-09 and min(negatividades) > 1e-09,
        off_diagonal_norm=float(np.linalg.norm(rho - np.diag(np.diag(rho)))),
    )


class RegistroLocal:
    """Almacenamiento fotónico ideal, sin pérdidas ni decoherencia local.

    No representa una Memory física. Mide únicamente la clave recibida; el
    administrador cuántico del simulador se encarga del colapso global.
    """

    def __init__(self, owner, foton, registrar):
        if foton.location is not owner:
            raise ValueError("El registro solo admite un fotón entregado a su propio nodo")
        self.owner, self.foton, self.registrar = (owner, foton, registrar)
        self.clave = foton.quantum_state
        self.medido = False
        self.recibido_ps = owner.timeline.now()

    def medir(self):
        from sequence.components.circuit import Circuit

        if self.medido:
            raise RuntimeError("El recurso ya fue medido")
        circuito = Circuit(1)
        circuito.measure(0)
        resultado = self.owner.timeline.quantum_manager.run_circuit(
            circuito, [self.clave], meas_samp=self.owner.get_generator().random()
        )[self.clave]
        self.medido = True
        self.registrar(
            "measurement",
            round_id=self.foton.round_id,
            valor=int(resultado),
            clave=self.clave,
            token=self.foton.name,
        )
        return int(resultado)


def crear_observacion(timeline, configuracion, modo):
    """Devuelve las comprobaciones de preparación y llegada, separadas de la elección."""
    claves_por_ronda = {}
    llegadas = {}
    verificaciones = {"prepared": [], "distributed": []}
    diagnostico_preparado = None

    def inspeccionar(claves):
        nonlocal diagnostico_preparado
        estado = timeline.quantum_manager.get(claves[0]).state
        if not np.allclose(
            matriz_densidad(estado),
            matriz_densidad(estado_recurso(configuracion.cantidad_nodos, modo)),
            atol=1e-12,
        ):
            raise AssertionError(
                "El recurso preparado o distribuido no coincide con el estado esperado"
            )
        if diagnostico_preparado is None:
            diagnostico_preparado = diagnosticar(estado, configuracion.cantidad_nodos)
        return dict(diagnostico_preparado)

    def al_preparar(round_id, claves):
        claves_por_ronda[round_id] = tuple(claves)
        verificaciones["prepared"].append(
            dict(round_id=round_id, time_ps=timeline.now(), **inspeccionar(claves))
        )

    def al_recibir(evento):
        if evento["event"] != "photon_receive":
            return
        ronda = evento["round_id"]
        entregados = llegadas.setdefault(ronda, set())
        entregados.add(evento["node"])
        if len(entregados) == configuracion.cantidad_nodos:
            # Inspeccionar la última llegada antes de su medición local.
            verificaciones["distributed"].append(
                dict(
                    round_id=ronda, time_ps=timeline.now(), **inspeccionar(claves_por_ronda[ronda])
                )
            )

    return al_preparar, al_recibir, verificaciones
