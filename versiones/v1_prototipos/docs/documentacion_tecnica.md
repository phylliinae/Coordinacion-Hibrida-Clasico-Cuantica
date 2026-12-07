# Documentación técnica de v1

Referencia de los prototipos originales. La [guía de v1](../README.md) contiene el propósito, la estructura y un comando de ejecución en una carpeta nueva. La [v4](../../v4_replicacion/README.md) es la implementación definitiva del proyecto.

## Scripts y parámetros

Los parámetros están escritos en cada archivo; estos scripts no ofrecen una interfaz de argumentos. Ejecutarlos con `--help` también inicia su código de nivel superior. El lanzador raíz `ejecutar.py` está destinado a v3/v4 y no es la entrada de v1.

| Script en `codigo/` | Configuración original | Salida en el directorio de trabajo |
| --- | --- | --- |
| [eleccion_clasica_basica.py](../codigo/eleccion_clasica_basica.py) | N = 3, 5, 7, 10, 15 y 20; identificadores consecutivos; canales clásicos con distancia 1.000 y retardo explícito de `10**9` ps. | `resultados_eleccion.csv` |
| [eleccion_hibrida_basica.py](../codigo/eleccion_hibrida_basica.py) | N = 3, 5 y 7; distancia cuántica 10 m; atenuación 0,2 dB/m; fidelidad de polarización 1; retardo clásico `10**9` ps; muestra de medición `0.4`. | `resultados_hibrido.csv` |
| [eleccion_hibrida_ideal.py](../codigo/eleccion_hibrida_ideal.py) | Misma selección central y tamaños que el básico; atenuación 0; anuncio de A programado después de la propagación. | `resultados_hibrido_sin_perdidas.csv` |
| [estadisticas_estado_w.py](../codigo/estadisticas_estado_w.py) | N = 3, 5 y 7; 1.000 repeticiones por tamaño; muestra `random.random()` en cada medición. | `estadisticas_estado_w.csv` |
| [costos_cuanticos.py](../codigo/costos_cuanticos.py) | N = 3, 5 y 7; 1.000 repeticiones por tamaño; medición con muestra aleatoria; cronómetro `time.perf_counter()`. | `costos_cuanticos.csv` |
| [experimento_perdidas.py](../codigo/experimento_perdidas.py) | Distancias 10, 20 y 50 m; atenuaciones 0, 0,2 y 1 dB/m; 10.000 fotones por combinación; fidelidad de polarización 1. | `resultados_perdidas_cuanticas.csv` y código de la biblioteca impreso por consola. |
| [exploracion_canal_cuantico.py](../codigo/exploracion_canal_cuantico.py) | Un fotón de A a B; distancia 10 m; atenuación 0; fidelidad de polarización 1. | Solo consola. |

Todos crean líneas de tiempo con límite `10**12` ps. Los cálculos explícitos de propagación emplean `0.0002` m/ps. `codigo/__init__.py` está vacío y no agrega lógica de coordinación.

Los seis scripts que producen CSV los abren con modo `w`: una ejecución desde una carpeta que ya contiene esos nombres los reemplaza. El clásico reescribe su CSV después de cada tamaño; los demás lo guardan al finalizar sus series. El ejemplo del README utiliza el intérprete de `.venv` de la raíz y una carpeta con nombre único para conservar los datos históricos. No importes estos módulos desde otros experimentos, porque sus bucles se ejecutan durante la importación. Las muestras aleatorias no fijan una semilla en estos scripts.

## Elección clásica

Cada participante recibe un nombre A, B, C… y un identificador consecutivo desde 1. Se crean canales clásicos dirigidos entre cada par de nodos y todos los protocolos comienzan en el instante virtual 0.

1. Cada nodo envía `PROPUESTA` a los otros N−1 participantes.
2. Al reunir las propuestas de todos, compara sus identificadores con el propio y elige el mayor.
3. Cada nodo envía `ANUNCIO_FINAL` a los otros N−1 participantes.
4. Registra `tiempo_reconocimiento` al recibir anuncios de todos los demás. La verificación global exige que todos hayan terminado y reconozcan al último nodo, cuyo identificador es el mayor.

En este modelo sin fallos se envían `M = 2N(N−1)` mensajes; cada envío recibido se cuenta también en la métrica de recepción. Los enlaces actúan en paralelo y cada mensaje tiene un retardo D = `10**9` ps, por lo que las dos fases producen una latencia virtual de `2D = 2 × 10**9` ps = 2 ms. `latencia` es el máximo tiempo de reconocimiento, medido desde 0. No representa tiempo de ejecución de Python ni incorpora recuperación ante fallos.

## Selección central de W y transmisión híbrida

Los dos híbridos crean N qubits en `timeline.quantum_manager` y asignan un vector de longitud `2**N`. Las posiciones `2**i` tienen amplitud `1/sqrt(N)` y el resto tiene amplitud cero. Así se representa:

\[
|W_N\rangle = \frac{1}{\sqrt{N}}\sum_{i=1}^{N}|0\cdots1_i\cdots0\rangle.
\]

Un circuito mide los N qubits mediante una sola llamada global a `run_circuit(..., meas_samp=0.4)`. El resultado es válido si aparece exactamente un 1; su posición se asocia con un nombre de nodo. Esta medición ocurre **antes de crear los nodos de comunicación y los fotones**. A recibe el líder ya calculado como dato inicial de su protocolo.

Después se crean canales clásicos entre todos los nodos y un canal cuántico desde A a cada receptor. A transmite un objeto `Photon` nuevo por destino. Esos objetos no se vinculan con las claves de los qubits de W; los receptores solo incrementan un contador al llegar un fotón. Por tanto, no se distribuye W ni se realizan mediciones locales de sus subsistemas en estos híbridos.

Con distancia d y velocidad v, el script calcula `t_q = round(d/v)`. Para d = 10 m y v = `0.0002` m/ps, `t_q = 50.000` ps = 50 ns. Programa el inicio del anuncio en `t_q + 1` ps.

### Híbrido básico con pérdidas

En `ProtocoloHibrido.start()`, A consulta directamente los contadores de todos los receptores. Si cualquiera es cero, retorna sin enviar mensajes clásicos. Si todos recibieron un fotón, A envía `RESULTADO_LIDER` a cada uno de los N−1 participantes, que guarda el líder anunciado. No se intercambian acuses de recepción ni se simulan reintentos.

La estimación del canal usa:

\[
p = 10^{-d\alpha/10},\qquad
I_{\mathrm{destino}} = \lceil 1/p\rceil,\qquad
I_{\mathrm{total}} = \lceil (N-1)/p\rceil.
\]

Con d = 10 m y α = 0,2 dB/m, p = `0.6309573444801932`; el código registra 2 intentos estimados por destino y 4, 7 y 10 en total para N = 3, 5 y 7. Estas columnas son cálculos redondeados del script: realmente se transmite un solo fotón por destino.

`latencia_clasica` guarda únicamente el retardo clásico de referencia D cuando todos recibieron fotones; no incluye la propagación cuántica ni el ps de separación. En caso de pérdida se deja vacía. `tiempo_final_simulacion` registra `timeline.now()`, que llega a `t_q + 1 + D` con anuncios o a `t_q + 1` cuando A decide no anunciar.

### Híbrido ideal

El canal tiene atenuación cero. A anuncia en `t_q + 1` sin consultar contadores; la comprobación de recepción se hace al evaluar las métricas después de la simulación. Si la transmisión a todos se considera exitosa, la columna llamada `latencia_clasica` contiene esta vez el total calculado `t_q + 1 + D = 1.000.050.001` ps, aproximadamente 1,00005 ms. Por ello, esa columna tiene distinta definición que en el híbrido básico.

En ambos CSV, `lider_medido` conserva el resultado central; `lider` queda vacío si la transmisión a todos falla. `medicion_valida` solo comprueba el número de resultados 1. `transmision_cuantica_exitosa` exige que cada receptor tenga al menos un fotón, y no equivale a una verificación distribuida de acuerdo.

El [esquema conservado de v1](../diagramas/esquema_basico_v1.png) representa el clásico y el híbrido básico con pérdidas, incluida la consulta directa de contadores. La variante ideal difiere en esa condición del anuncio.

## Experimentos auxiliares

### Estadísticas de W

Cada repetición crea una línea de tiempo y un estado W nuevos y usa `random.random()` como muestra de medición. Se cuenta una elección válida si aparece un único 1. La proporción guardada para cada nodo es `100 × veces_elegido / repeticiones`; el denominador incluye todas las repeticiones.

El CSV tiene una fila por nodo. Las columnas `repeticiones`, `mediciones_validas` y `mediciones_invalidas` repiten el total del tamaño en cada fila: no deben sumarse entre participantes. Esta prueba examina la medición central de W; no transmite el estado ni ejecuta un protocolo de elección entre nodos.

### Costos de Python

`costos_cuanticos.py` mide por separado el intervalo de `administrador.set(qubits, estado_w)` y el de `administrador.run_circuit(...)`. La creación de la línea de tiempo, los qubits, el vector W y el circuito ocurre fuera de esos intervalos. Los CSV guardan la media aritmética de cada intervalo en segundos y el número de mediciones con un único 1.

Estos costos dependen del equipo y del entorno de ejecución. No son tiempos de preparación o medición de hardware cuántico, ni son tiempos virtuales de SeQUeNCe.

### Pérdidas y exploración del canal

El ensayo de pérdidas crea un enlace A→B por combinación de distancia y atenuación. Transmite 10.000 fotones sin reservar intervalos de emisión y cuenta las llamadas al receptor. Calcula `perdidos = enviados − recibidos`, `porcentaje_recepcion = 100 × recibidos / enviados` y `tiempo_propagacion_esperado = distancia / 0.0002` en ps.

`tiempo_ejecucion_python` mide con `perf_counter()` desde el bucle de creación y transmisión de fotones hasta el final de `timeline.run()`, en segundos. Al terminar, el script imprime con `inspect.getsource()` las funciones `QuantumChannel.init`, `QuantumChannel.transmit` y `Photon.add_loss` de la biblioteca instalada; esa inspección forma parte de su exploración original.

La demostración mínima transmite un solo fotón y no guarda CSV. Conserva dos llamadas de registro del mismo receptor en B; este detalle del prototipo no debe interpretarse como dos receptores ni como dos envíos.

## Resultados históricos verificados

Lectura de los seis CSV conservados: 39 filas de datos en total, sin nuevas simulaciones. Los separadores de miles de las tablas son espacios; los valores decimales se presentan con coma, salvo los literales de código.

### Clásico · 6 filas

Fuente: [resultados_eleccion.csv](../resultados/resultados_eleccion.csv). Todas las filas indican elección completa; enviados y recibidos coinciden con `2N(N−1)`.

| N | Líder | Mensajes enviados = recibidos | Latencia (ps) |
| ---: | --- | ---: | ---: |
| 3 | C | 12 | 2 000 000 000 |
| 5 | E | 40 | 2 000 000 000 |
| 7 | G | 84 | 2 000 000 000 |
| 10 | J | 180 | 2 000 000 000 |
| 15 | O | 420 | 2 000 000 000 |
| 20 | T | 760 | 2 000 000 000 |

### Híbridos · 3 filas por archivo

Fuentes: [básico](../resultados/resultados_hibrido.csv) e [ideal](../resultados/resultados_hibrido_sin_perdidas.csv). Todas las mediciones centrales figuran válidas. Cada tamaño tiene una sola ejecución por variante.

| Variante | N | Líder medido / publicado en CSV | Fotones enviados / recibidos / perdidos | Mensajes enviados = recibidos | `latencia_clasica` (ps) | `tiempo_final_simulacion` (ps) |
| --- | ---: | --- | --- | ---: | ---: | ---: |
| Básico | 3 | B / B | 2 / 2 / 0 | 2 | 1 000 000 000 | 1 000 050 001 |
| Básico | 5 | C / vacío | 4 / 2 / 2 | 0 | vacío | 50 001 |
| Básico | 7 | E / vacío | 6 / 2 / 4 | 0 | vacío | 50 001 |
| Ideal | 3 | B / B | 2 / 2 / 0 | 2 | 1 000 050 001 | 1 000 050 001 |
| Ideal | 5 | C / C | 4 / 4 / 0 | 4 | 1 000 050 001 | 1 000 050 001 |
| Ideal | 7 | E / E | 6 / 6 / 0 | 6 | 1 000 050 001 | 1 000 050 001 |

Los campos vacíos se conservan como ausencia de resultado o latencia; no representan valores cero. Los ganadores B, C y E proceden de la muestra fija `0.4`, por lo que esta tabla no caracteriza su distribución estadística.

### Estadísticas de W · 15 filas

Fuente: [estadisticas_estado_w.csv](../resultados/estadisticas_estado_w.csv). Los conteos se presentan en orden A, B, C…; cada vector suma 1.000. Para cada tamaño se registran 1.000 mediciones válidas y ninguna inválida.

| N | Conteos por nodo | Porcentajes por nodo |
| ---: | --- | --- |
| 3 | 319; 350; 331 | 31,9; 35,0; 33,1 |
| 5 | 197; 199; 192; 214; 198 | 19,7; 19,9; 19,2; 21,4; 19,8 |
| 7 | 134; 152; 139; 137; 143; 143; 152 | 13,4; 15,2; 13,9; 13,7; 14,3; 14,3; 15,2 |

### Costos de Python · 3 filas

Fuente: [costos_cuanticos.csv](../resultados/costos_cuanticos.csv). Las 1.000 mediciones de cada tamaño figuran válidas. Medias redondeadas; los CSV contienen su precisión original.

| N | Preparación media (s) | Medición media (s) |
| ---: | ---: | ---: |
| 3 | 0,0000118044 | 0,0000733705 |
| 5 | 0,0000196939 | 0,0000924063 |
| 7 | 0,0000506643 | 0,000115275 |

### Pérdidas · 9 filas

Fuente: [resultados_perdidas_cuanticas.csv](../resultados/resultados_perdidas_cuanticas.csv). Se enviaron 10.000 fotones por escenario. En todas las filas, recibidos más perdidos suma 10.000 y el porcentaje coincide con la proporción recibida.

| Distancia (m) | Atenuación (dB/m) | Recibidos | Perdidos | Recepción (%) | Propagación esperada (ps) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 0 | 10 000 | 0 | 100 | 50 000 |
| 10 | 0,2 | 6 261 | 3 739 | 62,61 | 50 000 |
| 10 | 1 | 967 | 9 033 | 9,67 | 50 000 |
| 20 | 0 | 10 000 | 0 | 100 | 100 000 |
| 20 | 0,2 | 4 005 | 5 995 | 40,05 | 100 000 |
| 20 | 1 | 108 | 9 892 | 1,08 | 100 000 |
| 50 | 0 | 10 000 | 0 | 100 | 250 000 |
| 50 | 0,2 | 981 | 9 019 | 9,81 | 250 000 |
| 50 | 1 | 0 | 10 000 | 0 | 250 000 |

Los tiempos de ejecución de Python se conservan en el CSV. Cero recepciones en la última muestra no establece una probabilidad de recepción exactamente nula.

## Interpretación y límites

- El clásico elige el mayor identificador fijo; W selecciona una posición medida. No son reglas de elección equivalentes.
- El clásico espera anuncios de todos; el básico híbrido consulta contadores remotos y el ideal anuncia sin esa comprobación previa. La diferencia de mensajes no demuestra por sí sola una mejora de un protocolo distribuido comparable.
- La selección aproximadamente uniforme y el único 1 de las estadísticas respaldan el comportamiento del estado simulado. No prueban una distribución física de W. La distribución del recurso y las mediciones locales se desarrollan en etapas posteriores; v4 es la implementación definitiva.
- La latencia constante del clásico depende de enlaces paralelos con retardo fijo. No demuestra escalabilidad temporal de una red real. Las dos columnas híbridas llamadas `latencia_clasica` tampoco deben compararse sin ajustar sus definiciones.
- Los híbridos guardan una ejecución por tamaño, con una muestra central fija. Los éxitos y fallos guardados no estiman una tasa de éxito mediante repeticiones.
- Los intentos estimados del básico no se ejecutan. No se modela recuperación ante pérdidas ni fallos de participantes, y la confirmación no usa mensajes de acuse.
- El ensayo de pérdidas no reserva intervalos de emisión; caracteriza recepción en ese modelo, sin medir capacidad o saturación del enlace. Las métricas de reloj de Python dependen del equipo y no son costos físicos cuánticos.

## Fuentes y alcance de la revisión

Se leyó íntegramente el antiguo `versiones/v1_prototipos/LEEME.md`, los siete scripts y el `__init__.py` indicados, los seis CSV y el esquema de v1. El [README raíz](../../../README.md), [requisitos.txt](../../../dependencias/requisitos.txt) y [pyproject.toml](../../../pyproject.toml) se consultaron para identificar v4 como implementación definitiva y el entorno de la copia: Python 3.12–3.14, SeQUeNCe 1.3.1 y `.venv` en la raíz.

La revisión documental del 4 de diciembre de 2026 no importó los scripts, no ejecutó experimentos y no certifica su compatibilidad actual. Los resultados descritos proceden exclusivamente de los CSV existentes. Este documento y el README de v1 sustituyen el contenido del antiguo LEEME; la referencia histórica que presentaba v3 como vigente se actualiza a v4.
