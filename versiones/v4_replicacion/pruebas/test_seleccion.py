"""Pruebas del recurso y del protocolo de selección, antes de las escrituras."""

import unittest
from dataclasses import replace

from coordinacion.comun.protocolos import programar
from coordinacion.comun.recursos import diagnosticar, estado_recurso
from entrelazamiento.configuracion import Configuracion
from entrelazamiento.simulacion import construir


def seleccionar(tecnologia, cantidad=3, semilla=42, config=None):
    t, nodos, eventos = construir("leaderless", tecnologia, config or Configuracion(), semilla, [])
    salida = []
    selector = nodos["n0"].seleccion
    selector.al_terminar = lambda s, elegidos: salida.append(elegidos)
    programar(t, 0, selector, "iniciar", ("prueba", cantidad))
    t.init()
    t.run()
    return salida, eventos


class Seleccion(unittest.TestCase):
    def test_w5_w4_w3_entrelazados_y_medidos(self):
        salida, eventos = seleccionar("hibrido")
        self.assertEqual(len(set(salida[0])), 3)
        recursos = [e for e in eventos if e["evento"] == "w_preparado"]
        self.assertEqual([e["tamano"] for e in recursos], [5, 4, 3])
        for e in recursos:
            self.assertTrue(e["pure_genuine_entanglement"])
            self.assertAlmostEqual(e["w_fidelity"], 1)
            medidas = [
                m["bit"]
                for m in eventos
                if m["evento"] == "medicion" and m["sesion"] == e["sesion"]
            ]
            self.assertEqual(len(medidas), e["tamano"])
            self.assertEqual(sum(medidas), 1)
        self.assertFalse(any(e["nodo"] == "fuente" and e["evento"] == "medicion" for e in eventos))

    def test_clasico_sin_repetir_ni_recursos_cuanticos(self):
        salida, eventos = seleccionar("clasico")
        self.assertEqual(len(set(salida[0])), 3)
        self.assertFalse(any(e["evento"] == "foton_emitido" for e in eventos))

    def test_generacion_falla_y_agota_presupuesto(self):
        salida, eventos = seleccionar(
            "hibrido", config=replace(Configuracion(), probabilidad_generacion=0)
        )
        self.assertEqual(salida, [None])
        self.assertEqual(sum(e["evento"] == "generacion_fallida" for e in eventos), 3)
        self.assertFalse(any(e["evento"] == "seleccionado" for e in eventos))

    def test_perdida_total_no_se_convierte_en_seleccion_clasica(self):
        salida, eventos = seleccionar(
            "hibrido", config=replace(Configuracion(), atenuacion_db_m=100)
        )
        self.assertEqual(salida, [None])
        self.assertEqual(sum(e["evento"] == "foton_emitido" for e in eventos), 15)
        self.assertFalse(any(e["evento"] == "medicion" for e in eventos))

    def test_control_desfasado_no_es_entrelazado(self):
        d = diagnosticar(estado_recurso(5, "dephased_w"), 5)
        self.assertFalse(d["pure_genuine_entanglement"])
        self.assertAlmostEqual(d["min_cut_negativity"], 0)


if __name__ == "__main__":
    unittest.main()
