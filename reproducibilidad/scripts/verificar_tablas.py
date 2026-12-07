"""Contrasta cinco indicadores del CSV de grupos con sus JSON fuente."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
FUENTE_ORIGINAL = (
    ROOT / "versiones/v4_replicacion/resultados/validacion_w_final_20261123/resultados.json"
)
FUENTE_COMPLEMENTARIA = ROOT / "reproducibilidad/datos/resultados.json"
ESCENARIOS_BASE = ("ideal_1", "ideal_10", "conflictos_10", "perdidas_3", "fallo_fuente")
ESCENARIOS_COMPLEMENTARIOS = ("ideal_3", "perdidas_3_un_intento")
MODELOS = ("lider_unico", "multilider", "leaderless")
TECNOLOGIAS = ("clasico", "hibrido")
SEMILLAS = tuple(range(1000, 1010))
OPERACIONES_POR_ESCENARIO = {
    "ideal_1": 1,
    "ideal_3": 3,
    "ideal_10": 10,
    "conflictos_10": 10,
    "perdidas_3": 3,
    "perdidas_3_un_intento": 3,
    "fallo_fuente": 1,
}
INDICADORES = (
    "latencia_operaciones_us",
    "arranque_us",
    "mensajes_clasicos",
    "subsistemas_emitidos",
    "rondas",
)
CONTEOS = ("ensayos", "solicitadas", "exitos", "fallos")
Grupo = tuple[str, str, str]
Ensayo = dict[str, Any]
Estadisticas = dict[Grupo, dict[str, Any]]


def exigir(condicion: bool, mensaje: str) -> None:
    """Mantiene las validaciones activas incluso al ejecutar Python con -O."""
    if not condicion:
        raise ValueError(mensaje)


def numero(valor: Any, contexto: str) -> float:
    """Convierte un dato numérico y rechaza ausencias, booleanos y valores no finitos."""
    exigir(not isinstance(valor, bool) and valor not in (None, ""), f"{contexto}: falta un número")
    try:
        resultado = float(valor)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{contexto}: número inválido {valor!r}") from exc
    exigir(math.isfinite(resultado), f"{contexto}: el número debe ser finito")
    return resultado


def clave(fila: dict[str, Any], contexto: str) -> Grupo:
    """Obtiene la identidad de un grupo sin aceptar campos ausentes."""
    campos = ("escenario", "modelo", "tecnologia")
    exigir(
        all(isinstance(fila.get(c), str) and fila[c] for c in campos),
        f"{contexto}: faltan escenario, modelo o tecnologia",
    )
    return fila["escenario"], fila["modelo"], fila["tecnologia"]


def grupos_esperados(escenarios: tuple[str, ...]) -> set[Grupo]:
    """Construye el producto de escenarios, mecanismos y tecnologías de la campaña."""
    return {(e, m, t) for e in escenarios for m in MODELOS for t in TECNOLOGIAS}


def validar_campana(
    ensayos: Any, escenarios: tuple[str, ...], origen: str
) -> dict[Grupo, list[Ensayo]]:
    """Comprueba cobertura exacta, IDs locales únicos y diez semillas por grupo."""
    exigir(isinstance(ensayos, list), f"{origen}: se esperaba una lista JSON de ensayos")
    esperados = grupos_esperados(escenarios)
    exigir(
        len(ensayos) == len(esperados) * len(SEMILLAS),
        f"{origen}: cantidad de ensayos incorrecta: {len(ensayos)}",
    )
    grupos: dict[Grupo, list[Ensayo]] = defaultdict(list)
    ids: set[int] = set()
    for indice, ensayo in enumerate(ensayos):
        contexto = f"{origen}, fila {indice + 1}"
        exigir(isinstance(ensayo, dict), f"{contexto}: el ensayo debe ser un objeto")
        grupo = clave(ensayo, contexto)
        exigir(grupo in esperados, f"{contexto}: grupo inesperado {grupo}")
        identidad = ensayo.get("ensayo")
        exigir(type(identidad) is int, f"{contexto}: ensayo debe ser un entero")
        exigir(identidad not in ids, f"{contexto}: ensayo duplicado {identidad}")
        ids.add(identidad)
        exigir(type(ensayo.get("semilla")) is int, f"{contexto}: semilla debe ser un entero")
        operaciones = ensayo.get("operaciones")
        exigir(isinstance(operaciones, list), f"{contexto}: faltan operaciones")
        exigir(
            len(operaciones) == OPERACIONES_POR_ESCENARIO[grupo[0]],
            f"{contexto}: cantidad de operaciones incorrecta",
        )
        ids_operaciones: set[int] = set()
        for operacion in operaciones:
            exigir(isinstance(operacion, dict), f"{contexto}: operación inválida")
            identidad_op = operacion.get("id")
            exigir(
                type(identidad_op) is int and identidad_op >= 0,
                f"{contexto}: el ID de operación debe ser un entero no negativo",
            )
            exigir(
                identidad_op not in ids_operaciones,
                f"{contexto}: operación duplicada {identidad_op}",
            )
            ids_operaciones.add(identidad_op)
            exigir(type(operacion.get("exito")) is bool, f"{contexto}: exito debe ser booleano")
            if operacion["exito"]:
                exigir(
                    type(operacion.get("latencia_ps")) in (int, float),
                    f"{contexto}: latencia_ps debe ser numérica",
                )
                numero(operacion.get("latencia_ps"), f"{contexto}, latencia exitosa")
        exitos = sum(o["exito"] for o in operaciones)
        for campo, esperado in (("exitos", exitos), ("fallos", len(operaciones) - exitos)):
            exigir(
                type(ensayo.get(campo)) is int and ensayo[campo] == esperado,
                f"{contexto}: conteo {campo} inconsistente con operaciones",
            )
        arranque = ensayo.get("arranque")
        costos = ensayo.get("costos_totales")
        exigir(
            isinstance(arranque, dict) and isinstance(costos, dict),
            f"{contexto}: faltan arranque o costos_totales",
        )
        exigir(
            type(arranque.get("total_ps")) in (int, float),
            f"{contexto}: arranque.total_ps debe ser numérico",
        )
        numero(arranque.get("total_ps"), f"{contexto}, arranque.total_ps")
        for campo in ("mensajes_clasicos", "subsistemas_emitidos", "rondas"):
            valor = costos.get(campo)
            exigir(type(valor) is int and valor >= 0, f"{contexto}: costo {campo} inválido")
        grupos[grupo].append(ensayo)
    faltantes = esperados - grupos.keys()
    exigir(not faltantes, f"{origen}: grupos faltantes {sorted(faltantes)}")
    for grupo, filas in grupos.items():
        semillas = [r["semilla"] for r in filas]
        exigir(
            len(semillas) == len(set(semillas)) == len(SEMILLAS),
            f"{origen}, {grupo}: semillas duplicadas o cantidad incorrecta",
        )
        exigir(
            set(semillas) == set(SEMILLAS),
            f"{origen}, {grupo}: se requieren las semillas 1000..1009",
        )
    return dict(grupos)


def resolver_json(ruta: Path) -> Path:
    """Acepta resultados.json directamente o su carpeta contenedora."""
    ruta = ruta.resolve()
    return ruta / "resultados.json" if ruta.is_dir() else ruta


def huella(ruta: Path) -> str:
    """Identifica el archivo efectivamente leído sin alterar la fuente."""
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def cargar_fuente(
    ruta: Path, escenarios: tuple[str, ...]
) -> tuple[dict[Grupo, list[Ensayo]], dict[str, Any]]:
    """Carga y valida una campaña; sus IDs permanecen locales a cada fuente."""
    archivo = resolver_json(ruta)
    ensayos = json.loads(archivo.read_text(encoding="utf-8-sig"))
    grupos = validar_campana(ensayos, escenarios, str(archivo))
    return grupos, {
        "archivo": str(archivo),
        "sha256": huella(archivo),
        "grupos": len(grupos),
        "ensayos": len(ensayos),
        "operaciones": sum(len(r["operaciones"]) for r in ensayos),
    }


def recomputar_estadisticas(grupos: dict[Grupo, list[Ensayo]]) -> Estadisticas:
    """Calcula medias y DE muestrales sin redondear las estadísticas fuente."""
    esperado: Estadisticas = {}
    for grupo, ensayos in grupos.items():
        operaciones = [o for r in ensayos for o in r["operaciones"]]
        latencias = [o["latencia_ps"] / 1e6 for o in operaciones if o["exito"]]
        mediciones = {
            "latencia_operaciones_us": latencias,
            "arranque_us": [r["arranque"]["total_ps"] / 1e6 for r in ensayos],
            "mensajes_clasicos": [r["costos_totales"]["mensajes_clasicos"] for r in ensayos],
            "subsistemas_emitidos": [r["costos_totales"]["subsistemas_emitidos"] for r in ensayos],
            "rondas": [r["costos_totales"]["rondas"] for r in ensayos],
        }
        fila: dict[str, Any] = {
            "ensayos": len(ensayos),
            "solicitadas": len(operaciones),
            "exitos": len(latencias),
            "fallos": len(operaciones) - len(latencias),
        }
        for nombre, valores in mediciones.items():
            fila[nombre] = (
                statistics.mean(valores) if valores else None,
                statistics.stdev(valores) if len(valores) > 1 else None,
            )
        esperado[grupo] = fila
    return esperado


@dataclass
class Comparador:
    """Cuenta las celdas contrastadas con tolerancias absoluta y relativa."""

    valores: int = 0

    def comprobar(
        self, actual: Any, referencia: float | int | None, contexto: str, tolerancia: float = 1e-7
    ) -> None:
        if referencia is None:
            exigir(actual in ("", None), f"{contexto}: se esperaba ausencia, recibido {actual!r}")
        else:
            valor = numero(actual, contexto)
            exigir(
                math.isclose(valor, referencia, rel_tol=1e-10, abs_tol=tolerancia),
                f"{contexto}: {actual!r} no coincide con {referencia!r}",
            )
        self.valores += 1


def comprobar_filas_csv(filas: list[dict[str, Any]], esperado: Estadisticas) -> dict[str, Any]:
    """Contrasta claves únicas, cuatro conteos y media/DE de los cinco indicadores."""
    contador = Comparador()
    exigir(
        len(filas) == len(esperado),
        f"CSV: se esperaban {len(esperado)} filas; se encontraron {len(filas)}",
    )
    vistos: set[Grupo] = set()
    for indice, fila in enumerate(filas):
        grupo = clave(fila, f"CSV, fila {indice + 1}")
        exigir(grupo not in vistos, f"CSV: grupo duplicado {grupo}")
        exigir(grupo in esperado, f"CSV: grupo inesperado {grupo}")
        vistos.add(grupo)
        referencia = esperado[grupo]
        for nombre in INDICADORES:
            for sufijo, valor in zip(("media", "de"), referencia[nombre]):
                columna = nombre + "_" + sufijo
                exigir(columna in fila, f"CSV: falta la columna {columna}")
                contador.comprobar(fila[columna], valor, f"CSV, {grupo}, {columna}")
        for nombre in CONTEOS:
            exigir(nombre in fila, f"CSV: falta la columna {nombre}")
            exigir(
                numero(fila[nombre], f"CSV, {grupo}, {nombre}") == referencia[nombre],
                f"CSV, {grupo}: conteo {nombre} distinto del número de registros",
            )
            contador.comprobar(fila[nombre], referencia[nombre], f"CSV, {grupo}, {nombre}")
    exigir(vistos == set(esperado), f"CSV: faltan grupos {sorted(set(esperado) - vistos)}")
    return {
        "filas_comprobadas": len(filas),
        "grupos_unicos": len(vistos),
        "indicadores_media_y_de": list(INDICADORES),
        "conteos": list(CONTEOS),
        "valores_comprobados": contador.valores,
    }


def comprobar_csv(archivo: Path, esperado: Estadisticas) -> dict[str, Any]:
    """Lee exclusivamente estadisticos_por_grupo.csv, sin verificar otros CSV."""
    with archivo.open(encoding="utf-8-sig", newline="") as stream:
        lector = csv.DictReader(stream)
        campos = lector.fieldnames or []
        exigir(
            bool(campos) and len(campos) == len(set(campos)),
            "CSV: cabecera ausente o columnas duplicadas",
        )
        filas = list(lector)
    exigir(
        all(None not in fila and all(v is not None for v in fila.values()) for fila in filas),
        "CSV: cantidad de celdas distinta de la cabecera",
    )
    return {
        "archivo": str(archivo),
        "sha256": huella(archivo),
        **comprobar_filas_csv(filas, esperado),
    }


def verificar(
    analisis: Path,
    fuente: Path = FUENTE_ORIGINAL,
    fuente_complementaria: Path | None = FUENTE_COMPLEMENTARIA,
) -> dict[str, Any]:
    """Recomputa estadísticas desde las fuentes y verifica un CSV sin escribir entradas."""
    analisis = analisis.resolve()
    exigir(analisis.is_dir(), f"No existe la carpeta de análisis: {analisis}")
    grupos, original = cargar_fuente(fuente, ESCENARIOS_BASE)
    fuentes = [original]
    if fuente_complementaria is not None:
        complementos, informacion = cargar_fuente(fuente_complementaria, ESCENARIOS_COMPLEMENTARIOS)
        exigir(not grupos.keys() & complementos.keys(), "Las fuentes contienen grupos superpuestos")
        grupos.update(complementos)
        fuentes.append(informacion)
    esperado = recomputar_estadisticas(grupos)
    csv_comprobado = comprobar_csv(analisis / "tablas/estadisticos_por_grupo.csv", esperado)
    return {
        "coinciden": True,
        "grupos_comprobados": len(grupos),
        "valores_comprobados": csv_comprobado["valores_comprobados"],
        "semillas_por_grupo": len(SEMILLAS),
        "fuentes": fuentes,
        "csv": csv_comprobado,
    }


def guardar_informe(informe: dict[str, Any], salida: Path) -> Path:
    """Crea un informe nuevo con apertura exclusiva; nunca reemplaza archivos."""
    salida = salida.resolve()
    exigir(salida.suffix.lower() == ".json", "--salida debe identificar un archivo .json")
    for carpeta in (ROOT / "reproducibilidad", ROOT / "versiones"):
        exigir(
            not salida.is_relative_to(carpeta.resolve()),
            f"La salida debe quedar fuera de la carpeta protegida {carpeta}",
        )
    contenido = json.dumps(informe, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    salida.parent.mkdir(parents=True, exist_ok=True)
    with salida.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(contenido)
    return salida


def crear_parser() -> argparse.ArgumentParser:
    """Expone fuentes, análisis y salida nueva para verificar estadísticas por grupo."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--analisis",
        type=Path,
        required=True,
        help="Carpeta generada que contiene tablas/estadisticos_por_grupo.csv",
    )
    parser.add_argument(
        "--fuente",
        type=Path,
        default=FUENTE_ORIGINAL,
        help=f"JSON o carpeta de la campaña original (predeterminado: {FUENTE_ORIGINAL})",
    )
    complementos = parser.add_mutually_exclusive_group()
    complementos.add_argument(
        "--fuente-complementaria",
        type=Path,
        default=FUENTE_COMPLEMENTARIA,
        help=("JSON o carpeta complementaria; por defecto reproducibilidad/datos"),
    )
    complementos.add_argument(
        "--sin-complementos",
        action="store_true",
        help="Verificar únicamente los 30 grupos de la campaña original",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help=(
            "Informe JSON nuevo; por defecto "
            "resultados_reproducidos/verificacion_tablas_<timestamp>.json"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Ejecuta la verificación y escribe exclusivamente un informe nuevo al terminar."""
    parser = crear_parser()
    argumentos = parser.parse_args(argv)
    instante = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    salida = argumentos.salida or (
        ROOT / f"resultados_reproducidos/verificacion_tablas_{instante}.json"
    )
    try:
        informe = verificar(
            argumentos.analisis,
            argumentos.fuente,
            None if argumentos.sin_complementos else argumentos.fuente_complementaria,
        )
        archivo = guardar_informe(informe, salida)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps({**informe, "informe": str(archivo)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
