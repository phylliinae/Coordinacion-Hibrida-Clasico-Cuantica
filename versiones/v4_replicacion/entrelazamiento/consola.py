"""Ejecuciones reproducibles y evidencia legible; nunca sobrescribe resultados."""

import argparse
import csv
import gzip
import hashlib
import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from statistics import mean

from .configuracion import MODELOS, Configuracion, crear_carga
from .simulacion import ejecutar

BASE = Path(__file__).resolve().parents[1]


def guardar(destino, ensayos):
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=False)
    filas, operaciones, resultados = [], [], []
    with gzip.open(destino / "eventos.jsonl.gz", "wt", encoding="utf-8") as traza:
        for escenario, modelo, tecnologia, config, semilla, carga in ensayos:
            r, eventos = ejecutar(modelo, tecnologia, config, semilla, carga)
            identificador = len(resultados)
            r.update(ensayo=identificador, escenario=escenario)
            resultados.append(r)
            traza.write(json.dumps(dict(ensayo=identificador, eventos=eventos)) + "\n")
            exitos = [o for o in r["operaciones"] if o["exito"]]
            filas.append(
                dict(
                    ensayo=identificador,
                    escenario=escenario,
                    modelo=modelo,
                    tecnologia=tecnologia,
                    semilla=semilla,
                    exitos=r["exitos"],
                    fallos=r["fallos"],
                    arranque_ps=r["arranque"]["total_ps"],
                    seleccion_roles_ps=r["arranque"]["seleccion_ps"],
                    establecimiento_roles_ps=r["arranque"]["establecimiento_ps"],
                    latencia_media_exitos_ps=mean(o["latencia_ps"] for o in exitos)
                    if exitos
                    else None,
                    seleccion_media_ps=mean(o["seleccion_ps"] for o in r["operaciones"]),
                    rondas_arranque=r["arranque"]["seleccion"]["rondas"]
                    + r["arranque"]["establecimiento"]["rondas"],
                    rondas_media_operacion_exitosa=mean(o["costos"]["rondas"] for o in exitos)
                    if exitos
                    else None,
                    **r["amortizacion"],
                    **r["costos_totales"],
                )
            )
            for o in r["operaciones"]:
                operaciones.append(
                    dict(
                        ensayo=identificador,
                        id=o["id"],
                        exito=o["exito"],
                        receptor=o["receptor"],
                        latencia_ps=o["latencia_ps"],
                        duracion_observada_ps=o["duracion_observada_ps"],
                        seleccion_ps=o["seleccion_ps"],
                        ejecucion_ps=o["ejecucion_ps"],
                        mensajes_seleccion=o["seleccion"]["mensajes_clasicos"],
                        mensajes_escritura=o["escritura"]["mensajes_clasicos"],
                        rondas_seleccion=o["seleccion"]["rondas"],
                        rondas_escritura=o["escritura"]["rondas"],
                        motivo=o["motivo"],
                        **o["costos"],
                    )
                )
    (destino / "resultados.json").write_text(json.dumps(resultados, indent=2), encoding="utf-8")
    for nombre, datos in (("resumen.csv", filas), ("operaciones.csv", operaciones)):
        with (destino / nombre).open("w", newline="", encoding="utf-8-sig") as f:
            escritor = csv.DictWriter(f, fieldnames=list(datos[0]))
            escritor.writeheader()
            escritor.writerows(datos)
    informe = [
        "# Validación de la v4 con entrelazamiento W",
        "",
        "Latencia virtual en microsegundos, condicionada al éxito. Arranque se cobra aparte: "
        "selección y establecimiento de roles. Leaderless selecciona dentro de cada operación.",
        "",
        "Mensajes y rondas son promedios por ejecución (lote). Las rondas sumadas del lote "
        "representan trabajo de comunicación, no la duración crítica del lote concurrente. "
        "operaciones.csv contiene las rondas de cada escritura, incluyendo su selección.",
        "",
        "| Escenario | Mecanismo | Variante | Éxitos / operaciones | Arranque µs | Latencia µs | Mensajes clásicos | Subsistemas | Rondas acumuladas |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for grupo in dict.fromkeys((f["escenario"], f["modelo"], f["tecnologia"]) for f in filas):
        sub = [f for f in filas if (f["escenario"], f["modelo"], f["tecnologia"]) == grupo]
        indices = {f["ensayo"] for f in sub}
        latencias = [o["latencia_ps"] for o in operaciones if o["ensayo"] in indices and o["exito"]]
        lat = f"{mean(latencias) / 1e6:.3f}" if latencias else "sin éxitos"
        ex = sum(f["exitos"] for f in sub)
        total = sum(f["exitos"] + f["fallos"] for f in sub)
        informe.append(
            f"| {' | '.join(grupo)} | {ex}/{total} | "
            f"{mean(f['arranque_ps'] for f in sub) / 1e6:.3f} | {lat} | "
            f"{mean(f['mensajes_clasicos'] for f in sub):.1f} | "
            f"{mean(f['subsistemas_emitidos'] for f in sub):.1f} | "
            f"{mean(f['rondas'] for f in sub):.1f} |"
        )
    informe += [
        "",
        "## Rondas separadas y amortización (sin pérdidas)",
        "",
        "Estas filas corresponden al escenario ideal_10. La fracción amortizada es "
        "contabilidad del arranque, no una ronda física fraccionaria.",
        "",
        "| Mecanismo | Variante | Rondas de arranque | Rondas por escritura exitosa | Arranque amortizado µs/escritura |",
        "|---|---|---:|---:|---:|",
    ]
    for modelo in MODELOS:
        for tecnologia in ("clasico", "hibrido"):
            sub = [
                f
                for f in filas
                if f["escenario"] == "ideal_10"
                and f["modelo"] == modelo
                and f["tecnologia"] == tecnologia
            ]
            if sub and all(f["exitos"] for f in sub):
                informe.append(
                    f"| {modelo} | {tecnologia} | "
                    f"{mean(f['rondas_arranque'] for f in sub):.1f} | "
                    f"{mean(f['rondas_media_operacion_exitosa'] for f in sub):.1f} | "
                    f"{mean(f['arranque_ps_por_exito'] for f in sub) / 1e6:.3f} |"
                )
    informe += [
        "",
        "La confirmación acredita almacenamiento histórico, no permanencia como valor visible. "
        "Quórums intersectantes no implican consenso ni convergencia global sin reparación.",
        "",
        "Esta es una validación funcional y exploratoria con semillas reproducibles, "
        "no una demostración de ventaja cuántica ni una campaña estadística definitiva.",
    ]
    (destino / "INFORME.md").write_text("\n".join(informe) + "\n", encoding="utf-8")
    raiz = BASE.parents[1]
    fuentes = [
        *BASE.joinpath("entrelazamiento").glob("*.py"),
        *raiz.joinpath("versiones/v3_coordinacion_distribuida/coordinacion").rglob("*.py"),
    ]
    manifiesto = dict(
        sequence="1.3.1",
        unidades="ps",
        codigo_sha256={
            str(p.relative_to(raiz)): hashlib.sha256(p.read_bytes()).hexdigest() for p in fuentes
        },
    )
    manifiesto["resultados_sha256"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in destino.iterdir() if p.is_file()
    }
    (destino / "manifest.json").write_text(json.dumps(manifiesto, indent=2), encoding="utf-8")
    print(destino.resolve())


def principal():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("accion", choices=("simular", "comparar", "validar"))
    p.add_argument("--modelo", choices=MODELOS, default="lider_unico")
    p.add_argument("--tecnologia", choices=("clasico", "hibrido"), default="hibrido")
    p.add_argument("--nodos", type=int, default=5)
    p.add_argument("--quorum", type=int, default=3)
    p.add_argument("--lideres", type=int, default=2)
    p.add_argument("--escrituras", type=int, default=3)
    p.add_argument("--repeticiones", type=int, default=1)
    p.add_argument("--semilla", type=int, default=42)
    p.add_argument("--conflictos", action="store_true")
    p.add_argument("--intervalo-ps", type=int, default=0)
    p.add_argument("--atenuacion", type=float, default=0)
    p.add_argument("--probabilidad-generacion", type=float, default=1)
    p.add_argument("--preparacion-ps", type=int, default=1_000_000)
    p.add_argument("--medicion-ps", type=int, default=100_000)
    p.add_argument("--espera-intento-ps", type=int, default=1_000_000_000)
    p.add_argument("--intentos", type=int, default=3)
    p.add_argument("--salida", type=Path)
    a = p.parse_args()
    if not 1 <= a.repeticiones <= 1000:
        p.error("repeticiones debe estar entre 1 y 1000")
    cfg = Configuracion(
        nodos=a.nodos,
        quorum=a.quorum,
        lideres=a.lideres,
        atenuacion_db_m=a.atenuacion,
        probabilidad_generacion=a.probabilidad_generacion,
        preparacion_ps=a.preparacion_ps,
        medicion_ps=a.medicion_ps,
        espera_intento_ps=a.espera_intento_ps,
        maximo_intentos=a.intentos,
    )
    cfg.validar()
    escenarios = [("personal", cfg, crear_carga(a.escrituras, a.intervalo_ps, a.conflictos))]
    if a.accion == "validar":
        escenarios = [
            ("ideal_1", cfg, crear_carga(1)),
            ("ideal_10", cfg, crear_carga(10)),
            ("conflictos_10", cfg, crear_carga(10, conflictos=True)),
            ("perdidas_3", replace(cfg, atenuacion_db_m=0.001), crear_carga(3)),
            ("fallo_fuente", replace(cfg, probabilidad_generacion=0), crear_carga(1)),
        ]
    pares = (
        [(a.modelo, a.tecnologia)]
        if a.accion == "simular"
        else [(m, t) for m in MODELOS for t in ("clasico", "hibrido")]
    )
    ensayos = [
        (nombre, m, t, c, a.semilla + i, carga)
        for nombre, c, carga in escenarios
        for m, t in pares
        for i in range(a.repeticiones)
    ]
    salida = a.salida or BASE / "resultados" / "ejecuciones" / datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )
    guardar(salida, ensayos)
    return 0
