
import sequence as sq
from sequence.components import Circuit
import random
import time
import csv


def ejecutar_experimento(cantidad_nodos, repeticiones):
    tiempos_preparacion = []
    tiempos_medicion = []
    mediciones_validas = 0

    for repeticion in range(repeticiones):
        timeline = sq.Timeline(10**12)
        administrador = timeline.quantum_manager

        # Crear los qubits
        qubits = []

        for i in range(cantidad_nodos):
            qubits.append(administrador.new())

        # Construir el estado W
        amplitud = 1 / (cantidad_nodos ** 0.5)
        estado_w = [0] * (2 ** cantidad_nodos)

        for i in range(cantidad_nodos):
            estado_w[2 ** i] = amplitud

        # Medir tiempo de preparacion en Python
        inicio = time.perf_counter()

        administrador.set(qubits, estado_w)

        fin = time.perf_counter()
        tiempo_preparacion = fin - inicio

        # Construir el circuito de medicion
        circuito = Circuit(cantidad_nodos)

        for i in range(cantidad_nodos):
            circuito.measure(i)

        # Medir tiempo de ejecucion de la medicion
        muestra = random.random()

        inicio = time.perf_counter()

        resultado = administrador.run_circuit(
            circuito,
            qubits,
            meas_samp=muestra
        )

        fin = time.perf_counter()
        tiempo_medicion = fin - inicio

        # Verificar que exista exactamente un resultado 1
        cantidad_unos = 0

        for i in range(cantidad_nodos):
            if resultado[i] == 1:
                cantidad_unos += 1

        if cantidad_unos == 1:
            mediciones_validas += 1

        tiempos_preparacion.append(tiempo_preparacion)
        tiempos_medicion.append(tiempo_medicion)

    # Calcular promedios en segundos
    promedio_preparacion = (
        sum(tiempos_preparacion) / repeticiones
    )

    promedio_medicion = (
        sum(tiempos_medicion) / repeticiones
    )

    print()
    print("Nodos:", cantidad_nodos)
    print("Repeticiones:", repeticiones)
    print("Mediciones validas:", mediciones_validas)
    print(
        "Preparacion promedio (segundos):",
        promedio_preparacion
    )
    print(
        "Medicion promedio (segundos):",
        promedio_medicion
    )

    return {
        "nodos": cantidad_nodos,
        "repeticiones": repeticiones,
        "mediciones_validas": mediciones_validas,
        "tiempo_preparacion": promedio_preparacion,
        "tiempo_medicion": promedio_medicion
    }


resultados = []

for cantidad_nodos in [3, 5, 7]:
    resultado = ejecutar_experimento(cantidad_nodos, 1000)
    resultados.append(resultado)


# Guardar resultados
with open(
    "costos_cuanticos.csv",
    "w",
    newline="",
    encoding="utf-8"
) as archivo:

    escritor = csv.writer(archivo)

    escritor.writerow([
        "nodos",
        "repeticiones",
        "mediciones_validas",
        "tiempo_preparacion_python_segundos",
        "tiempo_medicion_python_segundos"
    ])

    for resultado in resultados:
        escritor.writerow([
            resultado["nodos"],
            resultado["repeticiones"],
            resultado["mediciones_validas"],
            resultado["tiempo_preparacion"],
            resultado["tiempo_medicion"]
        ])

print()
print("Resultados guardados en costos_cuanticos.csv")
