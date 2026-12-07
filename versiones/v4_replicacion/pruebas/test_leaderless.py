import unittest
from collections import Counter
from dataclasses import replace

from entrelazamiento.configuracion import Configuracion, Escritura, crear_carga
from entrelazamiento.simulacion import ejecutar
from test_seleccion import seleccionar


class Leaderless(unittest.TestCase):
    def test_cinco_receptores_concurrentes_w5_w4_w3_por_operacion(self):
        for tecnologia in ("clasico", "hibrido"):
            r, eventos = ejecutar("leaderless", tecnologia, carga=crear_carga(5, conflictos=True))
            self.assertEqual(r["exitos"], 5)
            self.assertEqual(r["arranque"]["roles"], ())
            self.assertEqual(len(set(o["receptor"] for o in r["operaciones"])), 5)
            for op in r["operaciones"]:
                self.assertEqual(len(set(op["replicas"])), 3)
                if tecnologia == "hibrido":
                    estados = [
                        e["tamano"]
                        for e in eventos
                        if e["evento"] == "w_preparado"
                        and e["sesion"].startswith(f"op:{op['id']}/")
                    ]
                    self.assertEqual(estados, [5, 4, 3])
                    self.assertEqual(op["seleccion"]["mediciones"], 12)
                    self.assertEqual(op["seleccion"]["rondas"], 15)
            conjuntos = [set(o["replicas"]) for o in r["operaciones"]]
            self.assertTrue(all(a & b for a in conjuntos for b in conjuntos))
            # Confirma historial, no que cada escritura quede como valor visible.
            for estado in r["almacenamiento"].values():
                if estado["historial"]:
                    self.assertEqual(
                        estado["visibles"][0]["identificador"], max(estado["historial"])
                    )

    def test_configurable_mayoria_sin_reemplazo(self):
        for n, q in ((3, 2), (6, 4)):
            r, _ = ejecutar("leaderless", "hibrido", replace(Configuracion(), nodos=n, quorum=q))
            self.assertEqual(r["exitos"], 3)
            self.assertTrue(all(len(set(o["replicas"])) == q for o in r["operaciones"]))

    def test_perdidas_reintentos_y_fallos_identificados(self):
        cfg = replace(Configuracion(), atenuacion_db_m=0.001, maximo_intentos=3)
        observados = []
        for semilla in range(10):
            r, _ = ejecutar("leaderless", "hibrido", cfg, semilla, crear_carga(2))
            observados.append(r)
            for op in r["operaciones"]:
                self.assertEqual(op["latencia_ps"] is not None, op["exito"])
                self.assertGreater(op["duracion_observada_ps"], 0)
        self.assertGreater(sum(r["exitos"] for r in observados), 0)
        self.assertGreater(sum(r["fallos"] for r in observados), 0)
        self.assertGreater(sum(r["costos_totales"]["intentos_agotados"] for r in observados), 0)

    def test_fallo_total_no_confirma_ni_almacena(self):
        r, _ = ejecutar(
            "leaderless", "hibrido", replace(Configuracion(), probabilidad_generacion=0)
        )
        self.assertEqual(r["fallos"], 3)
        self.assertEqual(r["exitos"], 0)
        self.assertFalse(any(v["historial"] for v in r["almacenamiento"].values()))

    def test_seleccion_aproximadamente_uniforme(self):
        # Guardia contra un ganador fijo o sesgo grosero, no demostración estadística.
        for tecnologia in ("clasico", "hibrido"):
            cuentas = Counter(
                seleccionar(tecnologia, 1, semilla)[0][0][0] for semilla in range(200)
            )
            self.assertEqual(len(cuentas), 5)
            self.assertTrue(all(20 <= c <= 65 for c in cuentas.values()), cuentas)

    def test_ids_duplicados_se_rechazan(self):
        carga = [(0, Escritura(1, 0, 1, 0)), (0, Escritura(1, 0, 2, 0))]
        with self.assertRaises(ValueError):
            ejecutar(carga=carga)

    def test_condiciones_invalidas(self):
        for cfg in (
            replace(Configuracion(), quorum=2),
            replace(Configuracion(), nodos=7),
            replace(Configuracion(), lideres=1),
            replace(Configuracion(), medicion_ps=0),
        ):
            with self.assertRaises(ValueError):
                cfg.validar()
