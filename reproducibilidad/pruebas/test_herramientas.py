"""Comprueba protección de datos, portabilidad y referencias sin ejecutar SeQUeNCe."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre, SCRIPTS / f"{nombre}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = module
    spec.loader.exec_module(module)
    return module


ANALISIS = cargar("analizar_resultados")
REPRODUCCION = cargar("reproducir_simulaciones")
ANCLAS = cargar("verificar_ancla")
TABLAS = cargar("verificar_tablas")


class ProteccionYPortabilidad(unittest.TestCase):
    def test_ayuda_sin_dependencias_desde_otro_directorio(self):
        """Las CLI pueden consultarse incluso sin paquetes instalados."""
        with tempfile.TemporaryDirectory() as directory:
            for script in SCRIPTS.glob("*.py"):
                with self.subTest(script=script.name):
                    result = subprocess.run(
                        [sys.executable, "-I", "-S", "-B", str(script), "--help"],
                        cwd=directory,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("--salida", result.stdout)
                    self.assertNotIn("--texto-tesis", result.stdout)

    def test_no_se_admiten_salidas_en_fuentes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for module in (REPRODUCCION, ANCLAS):
                for protected in ("versiones", "reproducibilidad"):
                    with self.subTest(module=module.__name__, protected=protected):
                        with self.assertRaises(ValueError):
                            module.validar_salida(root / protected / "nuevo", root)
            with self.assertRaises(ValueError):
                ANALISIS.validar_salida(root / "reproducibilidad/nuevo", root, [])

    def test_analisis_rechaza_directorio_existente_aunque_este_vacio(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileExistsError):
                ANALISIS.validar_salida(Path(directory), Path(directory), [])

    def test_informe_nuevo_no_reemplaza_el_anterior(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "informe.json"
            TABLAS.guardar_informe({"primero": True}, path)
            original = path.read_bytes()
            with self.assertRaises(FileExistsError):
                TABLAS.guardar_informe({"primero": False}, path)
            self.assertEqual(path.read_bytes(), original)

    def test_manifiestos_windows_y_linux_identifican_los_mismos_archivos(self):
        windows = {"versiones\\v4\\archivo.py": "huella"}
        linux = {"versiones/v4/archivo.py": "huella"}
        self.assertEqual(ANALISIS.normalizar_huellas(windows), linux)
        with self.assertRaises(ValueError):
            ANALISIS.normalizar_huellas({**windows, **linux})

    def test_una_huella_incorrecta_no_crea_productos(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "campana"
            source.mkdir()
            (source / "resultados.json").write_text("[]", encoding="utf-8")
            (source / "eventos.jsonl.gz").write_bytes(b"")
            (source / "manifest.json").write_text(
                json.dumps(
                    {
                        "resultados_sha256": {"resultados.json": "huella_incorrecta"},
                        "codigo_sha256": {},
                    }
                ),
                encoding="utf-8",
            )
            before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
            with self.assertRaises(ValueError):
                ANALISIS.validar_fuentes(root, [source])
            after = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
            self.assertEqual(before, after)


class ReferenciasDeterministas(unittest.TestCase):
    def casos(self):
        return [
            {
                "escenario": "ideal_1",
                "semilla": 1000,
                "modelo": model,
                "tecnologia": technology,
                "ensayo": index,
            }
            for index, (model, technology) in enumerate(ANCLAS.COMBINACIONES)
        ]

    def test_las_seis_referencias_deben_ser_distintas_y_completas(self):
        rows = self.casos()
        self.assertEqual(len(ANCLAS.seleccionar_anclas(rows)), 6)
        with self.assertRaises(ValueError):
            ANCLAS.seleccionar_anclas(rows[:-1])
        with self.assertRaises(ValueError):
            ANCLAS.seleccionar_anclas(rows + [rows[0]])

    def test_la_comparacion_detecta_cambios_en_los_resultados(self):
        expected = {"escenario": "anterior", "ensayo": 1, "latencia": 10}
        actual = {"escenario": "nuevo", "ensayo": 2, "latencia": 10}
        self.assertTrue(ANCLAS.comparar_resultados(expected, actual)["coincide"])
        actual["latencia"] = 11
        result = ANCLAS.comparar_resultados(expected, actual)
        self.assertFalse(result["coincide"])
        self.assertEqual(result["diferencias"][0]["ruta"], "/latencia")


if __name__ == "__main__":
    unittest.main()
