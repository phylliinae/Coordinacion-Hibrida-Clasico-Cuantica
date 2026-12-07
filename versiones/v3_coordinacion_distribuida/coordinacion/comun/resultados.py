"""Métricas, resúmenes y archivos de resultados del experimento."""

import csv
import json
import math
from pathlib import Path
from statistics import mean

RAIZ_VERSION = Path(__file__).resolve().parents[2]
RESULTADOS = RAIZ_VERSION / "resultados"


def preparar_salida(ruta: Path, permitir_reemplazo: bool = False) -> Path:
    """Impide escribir fuera de resultados o reemplazar resultados sin indicarlo."""
    salida = ruta.resolve()
    if salida == RESULTADOS.resolve() or not salida.is_relative_to(RESULTADOS.resolve()):
        raise ValueError("La salida debe ser una subcarpeta de resultados de la versión vigente")
    historicos = (RESULTADOS / "historicos").resolve()
    if salida == historicos or salida.is_relative_to(historicos):
        raise ValueError("Los resultados históricos se conservan; elige una carpeta nueva")
    if salida.exists() and any(salida.iterdir()) and not permitir_reemplazo:
        raise ValueError("La carpeta ya contiene resultados; elige otra o indica --reemplazar")
    return salida


def serializar_fila(row):
    return {
        key: json.dumps(value, sort_keys=True) if isinstance(value, (list, tuple, dict)) else value
        for key, value in row.items()
    }


def escribir_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows((serializar_fila(row) for row in rows))


def intervalo_wilson(exitos, ensayos):
    """Intervalo del 95 % para una tasa de éxito medida en varias repeticiones."""
    if ensayos <= 0 or not 0 <= exitos <= ensayos:
        raise ValueError("Se requiere al menos un ensayo y éxitos entre cero y el total")
    z = 1.959963984540054
    p = exitos / ensayos
    denominador = 1 + z * z / ensayos
    centro = (p + z * z / (2 * ensayos)) / denominador
    margen = z * math.sqrt(p * (1 - p) / ensayos + z * z / (4 * ensayos * ensayos)) / denominador
    return (max(0, centro - margen), min(1, centro + margen))


def predecir_exito(modo, configuracion):
    """Predicción de control; no reemplaza los datos medidos por el simulador."""
    supervivencia = 10 ** (-configuracion.distancia_m * configuracion.atenuacion_db_m / 10)
    unico_independiente = (1 - 1 / configuracion.cantidad_nodos) ** (
        configuracion.cantidad_nodos - 1
    )
    if modo in ("classical_rank", "quantum_rank"):
        q = max(
            0,
            1
            - configuracion.cantidad_nodos
            * (configuracion.cantidad_nodos - 1)
            / (2 * 2**configuracion.bits_ticket),
        )
        if modo == "quantum_rank":
            q *= supervivencia ** (
                configuracion.bits_ticket
                * configuracion.cantidad_nodos
                * (configuracion.cantidad_nodos - 1)
            )
        etiqueta = "lower_bound"
    elif modo == "classical_single":
        q, etiqueta = 1.0, "prediction"
    elif modo == "classical_coin":
        q, etiqueta = (unico_independiente, "prediction")
    else:
        q = configuracion.probabilidad_generacion * supervivencia**configuracion.cantidad_nodos
        if modo == "product":
            q *= unico_independiente
        elif modo == "ghz":
            q = 0
        etiqueta = "prediction"
    return dict(
        theory_kind=etiqueta,
        theory_success_per_round=q,
        theory_success_with_retry_budget=1 - (1 - q) ** configuracion.maximo_rondas,
    )


def resumir(modo, filas, configuracion):
    if not filas:
        raise ValueError("No hay ejecuciones para resumir")
    exitos = sum((fila["completed"] for fila in filas))
    inferior, superior = intervalo_wilson(exitos, len(filas))
    latencias = [fila["latency_ps"] for fila in filas if fila["completed"]]
    candidatos = {f"n{i}": 0 for i in range(configuracion.cantidad_nodos)}
    for fila in filas:
        if fila["completed"]:
            candidatos[fila["elected_leader"]] += 1
    resultado = dict(
        mode=modo,
        nodes=configuracion.cantidad_nodos,
        runs=len(filas),
        successes=exitos,
        success_rate=exitos / len(filas),
        success_wilson95_low=inferior,
        success_wilson95_high=superior,
        mean_latency_successes_ps=mean(latencias) if latencias else None,
        winner_counts_json=json.dumps(candidatos, sort_keys=True),
        **predecir_exito(modo, configuracion),
    )
    for clave in (
        "classical_sent",
        "classical_received",
        "photons_sent",
        "photons_received",
        "photons_lost_inferred",
        "generation_attempts",
        "generation_failures",
        "resources_prepared",
        "entangled_resources_fully_distributed",
        "resources_consumed",
        "measurements",
        "retries",
    ):
        resultado["mean_" + clave] = mean((fila[clave] for fila in filas))
    return resultado


def recopilar_metricas(
    modo,
    seed,
    configuracion,
    installed_version,
    formalism,
    timeline,
    participantes,
    eventos,
    verificaciones,
):
    def contar(tipo: str) -> int:
        return sum(e["event"] == tipo for e in eventos)

    aceptados = [p for p in participantes if p.reconocido_ps is not None]
    lideres = {p.lider for p in aceptados}
    completo = len(aceptados) == configuracion.cantidad_nodos and len(lideres) == 1
    lider = next(iter(lideres)) if len(lideres) == 1 else None
    enviados = contar("photon_send")
    recibidos = contar("photon_receive")
    intentos = contar("generation_attempt")
    rondas_ejecutadas = {
        e["round_id"] for e in eventos if e["event"] in ("generation_attempt", "classical_round")
    }
    rondas_medidas = {e["round_id"] for e in eventos if e["event"] == "measurement"}
    rondas_medidas &= {e["round_id"] for e in eventos if e["event"] == "resource_prepared"}
    rondas_exitosas = {p.ronda_final for p in aceptados}
    verificacion = verificaciones["prepared"][0] if verificaciones["prepared"] else {}
    entrelazado = verificacion.get("pure_genuine_entanglement", False)
    cola_vacia = len(timeline.events) == 0
    return dict(
        mode=modo,
        seed=seed,
        sequence_version=installed_version,
        formalism=formalism,
        completed=completo,
        agreement=len(lideres) <= 1,
        elected_leader=lider,
        recognized_nodes=len(aceptados),
        successful_round=min(rondas_exitosas) if completo else None,
        latency_ps=max((p.reconocido_ps for p in aceptados)) - configuracion.inicio_ps
        if completo
        else None,
        simulation_end_ps=timeline.now(),
        event_queue_drained=cola_vacia,
        classical_sent=contar("classical_send"),
        classical_received=contar("classical_receive"),
        quantum_transmissions=enviados,
        photons_sent=enviados,
        photons_received=recibidos,
        photons_lost_inferred=enviados - recibidos if cola_vacia else None,
        generation_attempts=intentos,
        generation_failures=contar("generation_failed"),
        preparation_gates_executed=sum(
            (e["value"] for e in eventos if e["event"] == "resource_prepared")
        ),
        resources_prepared=contar("resource_prepared"),
        entangled_resources_prepared=contar("resource_prepared") if entrelazado else 0,
        resources_fully_distributed=len(verificaciones["distributed"]),
        entangled_resources_fully_distributed=len(verificaciones["distributed"])
        if entrelazado
        else 0,
        resources_consumed=len(rondas_medidas),
        resources_unconsumed=contar("resource_prepared") - len(rondas_medidas),
        entangled_resources_consumed=len(rondas_medidas) if entrelazado else 0,
        measurements=contar("measurement"),
        retries=max(0, len(rondas_ejecutadas) - 1),
        executed_rounds=len(rondas_ejecutadas),
        invalid_rounds=len({e["round_id"] for e in eventos if e["event"] == "invalid_candidates"}),
        prepared_w_fidelity=verificacion.get("w_fidelity"),
        prepared_min_cut_negativity=verificacion.get("min_cut_negativity"),
        prepared_purity=verificacion.get("purity"),
        **configuracion.como_datos(),
    )
