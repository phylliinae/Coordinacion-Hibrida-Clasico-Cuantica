"""Análisis descriptivo reproducible de la campaña definitiva W, sin importar SeQUeNCe."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import platform
import statistics as st
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parent
MODELOS = ("lider_unico", "multilider", "leaderless")
TECNOLOGIAS = ("clasico", "hibrido")
ESCENARIOS_BASE = ("ideal_1", "ideal_10", "conflictos_10", "perdidas_3", "fallo_fuente")
ESCENARIOS_COMPLEMENTARIOS = ("ideal_3", "perdidas_3_un_intento")
ESCENARIOS = (
    "ideal_1",
    "ideal_3",
    "ideal_10",
    "conflictos_10",
    "perdidas_3_un_intento",
    "perdidas_3",
    "fallo_fuente",
)
NOMBRES = {"lider_unico": "Líder único", "multilider": "Multilíder", "leaderless": "Leaderless"}
CORTOS = {"lider_unico": "LU", "multilider": "ML", "leaderless": "LL"}
ETIQUETAS = {
    "ideal_1": "Ideal: 1 op.",
    "ideal_3": "Ideal: 3 op.",
    "ideal_10": "Ideal: 10 op.",
    "conflictos_10": "Conflictos: 10",
    "perdidas_3_un_intento": "Pérdidas: 1 intento",
    "perdidas_3": "Pérdidas: 3 intentos",
    "fallo_fuente": "Fallo fuente",
}
COLORES = {"clasico": "#3279B7", "hibrido": "#9973BD"}
US = 1000000.0


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stats(values):
    a = [float(x) for x in values if x is not None]
    return dict(
        n=len(a),
        media=st.mean(a) if a else None,
        de=st.stdev(a) if len(a) > 1 else None,
        mediana=st.median(a) if a else None,
        minimo=min(a) if a else None,
        maximo=max(a) if a else None,
    )


def agregar(row, nombre, values):
    row.update({nombre + "_" + k: v for k, v in stats(values).items()})


def guardar_csv(path, rows):
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys((k for row in rows for k in row)))
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def close(a, b):
    return math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-06)


def analizar(fuente, salida, complementaria=None):
    fuentes = [("original_20261123", fuente, ESCENARIOS_BASE, 300, 1500)]
    if complementaria is not None:
        fuentes.append(("complementos", complementaria, ESCENARIOS_COMPLEMENTARIOS, 120, 360))
    comprobaciones = {
        "origen": str(fuente.resolve()),
        "resultados": [],
        "codigo": [],
        "fuentes_inspeccionadas": [],
    }
    runs, trace = ([], {})
    codigo_referencia = None
    for origen, carpeta, esperados, n_ensayos, n_operaciones in fuentes:
        manifest = json.loads((carpeta / "manifest.json").read_text(encoding="utf-8"))
        registro = dict(
            origen=origen,
            ruta=str(carpeta.resolve()),
            ensayos=n_ensayos,
            operaciones=n_operaciones,
            escenarios=list(esperados),
            resultados=[],
        )
        for nombre, huella in manifest["resultados_sha256"].items():
            ok = digest(carpeta / nombre) == huella
            item = {"origen": origen, "archivo": nombre, "sha256": huella, "coincide": ok}
            comprobaciones["resultados"].append(item)
            registro["resultados"].append(item)
            if not ok:
                raise ValueError(f"Integridad de resultados ({origen}): {nombre}")
        codigo_manifest = normalizar_huellas(manifest["codigo_sha256"])
        if codigo_referencia is None:
            codigo_referencia = codigo_manifest
            for nombre, huella in codigo_referencia.items():
                p = ROOT / Path(nombre.replace("\\", "/"))
                ok = digest(p) == huella
                comprobaciones["codigo"].append(
                    {"archivo": nombre, "sha256": huella, "coincide": ok}
                )
                if not ok:
                    raise ValueError(f"Integridad del código: {nombre}")
        elif not codigo_manifest == codigo_referencia:
            raise ValueError(
                "Las campañas no identifican exactamente los mismos archivos y huellas de código"
            )
        registro["codigo_identico_al_original"] = True
        entorno = carpeta / "entorno_ejecucion.json"
        if entorno.exists():
            registro["entorno_ejecucion_sha256"] = digest(entorno)
            registro["entorno_ejecucion"] = json.loads(entorno.read_text(encoding="utf-8"))
        locales = json.loads((carpeta / "resultados.json").read_text(encoding="utf-8"))
        if not len(locales) == n_ensayos:
            raise ValueError((origen, len(locales), n_ensayos))
        if not sum((len(r["operaciones"]) for r in locales)) == n_operaciones:
            raise ValueError(
                "Comprobación incumplida: sum((len(r['operaciones']) for r in locales)) == n_operaciones"
            )
        if not len({r["ensayo"] for r in locales}) == n_ensayos:
            raise ValueError(
                "Comprobación incumplida: len({r['ensayo'] for r in locales}) == n_ensayos"
            )
        if not {r["escenario"] for r in locales} == set(esperados):
            raise ValueError(
                "Comprobación incumplida: {r['escenario'] for r in locales} == set(esperados)"
            )
        ids = {}
        for r in locales:
            local = r["ensayo"]
            global_id = len(runs)
            ids[local] = global_id
            r.update(origen=origen, ensayo_origen=local, ensayo=global_id)
            runs.append(r)
        vistos = set()
        with gzip.open(carpeta / "eventos.jsonl.gz", "rt", encoding="utf-8") as f:
            for line in f:
                t = json.loads(line)
                local = t["ensayo"]
                if not (local in ids and local not in vistos):
                    raise ValueError((origen, local))
                vistos.add(local)
                attempts = [e for e in t["eventos"] if e["evento"] == "intento"]
                datos = Counter((e["evento"] for e in t["eventos"]))
                datos["reintentos_reales"] = sum(
                    (int(e["sesion"].rsplit("/i", 1)[1]) > 0 for e in attempts)
                )
                trace[ids[local]] = datos
        if not vistos == set(ids):
            raise ValueError("Comprobación incumplida: vistos == set(ids)")
        comprobaciones["fuentes_inspeccionadas"].append(registro)
    escenarios = tuple((e for e in ESCENARIOS if any((r["escenario"] == e for r in runs))))
    if not len(runs) == (420 if complementaria is not None else 300):
        raise ValueError(
            "Comprobación incumplida: len(runs) == (420 if complementaria is not None else 300)"
        )
    if not len({r["ensayo"] for r in runs}) == len(runs) == len(trace):
        raise ValueError(
            "Comprobación incumplida: len({r['ensayo'] for r in runs}) == len(runs) == len(trace)"
        )
    grupos = defaultdict(list)
    resumen, operaciones = ([], [])
    for r in runs:
        key = (r["escenario"], r["modelo"], r["tecnologia"])
        grupos[key].append(r)
        config, arr, cost, ops = (
            r["configuracion"],
            r["arranque"],
            r["costos_totales"],
            r["operaciones"],
        )
        ns = sum((o["exito"] for o in ops))
        if not (ns == r["exitos"] and len(ops) - ns == r["fallos"]):
            raise ValueError(
                "Comprobación incumplida: ns == r['exitos'] and len(ops) - ns == r['fallos']"
            )
        if not trace[r["ensayo"]]["mensaje"] == cost["mensajes_clasicos"]:
            raise ValueError(
                "Comprobación incumplida: trace[r['ensayo']]['mensaje'] == cost['mensajes_clasicos']"
            )
        if not trace[r["ensayo"]]["foton_emitido"] == cost["subsistemas_emitidos"]:
            raise ValueError(
                "Comprobación incumplida: trace[r['ensayo']]['foton_emitido'] == cost['subsistemas_emitidos']"
            )
        if not trace[r["ensayo"]]["intento"] == cost["intentos"]:
            raise ValueError(
                "Comprobación incumplida: trace[r['ensayo']]['intento'] == cost['intentos']"
            )
        if not trace[r["ensayo"]]["intento_agotado"] == cost["intentos_agotados"]:
            raise ValueError(
                "Comprobación incumplida: trace[r['ensayo']]['intento_agotado'] == cost['intentos_agotados']"
            )
        if (
            not cost["subsistemas_emitidos"]
            == cost["subsistemas_recibidos"] + cost["subsistemas_perdidos"]
        ):
            raise ValueError(
                "Comprobación incumplida: cost['subsistemas_emitidos'] == cost['subsistemas_recibidos'] + cost['subsistemas_perdidos']"
            )
        for campo in ("mensajes_clasicos", "subsistemas_emitidos", "rondas", "intentos"):
            partes = (
                arr["seleccion"][campo]
                + arr["establecimiento"][campo]
                + sum((o["costos"][campo] for o in ops))
            )
            if not partes == cost[campo]:
                raise ValueError((r["ensayo"], campo, partes, cost[campo]))
        lat = [o["latencia_ps"] / US for o in ops if o["exito"]]
        row = dict(
            ensayo=r["ensayo"],
            origen=r["origen"],
            ensayo_origen=r["ensayo_origen"],
            escenario=r["escenario"],
            modelo=r["modelo"],
            tecnologia=r["tecnologia"],
            semilla=r["semilla"],
            solicitadas=len(ops),
            iniciadas=sum((o["inicio_ps"] is not None for o in ops)),
            exitos=ns,
            fallos=len(ops) - ns,
            arranque_exitoso=arr["exito"],
            arranque_us=arr["total_ps"] / US,
            seleccion_roles_us=arr["seleccion_ps"] / US,
            comunicacion_postseleccion_us=arr["establecimiento_ps"] / US,
            latencia_media_exitos_us=st.mean(lat) if lat else None,
            arranque_asignado_por_exito_us=arr["total_ps"] / US / ns if ns else None,
            latencia_mas_arranque_asignado_us=st.mean(lat) + arr["total_ps"] / US / ns
            if ns
            else None,
            lote_hasta_ultimo_resultado_us=max((o["fin_ps"] for o in ops)) / US,
            reintentos_reales=trace[r["ensayo"]]["reintentos_reales"],
            generaciones_fallidas=trace[r["ensayo"]]["generacion_fallida"],
            **cost,
            **config,
        )
        resumen.append(row)
        for o in ops:
            if o["exito"]:
                if not (o["latencia_ps"] is not None and o["inicio_ps"] is not None):
                    raise ValueError(
                        "Comprobación incumplida: o['latencia_ps'] is not None and o['inicio_ps'] is not None"
                    )
                if not close(o["latencia_ps"], o["seleccion_ps"] + o["ejecucion_ps"]):
                    raise ValueError(
                        "Comprobación incumplida: close(o['latencia_ps'], o['seleccion_ps'] + o['ejecucion_ps'])"
                    )
                if not close(o["latencia_ps"], o["fin_ps"] - o["inicio_ps"]):
                    raise ValueError(
                        "Comprobación incumplida: close(o['latencia_ps'], o['fin_ps'] - o['inicio_ps'])"
                    )
                if not len(set(o["replicas"])) == (
                    config["quorum"] if r["modelo"] == "leaderless" else config["nodos"]
                ):
                    raise ValueError(
                        "Comprobación incumplida: len(set(o['replicas'])) == (config['quorum'] if r['modelo'] == 'leaderless' else config['nodos'])"
                    )
                for n in o["replicas"]:
                    if o["id"] not in r["almacenamiento"][n]["historial"]:
                        raise ValueError(
                            "Comprobación incumplida: o['id'] in r['almacenamiento'][n]['historial']"
                        )
            elif o["latencia_ps"] is not None:
                raise ValueError("Comprobación incumplida: o['latencia_ps'] is None")
            operaciones.append(
                dict(
                    ensayo=r["ensayo"],
                    origen=r["origen"],
                    ensayo_origen=r["ensayo_origen"],
                    escenario=r["escenario"],
                    modelo=r["modelo"],
                    tecnologia=r["tecnologia"],
                    semilla=r["semilla"],
                    id=o["id"],
                    exito=o["exito"],
                    iniciada=o["inicio_ps"] is not None,
                    motivo=o["motivo"],
                    receptor=o["receptor"],
                    latencia_us=o["latencia_ps"] / US if o["latencia_ps"] is not None else None,
                    duracion_observada_us=o["duracion_observada_ps"] / US
                    if o["duracion_observada_ps"] is not None
                    else None,
                    seleccion_us=o["seleccion_ps"] / US if o["inicio_ps"] is not None else None,
                    escritura_us=o["ejecucion_ps"] / US if o["ejecucion_ps"] is not None else None,
                    **o["costos"],
                )
            )
    if not sum((len(r["operaciones"]) for r in runs)) == (
        1860 if complementaria is not None else 1500
    ):
        raise ValueError(
            "Comprobación incumplida: sum((len(r['operaciones']) for r in runs)) == (1860 if complementaria is not None else 1500)"
        )
    if not len(grupos) == (42 if complementaria is not None else 30):
        raise ValueError(
            "Comprobación incumplida: len(grupos) == (42 if complementaria is not None else 30)"
        )
    ensayop = {r["ensayo"]: r for r in resumen}
    statsgrupos, fases, comparaciones, fallos, recursos = ([], [], [], [], [])
    for key, rr in grupos.items():
        esc, modelo, tec = key
        seeds = sorted((r["semilla"] for r in rr))
        if not seeds == list(range(1000, 1010)):
            raise ValueError((key, seeds))
        op = [o for r in rr for o in r["operaciones"]]
        exitos = [o for o in op if o["exito"]]
        obs = [o for o in op if o["inicio_ps"] is not None]
        er = [ensayop[r["ensayo"]] for r in rr]
        s = dict(
            escenario=esc,
            modelo=modelo,
            tecnologia=tec,
            ensayos=len(rr),
            solicitadas=len(op),
            iniciadas=len(obs),
            exitos=len(exitos),
            fallos=len(op) - len(exitos),
            fallos_sin_inicio=len(op) - len(obs),
            ensayos_con_exitos=sum((bool(r["exitos"]) for r in rr)),
            ensayos_completos=sum((r["fallos"] == 0 for r in rr)),
            proporcion_exitos=len(exitos) / len(op),
        )
        agregar(s, "latencia_operaciones_us", [o["latencia_ps"] / US for o in exitos])
        agregar(s, "latencia_medias_ensayo_us", [e["latencia_media_exitos_us"] for e in er])
        agregar(s, "seleccion_operacion_exitosa_us", [o["seleccion_ps"] / US for o in exitos])
        agregar(s, "escritura_operacion_exitosa_us", [o["ejecucion_ps"] / US for o in exitos])
        agregar(
            s,
            "duracion_fallida_iniciada_us",
            [o["duracion_observada_ps"] / US for o in obs if not o["exito"]],
        )
        for campo in (
            "arranque_us",
            "seleccion_roles_us",
            "comunicacion_postseleccion_us",
            "lote_hasta_ultimo_resultado_us",
            "reintentos_reales",
            "generaciones_fallidas",
            "arranque_asignado_por_exito_us",
            "latencia_mas_arranque_asignado_us",
        ):
            agregar(s, campo, [e[campo] for e in er])
        for campo in rr[0]["costos_totales"]:
            agregar(s, campo, [r["costos_totales"][campo] for r in rr])
        statsgrupos.append(s)
        for fase in (
            "seleccion_inicial",
            "establecimiento_o_cierre",
            "seleccion_operaciones",
            "escrituras",
        ):
            costes = [
                r["arranque"]["seleccion"]
                if fase == "seleccion_inicial"
                else r["arranque"]["establecimiento"]
                if fase == "establecimiento_o_cierre"
                else {
                    k: sum(
                        (
                            o["seleccion" if fase == "seleccion_operaciones" else "escritura"][k]
                            for o in r["operaciones"]
                        )
                    )
                    for k in r["costos_totales"]
                }
                for r in rr
            ]
            f = dict(escenario=esc, modelo=modelo, tecnologia=tec, fase=fase, ensayos=len(rr))
            for campo in costes[0]:
                agregar(f, campo, [c[campo] for c in costes])
            fases.append(f)
        motives = Counter(((o["motivo"], o["inicio_ps"] is not None) for o in op if not o["exito"]))
        for (motivo, iniciada), cuenta in motives.items():
            fallos.append(
                dict(
                    escenario=esc,
                    modelo=modelo,
                    tecnologia=tec,
                    motivo=motivo,
                    operacion_iniciada=iniciada,
                    operaciones=cuenta,
                )
            )
        if tec == "hibrido":
            re = dict(escenario=esc, modelo=modelo, ensayos=len(rr))
            for campo in (
                "preparaciones",
                "estados_w",
                "subsistemas_emitidos",
                "subsistemas_recibidos",
                "subsistemas_perdidos",
                "mediciones",
                "intentos",
                "intentos_agotados",
            ):
                agregar(re, campo, [r["costos_totales"][campo] for r in rr])
                re[campo + "_total"] = sum((r["costos_totales"][campo] for r in rr))
            for campo in ("reintentos_reales", "generaciones_fallidas"):
                agregar(re, campo, [e[campo] for e in er])
                re[campo + "_total"] = sum((e[campo] for e in er))
            recursos.append(re)
    index = {(s["escenario"], s["modelo"], s["tecnologia"]): s for s in statsgrupos}
    campos = (
        "latencia_operaciones_us_media",
        "arranque_us_media",
        "mensajes_clasicos_media",
        "rondas_media",
        "lote_hasta_ultimo_resultado_us_media",
        "latencia_mas_arranque_asignado_us_media",
    )
    for esc in escenarios:
        for modelo in MODELOS:
            c, h = (index[esc, modelo, "clasico"], index[esc, modelo, "hibrido"])
            for campo in campos:
                cv, hv = (c[campo], h[campo])
                comparaciones.append(
                    dict(
                        escenario=esc,
                        modelo=modelo,
                        indicador=campo,
                        clasico=cv,
                        hibrido=hv,
                        diferencia_absoluta=hv - cv if cv is not None and hv is not None else None,
                        diferencia_porcentual=100 * (hv - cv) / cv
                        if cv not in (None, 0) and hv is not None
                        else None,
                    )
                )
    tablas = salida / "tablas"
    guardar_csv(tablas / "ensayos_procesados.csv", resumen)
    guardar_csv(tablas / "operaciones_procesadas.csv", operaciones)
    guardar_csv(tablas / "estadisticos_por_grupo.csv", statsgrupos)
    guardar_csv(tablas / "costos_por_fase.csv", fases)
    guardar_csv(tablas / "comparaciones_clasico_hibrido.csv", comparaciones)
    guardar_csv(tablas / "fallos_por_motivo.csv", fallos)
    guardar_csv(tablas / "recursos_y_reintentos.csv", recursos)
    controles = []
    if complementaria is not None:
        por_condicion = {
            (r["escenario"], r["modelo"], r["tecnologia"], r["semilla"]): r for r in runs
        }
        contrastes = (
            ("ideal_3", "perdidas_3", "atenuacion_db_m"),
            ("perdidas_3_un_intento", "perdidas_3", "maximo_intentos"),
        )
        indicadores = (
            ("proporcion_exitos", "proporción de escrituras confirmadas", "proporción"),
            (
                "latencia_operaciones_us_media",
                "latencia de escrituras exitosas",
                "µs/escritura exitosa",
            ),
            ("arranque_us_media", "arranque, incluido el fallido", "µs/ensayo"),
            ("mensajes_clasicos_media", "mensajes clásicos", "envíos/ensayo"),
            ("subsistemas_emitidos_media", "subsistemas emitidos", "subsistemas/ensayo"),
            ("rondas_media", "rondas acumuladas", "rondas/ensayo"),
            ("reintentos_reales_media", "reintentos reales", "reintentos/ensayo"),
        )
        for base, contraste, variable in contrastes:
            for modelo in MODELOS:
                for tec in TECNOLOGIAS:
                    for semilla in range(1000, 1010):
                        rb = por_condicion[base, modelo, tec, semilla]
                        rc = por_condicion[contraste, modelo, tec, semilla]
                        cb, cc = (dict(rb["configuracion"]), dict(rc["configuracion"]))
                        cb.pop(variable)
                        cc.pop(variable)
                        if not cb == cc:
                            raise ValueError((base, contraste, modelo, tec, semilla))
                        if not len(rb["operaciones"]) == len(rc["operaciones"]) == 3:
                            raise ValueError(
                                "Comprobación incumplida: len(rb['operaciones']) == len(rc['operaciones']) == 3"
                            )
                        if tec == "clasico":
                            for campo in (
                                "arranque",
                                "operaciones",
                                "exitos",
                                "fallos",
                                "costos_totales",
                                "amortizacion",
                                "almacenamiento",
                            ):
                                if not rb[campo] == rc[campo]:
                                    raise ValueError(
                                        (
                                            "Control clásico cambió",
                                            base,
                                            contraste,
                                            modelo,
                                            semilla,
                                            campo,
                                        )
                                    )
                    sb, sc = (index[base, modelo, tec], index[contraste, modelo, tec])
                    for campo, indicador, unidad in indicadores:
                        bv, cv = (sb[campo], sc[campo])
                        controles.append(
                            dict(
                                escenario_base=base,
                                escenario_contraste=contraste,
                                parametro_modificado=variable,
                                modelo=modelo,
                                tecnologia=tec,
                                indicador=indicador,
                                unidad=unidad,
                                ensayos_base=sb["ensayos"],
                                ensayos_contraste=sc["ensayos"],
                                solicitadas_base=sb["solicitadas"],
                                solicitadas_contraste=sc["solicitadas"],
                                exitos_base=sb["exitos"],
                                exitos_contraste=sc["exitos"],
                                valor_base=bv,
                                valor_contraste=cv,
                                diferencia_absoluta=cv - bv
                                if bv is not None and cv is not None
                                else None,
                                diferencia_puntos_porcentuales=100 * (cv - bv)
                                if campo == "proporcion_exitos"
                                else None,
                                diferencia_porcentual=100 * (cv - bv) / bv
                                if bv not in (None, 0) and cv is not None
                                else None,
                            )
                        )
        for r in runs:
            if r["escenario"] == "perdidas_3_un_intento":
                if not trace[r["ensayo"]]["reintentos_reales"] == 0:
                    raise ValueError(
                        "Comprobación incumplida: trace[r['ensayo']]['reintentos_reales'] == 0"
                    )
        comprobaciones["controles_misma_carga_y_parametros"] = True
        comprobaciones["clasico_identico_en_controles_por_semilla"] = True
        guardar_csv(tablas / "comparaciones_escenarios_controlados.csv", controles)
    parametros = []
    for esc in escenarios:
        rr = [r for r in runs if r["escenario"] == esc]
        configs = {json.dumps(r["configuracion"], sort_keys=True) for r in rr}
        if not len(configs) == 1:
            raise ValueError("Comprobación incumplida: len(configs) == 1")
        cargas = {len(r["operaciones"]) for r in rr}
        if not len(cargas) == 1:
            raise ValueError("Comprobación incumplida: len(cargas) == 1")
        parametros.append(
            dict(
                escenario=esc,
                ensayos=len(rr),
                semillas="1000..1009",
                escrituras_por_ensayo=cargas.pop(),
                intervalo_entre_solicitudes_ps=0,
                conflictos=esc == "conflictos_10",
                **rr[0]["configuracion"],
            )
        )
    guardar_csv(tablas / "condiciones_experimentales.csv", parametros)
    comprobaciones["conteos"] = dict(
        ensayos=len(runs),
        operaciones=len(operaciones),
        exitos=sum((o["exito"] for o in operaciones)),
        fallos=sum((not o["exito"] for o in operaciones)),
        fallos_sin_inicio=sum((not o["iniciada"] for o in operaciones)),
        fallos_iniciados=sum((o["iniciada"] and (not o["exito"]) for o in operaciones)),
        reintentos_reales=sum((e["reintentos_reales"] for e in resumen)),
    )
    comprobaciones["contabilidad_fases_y_trazas"] = True
    comprobaciones["confirmaciones_con_historial"] = True
    comprobaciones["ensayos_complementarios_analizados"] = 120 if complementaria is not None else 0
    comprobaciones["campana_complementaria"] = (
        "Analizados 120 registros complementarios con código y trazas verificados; este script no ejecuta simulaciones."
        if complementaria is not None
        else "No se incorporó una campaña complementaria."
    )
    return (runs, index, resumen, operaciones, recursos, comprobaciones)


def _generar_graficos(salida, index, ensayos, operaciones, recursos):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.patches import Patch

    escenarios = [e for e in ESCENARIOS if (e, MODELOS[0], TECNOLOGIAS[0]) in index]
    complementos = "perdidas_3_un_intento" in escenarios
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.titlesize": 12,
            "axes.labelsize": 10,
            "savefig.facecolor": "white",
        }
    )
    dest = salida / "graficos"
    dest.mkdir(parents=True, exist_ok=True)

    def guardar(fig, nombre):
        fig.savefig(dest / (nombre + ".png"), bbox_inches="tight", dpi=155)
        plt.close(fig)

    labels = [
        CORTOS[m] + "\n" + ("Clásico" if t == "clasico" else "Híbrido W")
        for m in MODELOS
        for t in TECNOLOGIAS
    ]
    colores = [COLORES[t] for m in MODELOS for t in TECNOLOGIAS]
    fig, ax = plt.subplots(figsize=(11, 5.2))
    x = np.arange(6)
    bases = np.zeros(6)
    segmentos = [
        [
            index["ideal_1", m, t]["seleccion_roles_us_media"]
            + index["ideal_1", m, t]["seleccion_operacion_exitosa_us_media"]
            for m in MODELOS
            for t in TECNOLOGIAS
        ],
        [
            index["ideal_1", m, t]["comunicacion_postseleccion_us_media"]
            for m in MODELOS
            for t in TECNOLOGIAS
        ],
        [
            index["ideal_1", m, t]["escritura_operacion_exitosa_us_media"]
            for m in MODELOS
            for t in TECNOLOGIAS
        ],
    ]
    for vals, hatch in zip(segmentos, ("///", "..", "")):
        ax.bar(x, vals, bottom=bases, color=colores, edgecolor="white", hatch=hatch, width=0.68)
        bases += vals
    for xi, y in zip(x, bases):
        ax.text(xi, y + 2, f"{y:.1f}", ha="center", fontsize=10)
    ax.set(
        xticks=x,
        xticklabels=labels,
        ylabel="Tiempo virtual desde el inicio (µs)",
        ylim=(0, max(bases) * 1.22),
        title="Una escritura sin pérdidas: selección, establecimiento y escritura",
    )
    ax.legend(
        handles=[
            Patch(facecolor="#eeeeee", hatch="///", label="Selección"),
            Patch(facecolor="#eeeeee", hatch="..", label="Establecimiento de roles"),
            Patch(facecolor="#eeeeee", label="Escritura"),
        ],
        loc="upper left",
        frameon=False,
    )
    fig.text(
        0.5,
        0.01,
        "N = 5; Q = 3; K = 2; 10 semillas. LU: líder único; ML: multilíder; LL: leaderless.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    guardar(fig, "01_tiempos_ideal_1")
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.9), sharey=True)
    condiciones_amortizadas = (
        ("ideal_1", "ideal_3", "ideal_10") if complementos else ("ideal_1", "ideal_10")
    )
    cantidades_amortizadas = [1, 3, 10] if complementos else [1, 10]
    for ax, m in zip(axes, MODELOS):
        for t in TECNOLOGIAS:
            yy = [
                index[e, m, t]["latencia_mas_arranque_asignado_us_media"]
                for e in condiciones_amortizadas
            ]
            dd = [
                index[e, m, t]["latencia_mas_arranque_asignado_us_de"] or 0
                for e in condiciones_amortizadas
            ]
            ax.errorbar(
                cantidades_amortizadas,
                yy,
                yerr=dd,
                marker="o",
                capsize=4,
                color=COLORES[t],
                label="Clásico" if t == "clasico" else "Híbrido W",
            )
            for xx, y in zip(cantidades_amortizadas, yy):
                ax.annotate(
                    f"{y:.2f}",
                    (xx, y),
                    textcoords="offset points",
                    xytext=(-25 if xx == 10 else 4, 8 if t == "hibrido" else -14),
                    fontsize=9,
                    color=COLORES[t],
                )
        ax.set(
            title=NOMBRES[m],
            xticks=cantidades_amortizadas,
            xlabel="Escrituras simultáneas por lote",
        )
    axes[0].set_ylabel("Latencia media + arranque asignado (µs/escritura)")
    axes[0].set_ylim(0, 175)
    fig.legend(
        handles=[
            Patch(facecolor=COLORES[t], label="Clásico" if t == "clasico" else "Híbrido W")
            for t in TECNOLOGIAS
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, 0.93),
        ncol=2,
        frameon=False,
    )
    fig.suptitle("Asignación contable del arranque: media ± DE entre 10 ensayos", fontsize=13)
    fig.text(
        0.5,
        0.01,
        "Sin pérdidas. Arranque dividido por escrituras confirmadas; esta suma no es la duración del lote concurrente.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 0.88))
    guardar(fig, "02_amortizacion")
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.1))
    for ax, k, titulo, yl in zip(
        axes,
        ("mensajes_clasicos", "subsistemas_emitidos", "rondas"),
        ("Mensajes clásicos", "Subsistemas W emitidos", "Rondas acumuladas"),
        ("Envíos clásicos por lote", "Subsistemas por lote", "Trabajo de comunicación por lote"),
    ):
        yy = [index["ideal_10", m, t][k + "_media"] for m in MODELOS for t in TECNOLOGIAS]
        dd = [index["ideal_10", m, t][k + "_de"] or 0 for m in MODELOS for t in TECNOLOGIAS]
        ax.bar(x, yy, yerr=dd, color=colores, edgecolor="white", capsize=3)
        ax.set(
            xticks=x,
            xticklabels=[
                CORTOS[m] + "\n" + ("C" if t == "clasico" else "W")
                for m in MODELOS
                for t in TECNOLOGIAS
            ],
            title=titulo,
            ylabel=yl,
            ylim=(0, max(yy) * 1.24),
        )
        for xi, y in zip(x, yy):
            ax.text(xi, y + max(yy) * 0.035, f"{y:.1f}", ha="center", fontsize=9)
    fig.suptitle("Diez escrituras simultáneas sin pérdidas: media ± DE de 10 ensayos", fontsize=13)
    fig.text(
        0.5,
        0.01,
        "C: clásico; W: híbrido W. Recursos separados; las rondas sumadas no son la profundidad crítica del lote.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 0.94))
    guardar(fig, "03_comunicacion_ideal_10")
    fig, axes = plt.subplots(1, 3, figsize=(18 if complementos else 15, 5.6), sharey=True)
    for ax, m in zip(axes, MODELOS):
        pos = np.arange(len(escenarios))
        for j, t in enumerate(TECNOLOGIAS):
            yy = [100 * index[e, m, t]["proporcion_exitos"] for e in escenarios]
            ax.bar(
                pos + (j - 0.5) * 0.34,
                yy,
                width=0.32,
                color=COLORES[t],
                label="Clásico" if t == "clasico" else "Híbrido W",
            )
            for xx, y, e in zip(pos + (j - 0.5) * 0.34, yy, escenarios):
                s = index[e, m, t]
                if t == "hibrido":
                    ax.text(
                        xx,
                        max(2, y + 2),
                        f"{s['exitos']}/{s['solicitadas']}",
                        ha="center",
                        fontsize=8,
                        rotation=90 if y == 100 else 0,
                    )
        ax.set(
            title=NOMBRES[m],
            xticks=pos,
            xticklabels=[ETIQUETAS[e] for e in escenarios],
            ylim=(0, 130),
        )
        ax.set_yticks([0, 20, 40, 60, 80, 100])
        ax.tick_params(axis="x", labelrotation=40, labelsize=8)
    axes[0].set_ylabel("Escrituras confirmadas (%)")
    axes[-1].legend(frameon=False, loc="upper right")
    fig.suptitle("Finalización por escenario: 10 ensayos por mecanismo y variante", fontsize=13)
    fig.text(
        0.5,
        0.01,
        "Éxitos/solicitudes W. Pérdidas: 0,001 dB/m y tres escrituras; se contrastan presupuestos de 1 y 3 intentos."
        if complementos
        else "Las etiquetas indican éxitos/solicitudes híbridas. Fallo de fuente: generación 0; pérdidas: 0,001 dB/m.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.13, 1, 0.94))
    guardar(fig, "04_exito_y_perdidas")
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.1))
    for ax, m in zip(axes, MODELOS):
        for t in TECNOLOGIAS:
            ops = [
                o
                for o in operaciones
                if o["escenario"] == "perdidas_3"
                and o["modelo"] == m
                and (o["tecnologia"] == t)
                and o["exito"]
            ]
            xx = [
                o["semilla"] - 1000 + (-0.13 if t == "clasico" else 0.13) + (o["id"] - 1) * 0.035
                for o in ops
            ]
            ax.scatter(
                xx,
                [o["latencia_us"] for o in ops],
                s=23,
                color=COLORES[t],
                alpha=0.8,
                label="Clásico" if t == "clasico" else "Híbrido W",
            )
        ax.set(title=NOMBRES[m], xticks=range(10), xlabel="Índice de semilla (1000 + índice)")
        fallos = [
            sum(
                (
                    not o["exito"]
                    for o in operaciones
                    if o["escenario"] == "perdidas_3"
                    and o["modelo"] == m
                    and (o["tecnologia"] == "hibrido")
                    and (o["semilla"] == 1000 + i)
                )
            )
            for i in range(10)
        ]
        ax.text(
            0.5,
            -0.23,
            "Fallos W por semilla: " + ", ".join(map(str, fallos)),
            transform=ax.transAxes,
            ha="center",
            fontsize=8,
        )
    axes[0].set_ylabel("Latencia de escritura exitosa (µs)")
    axes[-1].legend(frameon=False)
    fig.suptitle("Pérdidas con hasta tres intentos: latencias por escritura y semilla", fontsize=13)
    fig.text(
        0.5,
        0.01,
        "Cada punto es una escritura confirmada; las fallidas no tienen latencia de éxito. Las escrituras de un ensayo comparten recursos.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.1, 1, 0.94))
    guardar(fig, "05_latencias_por_semilla")
    if complementos:
        fig, axes = plt.subplots(2, 3, figsize=(15, 8.1))
        rr = {(r["escenario"], r["modelo"]): r for r in recursos}
        presupuestos = (
            ("perdidas_3_un_intento", "1 intento", "#D3BCE7"),
            ("perdidas_3", "3 intentos", "#9973BD"),
        )
        for columna, m in enumerate(MODELOS):
            for fila, campos in enumerate(
                (
                    (
                        ("subsistemas_emitidos", "Emitidos"),
                        ("subsistemas_recibidos", "Recibidos"),
                        ("subsistemas_perdidos", "Perdidos"),
                    ),
                    (
                        ("intentos", "Intentos"),
                        ("reintentos_reales", "Reintentos"),
                        ("intentos_agotados", "Vencimientos"),
                    ),
                )
            ):
                ax = axes[fila, columna]
                pos = np.arange(len(campos))
                for j, (esc, label, col) in enumerate(presupuestos):
                    yy = [rr[esc, m][campo + "_media"] for campo, _ in campos]
                    dd = [rr[esc, m][campo + "_de"] or 0 for campo, _ in campos]
                    ax.bar(
                        pos + (j - 0.5) * 0.35,
                        yy,
                        yerr=dd,
                        width=0.33,
                        color=col,
                        label=label,
                        capsize=3,
                    )
                ax.set(
                    xticks=pos,
                    xticklabels=[label for _, label in campos],
                    title=NOMBRES[m] if fila == 0 else "",
                    ylabel="Subsistemas por ensayo" if fila == 0 else "Conteo por ensayo",
                )
                if fila == 0 and columna == 2:
                    ax.legend(frameon=False)
        fig.suptitle(
            "Recuperación W bajo la misma carga y pérdidas: media ± DE de 10 ensayos", fontsize=13
        )
        fig.text(
            0.5,
            0.012,
            "Tres escrituras simultáneas; 0,001 dB/m. Se incluyen todos los ensayos, también los fallidos. Vencimientos ≠ reintentos.",
            ha="center",
            fontsize=9,
        )
        fig.tight_layout(rect=(0, 0.045, 1, 0.94))
    else:
        fig, axes = plt.subplots(1, 3, figsize=(14.5, 5))
        rr = {r["modelo"]: r for r in recursos if r["escenario"] == "perdidas_3"}
        pos = np.arange(3)
        grupos_recursos = (
            (
                ("subsistemas_emitidos", "Emitidos"),
                ("subsistemas_recibidos", "Recibidos"),
                ("subsistemas_perdidos", "Perdidos"),
            ),
            (
                ("intentos", "Intentos"),
                ("reintentos_reales", "Reintentos"),
                ("intentos_agotados", "Vencimientos"),
            ),
            (
                ("preparaciones", "Programadas"),
                ("estados_w", "W preparados"),
                ("mediciones", "Mediciones"),
            ),
        )
        for ax, campos, titulo in zip(
            axes,
            grupos_recursos,
            ("Distribución del recurso", "Intentos y recuperación", "Preparación y medición"),
        ):
            for j, (campo, label) in enumerate(campos):
                ax.bar(
                    pos + (j - 1) * 0.23,
                    [rr[m][campo + "_media"] for m in MODELOS],
                    width=0.22,
                    label=label,
                    color=("#9973BD", "#D3BCE7", "#604C76")[j],
                )
            ax.set(
                title=titulo,
                ylabel="Conteo por ensayo",
                xticks=pos,
                xticklabels=[NOMBRES[m] for m in MODELOS],
            )
            ax.legend(frameon=False)
        fig.suptitle(
            "Recursos de la variante W bajo pérdidas: media por ensayo (n = 10)", fontsize=13
        )
        fig.text(
            0.5,
            0.01,
            "Tres escrituras; 0,001 dB/m; máximo de tres intentos. Vencimientos ≠ reintentos.",
            ha="center",
            fontsize=9,
        )
        fig.tight_layout(rect=(0, 0.05, 1, 0.94))
    guardar(fig, "06_recursos_y_reintentos")


def normalizar_huellas(huellas: dict[str, str]) -> dict[str, str]:
    """Compara los mismos archivos entre manifiestos de Windows y Linux."""
    normalizadas = {nombre.replace("\\", "/"): huella for nombre, huella in huellas.items()}
    if len(normalizadas) != len(huellas):
        raise ValueError("El manifiesto contiene rutas equivalentes duplicadas.")
    return normalizadas


def validar_salida(salida: Path, repositorio: Path, fuentes: list[Path]) -> None:
    """Exige un destino nuevo separado del código y de todos los datos de entrada."""
    salida = salida.resolve()
    if salida.exists():
        raise FileExistsError(f"La salida ya existe: {salida}")
    protegidas = [repositorio / "versiones", repositorio / "reproducibilidad", *fuentes]
    if any(
        salida.is_relative_to(p.resolve()) or p.resolve().is_relative_to(salida) for p in protegidas
    ):
        raise ValueError("La salida debe estar separada de las fuentes y los datos de entrada.")
    if ".git" in salida.parts:
        raise ValueError("No se admiten salidas dentro de .git.")


def validar_fuentes(repositorio: Path, fuentes: list[Path]) -> None:
    """Comprueba los manifiestos antes de crear archivos de salida."""
    referencia = None
    for carpeta in fuentes:
        for nombre in ("manifest.json", "resultados.json", "eventos.jsonl.gz"):
            if not (carpeta / nombre).is_file():
                raise FileNotFoundError(carpeta / nombre)
        manifest = json.loads((carpeta / "manifest.json").read_text("utf-8"))
        for nombre, huella in manifest["resultados_sha256"].items():
            path = (carpeta / nombre).resolve()
            if not path.is_relative_to(carpeta.resolve()) or digest(path) != huella:
                raise ValueError(f"Integridad de resultados: {nombre}")
        codigo_manifest = normalizar_huellas(manifest["codigo_sha256"])
        if referencia is None:
            referencia = codigo_manifest
        elif codigo_manifest != referencia:
            raise ValueError("Las campañas identifican versiones distintas del código.")
        for nombre, huella in codigo_manifest.items():
            path = (repositorio / nombre.replace("\\", "/")).resolve()
            if not path.is_relative_to(repositorio) or digest(path) != huella:
                raise ValueError(f"Integridad del código: {nombre}")


def graficar(salida, index, ensayos, operaciones, recursos):
    """Genera seis PNG con una caché temporal que se retira al terminar."""
    with tempfile.TemporaryDirectory(prefix="hqc_matplotlib_") as cache:
        anterior = os.environ.get("MPLCONFIGDIR")
        os.environ["MPLCONFIGDIR"] = cache
        try:
            _generar_graficos(salida, index, ensayos, operaciones, recursos)
        finally:
            if anterior is None:
                os.environ.pop("MPLCONFIGDIR", None)
            else:
                os.environ["MPLCONFIGDIR"] = anterior


def guardar_metadatos(salida: Path, comprobaciones: dict) -> int:
    """Resume el análisis y permite identificar sus entradas y productos."""
    import matplotlib
    import numpy

    fuentes = [
        dict(
            campana=registro["origen"],
            ruta=registro["ruta"],
            ensayos=registro["ensayos"],
            operaciones=registro["operaciones"],
            manifest_sha256=digest(Path(registro["ruta"]) / "manifest.json"),
        )
        for registro in comprobaciones["fuentes_inspeccionadas"]
    ]
    productos = {
        p.relative_to(salida).as_posix(): digest(p)
        for p in salida.rglob("*")
        if p.is_file() and p.suffix in (".csv", ".png")
    }
    informe = {
        "_descripcion": "Resultado técnico del análisis: resume conteos, comprobaciones, fuentes, entorno y huellas de los CSV y gráficos generados.",
        "resumen": comprobaciones["conteos"],
        "comprobaciones": {
            "integridad_codigo_y_datos": True,
            "contabilidad_fases_y_trazas": comprobaciones["contabilidad_fases_y_trazas"],
            "confirmaciones_en_historial": comprobaciones["confirmaciones_con_historial"],
            "controles_comparables": comprobaciones.get("controles_misma_carga_y_parametros"),
        },
        "fuentes": fuentes,
        "entorno": dict(
            python=sys.version,
            plataforma=platform.platform(),
            matplotlib=matplotlib.__version__,
            numpy=numpy.__version__,
        ),
        "script_sha256": digest(Path(__file__)),
        "archivos_generados_sha256": productos,
    }
    (salida / "metadatos.json").write_text(
        json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return len(productos) + 1


def main() -> int:
    """Analiza las campañas conservadas usando rutas independientes del directorio actual."""
    from datetime import datetime

    global ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repositorio", type=Path, default=ROOT)
    parser.add_argument("--fuente", type=Path, help="Carpeta de la campaña original.")
    parser.add_argument("--fuente-complementaria", type=Path, help="Carpeta de los controles.")
    parser.add_argument("--sin-complementos", action="store_true")
    parser.add_argument("--salida", type=Path, help="Directorio nuevo de productos derivados.")
    args = parser.parse_args()
    ROOT = args.repositorio.resolve()
    if args.sin_complementos and args.fuente_complementaria is not None:
        parser.error("--sin-complementos es incompatible con --fuente-complementaria.")
    fuente = (
        args.fuente or ROOT / "versiones/v4_replicacion/resultados/validacion_w_final_20261123"
    ).resolve()
    complementaria = (
        None
        if args.sin_complementos
        else (
            args.fuente_complementaria or ROOT / "reproducibilidad/datos"
        ).resolve()
    )
    fuentes = [fuente] + ([complementaria] if complementaria is not None else [])
    salida = (
        args.salida
        or ROOT
        / "resultados_reproducidos"
        / ("analisis_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    ).resolve()
    validar_salida(salida, ROOT, fuentes)
    validar_fuentes(ROOT, fuentes)
    salida.mkdir(parents=True, exist_ok=False)
    _, index, ensayos, ops, recursos, checks = analizar(fuente, salida, complementaria)
    graficar(salida, index, ensayos, ops, recursos)
    archivos = guardar_metadatos(salida, checks)
    print(
        json.dumps(
            dict(conteos=checks["conteos"], archivos=archivos, salida=str(salida)),
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
