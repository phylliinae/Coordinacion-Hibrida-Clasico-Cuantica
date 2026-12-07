"""Ejecuta comparaciones reproducibles y guarda resultados por escenario."""

import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path

from .comun.configuracion import MODOS_CONTROLES, VERSION_SEQUENCE, Configuracion
from .comun.resultados import RESULTADOS, escribir_csv, preparar_salida, resumir, serializar_fila
from .comun.simulacion import comprobar_dependencias, ejecutar

GRUPOS = (
    "ideal",
    "candidato_unico",
    "multiples_candidatos",
    "controles",
    "perdidas",
    "generacion",
    "distancia",
    "retardo",
    "escalabilidad",
    "todos",
)


def planificar_escenarios(nombre, base):
    escenarios = {
        "ideal": [("ideal", base, ("classical_single", "w", "classical_rank", "quantum_rank"))],
        "candidato_unico": [("candidato_unico", base, ("classical_single", "w"))],
        "multiples_candidatos": [
            ("multiples_candidatos", base, ("classical_rank", "quantum_rank"))
        ],
        "controles": [("controles_una_ronda", replace(base, maximo_rondas=1), MODOS_CONTROLES)],
        "perdidas": [
            (
                "perdidas_una_ronda",
                replace(base, atenuacion_db_m=0.0002, maximo_rondas=1),
                ("classical_rank", "w"),
            ),
            (
                "perdidas_con_reintentos",
                replace(base, atenuacion_db_m=0.0002),
                ("classical_rank", "w"),
            ),
        ],
        "generacion": [
            (
                "generacion_con_reintentos",
                replace(base, probabilidad_generacion=0.5),
                ("classical_rank", "w"),
            )
        ],
        "distancia": [
            (
                f"distancia_{distancia}m",
                replace(
                    base,
                    distancia_m=distancia,
                    retardo_clasico_ps=round(distancia / base.velocidad_fibra_m_ps),
                    intervalo_rondas_ps=max(base.intervalo_rondas_ps, 200000000),
                    atenuacion_db_m=0.0002,
                ),
                ("classical_rank", "w"),
            )
            for distancia in (100, 1000, 5000)
        ],
        "retardo": [
            (
                f"retardo_clasico_{retardo}ps",
                replace(base, retardo_clasico_ps=retardo),
                ("classical_rank", "w"),
            )
            for retardo in (5000000, 10000000)
        ],
        "escalabilidad": [("escalabilidad", base, ("classical_rank", "w"))],
    }
    return (
        [escenario for grupo in escenarios.values() for escenario in grupo]
        if nombre == "todos"
        else escenarios[nombre]
    )


def validar_plan(
    grupo: str, tamanos: list[int], repeticiones: int, semilla: int, maximo_rondas: int
) -> list:
    """Comprueba todos los escenarios antes de abrir un archivo de salida."""
    if grupo not in GRUPOS:
        raise ValueError(f"Grupo desconocido: {grupo}")
    if repeticiones < 1 or semilla < 0 or not tamanos or any(n < 2 or n > 6 for n in tamanos):
        raise ValueError("Usa repeticiones positivas, semilla no negativa y tamaños entre 2 y 6")
    if len(set(tamanos)) != len(tamanos):
        raise ValueError("Los tamaños de red no deben repetirse")
    base = Configuracion(maximo_rondas=maximo_rondas)
    base.validar()
    plan = planificar_escenarios(grupo, base)
    for _, configuracion, modos in plan:
        for cantidad in tamanos:
            for modo in modos:
                replace(configuracion, cantidad_nodos=cantidad).validar_modo(modo)
    return plan


def ejecutar_escenario(
    nombre: str,
    base: Configuracion,
    modos: tuple,
    tamanos: list[int],
    repeticiones: int,
    semilla: int,
    salida: Path,
    grupo: str,
) -> None:
    """Escribe las trazas a medida que llegan para no acumularlas todas en memoria."""
    carpeta = salida / nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    resumenes, verificaciones = [], []
    for modo in modos:
        resultados = []
        with (carpeta / f"{modo}_eventos.csv").open("w", newline="", encoding="utf-8") as archivo:
            escritor = None
            for cantidad in tamanos:
                configuracion = replace(base, cantidad_nodos=cantidad)
                filas = []
                for repeticion in range(repeticiones):
                    metricas, eventos, auditoria = ejecutar(
                        modo, semilla + repeticion, configuracion
                    )
                    filas.append(dict(scenario=nombre, repetition=repeticion, **metricas))
                    for evento in eventos:
                        fila = dict(
                            nodes=cantidad,
                            repetition=repeticion,
                            seed=semilla + repeticion,
                            **evento,
                        )
                        if escritor is None:
                            escritor = csv.DictWriter(archivo, fieldnames=list(fila))
                            escritor.writeheader()
                        escritor.writerow(serializar_fila(fila))
                    for etapa, registros in auditoria.items():
                        verificaciones.extend(
                            dict(
                                mode=modo,
                                nodes=cantidad,
                                repetition=repeticion,
                                stage=etapa,
                                **registro,
                            )
                            for registro in registros
                        )
                resultados.extend(filas)
                resumen = dict(scenario=nombre, **resumir(modo, filas, configuracion))
                resumenes.append(resumen)
                print(
                    f"{nombre}: N={cantidad}, {modo}: "
                    f"{resumen['successes']}/{repeticiones} elecciones completas",
                    flush=True,
                )
        escribir_csv(carpeta / f"{modo}.csv", resultados)
    escribir_csv(carpeta / "verificaciones_estado.csv", verificaciones)
    escribir_csv(carpeta / "resumen.csv", resumenes)
    manifiesto = dict(
        scenario=nombre,
        sizes=tamanos,
        repetitions=repeticiones,
        seed=semilla,
        sequence_version=VERSION_SEQUENCE,
        command_suite=grupo,
        max_rounds=base.maximo_rondas,
    )
    (carpeta / "manifiesto.json").write_text(
        json.dumps(manifiesto, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def configurar_argumentos(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--grupo", choices=GRUPOS, default="ideal", help="Condiciones a comparar")
    parser.add_argument("--nodos", nargs="+", type=int, default=[2, 3, 4], help="Tamaños de red")
    parser.add_argument("--repeticiones", type=int, default=100)
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--rondas", type=int, default=5, help="Máximo de intentos por ejecución")
    parser.add_argument("--salida", type=Path, default=RESULTADOS / "nuevos")
    parser.add_argument(
        "--reemplazar", action="store_true", help="Permitir reemplazar una salida existente"
    )


def ejecutar_argumentos(args) -> None:
    plan = validar_plan(args.grupo, args.nodos, args.repeticiones, args.semilla, args.rondas)
    salida = preparar_salida(args.salida, args.reemplazar)
    # Detectar bibliotecas bloqueadas antes de crear archivos vacíos.
    comprobar_dependencias()
    for nombre, configuracion, modos in plan:
        ejecutar_escenario(
            nombre,
            configuracion,
            modos,
            args.nodos,
            args.repeticiones,
            args.semilla,
            salida,
            args.grupo,
        )


def principal(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    configurar_argumentos(parser)
    args = parser.parse_args(argv)
    try:
        ejecutar_argumentos(args)
    except ValueError as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
