import unittest
from dataclasses import replace

from entrelazamiento.configuracion import Configuracion, crear_carga
from entrelazamiento.simulacion import ejecutar


class Metricas(unittest.TestCase):
    def test_suma_fases_y_contadores_separados(self):
        for modelo in ("lider_unico", "multilider", "leaderless"):
            r, _ = ejecutar(modelo, "hibrido", carga=crear_carga(2))
            fases = [r["arranque"]["seleccion"], r["arranque"]["establecimiento"]]
            fases += [o["costos"] for o in r["operaciones"]]
            for campo in ("mensajes_clasicos", "subsistemas_emitidos", "rondas", "mediciones"):
                self.assertEqual(r["costos_totales"][campo], sum(f[campo] for f in fases))
            for o in r["operaciones"]:
                self.assertEqual(o["latencia_ps"], o["seleccion_ps"] + o["ejecucion_ps"])

    def test_preparacion_y_medicion_cuestan_tiempo(self):
        base = Configuracion()
        a, _ = ejecutar("leaderless", "hibrido", base, carga=crear_carga(1))
        b, _ = ejecutar(
            "leaderless",
            "hibrido",
            replace(base, preparacion_ps=base.preparacion_ps + 1_000_000),
            carga=crear_carga(1),
        )
        c, _ = ejecutar(
            "leaderless",
            "hibrido",
            replace(base, medicion_ps=base.medicion_ps + 1_000_000),
            carga=crear_carga(1),
        )
        self.assertEqual(
            b["operaciones"][0]["latencia_ps"] - a["operaciones"][0]["latencia_ps"], 3_000_000
        )
        self.assertEqual(
            c["operaciones"][0]["latencia_ps"] - a["operaciones"][0]["latencia_ps"], 3_000_000
        )
        self.assertEqual(a["costos_totales"]["medicion_acumulada_ps"], 12 * base.medicion_ps)

    def test_fuente_compartida_contabiliza_esperas(self):
        r, _ = ejecutar("leaderless", "hibrido", carga=crear_carga(10))
        self.assertGreater(r["costos_totales"]["espera_fuente_acumulada_ps"], 0)

    def test_reproducible_misma_semilla(self):
        a = ejecutar("leaderless", "hibrido", semilla=19)
        b = ejecutar("leaderless", "hibrido", semilla=19)
        self.assertEqual(a, b)

    def test_fallo_roles_no_oculta_costo(self):
        r, _ = ejecutar(
            "lider_unico", "hibrido", replace(Configuracion(), probabilidad_generacion=0)
        )
        self.assertFalse(r["arranque"]["exito"])
        self.assertGreater(r["arranque"]["total_ps"], 0)
        self.assertIsNone(r["amortizacion"]["arranque_ps_por_exito"])
