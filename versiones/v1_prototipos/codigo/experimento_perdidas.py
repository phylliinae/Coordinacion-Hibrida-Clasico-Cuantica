
import sequence as sq
import csv
import time

from sequence.topology.node import Node
from sequence.components import QuantumChannel
from sequence.components.photon import Photon


# Receptor que cuenta los fotones recibidos
class Receptor:
    def __init__(self, nombre):
        self.name = nombre
        self.fotones_recibidos = 0

    def get(self, foton):
        self.fotones_recibidos += 1


# Configuracion del experimento
DISTANCIAS = [10, 20, 50]
ATENUACIONES = [0, 0.2, 1.0]
CANTIDAD_FOTONES = 10000

VELOCIDAD = 0.0002
ARCHIVO_CSV = "resultados_perdidas_cuanticas.csv"


def ejecutar_experimento(distancia, atenuacion):
    # Crear una simulacion independiente para cada escenario
    timeline = sq.Timeline(10**12)

    nodo_a = Node("A", timeline)
    nodo_b = Node("B", timeline)

    receptor_b = Receptor("receptor_b")
    nodo_b.add_component(receptor_b)
    nodo_b.first_component_name = "receptor_b"

    canal = QuantumChannel(
        "canal_A_B",
        timeline,
        attenuation=atenuacion,
        distance=distancia,
        polarization_fidelity=1.0
    )

    canal.set_ends(nodo_a, nodo_b.name)
    canal.init()

    # Medir el tiempo real de ejecucion en Python
    inicio = time.perf_counter()

    # Enviar varios fotones por el mismo canal
    for i in range(CANTIDAD_FOTONES):
        foton = Photon(
            "foton_" + str(i),
            timeline
        )
        canal.transmit(foton, nodo_a)

    timeline.init()
    timeline.run()

    tiempo_ejecucion = time.perf_counter() - inicio

    enviados = CANTIDAD_FOTONES
    recibidos = receptor_b.fotones_recibidos
    perdidos = enviados - recibidos

    tiempo_simulado = distancia / VELOCIDAD

    return {
        "distancia": distancia,
        "atenuacion": atenuacion,
        "fotones_enviados": enviados,
        "fotones_recibidos": recibidos,
        "fotones_perdidos": perdidos,
        "porcentaje_recepcion": recibidos / enviados * 100,
        "tiempo_propagacion_esperado": tiempo_simulado,
        "tiempo_ejecucion_python": tiempo_ejecucion
    }


# Ejecutar todos los escenarios y guardar los resultados
resultados = []

for distancia in DISTANCIAS:
    for atenuacion in ATENUACIONES:
        resultado = ejecutar_experimento(distancia, atenuacion)
        resultados.append(resultado)

        print("\n------------------------------")
        print("Distancia:", resultado["distancia"])
        print("Atenuacion:", resultado["atenuacion"])
        print("Fotones enviados:", resultado["fotones_enviados"])
        print("Fotones recibidos:", resultado["fotones_recibidos"])
        print("Fotones perdidos:", resultado["fotones_perdidos"])
        print(
            "Porcentaje de recepcion:",
            round(resultado["porcentaje_recepcion"], 2), "%"
        )
        print(
            "Tiempo de propagacion esperado:",
            resultado["tiempo_propagacion_esperado"]
        )
        print(
            "Tiempo de ejecucion Python:",
            round(resultado["tiempo_ejecucion_python"], 6),
            "segundos"
        )

# Guardar los resultados en un CSV
with open(
    ARCHIVO_CSV,
    "w",
    newline="",
    encoding="utf-8"
) as archivo:
    columnas = resultados[0].keys()
    escritor = csv.DictWriter(archivo, fieldnames=columnas)

    escritor.writeheader()
    escritor.writerows(resultados)

print("\nExperimento finalizado.")
print("Resultados guardados en:", ARCHIVO_CSV)

import inspect
from sequence.components import QuantumChannel
from sequence.components.photon import Photon

print("=== Inicializacion del canal ===")
print(inspect.getsource(QuantumChannel.init))

print("=== Transmision del canal ===")
print(inspect.getsource(QuantumChannel.transmit))

print("=== Perdida del foton ===")
print(inspect.getsource(Photon.add_loss))