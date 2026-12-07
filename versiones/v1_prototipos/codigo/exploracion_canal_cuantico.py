
import sequence as sq

from sequence.topology.node import Node
from sequence.components import QuantumChannel
from sequence.components.photon import Photon


# Clase sencilla para recibir fotones

class Receptor:
    def __init__(self, nombre):
        self.name = nombre
        self.fotones_recibidos = 0

    def get(self, foton):
        self.fotones_recibidos += 1
        print("El nodo B recibio el foton:", foton.name)

# Crear la simulacion
timeline = sq.Timeline(10**12)

# Crear los nodos
nodo_a = Node("A", timeline)
nodo_b = Node("B", timeline)


# Crear el receptor del nodo B
receptor_b = Receptor("receptor_b")

# Registrar el receptor en el nodo B
nodo_b.add_component(receptor_b)
nodo_b.first_component_name = "receptor_b"


# Registrar el receptor como componente del nodo B
nodo_b.add_component(receptor_b)
nodo_b.first_component_name = receptor_b.name if hasattr(
    receptor_b, "name"
) else "receptor_b"

# Crear el canal cuantico
canal = QuantumChannel(
    "canal_A_B",
    timeline,
    attenuation=0,
    distance=10,
    polarization_fidelity=1.0
)

# Conectar e inicializar el canal
canal.set_ends(nodo_a, nodo_b.name)
canal.init()

# Crear el foton
foton = Photon("foton_A_B", timeline)

# Mostrar el tiempo de propagacion esperado
distancia = 10
velocidad = 0.0002
tiempo_propagacion = distancia / velocidad

print("Distancia:", distancia)
print("Velocidad de propagacion:", velocidad)
print("Tiempo de propagacion esperado:", tiempo_propagacion)

# Transmitir el foton
canal.transmit(foton, nodo_a)

# Ejecutar la simulacion
timeline.init()
timeline.run()

print("Simulacion finalizada")
print("Fotones recibidos por B:", receptor_b.fotones_recibidos)
print("Tiempo final de simulacion:", timeline.now())
