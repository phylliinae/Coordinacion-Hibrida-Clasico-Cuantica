"""Ejecuta el factorial temporal 3 x 3 mediante la API existente de v4.

La campaña completa conserva el orden original de celdas, escenarios, mecanismos,
variantes y semillas. ``--piloto`` ejecuta solo los seis casos de referencia.
Importar este archivo o consultar ``--help`` no carga SeQUeNCe.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

REPOSITORIO_PREDETERMINADO = Path(__file__).resolve().parents[2]
MANIFIESTO_RELATIVO = (
    Path("versiones")
    / "v4_replicacion"
    / "resultados"
    / "validacion_w_final_20261123"
    / "manifest.json"
)
US = 1_000_000
PREPARACIONES = (100_000, 1_000_000, 10_000_000)
MEDICIONES = (10_000, 100_000, 1_000_000)
MODELOS = ("lider_unico", "multilider", "leaderless")
VARIANTES = ("clasico", "hibrido")
SEMILLAS = tuple(range(1000, 1010))
ESCENARIOS = (
    {"nombre": "ideal_1", "escrituras": 1, "atenuacion_db_m": 0},
    {"nombre": "ideal_3", "escrituras": 3, "atenuacion_db_m": 0},
    {"nombre": "ideal_10", "escrituras": 10, "atenuacion_db_m": 0},
    {"nombre": "perdidas_3", "escrituras": 3, "atenuacion_db_m": 0.001},
)
PAQUETES = ("sequence", "numpy", "scipy", "qutip", "qutip-qip", "matplotlib")
Ensayo = tuple[str, str, str, Any, int, Any]


def sha256(ruta: Path) -> str:
    """Calcula el SHA-256 de un archivo sin cargarlo completo en memoria."""
    resumen = hashlib.sha256()
    with Path(ruta).open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def validar_repositorio(repositorio: Path) -> Path:
    """Resuelve la raíz y exige los paquetes locales y el manifiesto original."""
    raiz = Path(repositorio).expanduser().resolve()
    for version_local, paquete in (
        ("v3_coordinacion_distribuida", "coordinacion"),
        ("v4_replicacion", "entrelazamiento"),
    ):
        entrada = raiz / "versiones" / version_local / paquete / "__init__.py"
        if not entrada.is_file():
            raise ValueError(f"Repositorio incompleto: falta {entrada}")
    if not (raiz / MANIFIESTO_RELATIVO).is_file():
        raise ValueError(f"Falta el manifiesto original: {raiz / MANIFIESTO_RELATIVO}")
    return raiz


def validar_salida(salida: Path, repositorio: Path) -> Path:
    """Exige un directorio nuevo fuera de versiones y reproducibilidad."""
    entrada = Path(salida).expanduser()
    if entrada.exists() or entrada.is_symlink():
        raise ValueError(f"La salida debe ser un directorio nuevo: {entrada}")
    destino = entrada.resolve()
    raiz = Path(repositorio).expanduser().resolve()
    for protegida in (
        raiz / "versiones",
        raiz / "reproducibilidad",
        raiz / "dependencias",
        raiz / ".git",
    ):
        if destino.is_relative_to(protegida.resolve()):
            raise ValueError(f"No se permite una salida dentro de {protegida}")
    for padre in destino.parents:
        if padre.exists() and not padre.is_dir():
            raise ValueError(f"Un componente de la salida no es un directorio: {padre}")
    return destino


def validar_fuentes(repositorio: Path) -> dict[str, str]:
    """Exige las mismas 26 fuentes y SHA-256 que el manifiesto original de v4.

    Devuelve rutas relativas normalizadas y sus hashes para registrar la
    comprobación en el entorno de ejecución. No ejecuta el simulador.
    """
    raiz = Path(repositorio).expanduser().resolve()
    manifiesto = raiz / MANIFIESTO_RELATIVO
    with manifiesto.open(encoding="utf-8") as archivo:
        contenido = json.load(archivo)
    esperados = contenido.get("codigo_sha256") if isinstance(contenido, dict) else None
    if not isinstance(esperados, dict) or len(esperados) != 26:
        raise ValueError("El manifiesto original debe identificar exactamente 26 fuentes")
    rutas: dict[str, str] = {}
    for nombre, resumen in esperados.items():
        if not isinstance(nombre, str) or not isinstance(resumen, str):
            raise ValueError("El manifiesto contiene una fuente o un SHA-256 inválido")
        relativo = Path(nombre.replace("\\", "/"))
        ruta = (raiz / relativo).resolve()
        if relativo.is_absolute() or not ruta.is_relative_to(raiz / "versiones"):
            raise ValueError(f"Fuente fuera de versiones en el manifiesto: {nombre}")
        normalizado = relativo.as_posix()
        if normalizado in rutas:
            raise ValueError(f"Fuente duplicada en el manifiesto: {nombre}")
        if len(resumen) != 64 or any(c not in "0123456789abcdef" for c in resumen):
            raise ValueError(f"SHA-256 inválido para {nombre}")
        if not ruta.is_file() or sha256(ruta) != resumen:
            raise ValueError(f"Fuente distinta de la campaña original de v4: {nombre}")
        rutas[normalizado] = resumen
    actuales = {
        p.relative_to(raiz).as_posix()
        for p in (
            *(raiz / "versiones/v4_replicacion/entrelazamiento").glob("*.py"),
            *(raiz / "versiones/v3_coordinacion_distribuida/coordinacion").rglob("*.py"),
        )
    }
    if actuales != set(rutas):
        raise ValueError("El conjunto de fuentes locales difiere de las 26 fuentes originales")
    return rutas


def celdas() -> list[dict[str, Any]]:
    """Devuelve las nueve celdas, con la referencia 1/0,1 us en primer lugar."""
    pares = [(p, m) for p in PREPARACIONES for m in MEDICIONES]
    pares.remove((US, US // 10))
    pares.insert(0, (US, US // 10))
    return [
        {
            "id": f"p{preparacion}_m{medicion}",
            "preparacion_ps": preparacion,
            "medicion_ps": medicion,
            "preparacion_us": preparacion / US,
            "medicion_us": medicion / US,
        }
        for preparacion, medicion in pares
    ]


def crear_plan(piloto: bool = False) -> dict[str, Any]:
    """Construye el diseño sin dependencias científicas ni efectos secundarios.

    El plan completo tiene 2.160 ensayos y 9.180 operaciones solicitadas. El
    piloto conserva solo la celda de referencia, ideal_1 y semilla 1000: seis
    ensayos y seis operaciones. Cada llamada devuelve estructuras nuevas.
    """
    if type(piloto) is not bool:
        raise ValueError("piloto debe ser booleano")
    seleccion = celdas()[:1] if piloto else celdas()
    escenarios = [dict(escenario) for escenario in (ESCENARIOS[:1] if piloto else ESCENARIOS)]
    semillas = list(SEMILLAS[:1] if piloto else SEMILLAS)
    combinaciones = len(seleccion) * len(MODELOS) * len(VARIANTES) * len(semillas)
    return {
        "objetivo": "Sensibilidad de la comparación clásica/híbrida a preparación y medición",
        "tipo": "Factorial completo 3 x 3; análisis descriptivo condicionado al modelo",
        "modo": "piloto" if piloto else "completo",
        "celdas": seleccion,
        "escenarios": escenarios,
        "modelos": list(MODELOS),
        "variantes": list(VARIANTES),
        "semillas": semillas,
        "ensayos": combinaciones * len(escenarios),
        "operaciones_solicitadas": combinaciones * sum(e["escrituras"] for e in escenarios),
        "control": "Sorteo clásico 0,1 us y demás parámetros sin cambios",
        "rango": "0,1x, 1x y 10x de cada costo original; no calibrado a hardware",
        "no_incluye": "Conflictos y generación nula: no se repiten en este barrido",
        "estadistica": "Ensayo/semilla como réplica; latencia condicionada al éxito; fallos separados",
        "tiempos": "Arranque, latencia operativa y cierre desde t=0 diferenciados",
        "restricciones": "Sin modificación de fuentes ni resultados originales; solo archivos nuevos",
    }


def construir_ensayos(
    celda: dict[str, Any],
    tipo_configuracion: Callable[[], Any],
    crear_carga: Callable[..., Any],
    piloto: bool = False,
) -> list[Ensayo]:
    """Construye una celda con el contrato de ``entrelazamiento.consola.guardar``.

    Las dos fábricas se inyectan para comprobar el plan con una dataclass de
    prueba. El orden es escenario, mecanismo, variante y semilla, como en el
    barrido original; solo cambia preparación, medición y atenuación declaradas.
    """
    plan = crear_plan(piloto)
    if celda not in plan["celdas"]:
        raise ValueError("Celda ajena al plan seleccionado")
    configuracion = replace(
        tipo_configuracion(),
        preparacion_ps=celda["preparacion_ps"],
        medicion_ps=celda["medicion_ps"],
    )
    ensayos = []
    for escenario in plan["escenarios"]:
        actual = replace(configuracion, atenuacion_db_m=escenario["atenuacion_db_m"])
        actual.validar()
        for modelo in MODELOS:
            for variante in VARIANTES:
                for semilla in plan["semillas"]:
                    ensayos.append(
                        (
                            escenario["nombre"],
                            modelo,
                            variante,
                            actual,
                            semilla,
                            crear_carga(escenario["escrituras"]),
                        )
                    )
    return ensayos


def progreso(celda: str, ensayos: list[Ensayo]) -> Iterable[Ensayo]:
    """Informa cada 30 ensayos sin cambiar el orden consumido por guardar()."""
    for indice, ensayo in enumerate(ensayos):
        if indice % 30 == 0:
            print(f"{celda}: {indice}/{len(ensayos)} ensayos", flush=True)
        yield ensayo


def escribir_json_nuevo(ruta: Path, contenido: Any) -> None:
    """Escribe metadatos en modo exclusivo dentro de la salida ya reservada."""
    with ruta.open("x", encoding="utf-8") as archivo:
        json.dump(contenido, archivo, ensure_ascii=False, indent=2)
        archivo.write("\n")


def crear_parser() -> argparse.ArgumentParser:
    """Construye la CLI sin cargar paquetes científicos."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repositorio",
        type=Path,
        default=REPOSITORIO_PREDETERMINADO,
        help="raíz del repositorio (por defecto, dos directorios sobre este script)",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help="directorio totalmente nuevo; por defecto resultados_reproducidos/sensibilidad_TIMESTAMP",
    )
    parser.add_argument(
        "--piloto",
        action="store_true",
        help="solo referencia 1/0,1 us, ideal_1, tres mecanismos, dos variantes y semilla 1000",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Valida fuentes y salida, ejecuta v4 y conserva diseño y entorno."""
    parser = crear_parser()
    args = parser.parse_args(argv)
    try:
        raiz = validar_repositorio(args.repositorio)
        marca = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        salida = args.salida or (raiz / "resultados_reproducidos" / f"sensibilidad_{marca}")
        destino = validar_salida(salida, raiz)
        fuentes = validar_fuentes(raiz)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(
        f"Verificadas las {len(fuentes)} fuentes contra el manifiesto original de v4.", flush=True
    )
    # Evita generar cachés de bytecode dentro de los árboles de fuentes.
    sys.dont_write_bytecode = True
    for subdirectorio in ("v3_coordinacion_distribuida", "v4_replicacion"):
        sys.path.insert(0, str(raiz / "versiones" / subdirectorio))
    from entrelazamiento.almacenamiento import crear_carga
    from entrelazamiento.configuracion import Configuracion
    from entrelazamiento.consola import guardar

    plan = crear_plan(args.piloto)
    lotes = [
        (celda, construir_ensayos(celda, Configuracion, crear_carga, args.piloto))
        for celda in plan["celdas"]
    ]
    paquetes: dict[str, str | None] = {}
    for nombre in PAQUETES:
        try:
            paquetes[nombre] = version(nombre)
        except PackageNotFoundError:
            paquetes[nombre] = None
    inicio_utc = datetime.now(timezone.utc).isoformat()
    entorno = {
        "proposito": "Registrar el entorno, las fuentes verificadas y la finalización de esta ejecución",
        "python": sys.version,
        "plataforma": platform.platform(),
        "ejecutable": sys.executable,
        "paquetes": paquetes,
        "metadatos_ausentes": [nombre for nombre, valor in paquetes.items() if valor is None],
        "comando": sys.argv if argv is None else [str(Path(__file__).resolve()), *argv],
        "repositorio": str(raiz),
        "salida": str(destino),
        "inicio_utc": inicio_utc,
        "modo": plan["modo"],
        "manifiesto_fuentes": MANIFIESTO_RELATIVO.as_posix(),
        "manifiesto_fuentes_sha256": sha256(raiz / MANIFIESTO_RELATIVO),
        "codigo_sha256_verificado": fuentes,
        "celdas_completadas": [],
        "nota_tiempo_real": "El tiempo real de cómputo no es latencia simulada",
    }
    # La reserva exclusiva impide reanudar o sobrescribir una salida existente.
    destino.mkdir(parents=True, exist_ok=False)
    escribir_json_nuevo(destino / "diseno.json", {"fecha_utc": inicio_utc, **plan})
    inicio = time.perf_counter()
    try:
        for celda, ensayos in lotes:
            inicio_celda = time.perf_counter()
            guardar(destino / celda["id"], progreso(celda["id"], ensayos))
            duracion = time.perf_counter() - inicio_celda
            entorno["celdas_completadas"].append(
                {"id": celda["id"], "ensayos": len(ensayos), "tiempo_real_ejecucion_s": duracion}
            )
            print(
                f"Terminada {celda['id']}: {len(ensayos)} ensayos en {duracion:.2f} s", flush=True
            )
        entorno["estado"] = "completado"
    except BaseException as error:
        entorno["estado"] = "interrumpido" if isinstance(error, KeyboardInterrupt) else "fallido"
        entorno["error"] = {"tipo": type(error).__name__, "mensaje": str(error)}
        raise
    finally:
        entorno["fin_utc"] = datetime.now(timezone.utc).isoformat()
        entorno["tiempo_real_ejecucion_s"] = time.perf_counter() - inicio
        escribir_json_nuevo(destino / "entorno_ejecucion.json", entorno)
    print(
        f"Finalizada sensibilidad {plan['modo']}: {plan['ensayos']} ensayos; {destino}", flush=True
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
