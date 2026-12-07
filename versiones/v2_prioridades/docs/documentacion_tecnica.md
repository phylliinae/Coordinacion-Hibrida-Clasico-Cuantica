# Documentación técnica de v2

Esta guía consolida la especificación, implementación y evidencia de la comparación por prioridades. La entrada de uso, la estructura y la tabla de resultados están en el [README de v2](../README.md).

## Contrato de la elección

Cada nodo tiene una prioridad entera única y debe aceptar al mismo participante de mayor prioridad. Los nombres `n0`, `n1`, etc. identifican participantes; su orden no determina el ganador. Cada protocolo conoce su propia prioridad, sus pares y la configuración pública. El observador calcula `expected_leader` después de ejecutar los eventos para comprobar el resultado; no participa en la decisión.

La línea base consiste en un intercambio completo de prioridades seguido por confirmaciones de acuerdo. Cada nodo reúne N prioridades contando la propia, calcula el máximo, anuncia su candidato y acepta al reunir N confirmaciones coincidentes contando la suya. La confirmación expresa el candidato local, no que los demás hayan terminado; no se afirma conocimiento común infinito.

Esta base se eligió por su transparencia y porque permite conservar la misma lógica al cambiar el transporte. Requiere dos rondas y no pretende ser el algoritmo de elección más eficiente.

## Implementación y recorrido de un bit

[modelo.py](../comparacion_prioridades/modelo.py) separa `Config`, `ElectionMessage`, `ElectionNode`, `Election` y `run`. Cada `Election` mantiene `proposals`, `bits`, `confirmations`, `candidate`, `leader` y `recognized_ps`. La propuesta propia está disponible desde el inicio. `advance` compara solamente cuando están las N propuestas; después registra la confirmación propia y envía las demás. La aceptación local requiere la totalidad de confirmaciones coincidentes.

En `classical`, `start` envía mensajes `proposal` a todos los pares. En `hybrid`, cada prioridad usa B bits de ancho público fijo, menos significativo primero. Para cada enlace dirigido:

1. `Node.schedule_qubit` reserva una emisión; la biblioteca utiliza `QuantumChannel.schedule_transmit`.
2. Un evento `Process` llama a `emit` en el instante reservado.
3. `emit` prepara un `Photon` en `|0>` o `|1>` según el bit y lo envía con `Node.send_qubit`.
4. `QuantumChannel` aplica la atenuación y programa la recepción según la distancia y la velocidad.
5. `ElectionNode.receive_qubit` conserva el origen y entrega el fotón al protocolo del receptor.
6. `Photon.measure` mide en la base Z. Al reunir los B bits de un emisor, el receptor reconstruye su prioridad y vuelve a `advance`.
7. La comparación del máximo y los mensajes clásicos `confirm` siguen las mismas reglas de la base.

El origen y el índice `photon.slot` son framing público ideal; no llevan el valor del bit ni la prioridad. El nombre del fotón identifica origen, destino e índice. Los valores guardados en el diario son para el observador: el receptor no consulta el diario ni registros remotos. Sin recepción y medición no reconstruye la propuesta.

Los fotones usan estados locales de dimensión dos, sin `use_qm=True`. No se prepara un estado conjunto ni se manipula `timeline.quantum_manager`; v2 no necesita `Circuit`. Compartir internamente un administrador de simulación no implicaría acceso físico entre nodos.

`Timeline.init()` inicializa las entidades antes de transmitir. `ClassicalChannel` entrega mensajes sin pérdidas. La auditoría original de la biblioteca documentó que `QuantumChannel.init()` redondea el retardo a picosegundos y calcula la pérdida como `1 - 10**(-distance * attenuation / 10)`, con distancia en metros y atenuación en **dB/m**. `Protocol.received_message` es la interfaz implementada para los mensajes clásicos.

## Configuración y supuestos

Los predeterminados de `Config` son:

| Campo | Valor | Significado |
| --- | ---: | --- |
| `distance_m` | 1.000 | Distancia de cada enlace, en metros. |
| `classical_delay_ps` | 5.000.000 | Retardo clásico explícito: 5 µs. |
| `light_speed_m_ps` | 0,0002 | Velocidad de propagación cuántica, en m/ps. |
| `frequency_hz` | 80.000.000 | Frecuencia por enlace: 80 MHz, slots de 12.500 ps. |
| `attenuation_db_m` | 0 | Escenario ideal; el lote histórico con pérdidas usa 0,0002 dB/m. |
| `start_ps` | 0 | Inicio común de los protocolos. |
| `stop_ps` | 1.000.000.000 | Límite del simulador: 1 ms. |
| `priority_bits` | 8 | Ancho fijo: prioridades de 0 a 255. |

Ambos modelos usan una malla completa dirigida. Se suponen fotones individuales de emisión determinista, fidelidad de polarización 1, medición y detectores ideales, identidad del enlace y framing conocidos, canales independientes y emisión simultánea por enlaces distintos. El escenario de atenuación cambia solamente el canal cuántico; el clásico sigue siendo fiable.

No hay errores de bit, adversarios, fallos de nodos, reconfiguración, detección de fallos ni recuperación. Una prioridad incompleta impide confirmar; las confirmaciones ajenas no sustituyen la propuesta faltante. La cola puede vaciarse sin acuerdo. Eso registra ausencia de progreso: no es un timeout distribuido ni un anuncio de fracaso conocido por los nodos. La terminación equivalente de ambos transportes corresponde al escenario ideal.

`Config.validate` exige valores finitos; distancia, retardo y velocidad positivos; frecuencia mayor que cero y como máximo 10¹² Hz; atenuación no negativa; `0 <= start_ps < stop_ps`; y ancho B entre 1 y 32. Inicio, límite, retardo clásico y ancho deben ser enteros. `run` acepta entre 1 y 100 nodos, prioridades enteras únicas dentro de `0..2**B-1`, y modos `classical` o `hybrid`; rechaza booleanos como prioridades.

## API, lotes y ejecución segura

La API `run(priorities, mode='classical', seed=1, config=None)` devuelve `(metrics, journal)`. Por ejemplo, `run([19, 200, 2], 'hybrid', seed=42, config=Config())` usa prioridades dispersas y debe reconocer a `n1` en ideal.

[experimentos.py](../comparacion_prioridades/experimentos.py) ejecuta ambos modos para cada tamaño y repetición. Usa `seed + repetition`; la semilla del nodo i es esa semilla más i. Construye prioridades consecutivas y las permuta con `random.Random(seed)`, de modo que los dos transportes reciben las mismas entradas y el nombre no fija al ganador. Si N ocupa todo el espacio de B bits, usa `0..N-1`; en los demás casos, `1..N`.

| Opción CLI | Predeterminado | Función |
| --- | --- | --- |
| `--sizes` | `3 5 7 10` | Uno o varios tamaños de red. |
| `--repetitions` | `10` | Repeticiones positivas por tamaño y modelo. |
| `--seed` | `42` | Primera semilla, incrementada por repetición. |
| `--attenuation` | `0` | Atenuación cuántica en dB/m. |
| `--bits` | `8` | Ancho público de prioridad. |
| `--distance` | `1000` | Distancia por enlace, en metros. |
| `--classical-delay` | `5000000` | Retardo clásico, en ps. |
| `--frequency` | `80000000` | Frecuencia por enlace cuántico, en Hz. |
| `--output` | `resultados/` de v2 | Directorio base; debe especificarse una ruta nueva en cada lote. |

La CLI valida tamaños en `1..min(100, 2**bits)` y restringe la ruta resuelta de salida al directorio `versiones/v2_prioridades/resultados/`. Agrega automáticamente `ideal/` si la atenuación es cero o `attenuation/` si es positiva. La restricción de ubicación no evita sobrescrituras: `write_csv` abre los archivos con modo `w`. Usa siempre el comando con comprobación de salida nueva del [README](../README.md#ejecutar-desde-la-raíz-del-repositorio), desde la raíz del repositorio y con `.venv`; no reutilices los directorios históricos.

Para inspeccionar opciones o ejecutar las pruebas sin generar lotes:

```powershell
& ./.venv/Scripts/python.exe -B -m versiones.v2_prioridades.comparacion_prioridades.experimentos --help
& ./.venv/Scripts/python.exe -B -m unittest versiones.v2_prioridades.comparacion_prioridades.test_modelos -v
```

`-B` evita escribir bytecode. No hace falta escribir en el entorno ni en la biblioteca. El entorno histórico `dependencias/entornos/sequence` mencionado en documentos anteriores no se incluye en esta copia; las instrucciones actuales utilizan `.venv`.

## Archivos de salida y métricas

Cada escenario tiene cinco archivos: `classical.csv`, `hybrid.csv`, sus dos diarios `*_events.csv` y `summary.csv`. Los archivos por modelo contienen una fila por ejecución; el resumen agrupa por tamaño y modelo.

| Campos | Interpretación |
| --- | --- |
| `mode`, `scenario`, `nodes`, `repetition` | Modelo, escenario, tamaño y repetición del lote. |
| `seed`, `sequence_version`, `priorities` | Semilla de la ejecución, metadatos de SeQUeNCe y prioridades separadas por `;`. |
| `expected_leader` | Máximo calculado por el observador después de simular. |
| `elected_leader` | Único líder entre los nodos que aceptaron; puede existir sin aceptación global. |
| `completed`, `recognized_nodes` | Todos aceptaron al máximo correcto y cantidad de aceptaciones locales, respectivamente. |
| `classical_sent`, `classical_received` | Acciones clásicas efectivamente ejecutadas. |
| `quantum_transmissions`, `photons_sent`, `photons_received` | Transmisiones reales y fotones recibidos; las dos primeras columnas son iguales. |
| `photons_lost_inferred` | Enviados menos recibidos, solamente si la cola se vació. |
| `photons_unresolved` | Enviados sin recepción cuando quedan eventos pendientes al finalizar. |
| `latency_ps` | `max(recognized_ps) - start_ps`, solamente cuando `completed` es verdadero. |
| `simulation_end_ps`, `event_queue_drained` | Último instante ejecutado por `Timeline.now()` y estado final de la cola. |
| Campos de `Config` | Parámetros de la ejecución, con los nombres y unidades de la tabla de configuración. |

La biblioteca no produce un callback de pérdida para estos fotones. Por eso `photons_lost_inferred` es una inferencia de extremo a extremo y queda vacío si hay eventos pendientes. En ese caso se usa `photons_unresolved`. Una cola vacía no prueba acuerdo global.

Los diarios registran `nodes`, `repetition`, `time_ps`, `event`, `node`, `peer`, `kind`, `value` y `token`. Sus eventos son `classical_send`, `classical_receive`, `photon_send`, `photon_receive` y `recognize`. `photon_receive` registra la medición. Los contadores provienen de estas acciones, no de reservas futuras.

El resumen contiene `nodes`, `mode`, `scenario`, `runs`, `successes`, `mean_latency_successes_ps`, `mean_classical_sent` y `mean_photons_sent`. Solo promedia la latencia de éxitos; los promedios de envíos incluyen todas las ejecuciones del grupo. En una elección incompleta la latencia está vacía, nunca se convierte en cero. El tiempo final puede ser anterior al límite configurado y no mide segundos de ejecución de Python. El nodo único es un caso válido cuya elección ideal tiene latencia cero.

## Controles analíticos y costos omitidos

Para N > 1, sin pérdidas:

- Clásico: `2*N*(N-1)` mensajes y latencia `2*classical_delay_ps`.
- Híbrido: `N*(N-1)` mensajes clásicos y `B*N*(N-1)` fotones.
- Si el inicio está alineado con los slots, la latencia híbrida es `(B-1)*slot + round(distance_m/light_speed_m_ps) + classical_delay_ps`, con `slot = 10**12/frequency_hz` en los parámetros usados.

Con B=8 y 80 MHz, siete intervalos suman 87.500 ps. La propagación cuántica agrega 5.000.000 ps y la confirmación clásica otros 5.000.000 ps. Estas fórmulas contrastan los tiempos registrados; no sustituyen la medición de los eventos. El paralelismo independiente entre enlaces y el ancho fijo explican la latencia constante con N en los datos guardados.

El número de eventos y la memoria crecen como O(B·N²), sin vector conjunto de estado exponencial. Los límites N <= 100 y B <= 32 acotan recursos, pero no constituyen una validación de rendimiento a gran escala. Los diarios pueden ser voluminosos.

No se incluyen duración física de preparación o medición, eficiencia y ruido de detectores, fuentes, cabeceras, sincronización, enrutamiento, contención entre enlaces, memoria ni energía. Los mensajes clásicos son objetos completos sin límite de ancho de banda ni serialización; los fotones sí respetan slots. La comparación no mide capacidad, costo económico ni aceleración cuántica. Estudiar velocidad requeriría igualar presupuestos de ancho de banda, equipos y framing.

## Evidencia histórica y comprobación documental de 2026

La revisión documental del 4 de diciembre de 2026 leyó los diez CSV conservados en [ideal](../resultados/ideal/) y [attenuation](../resultados/attenuation/): **240 ejecuciones y 98.579 filas de eventos**. No importó scripts de experimentación ni repitió las simulaciones.

Se contrastaron los resúmenes con las filas individuales, `completed` con las aceptaciones y el máximo esperado, las latencias con los eventos `recognize`, los contadores con los diarios y las recepciones fotónicas con su token, extremos, bit e intervalo de propagación. También se comprobaron las mismas prioridades y semillas entre transportes, SeQUeNCe 1.3.1 y los parámetros guardados. En todos estos registros la cola terminó vacía y no quedaron fotones sin resolver.

El escenario ideal usa semillas 42..51: 40 ejecuciones por modelo. El híbrido emitió y recibió 12.640 fotones. El escenario con atenuación usa semillas 42..61: 80 ejecuciones por modelo; el híbrido emitió 25.280 fotones y recibió 24.231, con 1.049 pérdidas inferidas. Los resultados por tamaño y sus tiempos se presentan una sola vez en el [README](../README.md#resultados-principales-verificados).

Los promedios de mensajes clásicos del híbrido con pérdidas son 2,3; 5,4; 3,6 y 5,4 para N=3, 5, 7 y 10. Corresponden a elecciones incompletas, no a ahorro en elecciones exitosas. No se promedian latencias de fracasos. Los cero éxitos híbridos de esta muestra no equivalen a una probabilidad de éxito exactamente cero.

La documentación original informó que pasaron las seis pruebas de integración de [test_modelos.py](../comparacion_prioridades/test_modelos.py). En esta revisión se inspeccionó su contenido sin volver a ejecutarlas:

| Prueba | Cobertura |
| --- | --- |
| `test_ideal_equivalence_and_event_accounting` | Máximo y acuerdo para N=3, 5, 7, 10; conteos, correspondencia de transmisiones y recepciones, propagación y slots. |
| `test_seed_reproducibility_and_attenuation` | Reproducibilidad por semilla, pérdidas, elección incompleta y contabilidad fotónica. |
| `test_start_offset_single_node_and_sparse_priorities` | Inicio desplazado, prioridades dispersas y nodo único. |
| `test_cutoff_does_not_label_pending_photons_as_lost` | Corte con eventos pendientes, diferenciando pérdida inferida de fotones sin resolver. |
| `test_invalid_inputs` | Prioridades y parámetros inválidos. |
| `test_receiver_decodes_quantum_state_not_photon_name` | Reconstrucción de 173 por medición aun con un nombre de fotón engañoso y sin tabla global de prioridades. |

## Antecedentes y decisiones científicas

### Auditoría de los prototipos

La revisión original inspeccionó scripts sin ejecutarlos, pues varios inician experimentos y escriben CSV al importarse. Los nombres originales se conservan aquí para interpretar ese antecedente; los enlaces apuntan a los archivos reorganizados en v1.

| Nombre original y archivo conservado | Hallazgo documentado |
| --- | --- |
| `ClasicoBasicoSingleLeader.py` → [eleccion_clasica_basica.py](../../v1_prototipos/codigo/eleccion_clasica_basica.py) | Intercambio de propuestas y anuncios; máximo local y membresía fija. Su observador supone como ganador al último nodo, válido con la asignación creciente utilizada. |
| `HibridoIdealSingleLeader.py` → [eleccion_hibrida_ideal.py](../../v1_prototipos/codigo/eleccion_hibrida_ideal.py) | Prepara W con `quantum_manager.set` y lo mide centralmente mediante `run_circuit` con muestra fija 0,4. Los fotones posteriores son nuevos estados independientes. La latencia es una fórmula, no el máximo de aceptaciones. |
| `HibridoBasicoSingleLeader.py` → [eleccion_hibrida_basica.py](../../v1_prototipos/codigo/eleccion_hibrida_basica.py) | Separa W central de fotones independientes. El emisor consulta contadores remotos para decidir el anuncio, sin acuses. El retardo clásico de referencia no es latencia completa; los intentos estimados no son retransmisiones ejecutadas. |
| `EstadisticasEstadoW.py` → [estadisticas_estado_w.py](../../v1_prototipos/codigo/estadisticas_estado_w.py) | Estudia el azar del W central, sin elección distribuida por prioridad. Los índices coinciden con claves porque se crea un administrador nuevo. |
| `CostosCuanticos.py` → [costos_cuanticos.py](../../v1_prototipos/codigo/costos_cuanticos.py) | `perf_counter` mide ejecución de Python, no preparación física en tiempo simulado. W usa un vector de `2**N` amplitudes. |
| `ExplorarCanalCuantico.py` → [exploracion_canal_cuantico.py](../../v1_prototipos/codigo/exploracion_canal_cuantico.py) | Demuestra llegada de un fotón, con registro duplicado del receptor; no realiza elección ni distribuye W. |
| `ExperimentoPerdidasCuanticas.py` → [experimento_perdidas.py](../../v1_prototipos/codigo/experimento_perdidas.py) | Cuenta pérdidas de 10.000 fotones por escenario enviados al mismo instante sin reservar slots; no simula serialización real ni elección. |
| `main.py`, `SeQuenCe/__init__.py` | Ejemplo inicial de PyCharm y módulo vacío, respectivamente; antecedente de la auditoría, ausente de esta copia. |

La auditoría original también inspeccionó `Timeline`, `Node`, `Protocol`, `ClassicalChannel`, `QuantumChannel`, `Photon`, `Circuit` y `QuantumManagerKet` instalados, además de ejemplos oficiales. Registró metadatos `sequence-1.3.1` en ambos entornos y validación con el entorno histórico de SeQUeNCe. La versión se obtiene mediante `importlib.metadata.version('sequence')`; `sequence.__version__` podía indicar `unknown` en una instalación sin `pyproject.toml`. Es un antecedente de aquella revisión, separado de las comprobaciones de CSV efectuadas en 2026.

### Recursos cuánticos y comparación con otras elecciones

El transporte v2 usa estados ortogonales; no explota entrelazamiento, interferencia ni estados no ortogonales. Un enlace óptico convencional puede transportar esa misma información. No se afirma seguridad, QKD, autenticación ni mejora frente a un enlace óptico clásico. La disponibilidad de memorias, circuitos y generación de entrelazamiento en SeQUeNCe [1–3] no prueba una ventaja de coordinación.

Un estado W produce una selección aleatoria de un único excitado y no calcula el máximo de prioridades arbitrarias. Prepararlo con el ganador codificado presupondría resolver la elección. Una comparación mediante teleportación requeriría modelar generación, heraldado, memorias y correcciones, y seguiría necesitando comunicar las prioridades. Ese transporte adicional no se implementó sin una hipótesis experimental que lo justificara.

**Bully** [4] utiliza prioridades, mensajes hacia nodos de mayor ID, respuestas y anuncio del coordinador, con detección de fallos y temporizadores bajo sus hipótesis de comunicación. Sería una base adicional para investigar recuperación; v2 implementa un intercambio completo y no debe llamarse Bully.

**ZooKeeper FastLeaderElection** [5] compara época del par, zxid e ID y usa rondas, conjuntos de votantes, quórum y estados del líder. La activación y sincronización pertenecen a un sistema replicado mayor. Elegir el mayor ID no reproduce ZooKeeper: v2 no implementa ZooKeeper, Zab, replicación de logs ni tolerancia a particiones.

### Relación entre versiones

V1 exploró una selección central mediante W y fotones independientes. V2 hizo depender la información del receptor de la medición de los fotones recibidos y mantuvo la misma tarea de máximo y acuerdo entre transportes.

V3 reutiliza el transporte fotónico en el caso de múltiples candidatos, con tickets aleatorios y reintentos. Su híbrido W pertenece al caso de candidato único. V2 conserva prioridades dadas y no incorpora esas extensiones. Las tablas de ambas versiones no representan el mismo experimento: cambian la tarea, el ancho de los números y el tratamiento de fallos. La organización de las cuatro versiones y la implementación vigente se indican en el [README general](../../../README.md).

La comparación v2 es válida para la misma especificación de máximo y acuerdo en ideal, y como estudio de fragilidad de este transporte bajo atenuación. Una investigación posterior sobre ventaja cuántica necesitaría definir una función no clásica concreta —por ejemplo seguridad bajo un modelo de amenaza— y comparar implementaciones que garanticen esa misma función.

## Fuentes y referencias conservadas

La consolidación se basó en el antiguo `LEEME.md` de v2, el README interno completo, los cuatro archivos del paquete, los diez CSV de resultados, el README general, `pyproject.toml`, `dependencias/requisitos.txt` y los prototipos v1 enlazados en la auditoría. Las siguientes referencias se conservan de la documentación original; esta comprobación documental se apoyó en los archivos locales.

1. [Tutorial oficial de SeQUeNCe: hardware y nodos](https://sequence-rtd-tutorial.readthedocs.io/latest/tutorial/chapter2/hardware.html).
2. [SeQUeNCe: canales ópticos y unidades](https://sequence-rtd-tutorial.readthedocs.io/stable/references/components/optical_channel.html).
3. [SeQUeNCe: Photon](https://sequence-rtd-tutorial.readthedocs.io/stable/references/components/photon.html) y [Quantum Manager](https://sequence-rtd-tutorial.readthedocs.io/stable/references/kernel/quantum_manager.html).
4. H. Garcia-Molina, *Elections in a Distributed Computing System*, IEEE Transactions on Computers, C-31(1), 48–59, 1982. [DOI](https://doi.org/10.1109/TC.1982.1675889) y [copia del artículo](https://csis.pace.edu/~marchese/CS865/Papers/garcia_elections.pdf).
5. [Apache ZooKeeper: FastLeaderElection.java](https://github.com/apache/zookeeper/blob/master/zookeeper-server/src/main/java/org/apache/zookeeper/server/quorum/FastLeaderElection.java), métodos `totalOrderPredicate`, `getVoteTracker`, `checkLeader` y `lookForLeader`.
