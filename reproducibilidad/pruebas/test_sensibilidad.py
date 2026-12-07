"""Verifica el plan temporal y sus protecciones sin ejecutar SeQUeNCe."""

import importlib.util
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SPEC = importlib.util.spec_from_file_location(
    "sensibilidad_runner", SCRIPTS / "ejecutar_sensibilidad.py"
)
RUNNER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = RUNNER
SPEC.loader.exec_module(RUNNER)


@dataclass(frozen=True)
class ConfiguracionDePrueba:
    preparacion_ps: int = 1_000_000
    medicion_ps: int = 100_000
    atenuacion_db_m: float = 0
    sorteo_clasico_ps: int = 100_000
    espera_intento_ps: int = 1_000_000_000
    maximo_intentos: int = 3

    def validar(self):
        if self.preparacion_ps <= 0 or self.medicion_ps <= 0:
            raise ValueError("Tiempo no positivo")


class PlanTemporal(unittest.TestCase):
    def test_factorial_y_cargas_conservan_los_parametros_no_variados(self):
        plan = RUNNER.crear_plan()
        self.assertEqual(len(plan["celdas"]), 9)
        self.assertEqual(plan["semillas"], list(range(1000, 1010)))
        ensayos = [
            trial
            for cell in plan["celdas"]
            for trial in RUNNER.construir_ensayos(cell, ConfiguracionDePrueba, lambda n: [None] * n)
        ]
        self.assertEqual(len(ensayos), 2160)
        self.assertEqual(sum(len(trial[-1]) for trial in ensayos), 9180)
        self.assertEqual({trial[3].sorteo_clasico_ps for trial in ensayos}, {100_000})
        self.assertEqual({trial[3].espera_intento_ps for trial in ensayos}, {1_000_000_000})
        self.assertEqual({trial[3].maximo_intentos for trial in ensayos}, {3})
        self.assertEqual(
            {trial[0] for trial in ensayos}, {"ideal_1", "ideal_3", "ideal_10", "perdidas_3"}
        )

    def test_piloto_es_solo_la_referencia_y_no_un_barrido_completo(self):
        plan = RUNNER.crear_plan(True)
        ensayos = RUNNER.construir_ensayos(
            plan["celdas"][0], ConfiguracionDePrueba, lambda n: [None] * n, True
        )
        self.assertEqual(len(ensayos), 6)
        self.assertEqual({trial[0] for trial in ensayos}, {"ideal_1"})
        self.assertEqual({trial[4] for trial in ensayos}, {1000})
        self.assertEqual(
            {(trial[3].preparacion_ps, trial[3].medicion_ps) for trial in ensayos},
            {(1_000_000, 100_000)},
        )

    def test_plan_nuevo_no_comparte_listas_mutables(self):
        first = RUNNER.crear_plan()
        first["semillas"].clear()
        first["celdas"][0]["medicion_ps"] = 1
        second = RUNNER.crear_plan()
        self.assertEqual(len(second["semillas"]), 10)
        self.assertEqual(second["celdas"][0]["medicion_ps"], 100_000)

    def test_rechaza_salidas_existentes_y_carpetas_de_fuentes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("versiones", "reproducibilidad", "dependencias", ".git"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    RUNNER.validar_salida(root / name / "nueva", root)
            with self.assertRaises(ValueError):
                RUNNER.validar_salida(root, root)


if __name__ == "__main__":
    unittest.main()
