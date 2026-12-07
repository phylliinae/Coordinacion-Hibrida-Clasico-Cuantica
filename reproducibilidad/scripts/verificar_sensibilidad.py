"""Verifica una campaña factorial guardada y su análisis, sin simular.

Solo biblioteca estándar. --fuente requiere diseno.json y nueve celdas directas;
también admite el diseño histórico con las celdas bajo datos/. --analisis requiere
el resumen.json y sus seis CSV. Compara 240 anclas de resultados y trazas con
las referencias del repositorio, deriva costos y tiempos de los eventos y
recalcula estadísticas sin importar el analizador ni SeQUeNCe.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import re
import statistics as st
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPOSITORIO_PREDETERMINADO = Path(__file__).resolve().parents[2]
BASELINE = "p1000000_m100000"
MODELS = ("lider_unico", "multilider", "leaderless")
SCENARIOS = ("ideal_1", "ideal_3", "ideal_10", "perdidas_3")
VARIANTS = ("clasico", "hibrido")
US = 1_000_000
REQUIRED_FILES = {
    "resultados.json",
    "eventos.jsonl.gz",
    "operaciones.csv",
    "resumen.csv",
    "INFORME.md",
}
ATTEMPT = re.compile(r"^(roles|op:\d+)/p(\d+)/i(\d+)$")
DIAGNOSTIC_FLOATS = ("trace", "purity", "w_fidelity", "min_cut_negativity", "off_diagonal_norm")
DIAGNOSTIC_ATOL = 1e-12
METRICS = (
    "latencia_us",
    "arranque_us",
    "seleccion_roles_us",
    "establecimiento_us",
    "seleccion_operacion_us",
    "escritura_sin_seleccion_us",
    "cierre_us",
    "lote_confirmado_us",
    "mensajes_clasicos",
    "rondas",
    "reintentos",
    "intentos_agotados",
    "subsistemas_emitidos",
    "subsistemas_recibidos",
    "subsistemas_perdidos",
    "preparaciones",
    "estados_w",
    "mediciones",
    "espera_fuente_acumulada_ps",
    "preparacion_acumulada_ps",
    "medicion_acumulada_ps",
)
COMPARISON_METRICS = (
    "latencia_us",
    "arranque_us",
    "cierre_us",
    "lote_confirmado_us",
    "mensajes_clasicos",
    "rondas",
    "reintentos",
    "subsistemas_emitidos",
)


def require(condition, message):
    """Las validaciones siguen activas también al ejecutar python -O."""
    if not condition:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def reject_constant(value):
    raise ValueError(f"Constante JSON no finita: {value}")


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, f"Clave JSON repetida: {name}")
        result[name] = value
    return result


def loads(value):
    return json.loads(value, parse_constant=reject_constant, object_pairs_hook=unique_object)


def read_json(path):
    return loads(Path(path).read_text(encoding="utf-8-sig"))


def canonical(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    ).hexdigest()


def key(run):
    return run["escenario"], run["modelo"], run["tecnologia"], run["semilla"]


def normalized(run, classic=False):
    result = {name: value for name, value in run.items() if name not in ("ensayo", "escenario")}
    if classic:
        result["configuracion"] = {
            name: value
            for name, value in run["configuracion"].items()
            if name not in ("preparacion_ps", "medicion_ps")
        }
    return result


def normalized_source_paths(mapping):
    result = {name.replace("\\", "/"): value for name, value in mapping.items()}
    require(len(result) == len(mapping), "Rutas fuente repetidas tras normalizar separadores")
    return result


def safe_relative(root, name):
    path = (root / name.replace("\\", "/")).resolve()
    require(path.is_relative_to(root), f"Ruta fuera de la carpeta declarada: {name}")
    return path


def verify_manifest(folder, repository, expected_code=None):
    manifest_path = folder / "manifest.json"
    manifest = read_json(manifest_path)
    require(
        manifest["sequence"] == "1.3.1" and manifest["unidades"] == "ps",
        f"Versión/unidades inesperadas: {folder}",
    )
    require(
        set(manifest["resultados_sha256"]) == REQUIRED_FILES,
        f"Archivos declarados distintos: {folder}",
    )
    result_hashes = {}
    for name, expected in manifest["resultados_sha256"].items():
        actual = digest(safe_relative(folder, name))
        require(actual == expected, f"Hash de resultado: {folder / name}")
        result_hashes[name] = actual
    code = normalized_source_paths(manifest["codigo_sha256"])
    require(len(code) == 26, f"Se requieren 26 fuentes: {folder}")
    if expected_code is not None:
        require(code == expected_code, f"Fuentes distintas de las referencias: {folder}")
    for name, expected in code.items():
        require(digest(safe_relative(repository, name)) == expected, f"Hash fuente: {name}")
    info = dict(
        ruta=str(folder),
        manifest_sha256=digest(manifest_path),
        resultados_sha256=result_hashes,
        fuentes_verificadas=len(code),
    )
    for name in ("ejecucion.json", "entorno_ejecucion.json"):
        if (folder / name).is_file():
            info[name + "_sha256"] = digest(folder / name)
    return code, info


def trace_signature(events):
    """Separa exclusivamente cinco diagnósticos W; el resto permanece exacto."""
    exact, diagnostics = [], []
    for index, event in enumerate(events):
        if event["evento"] == "w_preparado":
            values = {name: event[name] for name in DIAGNOSTIC_FLOATS}
            require(
                all(type(value) is float and math.isfinite(value) for value in values.values()),
                f"Diagnóstico cuántico no finito/float en evento {index}",
            )
            diagnostics.append(dict(indice=index, valores=values))
            exact.append(
                {name: value for name, value in event.items() if name not in DIAGNOSTIC_FLOATS}
            )
        else:
            exact.append(event)
    return dict(exacto_sha256=canonical(exact), diagnosticos=diagnostics)


def compare_reference_trace(events, reference, case, audit):
    current = trace_signature(events)
    require(
        current["exacto_sha256"] == reference["exacto_sha256"],
        f"Ancla de traza: cambió orden, tiempo o campo no tolerado en {case}",
    )
    require(
        len(current["diagnosticos"]) == len(reference["diagnosticos"]),
        f"Número de diagnósticos en {case}",
    )
    for expected, actual in zip(reference["diagnosticos"], current["diagnosticos"]):
        require(expected["indice"] == actual["indice"], f"Orden de diagnósticos en {case}")
        for field in DIAGNOSTIC_FLOATS:
            old, new = expected["valores"][field], actual["valores"][field]
            audit["valores_comparados"] += 1
            require(
                math.isclose(old, new, rel_tol=0, abs_tol=DIAGNOSTIC_ATOL),
                f"Diagnóstico fuera de tolerancia {case}, evento {actual['indice']}, {field}: {old} / {new}",
            )
            if old != new:
                audit["diferencias_aceptadas"] += 1
                audit["por_campo"][field] = audit["por_campo"].get(field, 0) + 1
                difference = abs(old - new)
                audit["maxima_diferencia_absoluta"] = max(
                    audit["maxima_diferencia_absoluta"], difference
                )
                if len(audit["ejemplos"]) < 20:
                    audit["ejemplos"].append(
                        dict(
                            caso=case,
                            indice=actual["indice"],
                            campo=field,
                            referencia=old,
                            actual=new,
                            diferencia_absoluta=difference,
                        )
                    )


def costs(events):
    """Deriva contadores desde sucesos, independientemente de resultados.costos()."""
    count = Counter(e["evento"] for e in events)
    communications = defaultdict(list)
    for e in events:
        if e["evento"] in ("mensaje", "foton_emitido"):
            communications[(e["fase"], e["sesion"])].append(e["ronda"])
    photons = count["foton_emitido"]
    received = count["foton_recibido"]
    require(photons >= received, "Más subsistemas recibidos que emitidos")
    return dict(
        mensajes_clasicos=count["mensaje"],
        subsistemas_emitidos=photons,
        intercambios_totales=count["mensaje"] + photons,
        subsistemas_recibidos=received,
        subsistemas_perdidos=photons - received,
        bits_clasicos=sum(e["bits"] for e in events if e["evento"] == "mensaje"),
        rondas=sum(max(levels) for levels in communications.values()),
        preparaciones=count["preparacion_programada"],
        estados_w=count["w_preparado"],
        puertas=sum(e.get("puertas", 0) for e in events),
        mediciones=count["medicion"],
        intentos=count["intento"],
        intentos_agotados=count["intento_agotado"],
        preparacion_acumulada_ps=sum(
            e["duracion_ps"] for e in events if e["evento"] == "preparacion_programada"
        ),
        medicion_acumulada_ps=sum(e["duracion_ps"] for e in events if e["evento"] == "medicion"),
        espera_fuente_acumulada_ps=sum(e.get("espera_ps", 0) for e in events),
    )


def single(events, label):
    require(len(events) == 1, f"Se esperaba un evento {label}, recibidos {len(events)}")
    return events[0]


def check_trace(run, events):
    """Comprueba tiempos, almacenamiento, fases, colas, mensajes e intentos."""
    context = f"{key(run)}, ensayo={run['ensayo']}"
    require(
        all(type(e["tiempo_ps"]) is int and e["tiempo_ps"] >= 0 for e in events),
        f"Reloj inválido: {context}",
    )
    for event in events:
        if event["evento"] == "w_preparado":
            require(
                all(
                    type(event[name]) is float and math.isfinite(event[name])
                    for name in DIAGNOSTIC_FLOATS
                ),
                f"Diagnóstico cuántico no finito/float: {context}",
            )
    times = [e["tiempo_ps"] for e in events]
    require(times == sorted(times), f"Traza temporal desordenada: {context}")
    cfg = run["configuracion"]
    derived_costs = costs(events)
    require(run["costos_totales"] == derived_costs, f"Costos totales: {context}")

    # Todo envío remoto tiene exactamente una recepción tras la propagación.
    propagation = round(cfg["distancia_m"] / cfg["velocidad_m_ps"])
    emitted, delivered = Counter(), Counter()
    links = defaultdict(list)
    for e in events:
        if e["evento"] == "mensaje":
            require(e["nodo"] != e["destino"], f"Mensaje local contabilizado: {context}")
            emitted[
                (
                    e["nodo"],
                    e["destino"],
                    e["tipo"],
                    e["sesion"],
                    e["ronda"],
                    e["tiempo_ps"] + propagation,
                )
            ] += 1
            links[(e["nodo"], e["destino"])].append(e)
        elif e["evento"] == "recepcion" and e["emisor"] != e["nodo"]:
            delivered[
                (e["emisor"], e["nodo"], e["tipo"], e["sesion"], e["ronda"], e["tiempo_ps"])
            ] += 1
    require(emitted == delivered, f"Envíos/recepciones clásicos: {context}")
    for messages in links.values():
        previous = 0
        for e in messages:
            duration = math.ceil(e["bits"] * 1e12 / cfg["tasa_clasica_bps"])
            require(e["tiempo_ps"] >= previous + duration, f"Serialización clásica: {context}")
            previous = e["tiempo_ps"]

    attempts = [e for e in events if e["evento"] == "intento"]
    by_attempt = {e["sesion"]: e for e in attempts}
    require(len(by_attempt) == len(attempts), f"Identificador de intento repetido: {context}")
    retries = 0
    groups = defaultdict(list)
    for e in attempts:
        match = ATTEMPT.fullmatch(e["sesion"])
        require(match is not None, f"Identificador de intento inválido: {context}")
        session, position, retry = match.groups()
        retry = int(retry)
        require(retry < cfg["maximo_intentos"], f"Presupuesto excedido: {context}")
        groups[(session, int(position))].append(retry)
        retries += retry > 0
    for retry_numbers in groups.values():
        require(
            retry_numbers == list(range(len(retry_numbers))), f"Secuencia de intentos: {context}"
        )
    exhausted = [e for e in events if e["evento"] == "intento_agotado"]
    exhausted_keys = [e["sesion"] for e in exhausted]
    require(len(set(exhausted_keys)) == len(exhausted_keys), f"Vencimiento duplicado: {context}")
    selected = {e["sesion"] for e in events if e["evento"] == "seleccionado"}
    require(not selected.intersection(exhausted_keys), f"Intento agotado y elegido: {context}")
    for e in exhausted:
        require(
            e["sesion"] in by_attempt
            and e["tiempo_ps"] == by_attempt[e["sesion"]]["tiempo_ps"] + cfg["espera_intento_ps"],
            f"Vencimiento fuera de plazo: {context}",
        )

    prepared = [e for e in events if e["evento"] == "preparacion_programada"]
    source_free = 0
    completion = {}
    for e in prepared:
        require(e["duracion_ps"] == cfg["preparacion_ps"], f"Costo preparación: {context}")
        start = max(source_free, e["tiempo_ps"])
        require(e["espera_ps"] == start - e["tiempo_ps"], f"Cola de fuente: {context}")
        source_free = start + cfg["preparacion_ps"]
        completion[e["sesion"]] = source_free
    outcomes = [e for e in events if e["evento"] in ("w_preparado", "generacion_fallida")]
    require(
        Counter(e["sesion"] for e in outcomes) == Counter(e["sesion"] for e in prepared),
        f"Resultado de preparaciones programadas: {context}",
    )
    for e in outcomes:
        require(e["tiempo_ps"] == completion[e["sesion"]], f"Fin preparación: {context}")
    photon_emissions = Counter(
        (e["sesion"], e["destino"]) for e in events if e["evento"] == "foton_emitido"
    )
    photon_arrivals = Counter(
        (e["sesion"], e["nodo"]) for e in events if e["evento"] == "foton_recibido"
    )
    expected_photons = Counter()
    for e in outcomes:
        if e["evento"] == "w_preparado":
            candidates = by_attempt[e["sesion"]]["candidatos"]
            require(e["tamano"] == len(candidates), f"Tamaño del recurso W: {context}")
            expected_photons.update((e["sesion"], name) for name in candidates)
    require(photon_emissions == expected_photons, f"Distribución de cada W preparado: {context}")
    require(
        all(n == 1 and photon_emissions[p] == 1 for p, n in photon_arrivals.items()),
        f"Recepción de subsistema no emitido o duplicado: {context}",
    )
    for e in events:
        if e["evento"] in ("medicion", "sorteo"):
            field = "medicion_ps" if e["evento"] == "medicion" else "sorteo_ps"
            require(e["duracion_ps"] == cfg[field], f"Duración local {field}: {context}")
            if field == "sorteo_ps":
                require(
                    e["tiempo_ps"] == by_attempt[e["sesion"]]["tiempo_ps"] + cfg[field],
                    f"Reloj real del sorteo: {context}",
                )
            else:
                ready = [
                    r
                    for r in events
                    if r["evento"] == "recepcion"
                    and r["tipo"] == "READY"
                    and r["sesion"] == e["sesion"]
                    and r["nodo"] == e["nodo"]
                ]
                require(
                    {r["emisor"] for r in ready} == set(by_attempt[e["sesion"]]["candidatos"])
                    and e["tiempo_ps"] == max(r["tiempo_ps"] for r in ready) + cfg[field],
                    f"Reloj real de medición tras READY: {context}",
                )

    role_events = [e for e in events if e["sesion"].startswith("roles")]
    role_selection = [e for e in role_events if e["fase"] == "seleccion"]
    role_establishment = [e for e in role_events if e["fase"] == "roles"]
    if run["modelo"] == "leaderless":
        require(not role_events, f"Roles globales en leaderless: {context}")
        selection_end, start, roles, startup_success = 0, 0, [], True
    else:
        end = single([e for e in role_selection if e["evento"] == "fin_seleccion"], "fin roles")
        selection_end, roles = end["tiempo_ps"], end["elegidos"] or []
        startup_success = bool(roles)
        receipt = single(
            [
                e
                for e in role_events
                if e["evento"] == "recepcion"
                and e["nodo"] == "cliente"
                and e["tipo"] == ("LISTO" if startup_success else "SIN_ROLES")
            ],
            "cierre de arranque",
        )
        start = receipt["tiempo_ps"]
    expected_startup = dict(
        seleccion=costs(role_selection),
        establecimiento=costs(role_establishment),
        seleccion_ps=selection_end,
        establecimiento_ps=start - selection_end,
        total_ps=start,
        roles=roles,
        exito=startup_success,
    )
    require(run["arranque"] == expected_startup, f"Arranque derivado: {context}")

    successes, started, failed_started = 0, 0, 0
    for op in run["operaciones"]:
        session = f"op:{op['id']}"
        own = [e for e in events if e["sesion"] == session or e["sesion"].startswith(session + "/")]
        selection_events = [e for e in own if e["fase"] == "seleccion"]
        write_events = [e for e in own if e["fase"] == "escritura"]
        require(op["costos"] == costs(own), f"Costos operación {session}: {context}")
        require(
            op["seleccion"] == costs(selection_events) and op["escritura"] == costs(write_events),
            f"Costos de fases {session}: {context}",
        )
        if op["inicio_ps"] is None:
            require(
                not startup_success
                and not own
                and not op["exito"]
                and op["fin_ps"] == start
                and op["motivo"] == "seleccion_roles_agotada"
                and op["latencia_ps"] is None
                and op["duracion_observada_ps"] is None
                and op["ejecucion_ps"] is None
                and op["seleccion_ps"] == 0,
                f"Operación sin inicio {session}: {context}",
            )
            continue
        started += 1
        request = single([e for e in own if e["evento"] == "solicitud"], "solicitud")
        receipt = single(
            [
                e
                for e in own
                if e["evento"] == "recepcion"
                and e["nodo"] == "cliente"
                and e["tipo"] in ("CONFIRMAR", "FALLO")
            ],
            "respuesta al cliente",
        )
        final = single([e for e in own if e["evento"] == "finalizacion"], "finalización")
        success = receipt["tipo"] == "CONFIRMAR"
        duration = receipt["tiempo_ps"] - request["tiempo_ps"]
        require(
            op["inicio_ps"] == request["tiempo_ps"]
            and op["receptor"] == request["receptor"]
            and op["fin_ps"] == receipt["tiempo_ps"] == final["tiempo_ps"]
            and op["exito"] == success == final["exito"],
            f"Tiempos de cliente {session}: {context}",
        )
        if run["modelo"] == "leaderless":
            selection_start = single(
                [e for e in selection_events if e["evento"] == "inicio_seleccion"],
                "inicio selección operación",
            )
            selection_finish = single(
                [e for e in selection_events if e["evento"] == "fin_seleccion"],
                "fin selección operación",
            )
            selection_duration = selection_finish["tiempo_ps"] - selection_start["tiempo_ps"]
        else:
            require(not selection_events, f"Selección por escritura con roles: {context}")
            selection_duration = 0
        require(
            op["duracion_observada_ps"] == duration
            and op["latencia_ps"] == (duration if success else None)
            and op["seleccion_ps"] == selection_duration
            and op["ejecucion_ps"] == duration - selection_duration,
            f"Duraciones derivadas {session}: {context}",
        )
        if success:
            expected = cfg["quorum"] if run["modelo"] == "leaderless" else cfg["nodos"]
            require(
                op["motivo"] is None and len(set(op["replicas"])) == expected,
                f"Confirmación sin tamaño requerido: {context}",
            )
            for replica in op["replicas"]:
                require(
                    op["id"] in run["almacenamiento"][replica]["historial"],
                    f"Confirmación sin almacenamiento {session}: {context}",
                )
        else:
            failed_started += 1
            require(op["motivo"] == "seleccion_agotada", f"Motivo de fallo {session}: {context}")
        successes += success
    require(
        run["exitos"] == successes and run["fallos"] == len(run["operaciones"]) - successes,
        f"Éxitos/fallos: {context}",
    )
    amortization = dict(
        operaciones_confirmadas=successes,
        arranque_ps_por_exito=start / successes if successes else None,
        mensajes_por_exito=costs(role_events)["mensajes_clasicos"] / successes
        if successes
        else None,
        rondas_por_exito=costs(role_events)["rondas"] / successes if successes else None,
    )
    require(run["amortizacion"] == amortization, f"Amortización: {context}")
    # Descomposición de costos: arranque más todas las operaciones, incluidos fallos.
    for field, value in derived_costs.items():
        require(
            value
            == expected_startup["seleccion"][field]
            + expected_startup["establecimiento"][field]
            + sum(op["costos"][field] for op in run["operaciones"]),
            f"Conservación de costos {field}: {context}",
        )
    return dict(
        operaciones=len(run["operaciones"]),
        iniciadas=started,
        exitos=successes,
        fallos_sin_inicio=len(run["operaciones"]) - started,
        fallos_iniciados=failed_started,
        reintentos_reales=retries,
        cierre_lote_ps=max(op["fin_ps"] for op in run["operaciones"]),
        arranque_ps=start,
        **derived_costs,
    )


def validate_design(design):
    expected_levels = {
        (p, m) for p in (100_000, 1_000_000, 10_000_000) for m in (10_000, 100_000, 1_000_000)
    }
    cells = design["celdas"]
    require(
        len(cells) == 9 and design["ensayos"] == 2160 and design["operaciones_solicitadas"] == 9180,
        "Diseño distinto del factorial completo",
    )
    require(
        {(c["preparacion_ps"], c["medicion_ps"]) for c in cells} == expected_levels,
        "Niveles factoriales distintos",
    )
    require(len({c["id"] for c in cells}) == 9, "Identificadores de celda repetidos")
    for cell in cells:
        require(
            cell["id"] == f"p{cell['preparacion_ps']}_m{cell['medicion_ps']}"
            and cell["preparacion_us"] == cell["preparacion_ps"] / US
            and cell["medicion_us"] == cell["medicion_ps"] / US,
            "Celda incoherente",
        )
    require(
        design["escenarios"]
        == [
            dict(nombre="ideal_1", escrituras=1, atenuacion_db_m=0),
            dict(nombre="ideal_3", escrituras=3, atenuacion_db_m=0),
            dict(nombre="ideal_10", escrituras=10, atenuacion_db_m=0),
            dict(nombre="perdidas_3", escrituras=3, atenuacion_db_m=0.001),
        ],
        "Escenarios/cargas distintos",
    )
    require(
        tuple(design["modelos"]) == MODELS
        and tuple(design["variantes"]) == VARIANTS
        and design["semillas"] == list(range(1000, 1010)),
        "Mecanismos, variantes o semillas distintos",
    )


def campaign_folders(source, design):
    direct = [source / cell["id"] for cell in design["celdas"]]
    legacy = [source / "datos" / cell["id"] for cell in design["celdas"]]
    direct_present = [path.exists() for path in direct]
    legacy_present = [path.exists() for path in legacy]
    require(
        not (any(direct_present) and any(legacy_present)),
        "Layout ambiguo: hay celdas tanto directas como bajo datos/",
    )
    folders = direct if any(direct_present) else legacy
    require(all(path.is_dir() for path in folders), "Faltan las nueve carpetas de celdas")
    return dict(zip((cell["id"] for cell in design["celdas"]), folders)), (
        "directa" if folders is direct else "datos_legacy"
    )


def trace_records(folder):
    with gzip.open(folder / "eventos.jsonl.gz", "rt", encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            try:
                item = loads(line)
                require(
                    isinstance(item, dict) and isinstance(item["eventos"], list), "Traza inválida"
                )
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(
                    f"{folder / 'eventos.jsonl.gz'}, línea {number}: {error}"
                ) from error
            yield item


def historical_references(repository, complementary):
    references, traces, configurations, metadata = {}, {}, {}, []
    original_code = None
    sources = (
        (
            "originales",
            repository / "versiones/v4_replicacion/resultados/validacion_w_final_20261123",
            {"ideal_1", "ideal_10", "perdidas_3"},
            180,
        ),
        ("complementarios", complementary, {"ideal_3"}, 60),
    )
    for label, folder, scenarios, count in sources:
        code, info = verify_manifest(folder, repository, original_code)
        original_code = code
        runs = read_json(folder / "resultados.json")
        by_id = {r["ensayo"]: r for r in runs}
        require(len(by_id) == len(runs), f"Ensayo histórico repetido: {folder}")
        selected = {key(r): r for r in runs if r["escenario"] in scenarios}
        expected = {
            (scenario, model, variant, seed)
            for scenario in scenarios
            for model in MODELS
            for variant in VARIANTS
            for seed in range(1000, 1010)
        }
        require(
            set(selected) == expected
            and len(selected) == count
            and sum(r["escenario"] in scenarios for r in runs) == count,
            f"Anclas históricas incompletas/repetidas: {folder}",
        )
        for run_key, run in selected.items():
            require(run_key not in references, f"Ancla histórica duplicada: {run_key}")
            references[run_key] = canonical(normalized(run))
            configurations[run_key] = {
                name: value
                for name, value in run["configuracion"].items()
                if name not in ("preparacion_ps", "medicion_ps")
            }
        seen = set()
        for item in trace_records(folder):
            trial = item["ensayo"]
            require(
                trial in by_id and trial not in seen, f"Traza histórica ajena/repetida: {folder}"
            )
            seen.add(trial)
            run = by_id[trial]
            if key(run) in selected:
                # También se comprueba la consistencia funcional de las anclas originales.
                check_trace(run, item["eventos"])
                traces[key(run)] = trace_signature(item["eventos"])
        require(seen == set(by_id), f"Faltan trazas históricas: {folder}")
        metadata.append(dict(tipo=label, anclas=count, **info))
    require(len(references) == len(traces) == 240, "Se requieren 240 anclas históricas")
    return references, traces, configurations, original_code, metadata


def verify_traces(source, design, folders, repository, complementary):
    references, reference_traces, configurations, code, history = historical_references(
        repository, complementary
    )
    classic_runs, classic_traces, cells, dataset = {}, {}, [], {}
    baseline_checks = 0
    diagnostics = dict(
        evento="w_preparado",
        campos=list(DIAGNOSTIC_FLOATS),
        tolerancia_absoluta=DIAGNOSTIC_ATOL,
        tolerancia_relativa=0,
        valores_comparados=0,
        diferencias_aceptadas=0,
        por_campo={},
        maxima_diferencia_absoluta=0,
        ejemplos=[],
    )
    expected = {
        (s["nombre"], model, variant, seed)
        for s in design["escenarios"]
        for model in MODELS
        for variant in VARIANTS
        for seed in design["semillas"]
    }
    scenario_map = {s["nombre"]: s for s in design["escenarios"]}
    for cell in design["celdas"]:
        folder = folders[cell["id"]]
        _, info = verify_manifest(folder, repository, code)
        runs = read_json(folder / "resultados.json")
        by_id = {r["ensayo"]: r for r in runs}
        require(
            len(by_id) == len(runs) == len(expected) and {key(r) for r in runs} == expected,
            f"Diseño incompleto/duplicado: {cell['id']}",
        )
        for run in runs:
            config = run["configuracion"]
            require(
                config["preparacion_ps"] == cell["preparacion_ps"]
                and config["medicion_ps"] == cell["medicion_ps"]
                and config["atenuacion_db_m"] == scenario_map[run["escenario"]]["atenuacion_db_m"]
                and config["sorteo_ps"] == 100_000
                and len(run["operaciones"]) == scenario_map[run["escenario"]]["escrituras"],
                f"Parámetros/carga incorrectos: {cell['id']}, {key(run)}",
            )
            require(
                {
                    name: value
                    for name, value in config.items()
                    if name not in ("preparacion_ps", "medicion_ps")
                }
                == configurations[key(run)],
                f"Cambió otro parámetro: {cell['id']}, {key(run)}",
            )
            if cell["id"] == BASELINE:
                require(
                    canonical(normalized(run)) == references[key(run)], f"Ancla JSON: {key(run)}"
                )
                baseline_checks += 1
            if run["tecnologia"] == "clasico":
                fingerprint = canonical(normalized(run, classic=True))
                require(
                    classic_runs.setdefault(key(run), fingerprint) == fingerprint,
                    f"Control clásico cambió: {cell['id']}, {key(run)}",
                )
        seen, totals = set(), Counter()
        last_result_max, startup_max = 0, 0
        for item in trace_records(folder):
            trial = item["ensayo"]
            require(trial in by_id and trial not in seen, f"Traza ajena/repetida: {folder}")
            seen.add(trial)
            run, events = by_id[trial], item["eventos"]
            derived = check_trace(run, events)
            last_result_max = max(last_result_max, derived["cierre_lote_ps"])
            startup_max = max(startup_max, derived["arranque_ps"])
            totals.update(
                {
                    name: value
                    for name, value in derived.items()
                    if name not in ("cierre_lote_ps", "arranque_ps")
                }
            )
            fingerprint = canonical(events)
            if cell["id"] == BASELINE:
                compare_reference_trace(events, reference_traces[key(run)], key(run), diagnostics)
            if run["tecnologia"] == "clasico":
                require(
                    classic_traces.setdefault(key(run), fingerprint) == fingerprint,
                    f"Traza clásica cambió: {cell['id']}, {key(run)}",
                )
            dataset[(cell["id"],) + key(run)] = dict(run=run, derived=derived)
        require(seen == set(by_id), f"Faltan trazas: {folder}")
        cells.append(
            dict(
                celda=cell["id"],
                ensayos=len(runs),
                totales_derivados=dict(totals),
                maximo_cierre_lote_ps=last_result_max,
                maximo_arranque_ps=startup_max,
                **info,
            )
        )
    require(
        len(dataset) == 2160
        and sum(len(q["run"]["operaciones"]) for q in dataset.values()) == 9180,
        "Total de ensayos/operaciones incorrecto",
    )
    require(
        baseline_checks == 240 and len(classic_runs) == len(classic_traces) == 120,
        "Anclas/controles clásicos incompletos",
    )
    report = dict(
        coinciden=True,
        ensayos_verificados=2160,
        operaciones_verificadas=9180,
        anclas_json_y_traza_coincidentes=baseline_checks,
        diagnosticos_cuanticos=diagnostics,
        controles_clasicos_por_celda=120,
        controles_clasicos_celdas_comparadas=len(cells),
        fuentes_codigo_sha256=code,
        historicos=history,
        celdas=cells,
        comprobaciones=[
            "SHA-256 de archivos experimentales y 26 fuentes",
            "Reloj, propagación y serialización clásicos",
            "Cola y costos de fuente",
            "Intentos, reintentos, plazos y distribución W",
            "Arranque y operaciones desde eventos",
            "Costos totales y por fase; conservación",
            "Confirmaciones y almacenamiento",
            "240 anclas JSON y trazas",
            "120 controles clásicos en las nueve celdas",
        ],
        notas=[
            "No importa SeQUeNCe ni ejecuta simulaciones.",
            "Resultados, tiempos, latencias, orden y contadores se comparan exactamente.",
            "Solo cinco diagnósticos float de w_preparado admiten atol=1e-12 y rtol=0.",
            "No se reutilizan informes anteriores ni el snapshot integridad_antes del layout histórico.",
            "Cierre de lote es máximo fin_ps; no es drenaje de callbacks.",
        ],
    )
    return report, dataset


def statistics(values):
    values = [value for value in values if value is not None]
    return dict(
        n=len(values),
        media=st.mean(values) if values else None,
        de=st.stdev(values) if len(values) > 1 else None,
        minimo=min(values) if values else None,
        maximo=max(values) if values else None,
    )


def build_derived(design, folders, source, dataset):
    """Recalcula las tablas sin importar ni ejecutar el script de análisis."""
    trials, operations, groups, operation_groups = [], [], defaultdict(list), defaultdict(list)
    trial_index = {}
    for cell in design["celdas"]:
        for run_key, item in dataset.items():
            if run_key[0] != cell["id"]:
                continue
            run, derived = item["run"], item["derived"]
            own = run["operaciones"]
            successful = [operation for operation in own if operation["exito"]]
            ended = derived["cierre_lote_ps"]
            complete = len(successful) == len(own)
            has_roles = run["modelo"] != "leaderless"
            roles_established = has_roles and run["arranque"]["exito"]
            row = dict(
                celda=cell["id"],
                preparacion_us=cell["preparacion_ps"] / US,
                medicion_us=cell["medicion_ps"] / US,
                escenario=run["escenario"],
                modelo=run["modelo"],
                tecnologia=run["tecnologia"],
                semilla=run["semilla"],
                ensayo=run["ensayo"],
                solicitadas=len(own),
                exitos=derived["exitos"],
                fallos=len(own) - derived["exitos"],
                lote_completo=complete,
                sin_iniciar=derived["fallos_sin_inicio"],
                fallidas_iniciadas=derived["fallos_iniciados"],
                cierre_us=ended / US,
                lote_confirmado_us=ended / US if complete else None,
                arranque_us=derived["arranque_ps"] / US if has_roles else None,
                seleccion_roles_us=run["arranque"]["seleccion_ps"] / US
                if roles_established
                else None,
                establecimiento_us=run["arranque"]["establecimiento_ps"] / US
                if roles_established
                else None,
                reintentos=derived["reintentos_reales"],
                archivo_resultados=(folders[cell["id"]] / "resultados.json")
                .relative_to(source)
                .as_posix(),
                archivo_trazas=(folders[cell["id"]] / "eventos.jsonl.gz")
                .relative_to(source)
                .as_posix(),
            )
            # Se promedia primero en ps; dividir cada operación antes de promediar
            # puede introducir otro redondeo binario y dejaría de ser el cálculo publicado.
            for metric, field in (
                ("latencia_us", "latencia_ps"),
                ("seleccion_operacion_us", "seleccion_ps"),
                ("escritura_sin_seleccion_us", "ejecucion_ps"),
            ):
                row[metric] = (
                    st.mean(operation[field] for operation in successful) / US
                    if successful
                    else None
                )
            row.update({name: derived[name] for name in run["costos_totales"]})
            trials.append(row)
            trial_index[run_key] = row
            groups[run_key[:4]].append(row)
            for operation in own:
                record = dict(
                    celda=cell["id"],
                    escenario=run["escenario"],
                    modelo=run["modelo"],
                    tecnologia=run["tecnologia"],
                    semilla=run["semilla"],
                    ensayo=run["ensayo"],
                    id=operation["id"],
                    exito=operation["exito"],
                    motivo=operation["motivo"],
                    inicio_ps=operation["inicio_ps"],
                    fin_ps=operation["fin_ps"],
                    latencia_us=operation["latencia_ps"] / US
                    if operation["latencia_ps"] is not None
                    else None,
                    duracion_observada_us=operation["duracion_observada_ps"] / US
                    if operation["duracion_observada_ps"] is not None
                    else None,
                )
                operations.append(record)
                operation_groups[run_key[:4]].append(record)
    summaries, flat_stats = [], []
    for group_key, rows in groups.items():
        group = {
            name: rows[0][name]
            for name in (
                "celda",
                "escenario",
                "modelo",
                "tecnologia",
                "preparacion_us",
                "medicion_us",
            )
        }
        group.update(
            ensayos=len(rows),
            solicitadas=sum(row["solicitadas"] for row in rows),
            exitos=sum(row["exitos"] for row in rows),
            lotes_completos=sum(row["lote_completo"] for row in rows),
            sin_iniciar=sum(row["sin_iniciar"] for row in rows),
            fallidas_iniciadas=sum(row["fallidas_iniciadas"] for row in rows),
            metricas={metric: statistics(row[metric] for row in rows) for metric in METRICS},
        )
        group["metricas"]["latencia_agrupada_us"] = statistics(
            operation["latencia_us"] for operation in operation_groups[group_key]
        )
        summaries.append(group)
        flat = {name: value for name, value in group.items() if name != "metricas"}
        for metric, values in group["metricas"].items():
            flat.update({f"{metric}_{statistic}": value for statistic, value in values.items()})
        flat_stats.append(flat)
    indexed = {
        tuple(group[name] for name in ("celda", "escenario", "modelo", "tecnologia")): group
        for group in summaries
    }
    comparisons, comparison_rows, pairs, changes = [], [], [], []
    for group_key, classic in indexed.items():
        if group_key[-1] != "clasico":
            continue
        hybrid = indexed[group_key[:-1] + ("hibrido",)]
        contrast = {
            name: classic[name]
            for name in ("celda", "escenario", "modelo", "preparacion_us", "medicion_us")
        }
        contrast["metricas"] = {}
        common = {name: value for name, value in contrast.items() if name != "metricas"}
        for metric in COMPARISON_METRICS:
            cm, hm = classic["metricas"][metric]["media"], hybrid["metricas"][metric]["media"]
            delta = hm - cm if cm is not None and hm is not None else None
            differences, complete_differences = [], []
            for seed in design["semillas"]:
                c = trial_index[group_key + (seed,)]
                h = trial_index[group_key[:-1] + ("hibrido", seed)]
                if c[metric] is not None and h[metric] is not None:
                    difference = h[metric] - c[metric]
                    complete = c["lote_completo"] and h["lote_completo"]
                    differences.append(difference)
                    if complete:
                        complete_differences.append(difference)
                    pairs.append(
                        dict(
                            **common,
                            semilla=seed,
                            metrica=metric,
                            clasico=c[metric],
                            hibrido=h[metric],
                            diferencia=difference,
                            ambos_lotes_completos=complete,
                        )
                    )
            values = dict(
                clasico_media=cm,
                hibrido_media=hm,
                delta_media=delta,
                delta_pct=100 * delta / cm if delta is not None and cm else None,
                diferencias_por_semilla=statistics(differences),
                diferencias_ambos_lotes_completos=statistics(complete_differences),
            )
            contrast["metricas"][metric] = values
            comparison_rows.append(
                dict(
                    **common,
                    metrica=metric,
                    clasico_media=cm,
                    hibrido_media=hm,
                    diferencia_media=delta,
                    diferencia_pct=values["delta_pct"],
                    pares_disponibles=len(differences),
                    pares_lotes_completos=len(complete_differences),
                )
            )
        comparisons.append(contrast)
    for group_key, group in indexed.items():
        reference = indexed[(BASELINE,) + group_key[1:]]
        for metric in COMPARISON_METRICS:
            current, previous = (
                group["metricas"][metric]["media"],
                reference["metricas"][metric]["media"],
            )
            changes.append(
                dict(
                    **{
                        name: group[name]
                        for name in (
                            "celda",
                            "escenario",
                            "modelo",
                            "tecnologia",
                            "preparacion_us",
                            "medicion_us",
                        )
                    },
                    metrica=metric,
                    media=current,
                    referencia_media=previous,
                    cambio=current - previous
                    if current is not None and previous is not None
                    else None,
                    cambio_pct=100 * (current - previous) / previous
                    if current is not None and previous
                    else None,
                )
            )
    inversions = {
        metric: [
            dict(
                celda=contrast["celda"],
                escenario=contrast["escenario"],
                modelo=contrast["modelo"],
                diferencia_us=contrast["metricas"][metric]["delta_media"],
            )
            for contrast in comparisons
            if contrast["escenario"].startswith("ideal")
            and contrast["metricas"][metric]["delta_media"] is not None
            and contrast["metricas"][metric]["delta_media"] < 0
        ]
        for metric in ("latencia_us", "cierre_us")
    }
    ideal_failures = sum(row["fallos"] for row in trials if row["escenario"].startswith("ideal"))
    summary = dict(
        diseno=design,
        grupos=summaries,
        contrastes=comparisons,
        conclusiones=dict(inversiones_ideales=inversions, fallos_ideales=ideal_failures),
    )
    tables = {
        "ensayos_trazables.csv": (
            trials,
            ("celda", "escenario", "modelo", "tecnologia", "semilla"),
        ),
        "operaciones_trazables.csv": (
            operations,
            ("celda", "escenario", "modelo", "tecnologia", "semilla", "id"),
        ),
        "estadisticos_216_condiciones.csv": (
            flat_stats,
            ("celda", "escenario", "modelo", "tecnologia"),
        ),
        "contrastes_hibrido_clasico.csv": (
            comparison_rows,
            ("celda", "escenario", "modelo", "metrica"),
        ),
        "contrastes_por_semilla.csv": (
            pairs,
            ("celda", "escenario", "modelo", "semilla", "metrica"),
        ),
        "cambios_respecto_referencia.csv": (
            changes,
            ("celda", "escenario", "modelo", "tecnologia", "metrica"),
        ),
    }
    return summary, tables, indexed


class ExactAudit:
    """Igualdad exacta; conversión de representación solo al leer CSV."""

    def __init__(self):
        self.checked = 0
        self.failures = []
        self.path_adaptations = 0

    def check(self, actual, expected, context, csv_value=False):
        self.checked += 1
        original = actual
        try:
            if csv_value:
                if expected is None:
                    actual = None if actual == "" else actual
                elif type(expected) is bool:
                    require(actual in ("True", "False"), "Booleano CSV inválido")
                    actual = actual == "True"
                elif type(expected) is int:
                    actual = int(actual)
                elif type(expected) is float:
                    actual = float(actual)
                    require(math.isfinite(actual), "Float CSV no finito")
            ok = type(actual) is type(expected) and actual == expected
        except (TypeError, ValueError):
            ok = False
        if not ok:
            self.failures.append(dict(contexto=context, publicado=original, recalculado=expected))

    def tree(self, actual, expected, context):
        if isinstance(expected, dict):
            if not isinstance(actual, dict):
                self.check(actual, expected, context)
                return
            self.check(sorted(actual), sorted(expected), context + "/claves")
            for name, value in expected.items():
                if name in actual:
                    self.tree(actual[name], value, context + "/" + name)
        elif isinstance(expected, list):
            if not isinstance(actual, list):
                self.check(actual, expected, context)
                return
            self.check(len(actual), len(expected), context + "/longitud")
            for index, (observed, value) in enumerate(zip(actual, expected)):
                self.tree(observed, value, context + "/" + str(index))
        else:
            self.check(actual, expected, context)


def index_records(rows, names, context):
    indexed = {}
    for row in rows:
        record_key = tuple(row[name] for name in names)
        require(record_key not in indexed, f"Fila duplicada en {context}: {record_key}")
        indexed[record_key] = row
    return indexed


def locate_csv(analysis, name):
    candidates = [analysis / "tablas" / name, analysis / name]
    found = [path for path in candidates if path.is_file()]
    require(len(found) == 1, f"Se requiere un solo {name} en --analisis o --analisis/tablas")
    return found[0]


def compare_path(audit, actual, expected, source, context):
    """Acepta separadores nativos y el traslado documentado datos/celda → celda."""
    normalized = actual.replace("\\", "/")
    expected_normalized = expected.replace("\\", "/")
    physical = Path(normalized)
    if physical.is_absolute():
        matches = physical.resolve() == (source / expected_normalized).resolve()
    else:
        parts = normalized.removeprefix("./").split("/")
        expected_parts = expected_normalized.split("/")
        if parts and parts[0] == "datos":
            parts = parts[1:]
        if expected_parts and expected_parts[0] == "datos":
            expected_parts = expected_parts[1:]
        matches = parts == expected_parts and len(parts) == 2
    if matches and normalized != expected_normalized:
        audit.path_adaptations += 1
    audit.check(matches, True, context)


def verify_statistics(analysis, source, design, folders, dataset):
    expected, tables, indexed = build_derived(design, folders, source, dataset)
    audit = ExactAudit()
    summary_path = analysis / "resumen.json"
    published = read_json(summary_path)
    audit.check(sorted(published), sorted(expected), "resumen.json/claves")
    audit.tree(published.get("diseno"), expected["diseno"], "resumen.json/diseno")
    for name, keys in (
        ("grupos", ("celda", "escenario", "modelo", "tecnologia")),
        ("contrastes", ("celda", "escenario", "modelo")),
    ):
        actual_index = index_records(published[name], keys, f"resumen.json/{name}")
        expected_index = index_records(expected[name], keys, f"derivado/{name}")
        audit.check(sorted(actual_index), sorted(expected_index), f"resumen.json/{name}/claves")
        for record_key, value in expected_index.items():
            if record_key in actual_index:
                audit.tree(actual_index[record_key], value, f"resumen.json/{name}/{record_key}")
    audit.tree(published["conclusiones"], expected["conclusiones"], "resumen.json/conclusiones")
    file_hashes, table_reports = {"resumen.json": digest(summary_path)}, []
    for name, (expected_rows, keys) in tables.items():
        path = locate_csv(analysis, name)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            require(
                reader.fieldnames is not None
                and len(reader.fieldnames) == len(set(reader.fieldnames)),
                f"Cabecera CSV ausente/repetida: {path}",
            )
            actual_rows = list(reader)
        expected_fields = set(expected_rows[0])
        audit.check(sorted(reader.fieldnames), sorted(expected_fields), f"{name}/columnas")
        require(expected_fields.issubset(reader.fieldnames), f"Faltan columnas en {path}")
        # Los identificadores enteros no se comparan como texto, pero jamás se
        # redondean: int('1000.1') produce un error y no una semilla válida.
        for row in actual_rows:
            require(
                None not in row and all(value is not None for value in row.values()),
                f"Número de columnas inválido: {path}",
            )
            for integer_key in ("semilla", "id"):
                if integer_key in keys:
                    row[integer_key] = int(row[integer_key])
        actual_index = index_records(actual_rows, keys, str(path))
        expected_index = index_records(expected_rows, keys, "derivado/" + name)
        audit.check(sorted(actual_index), sorted(expected_index), f"{name}/filas")
        for record_key, value in expected_index.items():
            if record_key not in actual_index:
                continue
            row = actual_index[record_key]
            for field, expected_value in value.items():
                context = f"{name}/{record_key}/{field}"
                if field in ("archivo_resultados", "archivo_trazas"):
                    compare_path(audit, row[field], expected_value, source, context)
                else:
                    audit.check(
                        row[field],
                        expected_value,
                        context,
                        csv_value=field not in ("semilla", "id"),
                    )
        relative = path.relative_to(analysis).as_posix()
        file_hashes[relative] = digest(path)
        table_reports.append(
            dict(
                archivo=relative,
                filas_publicadas=len(actual_rows),
                filas_recalculadas=len(expected_rows),
                sha256=file_hashes[relative],
            )
        )
    signs = {}
    for metric in ("latencia_us", "cierre_us"):
        count = Counter()
        for contrast in expected["contrastes"]:
            if contrast["escenario"].startswith("ideal"):
                delta = contrast["metricas"][metric]["delta_media"]
                if delta is not None:
                    count[
                        "hibrida_mayor"
                        if delta > 0
                        else "hibrida_menor"
                        if delta < 0
                        else "iguales"
                    ] += 1
        signs[metric] = dict(count)
    ranges, trajectories = sensitivity_ranges_and_trajectories(indexed, dataset)
    metadata_path = analysis / "metadatos.json"
    if metadata_path.is_file():
        file_hashes["metadatos.json"] = digest(metadata_path)
    return dict(
        coinciden=not audit.failures,
        comprobaciones_exactas=audit.checked,
        errores=len(audit.failures),
        ejemplos_errores=audit.failures[:30],
        ensayos=len(dataset),
        operaciones=len(tables["operaciones_trazables.csv"][0]),
        condiciones=len(expected["grupos"]),
        contrastes=len(expected["contrastes"]),
        contrastes_metricas=len(tables["contrastes_hibrido_clasico.csv"][0]),
        contrastes_por_semilla=len(tables["contrastes_por_semilla.csv"][0]),
        archivos_analisis_sha256=file_hashes,
        tablas=table_reports,
        rutas_csv_normalizadas_o_adaptadas=audit.path_adaptations,
        metadatos_solo_huella=metadata_path.is_file(),
        signos_comparacion_ideal=signs,
        fallos_ideales=expected["conclusiones"]["fallos_ideales"],
        rangos_entre_nueve_celdas=ranges,
        cambios_trayectorias_frente_base=trajectories,
        definiciones=[
            "Estadísticas y seis CSV recalculados desde resultados y eventos funcionalmente comprobados.",
            "Comparación numérica exacta, sin tolerancia en tiempos, latencias, contadores ni derivados.",
            "Media de medias por ensayo; cada media temporal promedia ps y luego convierte a microsegundos.",
            "DE muestral entre ensayos; latencia agrupada por operación lleva denominador independiente.",
            "Arranque incluye fallos; subfases solo arranques exitosos; leaderless no aplica.",
            "Cierre es máximo fin_ps; lote confirmado exige todas las operaciones exitosas.",
            "Pares por semilla y subconjunto de ambos lotes completos se comprueban por separado.",
            "Rutas CSV se comprueban por celda/archivo; se admite traslado entre layout directo y datos/.",
            "metadatos.json se identifica por SHA-256; su contenido no sustituye verificaciones.",
        ],
    )


def sensitivity_ranges_and_trajectories(indexed, dataset):
    ranges, trajectories = [], []
    resource_fields = (
        "mensajes_clasicos",
        "rondas",
        "subsistemas_emitidos",
        "subsistemas_recibidos",
        "subsistemas_perdidos",
        "preparaciones",
        "estados_w",
        "mediciones",
        "reintentos",
        "intentos_agotados",
    )
    for scenario in SCENARIOS:
        for model in MODELS:
            conditions = [
                group
                for group_key, group in indexed.items()
                if group_key[1:] == (scenario, model, "hibrido")
            ]
            extents = dict(
                escenario=scenario, modelo=model, conteos_por_celda={}, medias_por_celda={}
            )
            for field in ("exitos", "lotes_completos", "sin_iniciar", "fallidas_iniciadas"):
                values = [group[field] for group in conditions]
                extents["conteos_por_celda"][field] = [min(values), max(values)]
            for metric in ("arranque_us", "latencia_us", "cierre_us", *resource_fields):
                values = [
                    group["metricas"][metric]["media"]
                    for group in conditions
                    if group["metricas"][metric]["media"] is not None
                ]
                extents["medias_por_celda"][metric] = [min(values), max(values)] if values else None
            ranges.append(extents)
            trajectory = Counter()
            for run_key, item in dataset.items():
                if run_key[0] == BASELINE or run_key[1:4] != (scenario, model, "hibrido"):
                    continue
                current, previous = item["run"], dataset[(BASELINE,) + run_key[1:]]["run"]
                require(
                    len(current["operaciones"]) == len(previous["operaciones"]),
                    f"Carga distinta en trayectoria: {run_key}",
                )
                membership, order, outcome = False, False, False
                trajectory["pares_ensayos"] += 1
                for new, old in zip(current["operaciones"], previous["operaciones"]):
                    require(new["id"] == old["id"], f"Orden/ID de operación distinto: {run_key}")
                    changed_membership = set(new.get("replicas", [])) != set(
                        old.get("replicas", [])
                    )
                    changed_order = new.get("replicas", []) != old.get("replicas", [])
                    changed_success = new["exito"] != old["exito"]
                    trajectory["operaciones_comparadas"] += 1
                    trajectory["operaciones_con_cambio_membresia"] += changed_membership
                    trajectory["operaciones_con_cambio_orden"] += changed_order
                    trajectory["operaciones_con_cambio_exito"] += changed_success
                    membership |= changed_membership
                    order |= changed_order
                    outcome |= changed_success
                trajectory["ensayos_con_cambio_membresia"] += membership
                trajectory["ensayos_con_cambio_orden"] += order
                trajectory["ensayos_con_cambio_exito"] += outcome
                trajectory["ensayos_con_cambio_roles"] += (
                    current["arranque"]["roles"] != previous["arranque"]["roles"]
                )
            trajectories.append(dict(escenario=scenario, modelo=model, **trajectory))
    return ranges, trajectories


def validate_output(path, repository, source, analysis):
    original = Path(path).expanduser()
    require(
        not original.exists() and not original.is_symlink(), f"El informe ya existe: {original}"
    )
    destination = original.resolve()
    protected = (
        source,
        analysis,
        repository / "versiones",
        repository / "reproducibilidad",
        repository / "referencias",
    )
    for folder in protected:
        require(
            not destination.is_relative_to(folder.resolve()),
            f"Salida dentro de una entrada protegida: {folder}",
        )
    for parent in destination.parents:
        require(
            not parent.exists() or parent.is_dir(),
            f"Un componente de salida no es un directorio: {parent}",
        )
    return destination


def error_report(error):
    return dict(coinciden=False, error_tipo=type(error).__name__, error=str(error))


def input_hashes(source, trace_report, analysis, statistics_report):
    """Recoge lo realmente comprobado, sin adoptar afirmaciones de informes previos."""
    paths = {source / "diseno.json": digest(source / "diseno.json")}
    if trace_report.get("coinciden"):
        for folder in trace_report["historicos"] + trace_report["celdas"]:
            root = Path(folder["ruta"])
            paths[root / "manifest.json"] = folder["manifest_sha256"]
            for name, sha256 in folder["resultados_sha256"].items():
                paths[root / name] = sha256
    for name, sha256 in statistics_report.get("archivos_analisis_sha256", {}).items():
        paths[analysis / name] = sha256
    return paths


def create_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fuente",
        type=Path,
        required=True,
        help="campaña completa con diseno.json y nueve carpetas de celdas (o datos/celda)",
    )
    parser.add_argument(
        "--analisis",
        type=Path,
        required=True,
        help="carpeta de análisis nuevo con resumen.json y seis CSV directos o en tablas/",
    )
    parser.add_argument(
        "--repositorio",
        type=Path,
        default=REPOSITORIO_PREDETERMINADO,
        help="raíz con las 26 fuentes y las referencias; por defecto la raíz relativa al script",
    )
    parser.add_argument(
        "--referencia-complementaria",
        type=Path,
        help="carpeta explícita con complementarios; por defecto REPOSITORIO/reproducibilidad/datos",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help="JSON nuevo; por defecto REPOSITORIO/resultados_reproducidos/verificacion_sensibilidad_TIMESTAMP.json",
    )
    return parser


def main(argv=None):
    parser = create_parser()
    args = parser.parse_args(argv)
    try:
        repository = args.repositorio.expanduser().resolve()
        source = args.fuente.expanduser().resolve()
        analysis = args.analisis.expanduser().resolve()
        require(
            repository.is_dir() and source.is_dir() and analysis.is_dir(),
            "Repositorio, fuente y análisis deben ser carpetas existentes",
        )
        complementary = (
            (args.referencia_complementaria or repository / "reproducibilidad/datos")
            .expanduser()
            .resolve()
        )
        design = read_json(source / "diseno.json")
        validate_design(design)
        folders, layout = campaign_folders(source, design)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        destination = validate_output(
            args.salida
            or repository / "resultados_reproducidos" / f"verificacion_sensibilidad_{stamp}.json",
            repository,
            source,
            analysis,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    report = dict(
        coinciden=False,
        fecha_utc=datetime.now(timezone.utc).isoformat(),
        verificador_sha256=digest(Path(__file__)),
        fuentes=dict(
            repositorio=str(repository),
            fuente=str(source),
            analisis=str(analysis),
            estructura_campana=layout,
            diseno_sha256=digest(source / "diseno.json"),
            referencia_original=str(
                repository / "versiones/v4_replicacion/resultados/validacion_w_final_20261123"
            ),
            referencia_complementaria=str(complementary),
            referencia_complementaria_explicita=args.referencia_complementaria is not None,
        ),
        muestras=dict(
            celdas_previstas=len(design["celdas"]),
            ensayos_previstos=design["ensayos"],
            operaciones_previstas=design["operaciones_solicitadas"],
        ),
    )
    dataset = None
    try:
        report["comprobacion_trazas"], dataset = verify_traces(
            source, design, folders, repository, complementary
        )
    except Exception as error:
        report["comprobacion_trazas"] = error_report(error)
    if dataset is None:
        report["estadisticos"] = dict(
            coinciden=False,
            ejecutado=False,
            motivo="No se recalcula el análisis sin una comprobación funcional completa de las entradas",
        )
    else:
        report["muestras"].update(
            celdas_verificadas=len(folders),
            ensayos_verificados=len(dataset),
            operaciones_verificadas=sum(
                len(item["run"]["operaciones"]) for item in dataset.values()
            ),
        )
        try:
            report["estadisticos"] = verify_statistics(analysis, source, design, folders, dataset)
            report["estadisticos"]["ejecutado"] = True
        except Exception as error:
            report["estadisticos"] = dict(ejecutado=True, **error_report(error))
    try:
        paths = input_hashes(
            source, report["comprobacion_trazas"], analysis, report["estadisticos"]
        )
        if report["comprobacion_trazas"].get("coinciden"):
            for name, expected in report["comprobacion_trazas"]["fuentes_codigo_sha256"].items():
                paths[safe_relative(repository, name)] = expected
        changed = [str(path) for path, expected in paths.items() if digest(path) != expected]
        report["fuentes"]["archivos_entrada_sha256"] = {
            str(path): value for path, value in paths.items()
        }
        report["fuentes"]["entradas_sin_cambios_durante_verificacion"] = not changed
        report["fuentes"]["entradas_alteradas_durante_verificacion"] = changed
        report["coinciden"] = (
            report["comprobacion_trazas"].get("coinciden", False)
            and report["estadisticos"].get("coinciden", False)
            and not changed
        )
    except Exception as error:
        report["fuentes"]["error_integridad_final"] = error_report(error)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(
        json.dumps(
            dict(
                coinciden=report["coinciden"],
                salida=str(destination),
                trazas=report["comprobacion_trazas"].get("coinciden", False),
                estadisticos=report["estadisticos"].get("coinciden", False),
            ),
            ensure_ascii=False,
        )
    )
    return 0 if report["coinciden"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
