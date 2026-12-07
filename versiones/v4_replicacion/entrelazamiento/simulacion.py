"""Construye red nativa y evalúa resultados sin intervenir en el protocolo."""

from importlib.metadata import version

from coordinacion.comun.protocolos import programar
from sequence.components.optical_channel import ClassicalChannel, QuantumChannel
from sequence.kernel.quantum_manager import QuantumManager
from sequence.kernel.timeline import Timeline

from .configuracion import MODELOS, Configuracion, crear_carga
from .escrituras import Escrituras
from .red import Nodo
from .seleccion import FuenteW, Selector


def construir(modelo, tecnologia, config, semilla, carga):
    config.validar()
    if modelo not in MODELOS or tecnologia not in ("clasico", "hibrido"):
        raise ValueError("Modelo o tecnología desconocidos")
    if type(semilla) is not int or semilla < 0:
        raise ValueError("Semilla debe ser entero no negativo")
    if version("sequence") != "1.3.1":
        raise RuntimeError("Se requiere SeQUeNCe 1.3.1")
    anterior = QuantumManager.get_active_formalism()
    try:
        timeline = Timeline(formalism="ket_vector")
    finally:
        QuantumManager.set_global_manager_formalism(anterior)
    eventos = []
    replicas = tuple(f"n{i}" for i in range(config.nodos))
    nombres = (
        (*replicas, "cliente", "fuente") if tecnologia == "hibrido" else (*replicas, "cliente")
    )
    nodos = {
        s: Nodo(s, timeline, config, semilla + 1000 + i, eventos) for i, s in enumerate(nombres)
    }
    for nodo in nodos.values():
        nodo.escrituras = Escrituras(nodo, modelo, replicas, carga)
        nodo.seleccion = Selector(nodo, tecnologia, replicas, nodo.escrituras.seleccion_terminada)
        for otro in nodos.values():
            if nodo is not otro:
                ClassicalChannel(
                    f"c_{nodo.name}_{otro.name}",
                    timeline,
                    config.distancia_m,
                    delay=config.propagacion_ps,
                ).set_ends(nodo, otro.name)
    if tecnologia == "hibrido":
        fuente = nodos["fuente"]
        fuente.fuente = FuenteW(fuente)
        for destino in replicas:
            QuantumChannel(
                f"q_{destino}",
                timeline,
                config.atenuacion_db_m,
                config.distancia_m,
                light_speed=config.velocidad_m_ps,
                polarization_fidelity=1,
                frequency=config.frecuencia_fotones_hz,
            ).set_ends(fuente, destino)
    return timeline, nodos, eventos


def ejecutar(modelo="lider_unico", tecnologia="clasico", config=None, semilla=42, carga=None):
    config = config or Configuracion()
    carga = list(crear_carga() if carga is None else carga)
    if not carga or len({e.identificador for _, e in carga}) != len(carga):
        raise ValueError("Se requiere carga con identificadores únicos")
    for tiempo, e in carga:
        if type(tiempo) is not int or tiempo < 0:
            raise ValueError("Inicio de operación inválido")
        e.codificar(config.bits_valor)
    timeline, nodos, eventos = construir(modelo, tecnologia, config, semilla, carga)
    proceso = nodos["cliente"].escrituras if modelo == "leaderless" else nodos["n0"].escrituras
    programar(timeline, 0, proceso, "lanzar_carga" if modelo == "leaderless" else "iniciar_roles")
    timeline.init()
    timeline.run()
    from .resultados import resumir

    return resumir(modelo, tecnologia, config, semilla, carga, nodos, eventos), eventos
