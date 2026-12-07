"""Recalcula la sensibilidad desde JSON y trazas, sin ejecutar simulaciones.

Uso: python reproducibilidad/scripts/analizar_sensibilidad.py --fuente CARPETA
La fuente contiene diseno.json y nueve celdas; se detecta también el formato
histórico datos/<celda>. Solo se escribe en una carpeta de salida nueva.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import importlib.metadata as md
import json
import platform
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
US = 1_000_000
REFERENCIA = "p1000000_m100000"
MODELOS = ("lider_unico", "multilider", "leaderless")
VARIANTES = ("clasico", "hibrido")
ESCENARIOS = {"ideal_1": 1, "ideal_3": 3, "ideal_10": 10, "perdidas_3": 3}
METRICAS = (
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
METRICAS_CONTRASTE = (
    "latencia_us",
    "arranque_us",
    "cierre_us",
    "lote_confirmado_us",
    "mensajes_clasicos",
    "rondas",
    "reintentos",
    "subsistemas_emitidos",
)


def leer_json(path):
    def rechazar_constante(value):
        raise ValueError(f"Número JSON no finito en {path}: {value}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=rechazar_constante)


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def relativa_segura(name):
    """Acepta separadores de ambos sistemas y rechaza rutas fuera del árbol."""
    if not isinstance(name, str):
        raise ValueError(f"Ruta de manifiesto inválida: {name!r}")
    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)
    if (
        not normalized
        or path.is_absolute()
        or ":" in normalized
        or ".." in path.parts
        or "." in normalized.split("/")
    ):
        raise ValueError(f"Ruta de manifiesto no relativa: {name!r}")
    return path.as_posix()


def archivo_interno(base, name):
    path = (base / relativa_segura(name)).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise ValueError(f"Archivo ausente o fuera de {base}: {name}")
    return path


def validar_diseno(design):
    expected = {(p, m) for p in (100_000, US, 10 * US) for m in (10_000, 100_000, US)}
    cells = design["celdas"]
    if len(cells) != 9 or len({c["id"] for c in cells}) != 9:
        raise ValueError("El diseño debe contener nueve celdas distintas")
    if {(c["preparacion_ps"], c["medicion_ps"]) for c in cells} != expected:
        raise ValueError("La preparación/medición debe formar el factorial 3 × 3 original")
    for c in cells:
        p, m = c["preparacion_ps"], c["medicion_ps"]
        if c["id"] != f"p{p}_m{m}" or c["preparacion_us"] != p / US or c["medicion_us"] != m / US:
            raise ValueError(f"Identificador o unidades de celda incorrectos: {c}")
    if set(design["modelos"]) != set(MODELOS) or len(design["modelos"]) != 3:
        raise ValueError("El diseño debe contener los tres mecanismos originales")
    if set(design["variantes"]) != set(VARIANTES) or len(design["variantes"]) != 2:
        raise ValueError("El diseño debe contener las dos variantes originales")
    if design["semillas"] != list(range(1000, 1010)):
        raise ValueError("Se requieren las diez semillas 1000–1009")
    scenarios = design["escenarios"]
    if len(scenarios) != 4 or {s["nombre"]: s["escrituras"] for s in scenarios} != ESCENARIOS:
        raise ValueError("Los escenarios/cargas no corresponden al barrido original")
    for s in scenarios:
        if s["atenuacion_db_m"] != (0.001 if s["nombre"] == "perdidas_3" else 0):
            raise ValueError(f"Atenuación distinta de la original: {s}")
    if design["ensayos"] != 2160 or design["operaciones_solicitadas"] != 9180:
        raise ValueError("El diseño debe especificar 2160 ensayos y 9180 operaciones")


def preverificar(fuente, repositorio):
    """Valida todos los hashes antes de procesar resultados o crear la salida."""
    design_path = archivo_interno(fuente, "diseno.json")
    design = leer_json(design_path)
    validar_diseno(design)
    direct = all((fuente / c["id"]).is_dir() for c in design["celdas"])
    legacy = all((fuente / "datos" / c["id"]).is_dir() for c in design["celdas"])
    if direct == legacy:
        raise ValueError("Se requiere una sola estructura completa: <celda> o datos/<celda>")
    datos = fuente if direct else fuente / "datos"
    input_hashes = {"diseno.json": sha(design_path)}
    code_hashes = None
    folders = {}
    for cell in design["celdas"]:
        folder = (datos / cell["id"]).resolve()
        if not folder.is_relative_to(fuente):
            raise ValueError(f"Celda fuera de la fuente: {folder}")
        folders[cell["id"]] = folder
        manifest_path = archivo_interno(folder, "manifest.json")
        manifest = leer_json(manifest_path)
        input_hashes[manifest_path.relative_to(fuente).as_posix()] = sha(manifest_path)
        results = manifest["resultados_sha256"]
        normalized_results = {relativa_segura(k): v for k, v in results.items()}
        if (
            len(normalized_results) != len(results)
            or not {"resultados.json", "eventos.jsonl.gz"} <= normalized_results.keys()
        ):
            raise ValueError(f"Manifiesto de resultados incompleto o duplicado: {manifest_path}")
        for name, expected_hash in normalized_results.items():
            path = archivo_interno(folder, name)
            actual = sha(path)
            if actual != expected_hash:
                raise ValueError(f"SHA-256 de resultados distinto: {path}")
            input_hashes[path.relative_to(fuente).as_posix()] = actual
        sources = manifest["codigo_sha256"]
        normalized_sources = {relativa_segura(k): v for k, v in sources.items()}
        if len(normalized_sources) != len(sources) or len(normalized_sources) != 26:
            raise ValueError(f"Se requieren las 26 fuentes originales: {manifest_path}")
        if code_hashes is None:
            code_hashes = normalized_sources
            for name, expected_hash in code_hashes.items():
                if sha(archivo_interno(repositorio, name)) != expected_hash:
                    raise ValueError(f"Fuente distinta del código v4 original: {name}")
        elif normalized_sources != code_hashes:
            raise ValueError(f"Las celdas no declaran las mismas fuentes: {manifest_path}")
    return (
        design,
        folders,
        dict(
            ruta=str(fuente),
            estructura="directa" if direct else "datos_legacy",
            archivos_sha256=input_hashes,
            codigo_sha256=code_hashes,
            manifiestos_verificados=9,
        ),
    )


def estadistica(values):
    a = [x for x in values if x is not None]
    return dict(
        n=len(a),
        media=st.mean(a) if a else None,
        de=st.stdev(a) if len(a) > 1 else None,
        minimo=min(a) if a else None,
        maximo=max(a) if a else None,
    )


def cargar_ensayos(design, folders, fuente):
    trials, ops = [], []
    expected_keys = {
        (s, m, t, seed)
        for s in ESCENARIOS
        for m in MODELOS
        for t in VARIANTES
        for seed in design["semillas"]
    }
    for cell in design["celdas"]:
        folder = folders[cell["id"]]
        raw = leer_json(folder / "resultados.json")
        traces = {}
        with gzip.open(folder / "eventos.jsonl.gz", "rt", encoding="utf-8") as f:
            for line in f:
                trace = json.loads(line)
                if trace["ensayo"] in traces:
                    raise ValueError(f"Traza duplicada en {cell['id']}: {trace['ensayo']}")
                traces[trace["ensayo"]] = trace["eventos"]
        if len(raw) != 240 or len(traces) != 240 or {r["ensayo"] for r in raw} != set(traces):
            raise ValueError(f"Se requieren 240 JSON y trazas distintos y emparejados: {folder}")
        seen = set()
        for r in raw:
            key = r["escenario"], r["modelo"], r["tecnologia"], r["semilla"]
            if key in seen or key not in expected_keys:
                raise ValueError(f"Ensayo duplicado o fuera del diseño: {cell['id']}, {key}")
            seen.add(key)
            operations = r["operaciones"]
            if len(operations) != ESCENARIOS[r["escenario"]] or len(
                {o["id"] for o in operations}
            ) != len(operations):
                raise ValueError(f"Operaciones ausentes o duplicadas: {cell['id']}, {key}")
            if any(type(o["exito"]) is not bool for o in operations):
                raise ValueError(f"Éxito debe ser booleano: {cell['id']}, {key}")
            successful = [o for o in operations if o["exito"]]
            if r["exitos"] != len(successful) or r["fallos"] != len(operations) - len(successful):
                raise ValueError(f"Contadores de éxito/fallo incoherentes: {cell['id']}, {key}")
            if any(o["latencia_ps"] is not None for o in operations if not o["exito"]):
                raise ValueError(
                    f"Una operación fallida no puede aportar latencia: {cell['id']}, {key}"
                )
            cfg = r["configuracion"]
            if (
                cfg["preparacion_ps"] != cell["preparacion_ps"]
                or cfg["medicion_ps"] != cell["medicion_ps"]
            ):
                raise ValueError(f"Costos temporales distintos del diseño: {cell['id']}, {key}")
            events = traces[r["ensayo"]]
            ended = max(o["fin_ps"] for o in operations)
            retry = sum(
                e["evento"] == "intento" and int(e["sesion"].rsplit("/i", 1)[1]) > 0 for e in events
            )
            row = dict(
                celda=cell["id"],
                preparacion_us=cell["preparacion_us"],
                medicion_us=cell["medicion_us"],
                escenario=r["escenario"],
                modelo=r["modelo"],
                tecnologia=r["tecnologia"],
                semilla=r["semilla"],
                ensayo=r["ensayo"],
                solicitadas=len(operations),
                exitos=r["exitos"],
                fallos=r["fallos"],
                lote_completo=r["fallos"] == 0,
                sin_iniciar=sum(o["inicio_ps"] is None for o in operations),
                fallidas_iniciadas=sum(
                    o["inicio_ps"] is not None and not o["exito"] for o in operations
                ),
                cierre_us=ended / US,
                lote_confirmado_us=ended / US if r["fallos"] == 0 else None,
                arranque_us=r["arranque"]["total_ps"] / US if r["modelo"] != "leaderless" else None,
                seleccion_roles_us=r["arranque"]["seleccion_ps"] / US
                if r["modelo"] != "leaderless" and r["arranque"]["exito"]
                else None,
                establecimiento_us=r["arranque"]["establecimiento_ps"] / US
                if r["modelo"] != "leaderless" and r["arranque"]["exito"]
                else None,
                reintentos=retry,
                archivo_resultados=(folder.relative_to(fuente) / "resultados.json").as_posix(),
                archivo_trazas=(folder.relative_to(fuente) / "eventos.jsonl.gz").as_posix(),
            )
            for name, field in (
                ("latencia_us", "latencia_ps"),
                ("seleccion_operacion_us", "seleccion_ps"),
                ("escritura_sin_seleccion_us", "ejecucion_ps"),
            ):
                row[name] = st.mean(o[field] for o in successful) / US if successful else None
            row.update(r["costos_totales"])
            trials.append(row)
            for o in operations:
                ops.append(
                    dict(
                        celda=cell["id"],
                        escenario=r["escenario"],
                        modelo=r["modelo"],
                        tecnologia=r["tecnologia"],
                        semilla=r["semilla"],
                        ensayo=r["ensayo"],
                        id=o["id"],
                        exito=o["exito"],
                        motivo=o["motivo"],
                        inicio_ps=o["inicio_ps"],
                        fin_ps=o["fin_ps"],
                        latencia_us=o["latencia_ps"] / US if o["latencia_ps"] is not None else None,
                        duracion_observada_us=o["duracion_observada_ps"] / US
                        if o["duracion_observada_ps"] is not None
                        else None,
                    )
                )
        if seen != expected_keys:
            raise ValueError(f"Faltan condiciones/semillas en {folder}")
    if len(trials) != 2160 or len(ops) != 9180:
        raise ValueError(f"Totales incorrectos: {len(trials)} ensayos, {len(ops)} operaciones")
    return trials, ops


def calcular_resumen(design, trials, ops):
    groups, opgroups = defaultdict(list), defaultdict(list)

    def key(r):
        return r["celda"], r["escenario"], r["modelo"], r["tecnologia"]

    for r in trials:
        groups[key(r)].append(r)
    for o in ops:
        opgroups[key(o)].append(o)
    summaries, flat = [], []
    for k, rows in groups.items():
        first = rows[0]
        g = {
            name: first[name]
            for name in (
                "celda",
                "escenario",
                "modelo",
                "tecnologia",
                "preparacion_us",
                "medicion_us",
            )
        }
        g.update(
            ensayos=len(rows),
            solicitadas=sum(r["solicitadas"] for r in rows),
            exitos=sum(r["exitos"] for r in rows),
            lotes_completos=sum(r["lote_completo"] for r in rows),
            sin_iniciar=sum(r["sin_iniciar"] for r in rows),
            fallidas_iniciadas=sum(r["fallidas_iniciadas"] for r in rows),
            metricas={name: estadistica(r[name] for r in rows) for name in METRICAS},
        )
        g["metricas"]["latencia_agrupada_us"] = estadistica(o["latencia_us"] for o in opgroups[k])
        summaries.append(g)
        f = {a: b for a, b in g.items() if a != "metricas"}
        for name, values in g["metricas"].items():
            f.update({f"{name}_{stat}": x for stat, x in values.items()})
        flat.append(f)
    if len(summaries) != 216 or any(g["ensayos"] != 10 for g in summaries):
        raise ValueError("Se requieren 216 condiciones con diez réplicas cada una")
    indexed = {key(g): g for g in summaries}
    trial_index = {key(r) + (r["semilla"],): r for r in trials}
    comparisons, comparison_rows, paired_rows = [], [], []
    for k, c in indexed.items():
        if k[-1] != "clasico":
            continue
        h = indexed[k[:-1] + ("hibrido",)]
        contrast = {
            n: c[n] for n in ("celda", "escenario", "modelo", "preparacion_us", "medicion_us")
        }
        contrast["metricas"] = {}
        for metric in METRICAS_CONTRASTE:
            cm, hm = c["metricas"][metric]["media"], h["metricas"][metric]["media"]
            delta = hm - cm if cm is not None and hm is not None else None
            ds, complete_ds = [], []
            for seed in design["semillas"]:
                a = trial_index[k + (seed,)]
                b = trial_index[k[:-1] + ("hibrido", seed)]
                if a[metric] is not None and b[metric] is not None:
                    ds.append(b[metric] - a[metric])
                    if a["lote_completo"] and b["lote_completo"]:
                        complete_ds.append(b[metric] - a[metric])
                    paired_rows.append(
                        dict(
                            **{n: contrast[n] for n in contrast if n != "metricas"},
                            semilla=seed,
                            metrica=metric,
                            clasico=a[metric],
                            hibrido=b[metric],
                            diferencia=b[metric] - a[metric],
                            ambos_lotes_completos=a["lote_completo"] and b["lote_completo"],
                        )
                    )
            v = dict(
                clasico_media=cm,
                hibrido_media=hm,
                delta_media=delta,
                delta_pct=100 * delta / cm if delta is not None and cm else None,
                diferencias_por_semilla=estadistica(ds),
                diferencias_ambos_lotes_completos=estadistica(complete_ds),
            )
            contrast["metricas"][metric] = v
            comparison_rows.append(
                dict(
                    **{n: contrast[n] for n in contrast if n != "metricas"},
                    metrica=metric,
                    clasico_media=cm,
                    hibrido_media=hm,
                    diferencia_media=delta,
                    diferencia_pct=v["delta_pct"],
                    pares_disponibles=len(ds),
                    pares_lotes_completos=len(complete_ds),
                )
            )
        comparisons.append(contrast)
    sensitivity = []
    for g in summaries:
        reference = indexed[(REFERENCIA, g["escenario"], g["modelo"], g["tecnologia"])]
        for metric in METRICAS_CONTRASTE:
            actual = g["metricas"][metric]["media"]
            original = reference["metricas"][metric]["media"]
            sensitivity.append(
                dict(
                    celda=g["celda"],
                    escenario=g["escenario"],
                    modelo=g["modelo"],
                    tecnologia=g["tecnologia"],
                    preparacion_us=g["preparacion_us"],
                    medicion_us=g["medicion_us"],
                    metrica=metric,
                    media=actual,
                    referencia_media=original,
                    cambio=actual - original
                    if actual is not None and original is not None
                    else None,
                    cambio_pct=100 * (actual - original) / original
                    if actual is not None and original
                    else None,
                )
            )
    ideal = [c for c in comparisons if c["escenario"].startswith("ideal")]
    numeric_checks = dict(
        inversiones_ideales={
            metric: [
                dict(
                    celda=c["celda"],
                    escenario=c["escenario"],
                    modelo=c["modelo"],
                    diferencia_us=c["metricas"][metric]["delta_media"],
                )
                for c in ideal
                if c["metricas"][metric]["delta_media"] is not None
                and c["metricas"][metric]["delta_media"] < 0
            ]
            for metric in ("latencia_us", "cierre_us")
        },
        fallos_ideales=sum(
            g["solicitadas"] - g["exitos"] for g in summaries if g["escenario"].startswith("ideal")
        ),
    )
    data = dict(
        diseno=design, grupos=summaries, contrastes=comparisons, conclusiones=numeric_checks
    )
    tables = {
        "ensayos_trazables.csv": trials,
        "operaciones_trazables.csv": ops,
        "estadisticos_216_condiciones.csv": flat,
        "contrastes_hibrido_clasico.csv": comparison_rows,
        "contrastes_por_semilla.csv": paired_rows,
        "cambios_respecto_referencia.csv": sensitivity,
    }
    return data, tables


def validar_salida(salida, fuente, repositorio):
    salida = salida.resolve()
    if salida.exists():
        raise ValueError(f"La salida debe ser una carpeta nueva: {salida}")
    protected = [fuente] + [
        repositorio / name for name in ("versiones", "reproducibilidad", "dependencias", ".git")
    ]
    for path in protected:
        path = path.resolve()
        if salida.is_relative_to(path) or path.is_relative_to(salida):
            raise ValueError(f"La salida se solapa con una ruta protegida: {path}")
    return salida


def export_csv(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def escribir_json(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def analizar(fuente, salida=None, repositorio=ROOT):
    fuente, repositorio = Path(fuente).resolve(), Path(repositorio).resolve()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    salida = validar_salida(
        Path(salida)
        if salida is not None
        else repositorio / "resultados_reproducidos" / f"analisis_sensibilidad_{stamp}",
        fuente,
        repositorio,
    )
    design, folders, provenance = preverificar(fuente, repositorio)
    trials, ops = cargar_ensayos(design, folders, fuente)
    data, tables = calcular_resumen(design, trials, ops)
    # Revalidar la instantánea antes de publicar archivos derivados.
    for name, expected in provenance["archivos_sha256"].items():
        if sha(archivo_interno(fuente, name)) != expected:
            raise ValueError(f"La fuente cambió durante el análisis: {name}")
    for name, expected in provenance["codigo_sha256"].items():
        if sha(archivo_interno(repositorio, name)) != expected:
            raise ValueError(f"El código fuente cambió durante el análisis: {name}")
    packages = {}
    for name in ("sequence", "numpy", "scipy", "qutip", "qutip-qip", "matplotlib"):
        try:
            packages[name] = md.version(name)
        except md.PackageNotFoundError:
            packages[name] = None
    metadata = dict(
        fecha_utc=datetime.now(timezone.utc).isoformat(),
        analizador_sha256=sha(Path(__file__)),
        fuente=provenance,
        repositorio=str(repositorio),
        conteos=dict(
            celdas=9,
            ensayos=len(trials),
            operaciones=len(ops),
            condiciones=len(data["grupos"]),
            contrastes=len(data["contrastes"]),
            filas_csv={name: len(rows) for name, rows in tables.items()},
        ),
        entorno=dict(
            python=sys.version,
            plataforma=platform.platform(),
            ejecutable=sys.executable,
            paquetes=packages,
        ),
        simulaciones_ejecutadas=False,
    )
    salida.mkdir(parents=True, exist_ok=False)
    (salida / "tablas").mkdir()
    for name, rows in tables.items():
        export_csv(salida / "tablas" / name, rows)
    escribir_json(salida / "resumen.json", data)
    escribir_json(salida / "metadatos.json", metadata)
    return dict(
        salida=str(salida),
        resumen=str(salida / "resumen.json"),
        **metadata["conteos"],
        simulaciones_ejecutadas=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fuente", type=Path, required=True, help="Carpeta con diseno.json y nueve celdas"
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help="Carpeta nueva; por defecto resultados_reproducidos/analisis_sensibilidad_TIMESTAMP",
    )
    parser.add_argument(
        "--repositorio",
        type=Path,
        default=ROOT,
        help="Repositorio cuyas 26 fuentes v4 se comprueban",
    )
    args = parser.parse_args()
    try:
        result = analizar(args.fuente, args.salida, args.repositorio)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
