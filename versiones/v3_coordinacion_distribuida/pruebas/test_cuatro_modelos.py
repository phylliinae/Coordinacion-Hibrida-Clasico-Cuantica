"""Los cuatro modelos operan con canales y mediciones reales de SeQUeNCe."""

import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from coordinacion.comun.configuracion import Configuracion, cargar_modelo
from coordinacion.comun.resultados import RESULTADOS, predecir_exito
from coordinacion.comun.simulacion import ejecutar


class PruebasCuatroModelos(unittest.TestCase):
    def test_cuatro_entradas_acuerdan_para_distintos_tamanos_y_semillas(self):
        for n in (2, 3, 4, 6):
            for semilla in (1, 42, 91):
                for caso in ("candidato_unico", "multiples_candidatos"):
                    for tecnologia in ("clasico", "hibrido"):
                        with self.subTest(n=n, semilla=semilla, caso=caso, tecnologia=tecnologia):
                            m, _, _ = cargar_modelo(caso, tecnologia).ejecutar(
                                semilla, Configuracion(cantidad_nodos=n, maximo_rondas=1)
                            )
                            self.assertTrue(m["completed"])
                            self.assertTrue(m["agreement"])
                            self.assertEqual(m["recognized_nodes"], n)
                            self.assertTrue(m["event_queue_drained"])
                            self.assertEqual(m["photons_lost_inferred"], 0)

    def test_turno_garantiza_un_solo_candidato_y_no_impone_el_ganador(self):
        ganadores = {f"n{i}": 0 for i in range(3)}
        for semilla in range(90):
            m, eventos, _ = ejecutar("classical_single", semilla, Configuracion(maximo_rondas=1))
            muestras = [e["value"] for e in eventos if e["event"] == "local_sample"]
            self.assertEqual(len(muestras), 3)
            self.assertEqual(sum(muestras), 1)
            turnos = [
                e for e in eventos if e["event"] == "classical_send" and e["value"][0] == "TOKEN"
            ]
            self.assertEqual([(e["node"], e["peer"]) for e in turnos], [("n0", "n1"), ("n1", "n2")])
            self.assertTrue(all(type(e["value"][1]) is bool for e in turnos))
            self.assertEqual(m["classical_sent"], 14)
            self.assertEqual(m["latency_ps"], 20_000_000)
            self.assertEqual(m["measurements"], 0)
            ganadores[m["elected_leader"]] += 1
        self.assertTrue(all(10 < cantidad < 50 for cantidad in ganadores.values()), ganadores)

    def test_hibrido_reconstruye_tickets_identicos_al_clasico(self):
        for n in (2, 3, 6):
            configuracion = Configuracion(cantidad_nodos=n, maximo_rondas=1)
            clasico, ec, _ = ejecutar("classical_rank", 42, configuracion)
            hibrido, eh, auditoria = ejecutar("quantum_rank", 42, configuracion)
            muestras = {e["node"]: e["value"] for e in ec if e["event"] == "local_sample"}
            self.assertEqual(
                muestras, {e["node"]: e["value"] for e in eh if e["event"] == "local_sample"}
            )
            recibidos = [e for e in eh if e["event"] == "ticket_receive"]
            self.assertEqual(len(recibidos), n * (n - 1))
            for e in recibidos:
                self.assertEqual(e["value"], muestras[e["peer"]])
            self.assertEqual(clasico["elected_leader"], hibrido["elected_leader"])
            self.assertEqual(hibrido["photons_sent"], n * (n - 1) * configuracion.bits_ticket)
            self.assertEqual(hibrido["measurements"], hibrido["photons_sent"])
            self.assertEqual(hibrido["classical_sent"], n * (n - 1))
            self.assertEqual(hibrido["resources_consumed"], 0)
            self.assertEqual(hibrido["resources_unconsumed"], 0)
            self.assertEqual(auditoria, {"prepared": [], "distributed": []})
            self.assertTrue(
                all(e["value"][0] == "CONFIRM" for e in eh if e["event"] == "classical_send")
            )
            enviados = {e["token"]: e for e in eh if e["event"] == "photon_send"}
            for e in eh:
                if e["event"] == "photon_receive":
                    self.assertEqual(
                        e["time_ps"] - enviados[e["token"]]["time_ps"],
                        configuracion.retardo_cuantico_ps,
                    )

    def test_decodifica_el_estado_fisico_no_el_nombre_del_foton(self):
        from coordinacion.multiples_candidatos import hibrido

        original = hibrido.emitir_bit

        def emitir_alterado(participante, destino, ronda, indice):
            enviar = participante.owner.send_qubit

            def alterar(destino, foton):
                foton.name = "nombre sin datos"
                foton.set_state((1 + 0j, 0j))
                enviar(destino, foton)

            with patch.object(participante.owner, "send_qubit", alterar):
                original(participante, destino, ronda, indice)

        with patch.object(hibrido, "emitir_bit", emitir_alterado):
            m, eventos, _ = ejecutar("quantum_rank", 42, Configuracion(maximo_rondas=1))
        self.assertFalse(m["completed"])
        self.assertTrue(all(e["value"] == 0 for e in eventos if e["event"] == "ticket_receive"))

    def test_perdida_total_agota_reintentos_sin_inventar_lider(self):
        c = Configuracion(maximo_rondas=3, atenuacion_db_m=100)
        m, _, _ = ejecutar("quantum_rank", 42, c)
        self.assertFalse(m["completed"])
        self.assertIsNone(m["elected_leader"])
        self.assertEqual(m["photons_received"], 0)
        self.assertEqual(m["measurements"], 0)
        self.assertEqual(m["photons_sent"], 3 * 6 * 32)
        self.assertEqual(m["executed_rounds"], 3)
        self.assertEqual(m["retries"], 2)
        self.assertEqual(m["resources_unconsumed"], 0)

    def test_perdidas_parciales_se_recuperan_y_empates_no_se_resuelven_por_id(self):
        c = Configuracion(bits_ticket=1, maximo_rondas=10)
        empates = [ejecutar("quantum_rank", seed, c)[0] for seed in range(20)]
        self.assertTrue(any(m["invalid_rounds"] for m in empates))
        self.assertTrue(any(m["completed"] and m["retries"] > 0 for m in empates))
        c = replace(c, bits_ticket=8, atenuacion_db_m=0.0002)
        perdidas = [ejecutar("quantum_rank", seed, c)[0] for seed in range(20)]
        self.assertTrue(
            any(
                m["completed"] and m["retries"] > 0 and m["photons_lost_inferred"] > 0
                for m in perdidas
            )
        )
        self.assertTrue(all(m["agreement"] for m in perdidas))

    def test_reproducibilidad_de_los_dos_modelos_nuevos(self):
        for modo in ("classical_single", "quantum_rank"):
            c = Configuracion(bits_ticket=4, maximo_rondas=4, atenuacion_db_m=0.0002)
            self.assertEqual(ejecutar(modo, 7, c), ejecutar(modo, 7, c))

    def test_intervalos_no_permiten_rondas_superpuestas(self):
        with self.assertRaisesRegex(ValueError, "intervalo"):
            ejecutar(
                "classical_single",
                configuracion=Configuracion(cantidad_nodos=6, intervalo_rondas_ps=30_000_000),
            )
        with self.assertRaisesRegex(ValueError, "intervalo"):
            ejecutar("quantum_rank", configuracion=Configuracion(frecuencia_hz=100_000))

    def test_predicciones_y_carpeta_de_resultados(self):
        c = Configuracion()
        self.assertEqual(RESULTADOS, Path(__file__).resolve().parents[1] / "resultados")
        self.assertEqual(predecir_exito("classical_single", c)["theory_success_per_round"], 1)
        self.assertEqual(predecir_exito("quantum_rank", c), predecir_exito("classical_rank", c))
        c = replace(c, atenuacion_db_m=0.0002)
        self.assertLess(
            predecir_exito("quantum_rank", c)["theory_success_per_round"],
            predecir_exito("w", c)["theory_success_per_round"],
        )
