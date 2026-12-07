"""Entrada principal para ejecutar simulaciones de coordinación distribuida."""

# Este script permite iniciar las simulaciones desde la raíz del proyecto.
# En v4 se pueden ejecutar los mecanismos con líder único, múltiples líderes
# y sin líder global, tanto en su variante clásica como en la híbrida con W.
# El comando «simular» ejecuta el mecanismo y la variante indicados; «comparar»
# ejecuta las seis combinaciones con la carga de escrituras configurada.
# «validar» ejecuta los escenarios predefinidos de comprobación de v4.
#
# V4 es la versión predeterminada. La opción --version 3 permite utilizar
# los experimentos anteriores de elección de un participante de v3.
# --help muestra las acciones y parámetros de la versión seleccionada.
#
# Con el entorno Python preparado, ejemplos de uso desde la raíz:
#   python ejecutar.py simular --modelo lider_unico --tecnologia clasico
#   python ejecutar.py comparar --escrituras 10
#   python ejecutar.py --version 3 --help
#
# El lanzador selecciona la versión y entrega el resto de los argumentos a
# su consola. Los protocolos, la simulación y el registro de resultados
# están implementados en los módulos de cada versión. Ambas carpetas se
# incluyen en la búsqueda de paquetes porque v4 utiliza componentes de v3.
# Las pruebas automáticas se ejecutan con verificar.py; la repetición de
# campañas y el análisis de archivos se gestionan desde reproducibilidad/.

import argparse
import sys
from pathlib import Path

VERSIONES = Path(__file__).resolve().parent / "versiones"
VERSION_3 = VERSIONES / "v3_coordinacion_distribuida"
VERSION_VIGENTE = VERSIONES / "v4_replicacion"


def principal() -> int:
    selector = argparse.ArgumentParser(add_help=False)
    selector.add_argument("--version", choices=("3", "4"), default="4")
    opciones, resto = selector.parse_known_args()
    sys.argv[1:] = resto
    # La v4 importa utilidades comunes de v3; no copia ni modifica sus protocolos.
    for ruta in (VERSION_3, VERSION_VIGENTE):
        sys.path.insert(0, str(ruta))
    if opciones.version == "3":
        from coordinacion.consola import principal as iniciar_consola
    else:
        from entrelazamiento.consola import principal as iniciar_consola

    return iniciar_consola()


if __name__ == "__main__":
    raise SystemExit(principal())
