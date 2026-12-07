"""Integración con estados y eventos reales de SeQUeNCe; sin sustitutos del simulador."""

import inspect
import unittest
from dataclasses import replace

import numpy as np
from coordinacion.comun.configuracion import Configuracion
from coordinacion.comun.protocolos import FuenteCuantica, NodoParticipante, Participante
from coordinacion.comun.recursos import (
    RegistroLocal,
    crear_circuito,
    diagnosticar,
    estado_recurso,
    matriz_densidad,
    preparar_recurso,
)
from coordinacion.comun.simulacion import ejecutar
from sequence.components.photon import Photon
from sequence.kernel.quantum_manager import QuantumManager
from sequence.kernel.timeline import Timeline


class PruebasIntegracionRecursos(unittest.TestCase):
    def test_preparacion_con_puertas_y_entrelazamiento_en_todos_los_cortes(self):
        previous = QuantumManager.get_active_formalism()
        try:
            for n in (2, 3, 4, 5, 6):
                timeline = Timeline(formalism="ket_vector")
                keys = [timeline.quantum_manager.new() for _ in range(n)]
                gates = preparar_recurso(timeline.quantum_manager, keys, "w")
                state = timeline.quantum_manager.get(keys[0]).state
                np.testing.assert_allclose(
                    matriz_densidad(state), matriz_densidad(estado_recurso(n, "w")), atol=1e-12
                )
                check = diagnosticar(state, n)
                self.assertTrue(check["pure_genuine_entanglement"])
                self.assertAlmostEqual(check["min_cut_negativity"], np.sqrt(n - 1) / n)
                self.assertEqual(gates, 1 + 13 * (n - 1))
                self.assertEqual(crear_circuito(n, "w").measured_qubits, [])
        finally:
            QuantumManager.set_global_manager_formalism(previous)

    def test_controles_separables_y_ghz_entrelazado(self):
        for n in (2, 3, 4):
            w = estado_recurso(n, "w")
            dephased = estado_recurso(n, "dephased_w")
            np.testing.assert_allclose(np.diag(matriz_densidad(w)), np.diag(dephased))
            for modo in ("product", "dephased_w"):
                check = diagnosticar(estado_recurso(n, modo), n)
                self.assertAlmostEqual(check["min_cut_negativity"], 0)
                self.assertFalse(check["pure_genuine_entanglement"])
            self.assertAlmostEqual(diagnosticar(dephased, n)["w_fidelity"], 1 / n)
            self.assertEqual(diagnosticar(dephased, n)["off_diagonal_norm"], 0)
            self.assertTrue(diagnosticar(estado_recurso(n, "ghz"), n)["pure_genuine_entanglement"])

    def test_medicion_local_sin_consultas_globales_para_decidir(self):
        for cls in (Participante, RegistroLocal):
            code = inspect.getsource(cls)
            self.assertNotIn("quantum_manager.get(", code)
            self.assertNotIn("quantum_manager.states", code)
            self.assertNotIn("auditor", code)
        self.assertNotIn(".measure(", inspect.getsource(FuenteCuantica))
        timeline = Timeline()
        node = NodoParticipante("only_owner", timeline, seed=7)
        photon = Photon("local", timeline, location=node, use_qm=True)
        photon.round_id = 0
        registro = RegistroLocal(node, photon, lambda *args, **kwargs: None)
        self.assertEqual(registro.medir(), 0)
        with self.assertRaises(RuntimeError):
            registro.medir()


class PruebasIntegracionProtocolos(unittest.TestCase):
    def test_acuerdo_ideal_tarea_equivalente_y_tamanos(self):
        for n in (2, 3, 4, 6):
            configuracion = Configuracion(cantidad_nodos=n, maximo_rondas=1)
            for modo in ("w", "classical_rank"):
                with self.subTest(n=n, mode=modo):
                    metrics, events, audit = ejecutar(modo, configuracion=configuracion)
                    self.assertTrue(metrics["completed"])
                    self.assertTrue(metrics["agreement"])
                    self.assertEqual(metrics["recognized_nodes"], n)
                    self.assertIn(metrics["elected_leader"], [f"n{i}" for i in range(n)])
                    self.assertEqual(metrics["classical_sent"], metrics["classical_received"])
                    self.assertEqual(metrics["photons_lost_inferred"], 0)
                    self.assertEqual(metrics["latency_ps"], 21000000 if modo == "w" else 10000000)
                    if modo == "w":
                        self.assertEqual(metrics["classical_sent"], 3 * n * (n - 1) + n)
                        self.assertEqual(metrics["photons_sent"], n)
                        self.assertEqual(metrics["measurements"], n)
                        self.assertEqual(metrics["entangled_resources_fully_distributed"], 1)
                        self.assertEqual(len(audit["distributed"]), 1)
                        self.assertAlmostEqual(audit["distributed"][0]["w_fidelity"], 1)
                        bits = [e["value"] for e in events if e["event"] == "measurement"]
                        self.assertEqual(sum(bits), 1)
                    else:
                        self.assertEqual(metrics["classical_sent"], 2 * n * (n - 1))
                        self.assertEqual(metrics["quantum_transmissions"], 0)

    def test_correspondencia_de_fotones_mensajes_mediciones_y_tiempos(self):
        configuracion = Configuracion(inicio_ps=123, maximo_rondas=2)
        metrics, events, _ = ejecutar("w", configuracion=configuracion)
        sent = {e["token"]: e for e in events if e["event"] == "photon_send"}
        received = {e["token"]: e for e in events if e["event"] == "photon_receive"}
        self.assertEqual(set(sent), set(received))
        for token, event in received.items():
            self.assertEqual(
                event["time_ps"] - sent[token]["time_ps"], configuracion.retardo_cuantico_ps
            )
            self.assertEqual(event["key"], sent[token]["key"])
            self.assertNotEqual(event["node"], sent[token]["node"])
        for event in events:
            if event["event"] == "measurement":
                arrival = received[event["token"]]
                self.assertEqual(event["key"], arrival["key"])
                self.assertEqual(event["node"], arrival["node"])
                self.assertGreaterEqual(
                    event["time_ps"] - arrival["time_ps"], configuracion.retardo_clasico_ps
                )
                self.assertLessEqual(
                    max((e["time_ps"] for e in received.values())), event["time_ps"]
                )
        sends = [e for e in events if e["event"] == "classical_send"]
        receives = [e for e in events if e["event"] == "classical_receive"]
        for event in sends:
            matches = [
                e
                for e in receives
                if e["peer"] == event["node"]
                and e["node"] == event["peer"]
                and (e["round_id"] == event["round_id"])
                and (e["value"] == event["value"])
            ]
            self.assertEqual(len(matches), 1)
            self.assertEqual(
                matches[0]["time_ps"] - event["time_ps"], configuracion.retardo_clasico_ps
            )
        recognizes = [e["time_ps"] for e in events if e["event"] == "recognize"]
        self.assertEqual(metrics["latency_ps"], max(recognizes) - configuracion.inicio_ps)
        self.assertEqual(metrics["simulation_end_ps"], max((e["time_ps"] for e in events)))

    def test_w_y_desfasado_conservan_la_distribucion_en_z(self):
        for seed in range(20):
            configuracion = Configuracion(cantidad_nodos=3, maximo_rondas=1)
            w, ew, aw = ejecutar("w", seed, configuracion)
            classical_mix, em, am = ejecutar("dephased_w", seed, configuracion)
            self.assertTrue(w["completed"] and classical_mix["completed"])
            self.assertEqual(w["elected_leader"], classical_mix["elected_leader"])
            self.assertEqual(
                [e["value"] for e in ew if e["event"] == "measurement"],
                [e["value"] for e in em if e["event"] == "measurement"],
            )
            self.assertGreater(aw["distributed"][0]["min_cut_negativity"], 0)
            self.assertAlmostEqual(am["distributed"][0]["min_cut_negativity"], 0)

    def test_ghz_sin_unicidad_y_producto_con_colisiones(self):
        configuracion = Configuracion(cantidad_nodos=3, maximo_rondas=1)
        collisions = 0
        for seed in range(30):
            metrics, events, _ = ejecutar("ghz", seed, configuracion)
            bits = [e["value"] for e in events if e["event"] == "measurement"]
            self.assertIn(sum(bits), (0, 3))
            self.assertFalse(metrics["completed"])
            metrics, events, _ = ejecutar("product", seed, configuracion)
            collisions += not metrics["completed"]
        self.assertGreater(collisions, 5)
        self.assertLess(collisions, 29)

    def test_perdidas_y_generacion_fallida_no_crean_ganadores(self):
        configuracion = Configuracion(maximo_rondas=3, atenuacion_db_m=100)
        metrics, events, _ = ejecutar("w", configuracion=configuracion)
        self.assertFalse(metrics["completed"])
        self.assertEqual(metrics["photons_received"], 0)
        self.assertEqual(metrics["photons_lost_inferred"], 9)
        self.assertEqual(metrics["measurements"], 0)
        self.assertEqual(metrics["generation_attempts"], 3)
        self.assertEqual(metrics["retries"], 2)
        self.assertIsNone(metrics["latency_ps"])
        configuracion = replace(configuracion, atenuacion_db_m=0, probabilidad_generacion=0)
        metrics, _, _ = ejecutar("w", configuracion=configuracion)
        self.assertEqual(metrics["generation_failures"], 3)
        self.assertEqual(metrics["resources_prepared"], 0)
        self.assertEqual(metrics["photons_sent"], 0)
        self.assertFalse(metrics["completed"])

    def test_reproducibilidad_y_recuperacion_con_reintentos(self):
        configuracion = Configuracion(maximo_rondas=5, probabilidad_generacion=0.5)
        results = [ejecutar("w", seed, configuracion) for seed in range(12)]
        recovered = [r for r in results if r[0]["completed"] and r[0]["retries"] > 0]
        self.assertTrue(recovered)
        for metrics, events, audit in recovered:
            self.assertEqual(
                (metrics, events, audit), ejecutar("w", metrics["seed"], configuracion)
            )
            expected = (
                metrics["successful_round"] * configuracion.intervalo_rondas_ps
                + configuracion.preparacion_ps
                + configuracion.retardo_cuantico_ps
                + 3 * configuracion.retardo_clasico_ps
            )
            self.assertEqual(metrics["latency_ps"], expected)
            self.assertEqual(metrics["generation_attempts"], metrics["successful_round"] + 1)

    def test_empates_clasicos_reintentan_sin_desempatar_por_id(self):
        configuracion = Configuracion(cantidad_nodos=4, bits_ticket=1, maximo_rondas=5)
        results = [ejecutar("classical_rank", seed, configuracion)[0] for seed in range(12)]
        self.assertTrue(any((r["invalid_rounds"] for r in results)))
        self.assertTrue(any((r["completed"] and r["retries"] > 0 for r in results)))

    def test_distribucion_de_ganadores_y_controles_de_una_ronda(self):
        leaders = {f"n{i}": 0 for i in range(3)}
        for seed in range(90):
            metrics, _, _ = ejecutar("w", seed, Configuracion(maximo_rondas=1))
            leaders[metrics["elected_leader"]] += 1
        self.assertTrue(all((10 < count < 50 for count in leaders.values())), leaders)

    def test_limites_de_configuracion(self):
        for configuracion in (
            Configuracion(cantidad_nodos=7),
            Configuracion(cantidad_nodos=1),
            Configuracion(maximo_rondas=0),
            Configuracion(probabilidad_generacion=2),
            Configuracion(distancia_m=-1),
            Configuracion(retardo_clasico_ps=1),
            Configuracion(intervalo_rondas_ps=1),
            Configuracion(frecuencia_hz=0),
        ):
            with self.assertRaises(ValueError):
                ejecutar("w", configuracion=configuracion)
        with self.assertRaises(ValueError):
            ejecutar("unknown")


if __name__ == "__main__":
    unittest.main()
