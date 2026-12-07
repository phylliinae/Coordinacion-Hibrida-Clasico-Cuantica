"""Comprueba los estados con NumPy; no sustituye la integración de SeQUeNCe."""

import unittest

import numpy as np
from coordinacion.comun.recursos import diagnosticar, estado_recurso, matriz_densidad


class PruebasEstados(unittest.TestCase):
    def test_w_esta_normalizado_y_tiene_una_excitacion(self):
        for cantidad in range(2, 7):
            estado = estado_recurso(cantidad, "w")
            self.assertAlmostEqual(float(np.vdot(estado, estado).real), 1)
            self.assertEqual(np.count_nonzero(estado), cantidad)
            for indice in np.flatnonzero(estado):
                self.assertEqual(int(indice).bit_count(), 1)

    def test_w_puro_esta_entrelazado_en_todos_los_cortes(self):
        for cantidad in range(2, 7):
            verificacion = diagnosticar(estado_recurso(cantidad, "w"), cantidad)
            self.assertTrue(verificacion["pure_genuine_entanglement"])
            self.assertAlmostEqual(
                verificacion["min_cut_negativity"], np.sqrt(cantidad - 1) / cantidad
            )

    def test_desfasado_conserva_probabilidades_pero_no_entrelazamiento(self):
        for cantidad in (2, 3, 4):
            puro = matriz_densidad(estado_recurso(cantidad, "w"))
            desfasado = estado_recurso(cantidad, "dephased_w")
            np.testing.assert_allclose(np.diag(puro), np.diag(desfasado))
            verificacion = diagnosticar(desfasado, cantidad)
            self.assertAlmostEqual(verificacion["min_cut_negativity"], 0)
            self.assertFalse(verificacion["pure_genuine_entanglement"])

    def test_producto_es_separable_y_ghz_esta_entrelazado(self):
        self.assertAlmostEqual(
            diagnosticar(estado_recurso(3, "product"), 3)["min_cut_negativity"], 0
        )
        self.assertTrue(diagnosticar(estado_recurso(3, "ghz"), 3)["pure_genuine_entanglement"])


if __name__ == "__main__":
    unittest.main()
