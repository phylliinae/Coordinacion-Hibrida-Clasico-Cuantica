import unittest
from types import SimpleNamespace

from entrelazamiento.almacenamiento import Escritura, almacenar


class Almacenamiento(unittest.TestCase):
    def nodo(self):
        return SimpleNamespace(
            historial={}, almacen={}, transporte=SimpleNamespace(anotar=lambda *a, **k: None)
        )

    def test_idempotencia_y_orden_independiente_de_llegada(self):
        a, b = self.nodo(), self.nodo()
        entradas = [Escritura(1, 0, 7, 2), Escritura(2, 0, 8, 1), Escritura(3, 0, 9, 2)]
        for e in entradas * 2:
            almacenar(a, e)
        for e in reversed(entradas):
            almacenar(b, e)
        self.assertEqual(a.almacen, b.almacen)
        self.assertEqual(a.historial, b.historial)
        self.assertEqual(a.almacen[0].identificador, 3)

    def test_no_acepta_id_reutilizado_con_otro_valor(self):
        n = self.nodo()
        almacenar(n, Escritura(1, 0, 7, 0))
        with self.assertRaises(ValueError):
            almacenar(n, Escritura(1, 0, 8, 0))

    def test_codificacion_sin_perdida(self):
        e = Escritura(7, 5, 123, 9)
        self.assertEqual(Escritura.decodificar(e.codificar(32), 32), e)
