"""Interfaz en español para ejecutar, comparar y revisar la instalación."""

import argparse
import sys

from .comun.configuracion import Configuracion, cargar_modelo
from .experimentos import configurar_argumentos, ejecutar_argumentos

MODELOS = {
    "tickets": "classical_rank",
    "unico_clasico": "classical_single",
    "tickets_cuanticos": "quantum_rank",
    "monedas": "classical_coin",
    "w": "w",
    "producto": "product",
    "w_desfasado": "dephased_w",
    "ghz": "ghz",
}


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Coordinación distribuida — versión 3 (vigente)")
    comandos = parser.add_subparsers(dest="comando", required=True)
    simular = comandos.add_parser("simular", help="Ejecutar una elección")
    simular.add_argument("--modelo", choices=MODELOS, help="Alias directo: tickets, w o un control")
    simular.add_argument("--caso", choices=("candidato_unico", "multiples_candidatos"))
    simular.add_argument("--tecnologia", choices=("clasico", "hibrido"))
    simular.add_argument("--nodos", type=int, default=3)
    simular.add_argument("--semilla", type=int, default=42)
    simular.add_argument("--rondas", type=int, default=5)
    simular.add_argument("--atenuacion", type=float, default=0, help="Pérdida del canal, en dB/m")
    simular.add_argument(
        "--generacion", type=float, default=1, help="Probabilidad de preparar el recurso"
    )
    comparaciones = comandos.add_parser(
        "experimentos", help="Comparar modelos y guardar resultados"
    )
    configurar_argumentos(comparaciones)
    comandos.add_parser("diagnostico", help="Comprobar SeQUeNCe y sus bibliotecas")
    return parser


def principal(argv=None) -> int:
    parser = crear_parser()
    args = parser.parse_args(argv)
    try:
        if args.comando == "experimentos":
            ejecutar_argumentos(args)
        elif args.comando == "diagnostico":
            from .comun.simulacion import comprobar_dependencias

            comprobar_dependencias()
            print("SeQUeNCe 1.3.1 y sus bibliotecas se cargaron correctamente.")
        else:
            from .comun.simulacion import ejecutar

            configuracion = Configuracion(
                cantidad_nodos=args.nodos,
                maximo_rondas=args.rondas,
                atenuacion_db_m=args.atenuacion,
                probabilidad_generacion=args.generacion,
            )
            if args.caso or args.tecnologia:
                if not args.caso or not args.tecnologia or args.modelo:
                    raise ValueError("Indica --caso y --tecnologia juntos, sin --modelo")
                modelo = cargar_modelo(args.caso, args.tecnologia)
                metricas, _, _ = modelo.ejecutar(args.semilla, configuracion)
                nombre_modelo = f"{args.caso}/{args.tecnologia}"
            else:
                nombre_modelo = args.modelo or "w"
                metricas, _, _ = ejecutar(MODELOS[nombre_modelo], args.semilla, configuracion)
            print(f"Modelo: {nombre_modelo}; participantes: {args.nodos}")
            print("Elección completa: " + ("sí" if metricas["completed"] else "no"))
            print(f"Líder reconocido: {metricas['elected_leader'] or 'ninguno'}")
            if metricas["latency_ps"] is not None:
                print(
                    f"Tiempo hasta completar la elección: {metricas['latency_ps'] / 1_000_000:g} µs"
                )
            print(f"Mensajes clásicos enviados: {metricas['classical_sent']}")
            print(f"Fotones enviados: {metricas['photons_sent']}")
    except (ValueError, RuntimeError, ImportError, OSError) as error:
        print(f"No se pudo completar la operación: {error}", file=sys.stderr)
        if isinstance(error, (ImportError, OSError)):
            print(
                "Revisa dependencias/LEEME.md. No se han cambiado las protecciones de Windows.",
                file=sys.stderr,
            )
        return 1
    return 0
