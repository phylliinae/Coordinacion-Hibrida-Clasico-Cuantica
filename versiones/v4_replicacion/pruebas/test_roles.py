import unittest
from dataclasses import replace

from entrelazamiento.configuracion import Configuracion, crear_carga
from entrelazamiento.simulacion import ejecutar


class Roles(unittest.TestCase):
    def test_lider_unico_ambas_variantes(self):
        for tecnologia in ("clasico", "hibrido"):
            r, _ = ejecutar("lider_unico", tecnologia)
            self.assertEqual(r["exitos"], 3)
            self.assertEqual(len(r["arranque"]["roles"]), 1)
            for o in r["operaciones"]:
                self.assertEqual(len(o["replicas"]), 5)
                self.assertEqual(o["escritura"]["rondas"], 4)
                self.assertEqual(o["seleccion"]["estados_w"], 0)

    def test_multilider_dos_roles_activos_y_conflictos_concurrentes(self):
        salidas = []
        for tecnologia in ("clasico", "hibrido"):
            r, ev = ejecutar("multilider", tecnologia, carga=crear_carga(10, conflictos=True))
            roles = r["arranque"]["roles"]
            self.assertEqual(len(set(roles)), 2)
            self.assertEqual(set(o["receptor"] for o in r["operaciones"]), set(roles))
            self.assertEqual(r["exitos"], 10)
            self.assertEqual(
                {v["visibles"][0]["identificador"] for v in r["almacenamiento"].values()}, {9}
            )
            salidas.append(r)
            if tecnologia == "hibrido":
                self.assertEqual([e["tamano"] for e in ev if e["evento"] == "w_preparado"], [5, 4])
        self.assertEqual(salidas[0]["almacenamiento"], salidas[1]["almacenamiento"])
        self.assertEqual(
            salidas[0]["operaciones"][0]["escritura"]["mensajes_clasicos"],
            salidas[1]["operaciones"][0]["escritura"]["mensajes_clasicos"],
        )

    def test_seleccion_inicial_se_amortiza_sin_repetirse(self):
        a, _ = ejecutar("multilider", "hibrido", carga=crear_carga(1))
        b, _ = ejecutar("multilider", "hibrido", carga=crear_carga(10))
        self.assertEqual(a["arranque"], b["arranque"])
        self.assertAlmostEqual(
            a["amortizacion"]["arranque_ps_por_exito"],
            10 * b["amortizacion"]["arranque_ps_por_exito"],
        )

    def test_sin_roles_no_se_escribe(self):
        r, _ = ejecutar(
            "multilider", "hibrido", replace(Configuracion(), probabilidad_generacion=0)
        )
        self.assertEqual(r["exitos"], 0)
        self.assertEqual(r["fallos"], 3)
        self.assertTrue(all(o["latencia_ps"] is None for o in r["operaciones"]))
        self.assertFalse(any(v["historial"] for v in r["almacenamiento"].values()))
