"""Contrasta seis diccionarios de resultados con la referencia original de v4.

Verifica ideal_1, semilla 1000, para los tres mecanismos y sus dos tecnologías.
No compara trazas de eventos ni reproduce la campaña completa. Importar este
archivo o consultar ``--help`` no carga SeQUeNCe ni ejecuta simulaciones.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

REPOSITORIO_PREDETERMINADO = Path(__file__).resolve().parents[2]
FUENTE_RELATIVA = (
    Path("versiones")
    / "v4_replicacion"
    / "resultados"
    / "validacion_w_final_20261123"
    / "resultados.json"
)
COMBINACIONES = tuple(
    (modelo, tecnologia)
    for modelo in ("lider_unico", "multilider", "leaderless")
    for tecnologia in ("clasico", "hibrido")
)
CAMPOS_EXCLUIDOS = ("escenario", "ensayo")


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
    """Exige un archivo nuevo; su directorio padre puede existir."""
    destino_original = Path(salida).expanduser()
    if destino_original.exists() or destino_original.is_symlink():
        raise ValueError(f"El archivo de salida ya existe: {destino_original}")
    destino = destino_original.resolve()
    raiz = Path(repositorio).expanduser().resolve()
    for protegida in (raiz / "versiones", raiz / "reproducibilidad", raiz / "referencias"):
        if destino.is_relative_to(protegida.resolve()):
            raise ValueError(f"No se permite una salida dentro de {protegida}")
    for padre in destino.parents:
        if padre.exists() and not padre.is_dir():
            raise ValueError(f"Un componente de la salida no es un directorio: {padre}")
    return destino


def seleccionar_anclas(datos: Any) -> list[dict[str, Any]]:
    """Exige exactamente una referencia ideal_1/1000 por combinación conocida."""
    if not isinstance(datos, list):
        raise ValueError("La fuente debe contener una lista JSON de resultados")
    por_combinacion: dict[tuple[str, str], dict[str, Any]] = {}
    for indice, fila in enumerate(datos):
        if not isinstance(fila, dict):
            raise ValueError(f"La fila {indice} de la fuente no es un objeto JSON")
        if fila.get("escenario") != "ideal_1":
            continue
        if type(fila.get("semilla")) is not int:
            raise ValueError(f"La fila ideal_1 {indice} no tiene una semilla entera")
        if fila["semilla"] != 1000:
            continue
        modelo = fila.get("modelo")
        tecnologia = fila.get("tecnologia")
        if not isinstance(modelo, str) or not isinstance(tecnologia, str):
            raise ValueError(f"La fila de ancla {indice} no identifica modelo y tecnología")
        combinacion = (modelo, tecnologia)
        if combinacion not in COMBINACIONES:
            raise ValueError(f"Combinación de ancla desconocida: {combinacion}")
        if combinacion in por_combinacion:
            raise ValueError(f"Referencia de ancla duplicada: {combinacion}")
        por_combinacion[combinacion] = fila
    faltantes = [par for par in COMBINACIONES if par not in por_combinacion]
    if faltantes:
        raise ValueError(f"Se requieren seis anclas únicas; faltan: {faltantes}")
    return [por_combinacion[par] for par in COMBINACIONES]


def diferencias_resultados(esperado: Any, actual: Any, ruta: str = "") -> list[dict[str, Any]]:
    """Detalla valores, claves o elementos distintos mediante rutas JSON Pointer."""
    if esperado == actual:
        return []
    if isinstance(esperado, dict) and isinstance(actual, dict):
        diferencias = []
        for clave in sorted(esperado.keys() | actual.keys()):
            segmento = str(clave).replace("~", "~0").replace("/", "~1")
            siguiente = f"{ruta}/{segmento}"
            if clave not in esperado:
                diferencias.append(
                    {"ruta": siguiente, "tipo": "campo_inesperado", "actual": actual[clave]}
                )
            elif clave not in actual:
                diferencias.append(
                    {"ruta": siguiente, "tipo": "campo_ausente", "esperado": esperado[clave]}
                )
            else:
                diferencias.extend(
                    diferencias_resultados(esperado[clave], actual[clave], siguiente)
                )
        return diferencias
    if isinstance(esperado, list) and isinstance(actual, list):
        diferencias = []
        for indice in range(max(len(esperado), len(actual))):
            siguiente = f"{ruta}/{indice}"
            if indice >= len(esperado):
                diferencias.append(
                    {"ruta": siguiente, "tipo": "elemento_inesperado", "actual": actual[indice]}
                )
            elif indice >= len(actual):
                diferencias.append(
                    {"ruta": siguiente, "tipo": "elemento_ausente", "esperado": esperado[indice]}
                )
            else:
                diferencias.extend(
                    diferencias_resultados(esperado[indice], actual[indice], siguiente)
                )
        return diferencias
    return [{"ruta": ruta, "tipo": "valor_distinto", "esperado": esperado, "actual": actual}]


def comparar_resultados(esperado: dict[str, Any], actual: dict[str, Any]) -> dict[str, Any]:
    """Compara dict completos canonicalizados, excluyendo solo escenario y ensayo."""
    if not isinstance(esperado, dict) or not isinstance(actual, dict):
        raise ValueError("La comparación requiere dos diccionarios de resultados")
    normalizados = []
    for resultado in (esperado, actual):
        contenido = {
            clave: valor for clave, valor in resultado.items() if clave not in CAMPOS_EXCLUIDOS
        }
        normalizados.append(json.loads(json.dumps(contenido, allow_nan=False)))
    referencia, observado = normalizados
    return {
        "coincide": referencia == observado,
        "diferencias": diferencias_resultados(referencia, observado),
    }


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
        "--fuente",
        type=Path,
        help=f"JSON de referencia; por defecto REPOSITORIO/{FUENTE_RELATIVA.as_posix()}",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help="archivo JSON nuevo; por defecto resultados_reproducidos/anclas_TIMESTAMP.json",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Valida las referencias, contrasta los seis casos y escribe un informe nuevo."""
    parser = crear_parser()
    args = parser.parse_args(argv)
    try:
        raiz = validar_repositorio(args.repositorio)
        marca = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        salida = args.salida or (raiz / "resultados_reproducidos" / f"anclas_{marca}.json")
        destino = validar_salida(salida, raiz)
        fuente = (args.fuente or raiz / FUENTE_RELATIVA).expanduser().resolve()
        with fuente.open(encoding="utf-8") as archivo:
            datos = json.load(archivo)
        anclas = seleccionar_anclas(datos)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    for subdirectorio in ("v3_coordinacion_distribuida", "v4_replicacion"):
        sys.path.insert(0, str(raiz / "versiones" / subdirectorio))
    from entrelazamiento.almacenamiento import crear_carga
    from entrelazamiento.configuracion import Configuracion
    from entrelazamiento.simulacion import ejecutar

    configuracion = Configuracion()
    configuracion.validar()
    destino.parent.mkdir(parents=True, exist_ok=True)
    # El modo exclusivo protege también si apareció un archivo tras la validación.
    with destino.open("x", encoding="utf-8") as archivo:
        casos = []
        for referencia in anclas:
            caso = {
                "modelo": referencia["modelo"],
                "tecnologia": referencia["tecnologia"],
                "semilla": 1000,
                "escenario": "ideal_1",
                "ensayo_fuente": referencia.get("ensayo"),
            }
            try:
                actual, _ = ejecutar(
                    referencia["modelo"],
                    referencia["tecnologia"],
                    configuracion,
                    1000,
                    crear_carga(1),
                )
                caso.update(comparar_resultados(referencia, actual))
            except Exception as error:
                caso.update(
                    {
                        "coincide": False,
                        "error": {"tipo": type(error).__name__, "mensaje": str(error)},
                    }
                )
            casos.append(caso)
        informe = {
            "fuente": str(fuente),
            "repositorio": str(raiz),
            "alcance": (
                "Seis diccionarios de resultados ideal_1/1000, excluidos solo escenario "
                "y ensayo. No compara eventos ni reproduce la campaña completa."
            ),
            "campos_excluidos": list(CAMPOS_EXCLUIDOS),
            "anclas": len(casos),
            "comparaciones_completadas": sum("diferencias" in caso for caso in casos),
            "casos": casos,
            "todos_coinciden": all(caso["coincide"] for caso in casos),
        }
        json.dump(informe, archivo, ensure_ascii=False, indent=2)
        archivo.write("\n")
    print(
        json.dumps(
            {
                "anclas": len(casos),
                "todos_coinciden": informe["todos_coinciden"],
                "salida": str(destino),
            },
            ensure_ascii=False,
        )
    )
    return 0 if informe["todos_coinciden"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
