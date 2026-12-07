"""Ejecuta las pruebas de la versión vigente sin depender de la carpeta actual."""

# Punto de entrada a las pruebas automáticas de los mecanismos de coordinación.
# Comprueba los comportamientos definidos en las pruebas de cada versión,
# como la selección de participantes, el almacenamiento y las confirmaciones.
# Utiliza v4 por defecto; --version 3 selecciona las pruebas de v3.
# Sin opciones adicionales descubre todos los archivos test_*.py de esa versión.
# --solo-unitarias limita la ejecución a test_unitarias y, en v3, test_recursos.
# Emplea el mismo intérprete de Python, configura las rutas de importación y
# devuelve el código de salida de unittest para indicar éxito o fallo.
# La comprobación de cifras y la repetición de campañas experimentales tienen
# sus propias herramientas en reproducibilidad/.

import argparse
import os
import subprocess
import sys

from ejecutar import VERSION_3, VERSION_VIGENTE


def principal() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", choices=("3", "4"), default="4")
    parser.add_argument(
        "--solo-unitarias",
        action="store_true",
        help="Comprobar reglas y archivos sin cargar SeQUeNCe",
    )
    args = parser.parse_args()
    entorno = os.environ.copy()
    vigente = VERSION_3 if args.version == "3" else VERSION_VIGENTE
    entorno["PYTHONPATH"] = os.pathsep.join(map(str, (vigente, VERSION_3)))
    comando = [sys.executable, "-B", "-m", "unittest"]
    if args.solo_unitarias:
        comando += ["pruebas.test_unitarias"]
        if args.version == "3":
            comando += ["pruebas.test_recursos"]
        comando += ["-v"]
    else:
        comando += [
            "discover",
            "-s",
            str(vigente / "pruebas"),
            "-p",
            "test_*.py",
            "-v",
        ]
    return subprocess.run(comando, cwd=vigente, env=entorno, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(principal())
