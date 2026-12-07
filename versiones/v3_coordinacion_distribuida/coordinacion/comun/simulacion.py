"""Punto de entrada de una ejecución, independiente de la interfaz de consola."""

from importlib import import_module
from importlib.metadata import version

from .configuracion import (
    MODOS_RECURSO_COMPARTIDO,
    VERSION_SEQUENCE,
    Configuracion,
    cargar_modalidad,
)
from .resultados import recopilar_metricas


def crear_registro(timeline, al_anotar=None):
    """Una lista y una función bastan para guardar los eventos de esta ejecución."""
    eventos = []

    def registrar(nodo, evento, par="", round_id=-1, valor=None, clave=None, token=""):
        eventos.append(
            dict(
                time_ps=timeline.now(),
                node=nodo,
                event=evento,
                peer=par,
                round_id=round_id,
                value=valor,
                key=clave,
                token=token,
            )
        )
        if al_anotar is not None:
            al_anotar(eventos[-1])

    return eventos, registrar


def construir_red(modo: str, semilla: int, configuracion: Configuracion):
    """Prepara nodos, canales y primer evento. Todavía no ejecuta la simulación."""
    from sequence.components.optical_channel import ClassicalChannel, QuantumChannel
    from sequence.kernel.quantum_manager import QuantumManager
    from sequence.kernel.timeline import Timeline
    from sequence.topology.node import Node

    from .protocolos import FuenteCuantica, NodoParticipante, Participante, programar
    from .recursos import crear_observacion

    formalismo = "density_matrix" if modo == "dephased_w" else "ket_vector"
    anterior = QuantumManager.get_active_formalism()
    try:
        timeline = Timeline(configuracion.fin_ps, formalism=formalismo)
    finally:
        QuantumManager.set_global_manager_formalism(anterior)
    al_preparar, al_recibir, verificaciones = crear_observacion(timeline, configuracion, modo)
    cuantico = modo in MODOS_RECURSO_COMPARTIDO
    eventos, registrar_evento = crear_registro(timeline, al_recibir if cuantico else None)
    nodos = [
        NodoParticipante(f"n{i}", timeline, seed=semilla + 1000 + i)
        for i in range(configuracion.cantidad_nodos)
    ]
    nombres = tuple(nodo.name for nodo in nodos)
    modalidad = cargar_modalidad(modo)
    participantes = [
        Participante(nodo, nombres, modo, configuracion, registrar_evento, modalidad)
        for nodo in nodos
    ]
    fuente = None
    todos_los_nodos = list(nodos)
    if cuantico:
        nodo_fuente = Node("source", timeline, seed=semilla + 999_999)
        fuente = FuenteCuantica(
            nodo_fuente, nombres, modo, configuracion, registrar_evento, al_preparar
        )
        todos_los_nodos.append(nodo_fuente)
        for nodo in nodos:
            QuantumChannel(
                "q_" + nodo.name,
                timeline,
                configuracion.atenuacion_db_m,
                configuracion.distancia_m,
                polarization_fidelity=1,
                light_speed=configuracion.velocidad_fibra_m_ps,
                frequency=configuracion.frecuencia_hz,
            ).set_ends(nodo_fuente, nodo.name)
    if modo == "quantum_rank":
        for emisor in nodos:
            for receptor in nodos:
                if emisor is receptor:
                    continue
                QuantumChannel(
                    f"q_{emisor.name}_{receptor.name}",
                    timeline,
                    configuracion.atenuacion_db_m,
                    configuracion.distancia_m,
                    polarization_fidelity=1,
                    light_speed=configuracion.velocidad_fibra_m_ps,
                    frequency=configuracion.frecuencia_hz,
                ).set_ends(emisor, receptor.name)
    for emisor in todos_los_nodos:
        for receptor in todos_los_nodos:
            if emisor is receptor:
                continue
            ClassicalChannel(
                f"c_{emisor.name}_{receptor.name}",
                timeline,
                configuracion.distancia_m,
                delay=configuracion.retardo_clasico_ps,
            ).set_ends(emisor, receptor.name)
    if cuantico:
        programar(timeline, configuracion.inicio_ps, fuente, "intentar", (0,))
    else:
        for participante in participantes:
            programar(
                timeline, configuracion.inicio_ps, participante, "iniciar_ronda_clasica", (0,)
            )
    return timeline, participantes, eventos, verificaciones


def comprobar_dependencias() -> None:
    instalada = version("sequence")
    if instalada != VERSION_SEQUENCE:
        raise RuntimeError(f"Se requiere SeQUeNCe {VERSION_SEQUENCE}; está instalada {instalada}")
    import_module(".protocolos", __package__)


def ejecutar(modo: str = "w", seed: int = 42, configuracion: Configuracion | None = None):
    """Devuelve métricas, eventos y verificaciones del recurso.

    `seed` se conserva para enlazar las ejecuciones con los CSV históricos.
    La carga de SeQUeNCe ocurre aquí: consultar la ayuda o validar parámetros
    no requiere inicializar las bibliotecas cuánticas.
    """
    configuracion = configuracion or Configuracion()
    configuracion.validar_modo(modo)
    if type(seed) is not int or seed < 0:
        raise ValueError("La semilla debe ser un entero no negativo")
    comprobar_dependencias()

    timeline, participantes, eventos, verificaciones = construir_red(modo, seed, configuracion)
    timeline.init()
    timeline.run()
    formalismo = "density_matrix" if modo == "dephased_w" else "ket_vector"
    metricas = recopilar_metricas(
        modo,
        seed,
        configuracion,
        VERSION_SEQUENCE,
        formalismo,
        timeline,
        participantes,
        eventos,
        verificaciones,
    )
    return metricas, eventos, verificaciones
