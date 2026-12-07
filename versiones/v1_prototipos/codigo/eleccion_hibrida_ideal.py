
import sequence as sq
from sequence.protocol import Protocol
from sequence.message import Message
from sequence.components import Circuit, QuantumChannel
from sequence.components.photon import Photon
import csv


# -----------------------------------------
# 1. Parametros de los canales
# -----------------------------------------

DISTANCIA_CUANTICA = 10
ATENUACION_CUANTICA = 0.0
VELOCIDAD_PROPAGACION = 0.0002
RETARDO_CLASICO = 10**9


# -----------------------------------------
# 2. Mensaje clasico con el resultado
# -----------------------------------------

class MensajeLider(Message):

    def __init__(self, receptor, lider):
        super().__init__("RESULTADO_LIDER", receptor)
        self.lider = lider


# -----------------------------------------
# 3. Receptor de fotones
# -----------------------------------------

class ReceptorCuantico:

    def __init__(self, nombre):
        self.name = nombre
        self.fotones_recibidos = 0

    def get(self, foton):
        self.fotones_recibidos += 1

        print(
            self.name,
            "recibio el foton:",
            foton.name
        )


# -----------------------------------------
# 4. Protocolo de comunicacion clasica
# -----------------------------------------

class ProtocoloHibrido(Protocol):

    def __init__(
        self,
        nodo,
        nombre,
        destinos,
        lider=None
    ):
        super().__init__(nodo, nombre)

        self.destinos = destinos
        self.lider = lider

        self.mensajes_enviados = 0
        self.mensajes_recibidos = 0

        nodo.protocols.append(self)

    def start(self):

        print(
            self.owner.name,
            "comunica el resultado de la medicion"
        )

        for destino in self.destinos:

            mensaje = MensajeLider(
                "hibrido_" + destino,
                self.lider
            )

            self.owner.send_message(destino, mensaje)
            self.mensajes_enviados += 1

            print(
                self.owner.name,
                "informa a",
                destino,
                "que el lider es",
                self.lider
            )

    def received_message(self, src, msg):

        self.mensajes_recibidos += 1
        self.lider = msg.lider

        print(
            self.owner.name,
            "recibe de",
            src,
            "el resultado: lider",
            self.lider
        )

        return True


# -----------------------------------------
# 5. Experimento hibrido para n nodos
# -----------------------------------------

def ejecutar_experimento(cantidad_nodos):

    print("\n" + "=" * 60)
    print(
        "EXPERIMENTO HIBRIDO SIN PERDIDAS CON",
        cantidad_nodos,
        "NODOS"
    )
    print("=" * 60)

    # Crear una linea de tiempo independiente
    timeline = sq.Timeline(10**12)
    administrador = timeline.quantum_manager

    # Crear un qubit por cada nodo
    qubits = []

    for i in range(cantidad_nodos):
        qubits.append(administrador.new())

    # Preparar el estado W_n
    amplitud = 1 / (cantidad_nodos ** 0.5)
    estado_w = [0] * (2 ** cantidad_nodos)

    for i in range(cantidad_nodos):
        posicion = 2 ** i
        estado_w[posicion] = amplitud

    administrador.set(qubits, estado_w)

    print(
        "Estado W preparado para",
        cantidad_nodos,
        "qubits"
    )

    # Medir todos los qubits
    circuito = Circuit(cantidad_nodos)

    for i in range(cantidad_nodos):
        circuito.measure(i)

    resultado = administrador.run_circuit(
        circuito,
        qubits,
        meas_samp=0.4
    )

    # Crear nombres A, B, C, D...
    nombres_nodos = []

    for i in range(cantidad_nodos):
        nombres_nodos.append(chr(65 + i))

    # Determinar el lider a partir de la medicion
    lider = None
    cantidad_unos = 0

    for i, clave in enumerate(qubits):

        if resultado[clave] == 1:
            lider = nombres_nodos[i]
            cantidad_unos += 1

    print("\nResultados de la medicion:", resultado)
    print("Cantidad de resultados 1:", cantidad_unos)
    print("Lider obtenido:", lider)

    medicion_valida = cantidad_unos == 1

    # Si la medicion no es valida, terminar el experimento
    if not medicion_valida:

        print(
            "Medicion no valida para elegir un unico lider"
        )

        return {
            "nodos": cantidad_nodos,
            "medicion_valida": False,
            "lider": None,
            "lider_medido": lider,
            "transmision_cuantica_exitosa": False,
            "fotones_enviados": 0,
            "fotones_recibidos": 0,
            "fotones_perdidos": 0,
            "mensajes_enviados": 0,
            "mensajes_recibidos": 0,
            "latencia_clasica": None,
            "tiempo_final_simulacion": 0,
            "distancia_cuantica": DISTANCIA_CUANTICA,
            "atenuacion_cuantica": ATENUACION_CUANTICA,
            "tiempo_propagacion_cuantica":
                DISTANCIA_CUANTICA / VELOCIDAD_PROPAGACION
        }

    # -----------------------------------------
    # 6. Crear los nodos de SeQUeNCe
    # -----------------------------------------

    nodos = []

    for nombre in nombres_nodos:
        nodos.append(sq.Node(nombre, timeline))

    # Crear canales clasicos entre todos los nodos
    for origen in nodos:

        for destino in nodos:

            if origen != destino:

                canal = sq.ClassicalChannel(
                    "canal_" + origen.name + "_" + destino.name,
                    timeline,
                    1000,
                    delay=RETARDO_CLASICO
                )

                canal.set_ends(origen, destino.name)

    # -----------------------------------------
    # 7. Crear receptores y canales cuanticos
    # -----------------------------------------

    receptores = {}
    canales_cuanticos = {}

    for nodo in nodos:

        if nodo.name != "A":

            receptor = ReceptorCuantico(
                "receptor_" + nodo.name
            )

            nodo.add_component(receptor)
            nodo.first_component_name = receptor.name

            receptores[nodo.name] = receptor

            canal = QuantumChannel(
                "canal_cuantico_A_" + nodo.name,
                timeline,
                attenuation=ATENUACION_CUANTICA,
                distance=DISTANCIA_CUANTICA,
                polarization_fidelity=1.0
            )

            canal.set_ends(nodos[0], nodo.name)
            canal.init()

            canales_cuanticos[nodo.name] = canal

    # Enviar un foton a cada destino
    for destino in receptores:

        foton = Photon(
            "foton_A_" + destino,
            timeline
        )

        canales_cuanticos[destino].transmit(
            foton,
            nodos[0]
        )

    # -----------------------------------------
    # 8. Crear los protocolos
    # -----------------------------------------

    protocolos = {}

    for nodo in nodos:

        destinos = [
            otro.name for otro in nodos
            if otro != nodo
        ]

        protocolo = ProtocoloHibrido(
            nodo,
            "hibrido_" + nodo.name,
            destinos,
            lider if nodo.name == "A" else None
        )

        protocolos[nodo.name] = protocolo

    # -----------------------------------------
    # 9. Programar el anuncio clasico
    # despues de la propagacion cuantica
    # -----------------------------------------

    tiempo_cuantico = round(
        DISTANCIA_CUANTICA / VELOCIDAD_PROPAGACION
    )

    proceso = sq.Process(
        protocolos["A"],
        "start",
        []
    )

    evento = sq.Event(
        tiempo_cuantico + 1,
        proceso
    )

    timeline.schedule(evento)

    # Ejecutar la simulacion
    timeline.init()
    timeline.run()

    # -----------------------------------------
    # 10. Revisar la transmision cuantica
    # -----------------------------------------

    fotones_enviados = len(receptores)

    fotones_recibidos = sum(
        receptor.fotones_recibidos
        for receptor in receptores.values()
    )

    fotones_perdidos = (
        fotones_enviados - fotones_recibidos
    )

    distribucion_exitosa = all(
        receptor.fotones_recibidos > 0
        for receptor in receptores.values()
    )

    print("\n=== RESULTADO DE LA TRANSMISION ===")
    print("Transmision a todos los destinos:", distribucion_exitosa)
    print("Fotones enviados:", fotones_enviados)
    print("Fotones recibidos:", fotones_recibidos)
    print("Fotones perdidos:", fotones_perdidos)

    # -----------------------------------------
    # 11. Calcular metricas
    # -----------------------------------------

    total_enviados = sum(
        protocolo.mensajes_enviados
        for protocolo in protocolos.values()
    )

    total_recibidos = sum(
        protocolo.mensajes_recibidos
        for protocolo in protocolos.values()
    )

    tiempo_final = timeline.now()

    # Tiempo de propagacion cuantica mas el retardo
    # hasta recibir los anuncios clasicos.
    if distribucion_exitosa:
        latencia_total = (
            tiempo_cuantico + 1 + RETARDO_CLASICO
        )
    else:
        latencia_total = None

    print("\n=== METRICAS ===")
    print("Nodos:", cantidad_nodos)
    print("Medicion valida:", medicion_valida)
    print("Lider medido:", lider)
    print("Transmision cuantica exitosa:", distribucion_exitosa)
    print("Mensajes clasicos enviados:", total_enviados)
    print("Mensajes clasicos recibidos:", total_recibidos)
    print("Latencia total estimada:", latencia_total)
    print("Tiempo final de simulacion:", tiempo_final)

    return {
        "nodos": cantidad_nodos,
        "medicion_valida": medicion_valida,
        "lider": lider if distribucion_exitosa else None,
        "lider_medido": lider,
        "transmision_cuantica_exitosa": distribucion_exitosa,
        "fotones_enviados": fotones_enviados,
        "fotones_recibidos": fotones_recibidos,
        "fotones_perdidos": fotones_perdidos,
        "mensajes_enviados": total_enviados,
        "mensajes_recibidos": total_recibidos,
        "latencia_clasica": latencia_total,
        "tiempo_final_simulacion": tiempo_final,
        "distancia_cuantica": DISTANCIA_CUANTICA,
        "atenuacion_cuantica": ATENUACION_CUANTICA,
        "tiempo_propagacion_cuantica": tiempo_cuantico
    }


# -----------------------------------------
# 12. Ejecutar los experimentos
# -----------------------------------------

resultados = []

for cantidad_nodos in [3, 5, 7]:

    resultado_experimento = ejecutar_experimento(
        cantidad_nodos
    )

    resultados.append(resultado_experimento)


# -----------------------------------------
# 13. Guardar resultados en CSV
# -----------------------------------------

with open(
    "resultados_hibrido_sin_perdidas.csv",
    "w",
    newline="",
    encoding="utf-8-sig"
) as archivo:

    columnas = [
        "nodos",
        "medicion_valida",
        "lider",
        "lider_medido",
        "transmision_cuantica_exitosa",
        "fotones_enviados",
        "fotones_recibidos",
        "fotones_perdidos",
        "mensajes_enviados",
        "mensajes_recibidos",
        "latencia_clasica",
        "tiempo_final_simulacion",
        "distancia_cuantica",
        "atenuacion_cuantica",
        "tiempo_propagacion_cuantica"
    ]

    escritor = csv.DictWriter(
        archivo,
        fieldnames=columnas
    )

    escritor.writeheader()
    escritor.writerows(resultados)

print(
    "\nResultados guardados en "
    "resultados_hibrido_sin_perdidas.csv"
)
