"""Reglas y límites que pueden verificarse sin cargar SeQUeNCe."""

import csv
import itertools
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from coordinacion.comun.configuracion import (
    COLUMNAS_CONFIGURACION,
    Configuracion,
    buscar_candidatos,
    confirmaciones_coinciden,
)
from coordinacion.comun.resultados import (
    RESULTADOS,
    escribir_csv,
    intervalo_wilson,
    predecir_exito,
    preparar_salida,
    recopilar_metricas,
    resumir,
)
from coordinacion.comun.simulacion import crear_registro, ejecutar
from coordinacion.consola import MODELOS, crear_parser
from coordinacion.experimentos import validar_plan


class PruebasSeleccion(unittest.TestCase):
    def test_las_cuatro_entradas_indican_su_disponibilidad_real(self):
        from coordinacion.comun.configuracion import cargar_modelo

        for caso, tecnologia, disponible in (
            ("candidato_unico", "hibrido", True),
            ("multiples_candidatos", "clasico", True),
            ("candidato_unico", "clasico", True),
            ("multiples_candidatos", "hibrido", True),
        ):
            with self.subTest(caso=caso, tecnologia=tecnologia):
                modelo = cargar_modelo(caso, tecnologia)
                self.assertEqual(modelo.DISPONIBLE, disponible)

    def test_cada_modalidad_tiene_su_propia_regla(self):
        from coordinacion.comun.configuracion import cargar_modalidad

        unico = cargar_modalidad("w")
        multiples = cargar_modalidad("classical_rank")
        self.assertEqual(unico.__name__, "coordinacion.candidato_unico.hibrido")
        self.assertEqual(multiples.__name__, "coordinacion.multiples_candidatos.clasico")
        self.assertEqual(unico.buscar_candidatos({"n0": 1, "n1": 7}), ["n0"])
        self.assertEqual(multiples.buscar_candidatos({"n0": 1, "n1": 7}), ["n1"])

    def test_w_no_sortea_tickets_y_los_controles_son_explicitos(self):
        from coordinacion.comun.configuracion import cargar_modalidad

        with self.assertRaises(RuntimeError):
            cargar_modalidad("w").sortear(None, Configuracion())
        for modo in ("classical_coin", "product", "dephased_w", "ghz"):
            self.assertEqual(cargar_modalidad(modo).__name__, "coordinacion.controles")

    def test_tickets_conservan_la_regla_original_incluidos_empates(self):
        # Explorar todos estos casos detecta cambios en empates y valores cero.
        for cantidad in range(2, 7):
            for valores in itertools.product(range(3), repeat=cantidad):
                informes = dict(zip((f"n{i}" for i in range(cantidad)), valores))
                esperados = [n for n, v in informes.items() if v == max(valores)]
                self.assertEqual(buscar_candidatos(informes, "classical_rank"), esperados)

    def test_estado_w_con_una_excitacion(self):
        for cantidad in range(2, 7):
            for ganador in range(cantidad):
                informes = {f"n{i}": int(i == ganador) for i in range(cantidad)}
                self.assertEqual(buscar_candidatos(informes, "w"), [f"n{ganador}"])

    def test_bits_no_crean_un_ganador_si_faltan_candidatos_o_hay_varios(self):
        for modo in ("classical_coin", "w", "product", "dephased_w", "ghz"):
            self.assertEqual(buscar_candidatos({"n0": 0, "n1": 0}, modo), [])
            self.assertEqual(buscar_candidatos({"n0": 1, "n1": 1}, modo), ["n0", "n1"])

    def test_informes_vacios_o_modo_desconocido(self):
        self.assertEqual(buscar_candidatos({}, "classical_rank"), [])
        with self.assertRaises(ValueError):
            buscar_candidatos({"n0": 1}, "desconocido")

    def test_confirmar_exige_todos_los_mensajes_y_el_mismo_candidato(self):
        self.assertFalse(confirmaciones_coinciden(None, {"n0": "n0"}, 1))
        self.assertFalse(confirmaciones_coinciden("n0", {"n0": "n0"}, 2))
        self.assertFalse(confirmaciones_coinciden("n0", {"n0": "n0", "n1": "n1"}, 2))
        self.assertTrue(confirmaciones_coinciden("n0", {"n0": "n0", "n1": "n0"}, 2))


class PruebasConfiguracion(unittest.TestCase):
    def test_api_valida_antes_de_cargar_el_simulador(self):
        with self.assertRaises(ValueError):
            ejecutar("w", configuracion=Configuracion(cantidad_nodos=1))
        with self.assertRaises(ValueError):
            ejecutar("w", seed=-1)

    def test_valores_por_defecto_y_conversion_de_tiempos(self):
        configuracion = Configuracion()
        configuracion.validar()
        self.assertEqual(configuracion.retardo_cuantico_ps, 5_000_000)
        self.assertEqual(configuracion.fin_ps, 500_000_001)

    def test_datos_exportados_conservan_las_columnas_historicas(self):
        datos = Configuracion().como_datos()
        self.assertEqual(set(datos), set(COLUMNAS_CONFIGURACION.values()))
        self.assertEqual(datos["nodes"], 3)
        self.assertEqual(datos["rank_bits"], 32)

    def test_rechaza_tipos_invalidos_y_valores_no_finitos(self):
        for campo, valor in [
            ("cantidad_nodos", True),
            ("cantidad_nodos", 3.0),
            ("distancia_m", "1000"),
            ("distancia_m", float("inf")),
            ("probabilidad_generacion", float("nan")),
        ]:
            with self.subTest(campo=campo, valor=valor), self.assertRaises(ValueError):
                replace(Configuracion(), **{campo: valor}).validar()

    def test_rechaza_solapamientos_y_retardos_imposibles(self):
        for cambios in (
            {"intervalo_rondas_ps": 1},
            {"retardo_clasico_ps": 1},
            {"cantidad_nodos": 7},
            {"maximo_rondas": 0},
            {"bits_ticket": 53},
            {"probabilidad_generacion": 1.1},
        ):
            with self.subTest(cambios=cambios), self.assertRaises(ValueError):
                replace(Configuracion(), **cambios).validar()

    def test_todos_los_escenarios_son_validos_para_los_tamanos_admitidos(self):
        self.assertEqual(len(validar_plan("todos", [2, 3, 4, 5, 6], 1, 42, 5)), 13)

    def test_no_acepta_un_plan_vacio_ni_tamanos_repetidos(self):
        for tamanos in ([], [3, 3]):
            with self.assertRaises(ValueError):
                validar_plan("ideal", tamanos, 1, 42, 5)


class PruebasArchivosYEstadisticas(unittest.TestCase):
    def test_protege_los_historicos_incluso_con_reemplazo_explicito(self):
        for ruta in (
            RESULTADOS,
            RESULTADOS.parent,
            RESULTADOS / "historicos",
            RESULTADOS / "historicos" / "otra_carpeta",
        ):
            with self.subTest(ruta=ruta), self.assertRaises(ValueError):
                preparar_salida(ruta, permitir_reemplazo=True)

    def test_no_reemplaza_resultados_sin_indicarlo(self):
        RESULTADOS.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=RESULTADOS) as temporal:
            carpeta = Path(temporal)
            (carpeta / "resultado.csv").write_text("dato", encoding="utf-8")
            with self.assertRaises(ValueError):
                preparar_salida(carpeta)
            self.assertEqual(preparar_salida(carpeta, True), carpeta.resolve())

    def test_csv_conserva_acentos_y_serializa_listas(self):
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "datos.csv"
            escribir_csv(ruta, [{"nombre": "elección", "valores": [0, 1]}])
            with ruta.open(encoding="utf-8", newline="") as archivo:
                fila = next(csv.DictReader(archivo))
            self.assertEqual(fila["nombre"], "elección")
            self.assertEqual(json.loads(fila["valores"]), [0, 1])

    def test_intervalos_wilson_y_entradas_invalidas(self):
        bajo, alto = intervalo_wilson(50, 100)
        self.assertLess(bajo, 0.5)
        self.assertGreater(alto, 0.5)
        for exitos, ensayos in ((0, 0), (-1, 10), (11, 10)):
            with self.assertRaises(ValueError):
                intervalo_wilson(exitos, ensayos)

    def test_predicciones_no_confunden_ghz_con_una_eleccion_unica(self):
        self.assertEqual(predecir_exito("ghz", Configuracion())["theory_success_per_round"], 0)
        self.assertEqual(predecir_exito("w", Configuracion())["theory_success_per_round"], 1)

    def test_no_promedia_una_latencia_inventada_si_no_hay_resultados(self):
        with self.assertRaises(ValueError):
            resumir("w", [], Configuracion())

    def test_opciones_de_consola_en_espanol(self):
        args = crear_parser().parse_args(["simular", "--modelo", "tickets", "--nodos", "4"])
        self.assertEqual(MODELOS[args.modelo], "classical_rank")
        self.assertEqual(args.nodos, 4)


class PruebasMetricas(unittest.TestCase):
    def test_aceptaciones_parciales_no_producen_latencia_de_exito(self):
        reloj = SimpleNamespace(now=lambda: 123, events=[])
        eventos, registrar = crear_registro(reloj)
        participantes = [SimpleNamespace(reconocido_ps=10, lider="n0", ronda_final=0)]
        participantes += [SimpleNamespace(reconocido_ps=None) for _ in range(2)]
        verificaciones = {"prepared": [], "distributed": []}
        metricas = recopilar_metricas(
            "w",
            42,
            Configuracion(),
            "1.3.1",
            "ket_vector",
            reloj,
            participantes,
            eventos,
            verificaciones,
        )
        self.assertFalse(metricas["completed"])
        self.assertEqual(metricas["recognized_nodes"], 1)
        self.assertIsNone(metricas["latency_ps"])

    def test_resumen_excluye_fracasos_del_promedio_de_latencia(self):
        costos = dict.fromkeys(
            (
                "classical_sent",
                "classical_received",
                "photons_sent",
                "photons_received",
                "photons_lost_inferred",
                "generation_attempts",
                "generation_failures",
                "resources_prepared",
                "entangled_resources_fully_distributed",
                "resources_consumed",
                "measurements",
                "retries",
            ),
            0,
        )
        filas = [
            dict(costos, completed=True, elected_leader="n0", latency_ps=30),
            dict(costos, completed=False, elected_leader=None, latency_ps=None),
        ]
        resumen = resumir("w", filas, Configuracion())
        self.assertEqual(resumen["mean_latency_successes_ps"], 30)
        self.assertEqual(resumen["success_rate"], 0.5)

    def test_sin_aceptaciones_no_se_etiqueta_como_eleccion_completa(self):
        reloj = SimpleNamespace(now=lambda: 123, events=[])
        eventos, registrar = crear_registro(reloj)
        participantes = [SimpleNamespace(reconocido_ps=None) for _ in range(3)]
        verificaciones = {"prepared": [], "distributed": []}
        metricas = recopilar_metricas(
            "w",
            42,
            Configuracion(),
            "1.3.1",
            "ket_vector",
            reloj,
            participantes,
            eventos,
            verificaciones,
        )
        self.assertFalse(metricas["completed"])
        self.assertTrue(metricas["agreement"])
        self.assertIsNone(metricas["latency_ps"])
        self.assertIsNone(metricas["elected_leader"])

    def test_bitacora_notifica_despues_de_guardar_el_evento(self):
        recibidos = []
        eventos, registrar = crear_registro(SimpleNamespace(now=lambda: 10), recibidos.append)
        registrar("n0", "recognize", valor="n0")
        self.assertEqual(eventos, recibidos)
        self.assertEqual(recibidos[0]["time_ps"], 10)


if __name__ == "__main__":
    unittest.main()
