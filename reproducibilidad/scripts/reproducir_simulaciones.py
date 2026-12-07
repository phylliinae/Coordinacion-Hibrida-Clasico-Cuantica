"""Reproduce campañas W con los mecanismos existentes y una salida nueva.

Las semillas predeterminadas son 1000..1009. Importar este archivo o consultar
``--help`` no carga SeQUeNCe ni ejecuta simulaciones.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

REPOSITORIO_PREDETERMINADO = Path(__file__).resolve().parents[2]
CAMPANAS = ("original", "complementos")
TECNOLOGIAS = ("clasico", "hibrido")
Ensayo = tuple[str, str, str, Any, int, Any]


def validar_repositorio(repositorio: Path) -> Path:
    """Resuelve la raíz y exige los paquetes locales que utiliza la v4."""
    raiz = Path(repositorio).expanduser().resolve()
    for version_local, paquete in (
        ("v3_coordinacion_distribuida", "coordinacion"),
        ("v4_replicacion", "entrelazamiento"),
    ):
        entrada = raiz / "versiones" / version_local / paquete / "__init__.py"
        if not entrada.is_file():
            raise ValueError(f"Repositorio incompleto: falta {entrada}")
    return raiz


def validar_salida(salida: Path, repositorio: Path) -> Path:
    """Exige un directorio nuevo fuera de los árboles de fuentes y referencias."""
    destino_original = Path(salida).expanduser()
    if destino_original.exists() or destino_original.is_symlink():
        raise ValueError(f"La salida debe ser un directorio nuevo: {destino_original}")
    destino = destino_original.resolve()
    raiz = Path(repositorio).expanduser().resolve()
    for protegida in (raiz / "versiones", raiz / "reproducibilidad", raiz / "referencias"):
        if destino.is_relative_to(protegida.resolve()):
            raise ValueError(f"No se permite una salida dentro de {protegida}")
    for padre in destino.parents:
        if padre.exists() and not padre.is_dir():
            raise ValueError(f"Un componente de la salida no es un directorio: {padre}")
    return destino


def validar_parametros(semilla: int, repeticiones: int) -> None:
    """Valida la serie de semillas antes de construir o ejecutar ensayos."""
    if type(semilla) is not int or semilla < 0:
        raise ValueError("semilla debe ser un entero no negativo")
    if type(repeticiones) is not int or not 1 <= repeticiones <= 1000:
        raise ValueError("repeticiones debe ser un entero entre 1 y 1000")


def construir_ensayos(
    campana: str,
    semilla: int,
    repeticiones: int,
    tipo_configuracion: Callable[[], Any],
    crear_carga: Callable[..., Any],
    modelos: Iterable[str],
) -> list[Ensayo]:
    """Conserva los planes originales; permite comprobarlos sin un simulador.

    Las dependencias se reciben como argumentos para poder inspeccionar el plan
    con una configuración y una fábrica de cargas de prueba, sin ejecutar casos.
    """
    validar_parametros(semilla, repeticiones)
    if campana not in CAMPANAS:
        raise ValueError(f"Campaña desconocida: {campana}")
    cfg = tipo_configuracion()
    if campana == "original":
        escenarios = [
            ("ideal_1", cfg, crear_carga(1)),
            ("ideal_10", cfg, crear_carga(10)),
            ("conflictos_10", cfg, crear_carga(10, conflictos=True)),
            ("perdidas_3", replace(cfg, atenuacion_db_m=0.001), crear_carga(3)),
            ("fallo_fuente", replace(cfg, probabilidad_generacion=0), crear_carga(1)),
        ]
    else:
        escenarios = [
            ("ideal_3", cfg, crear_carga(3)),
            (
                "perdidas_3_un_intento",
                replace(cfg, atenuacion_db_m=0.001, maximo_intentos=1),
                crear_carga(3),
            ),
        ]
    for _, configuracion, _ in escenarios:
        configuracion.validar()
    modelos_locales = tuple(modelos)
    if not modelos_locales:
        raise ValueError("No hay mecanismos para construir la campaña")
    return [
        (nombre, modelo, tecnologia, configuracion, semilla + i, carga)
        for nombre, configuracion, carga in escenarios
        for modelo in modelos_locales
        for tecnologia in TECNOLOGIAS
        for i in range(repeticiones)
    ]


def crear_parser() -> argparse.ArgumentParser:
    """Construye la CLI sin importar los paquetes de simulación."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repositorio",
        type=Path,
        default=REPOSITORIO_PREDETERMINADO,
        help="raíz del repositorio (por defecto, la raíz relativa a este script)",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help="directorio nuevo; por defecto resultados_reproducidos/CAMPANA_TIMESTAMP",
    )
    parser.add_argument("--campana", choices=CAMPANAS, default="complementos")
    parser.add_argument("--semilla", type=int, default=1000)
    parser.add_argument("--repeticiones", type=int, default=10)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Valida rutas y parámetros, ejecuta el plan y registra su entorno."""
    parser = crear_parser()
    args = parser.parse_args(argv)
    try:
        raiz = validar_repositorio(args.repositorio)
        validar_parametros(args.semilla, args.repeticiones)
        marca = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        salida = args.salida or (raiz / "resultados_reproducidos" / f"{args.campana}_{marca}")
        destino = validar_salida(salida, raiz)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    for subdirectorio in ("v3_coordinacion_distribuida", "v4_replicacion"):
        sys.path.insert(0, str(raiz / "versiones" / subdirectorio))
    from entrelazamiento.almacenamiento import crear_carga
    from entrelazamiento.configuracion import MODELOS, Configuracion
    from entrelazamiento.consola import guardar

    ensayos = construir_ensayos(
        args.campana, args.semilla, args.repeticiones, Configuracion, crear_carga, MODELOS
    )
    paquetes: dict[str, str | None] = {}
    for nombre in ("sequence", "numpy", "scipy", "qutip"):
        try:
            paquetes[nombre] = version(nombre)
        except PackageNotFoundError:
            paquetes[nombre] = None
    entorno = {
        "python": sys.version,
        "plataforma": platform.platform(),
        "paquetes": paquetes,
        "campana": args.campana,
        "semillas": list(range(args.semilla, args.semilla + args.repeticiones)),
        "ensayos": len(ensayos),
        "comando": sys.argv if argv is None else [str(Path(__file__).resolve()), *argv],
        "repositorio": str(raiz),
        "salida": str(destino),
        "metadatos_ausentes": [nombre for nombre, valor in paquetes.items() if valor is None],
    }
    # guardar() reserva el directorio con exist_ok=False antes de ejecutar casos.
    guardar(destino, ensayos)
    with (destino / "entorno_ejecucion.json").open("x", encoding="utf-8") as archivo:
        json.dump(entorno, archivo, ensure_ascii=False, indent=2)
        archivo.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
