
import sequence as sq
from enum import Enum, auto
from sequence.protocol import Protocol
from sequence.message import Message
import csv


# Tipos de mensajes
class TipoMensaje(Enum):
    PROPUESTA = auto()
    ANUNCIO_FINAL = auto()


# Mensaje con el nombre y el identificador del nodo
class MensajeEleccion(Message):

    def __init__(self, tipo, receptor, candidato, identificador):
        super().__init__(tipo, receptor)
        self.candidato = candidato
        self.identificador = identificador


# Protocolo de elección de líder
class ProtocoloEleccion(Protocol):

    def __init__(self, nodo, nombre, destinos, identificador):
        super().__init__(nodo, nombre)

        self.destinos = destinos
        self.identificador = identificador

        self.propuestas_recibidas = {}
        self.anuncios_recibidos = set()

        self.lider = None
        self.mensajes_enviados = 0
        self.mensajes_recibidos = 0

        self.tiempo_inicio = None
        self.tiempo_reconocimiento = None

        self.anuncio_enviado = False

        nodo.protocols.append(self)

    def start(self):
        self.tiempo_inicio = self.owner.timeline.now()

        print(self.owner.name, "inicia la elección")

        # FASE 1: enviar propuestas
        for destino in self.destinos:
            mensaje = MensajeEleccion(
                TipoMensaje.PROPUESTA,
                "eleccion_" + destino,
                self.owner.name,
                self.identificador
            )

            self.owner.send_message(destino, mensaje)
            self.mensajes_enviados += 1

            print(self.owner.name, "envía su propuesta a", destino)

    def received_message(self, src, msg):
        self.mensajes_recibidos += 1

        print(self.owner.name, "recibe un mensaje de", src)

        # FASE 2: recibir propuestas y determinar el ganador
        if msg.msg_type == TipoMensaje.PROPUESTA:

            if src not in self.propuestas_recibidas:
                self.propuestas_recibidas[src] = (
                    msg.candidato,
                    msg.identificador
                )

            # Esperar las propuestas de todos los demás nodos
            if (
                len(self.propuestas_recibidas) == len(self.destinos)
                and not self.anuncio_enviado
            ):
                self.anuncio_enviado = True

                mayor_identificador = self.identificador
                candidato_ganador = self.owner.name

                for candidato, identificador in (
                    self.propuestas_recibidas.values()
                ):
                    if identificador > mayor_identificador:
                        mayor_identificador = identificador
                        candidato_ganador = candidato

                self.lider = candidato_ganador

                print(
                    self.owner.name,
                    "determina que el líder es",
                    self.lider
                )

                # FASE 3: anunciar el resultado definitivo
                for destino in self.destinos:
                    anuncio = MensajeEleccion(
                        TipoMensaje.ANUNCIO_FINAL,
                        "eleccion_" + destino,
                        self.lider,
                        mayor_identificador
                    )

                    self.owner.send_message(destino, anuncio)
                    self.mensajes_enviados += 1

                    print(
                        self.owner.name,
                        "anuncia a",
                        self.lider,
                        "como líder a",
                        destino
                    )

        # Recibir anuncios finales de los otros nodos
        elif msg.msg_type == TipoMensaje.ANUNCIO_FINAL:

            self.anuncios_recibidos.add(src)
            self.lider = msg.candidato

            print(
                self.owner.name,
                "recibe el anuncio final:",
                self.lider,
                "es el líder"
            )

            # Finalizar al recibir anuncios de todos los demás
            if (
                len(self.anuncios_recibidos) == len(self.destinos)
                and self.tiempo_reconocimiento is None
            ):
                self.tiempo_reconocimiento = (
                    self.owner.timeline.now()
                )

                print(
                    self.owner.name,
                    "ha completado la elección en el tiempo",
                    self.tiempo_reconocimiento
                )

        return True


# Función que ejecuta un experimento con una cantidad de nodos
def ejecutar_experimento(cantidad_nodos):

    print("\n" + "=" * 60)
    print("EXPERIMENTO CON", cantidad_nodos, "NODOS")
    print("=" * 60)

    # Crear una línea de tiempo independiente
    timeline = sq.Timeline(10**12)

    # Crear los nodos automáticamente: A, B, C, D...
    nodos = []

    for i in range(cantidad_nodos):
        nombre = chr(65 + i)
        nodo = sq.Node(nombre, timeline)
        nodos.append(nodo)

    # Asignar identificadores consecutivos
    identificadores = {}

    for i, nodo in enumerate(nodos):
        identificadores[nodo.name] = i + 1

    # Conectar todos los nodos mediante canales clásicos
    for origen in nodos:
        for destino in nodos:
            if origen != destino:
                canal = sq.ClassicalChannel(
                    "canal_" + origen.name + "_" + destino.name,
                    timeline,
                    1000,
                    delay=10**9
                )

                canal.set_ends(origen, destino.name)

    # Crear los protocolos
    protocolos = {}

    for nodo in nodos:
        destinos = [
            otro.name for otro in nodos
            if otro != nodo
        ]

        protocolo = ProtocoloEleccion(
            nodo,
            "eleccion_" + nodo.name,
            destinos,
            identificadores[nodo.name]
        )

        protocolos[nodo.name] = protocolo

    # Iniciar la elección en todos los nodos
    for nodo in nodos:
        proceso = sq.Process(
            protocolos[nodo.name],
            "start",
            []
        )

        evento = sq.Event(0, proceso)
        timeline.schedule(evento)

    # Ejecutar la simulación
    timeline.init()
    timeline.run()

    # Mostrar resultados por nodo
    print("\nResultados por nodo:")

    for nodo in nodos:
        protocolo = protocolos[nodo.name]

        print(
            nodo.name,
            "- líder reconocido:", protocolo.lider,
            "- propuestas recibidas:",
            len(protocolo.propuestas_recibidas),
            "- anuncios finales recibidos:",
            len(protocolo.anuncios_recibidos),
            "- mensajes enviados:", protocolo.mensajes_enviados,
            "- mensajes recibidos:", protocolo.mensajes_recibidos,
            "- tiempo de reconocimiento:",
            protocolo.tiempo_reconocimiento
        )

    # Calcular las métricas globales
    total_enviados = sum(
        protocolo.mensajes_enviados
        for protocolo in protocolos.values()
    )

    total_recibidos = sum(
        protocolo.mensajes_recibidos
        for protocolo in protocolos.values()
    )

    tiempos_finalizacion = [
        protocolo.tiempo_reconocimiento
        for protocolo in protocolos.values()
        if protocolo.tiempo_reconocimiento is not None
    ]

    # Obtener el líder esperado: el nodo con mayor identificador
    lider_esperado = nodos[-1].name

    eleccion_completa = (
        len(tiempos_finalizacion) == len(nodos)
        and all(
            protocolo.lider == lider_esperado
            for protocolo in protocolos.values()
        )
    )

    if eleccion_completa:
        tiempo_finalizacion = max(tiempos_finalizacion)
        latencia = tiempo_finalizacion
    else:
        latencia = None

    print("\nMétricas globales:")
    print("Cantidad de nodos:", cantidad_nodos)
    print("Líder esperado:", lider_esperado)
    print("Elección completada:", eleccion_completa)
    print("Total de mensajes enviados:", total_enviados)
    print("Total de mensajes recibidos:", total_recibidos)
    print("Latencia de elección:", latencia)

    # Devolver los resultados para compararlos al final
    return {
        "nodos": cantidad_nodos,
        "lider": lider_esperado,
        "completada": eleccion_completa,
        "enviados": total_enviados,
        "recibidos": total_recibidos,
        "latencia": latencia
    }


# Ejecutar los tres experimentos
resultados = []

for cantidad in [3, 5, 7, 10, 15, 20]:
    resultado = ejecutar_experimento(cantidad)
    resultados.append(resultado)

    # Crear el archivo CSV
    with open("resultados_eleccion.csv", "w", newline="", encoding="utf-8-sig") as archivo:
        columnas = [
            "nodos",
            "lider",
            "eleccion_completada",
            "mensajes_enviados",
            "mensajes_recibidos",
            "latencia"
        ]

        escritor = csv.DictWriter(archivo, fieldnames=columnas)
        escritor.writeheader()

        for resultado in resultados:
            escritor.writerow({
                "nodos": resultado["nodos"],
                "lider": resultado["lider"],
                "eleccion_completada": resultado["completada"],
                "mensajes_enviados": resultado["enviados"],
                "mensajes_recibidos": resultado["recibidos"],
                "latencia": resultado["latencia"]
            })

    print("\nResultados guardados en resultados_eleccion.csv")

# Mostrar una tabla comparativa final
print("\n" + "=" * 75)
print("COMPARACIÓN FINAL DE LOS EXPERIMENTOS")
print("=" * 75)

print(
    "Nodos | Líder | Completada | Enviados | Recibidos | Latencia"
)

for resultado in resultados:
    print(
        resultado["nodos"], "|",
        resultado["lider"], "|",
        resultado["completada"], "|",
        resultado["enviados"], "|",
        resultado["recibidos"], "|",
        resultado["latencia"]
    )

print("\nTodos los experimentos han finalizado.")
