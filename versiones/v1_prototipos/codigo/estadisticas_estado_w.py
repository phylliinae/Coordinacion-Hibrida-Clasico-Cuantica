
import sequence as sq
from sequence.components import Circuit
import random
import csv


def realizar_medicion(cantidad_nodos):
    # Crear una nueva simulacion para cada repeticion
    timeline = sq.Timeline(10**12)
    administrador = timeline.quantum_manager

    # Crear los qubits
    qubits = []

    for i in range(cantidad_nodos):
        qubits.append(administrador.new())

    # Preparar el estado W
    amplitud = 1 / (cantidad_nodos ** 0.5)

    estado_w = [0] * (2 ** cantidad_nodos)

    for i in range(cantidad_nodos):
        estado_w[2 ** i] = amplitud

    administrador.set(qubits, estado_w)

    # Medir todos los qubits
    circuito = Circuit(cantidad_nodos)

    for i in range(cantidad_nodos):
        circuito.measure(i)

    # Usar una muestra aleatoria para esta repeticion
    muestra = random.random()

    resultado = administrador.run_circuit(
        circuito,
        qubits,
        meas_samp=muestra
    )

    # Identificar los nodos que obtuvieron resultado 1
    nodos_elegidos = []

    for i in range(cantidad_nodos):
        if resultado[i] == 1:
            nodos_elegidos.append(i)

    # La medicion es valida si hay exactamente un resultado 1
    if len(nodos_elegidos) == 1:
        return nodos_elegidos[0]

    return None


def ejecutar_experimento(cantidad_nodos, repeticiones):
    nombres = []

    for i in range(cantidad_nodos):
        nombres.append(chr(65 + i))

    conteo_lideres = [0] * cantidad_nodos
    mediciones_validas = 0
    mediciones_invalidas = 0

    print()
    print("=" * 45)
    print("NODOS:", cantidad_nodos)
    print("REPETICIONES:", repeticiones)
    print("=" * 45)

    for repeticion in range(repeticiones):
        lider = realizar_medicion(cantidad_nodos)

        if lider is not None:
            conteo_lideres[lider] += 1
            mediciones_validas += 1
        else:
            mediciones_invalidas += 1

    # Mostrar las estadisticas
    for i in range(cantidad_nodos):
        porcentaje = conteo_lideres[i] / repeticiones * 100

        print(
            "Nodo", nombres[i],
            "| Veces elegido:", conteo_lideres[i],
            "| Porcentaje:", round(porcentaje, 2), "%"
        )

    print("Mediciones validas:", mediciones_validas)
    print("Mediciones invalidas:", mediciones_invalidas)

    return {
        "nodos": cantidad_nodos,
        "repeticiones": repeticiones,
        "mediciones_validas": mediciones_validas,
        "mediciones_invalidas": mediciones_invalidas,
        "conteo_lideres": conteo_lideres,
        "nombres": nombres
    }


# Ejecutar los experimentos
repeticiones = 1000
resultados = []

for cantidad_nodos in [3, 5, 7]:
    resultado = ejecutar_experimento(
        cantidad_nodos,
        repeticiones
    )

    resultados.append(resultado)


# Guardar los resultados en un archivo CSV
with open(
    "estadisticas_estado_w.csv",
    "w",
    newline="",
    encoding="utf-8"
) as archivo:

    escritor = csv.writer(archivo)

    escritor.writerow([
        "nodos",
        "repeticiones",
        "mediciones_validas",
        "mediciones_invalidas",
        "nombre_nodo",
        "veces_elegido",
        "porcentaje"
    ])

    for resultado in resultados:
        for i in range(resultado["nodos"]):
            veces = resultado["conteo_lideres"][i]
            porcentaje = veces / resultado["repeticiones"] * 100

            escritor.writerow([
                resultado["nodos"],
                resultado["repeticiones"],
                resultado["mediciones_validas"],
                resultado["mediciones_invalidas"],
                resultado["nombres"][i],
                veces,
                round(porcentaje, 2)
            ])

print()
print("Resultados guardados en estadisticas_estado_w.csv")
