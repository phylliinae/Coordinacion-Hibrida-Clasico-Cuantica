# Documentación técnica de v3

Esta guía describe los modelos, protocolos, parámetros, resultados y pruebas de **v3 — coordinación distribuida**, antecedente de la [v4 definitiva](../../v4_replicacion/README.md). Las rutas enlazan el código y los datos conservados en el repositorio.

## 1. Alcance y evolución

La tarea es elegir un líder aleatorio de una membresía fija y conseguir que todos lo acepten. La elección aleatoria se distingue de la búsqueda del máximo de prioridades privadas de entrada. El máximo de tickets aleatorios es una forma de elección simétrica, no una política de prioridad de negocio. Los nombres identifican emisores y destinos; nunca resuelven un empate.

| Etapa conservada | Contenido y alcance |
| --- | --- |
| Comparación inicial | W distribuido frente a tickets clásicos, monedas y ablaciones; resultados principales con 100 repeticiones para N=2, 3 y 4, más escalabilidad ampliada. |
| Ampliación a cuatro modelos | Añade el turno clásico y el transporte fotónico de tickets; separa `candidato_unico` de `multiples_candidatos`, con infraestructura común. El lote `cuatro_modelos_20261119` compara las cuatro variantes en ideal. |
| Reorganización y v4 | V3 conserva su experimento de elección; v4 incorpora su propia coordinación de escrituras y reutiliza utilidades de v3. Las menciones antiguas a «v3 vigente» describían esa etapa, no la versión definitiva actual. |

**Todos los modelos principales de v3 terminan con un líder único.** Dos clases de candidatura y dos tecnologías forman cuatro variantes; no son dos líderes. La comparación funcional exige acuerdo y terminación bajo supuestos explícitos, no que algoritmos distintos produzcan el mismo ganador con la misma semilla.

El modelo W prepara un recurso entrelazado, distribuye sus subsistemas por canales del simulador y realiza mediciones locales para generar una candidatura. El acuerdo final necesita mensajes clásicos. La ablación de W desfasado reproduce la distribución observada con un estado separable; por tanto, la elección no demuestra necesidad del entrelazamiento, ventaja cuántica, seguridad, tolerancia bizantina ni una separación de solvencia en redes anónimas.

## 2. Organización del código y de la red

Los módulos de cada modalidad contienen su regla específica y una entrada `ejecutar(seed=42, configuracion=None)`. La infraestructura compartida evita cuatro copias de red, mensajes, confirmaciones y métricas.

| Archivo, relativo a la carpeta v3 | Responsabilidad |
| --- | --- |
| [coordinacion/candidato_unico/clasico.py](../coordinacion/candidato_unico/clasico.py) | Turno TOKEN, candidatura local y entrada `classical_single`. |
| [coordinacion/candidato_unico/hibrido.py](../coordinacion/candidato_unico/hibrido.py) | Circuito W, candidato con bit 1 y entrada `w`; no sortea tickets. |
| [coordinacion/multiples_candidatos/clasico.py](../coordinacion/multiples_candidatos/clasico.py) | Sorteo uniforme de tickets, máximo único y entrada `classical_rank`. |
| [coordinacion/multiples_candidatos/hibrido.py](../coordinacion/multiples_candidatos/hibrido.py) | Importa el sorteo y máximo del clásico; emite, mide y reconstruye bits para `quantum_rank`. |
| [coordinacion/comun/configuracion.py](../coordinacion/comun/configuracion.py) | Configuración inmutable, límites, tiempos, carga de modalidades y condición común de confirmación. |
| [coordinacion/comun/protocolos.py](../coordinacion/comun/protocolos.py) | Nodos, mensajes, estados de ronda, participantes, fuente y temporizadores. |
| [coordinacion/comun/recursos.py](../coordinacion/comun/recursos.py) | Circuitos, estados de control, registro local y observación separada del recurso. |
| [coordinacion/comun/simulacion.py](../coordinacion/comun/simulacion.py) | Construye la red, comprueba dependencias, ejecuta la cola de eventos y devuelve métricas, eventos y auditoría. |
| [coordinacion/comun/resultados.py](../coordinacion/comun/resultados.py) | Contadores, latencias, intervalos Wilson, predicciones y protección/exportación de archivos. |
| [coordinacion/controles.py](../coordinacion/controles.py) | Postulación por bit para monedas, producto, W desfasado y GHZ; son controles, no cuatro modelos principales adicionales. |
| [coordinacion/experimentos.py](../coordinacion/experimentos.py) | Planes por grupo, repeticiones, manifiestos, resúmenes y trazas. |
| [coordinacion/consola.py](../coordinacion/consola.py) | Interfaz en español; `coordinacion/__main__.py` permite la entrada como módulo. |
| `__init__.py` | Identificación de paquetes. |

Hay N participantes `n0`…`n(N-1)` de SeQUeNCe. Todos los modelos instalan una malla clásica completa dirigida entre participantes. La cadena lógica TOKEN utiliza N−1 enlaces de esa malla; no reemplaza la topología por una red física en cadena.

| Modelos | Infraestructura adicional |
| --- | --- |
| `classical_single`, `classical_rank`, `classical_coin` | Ninguna fuente ni canal cuántico. |
| `w`, `product`, `dephased_w`, `ghz` | Nodo independiente `source`, estrella cuántica hacia los N participantes y malla clásica entre todos los nodos, incluida la fuente. El protocolo usa DONE hacia ella; no utiliza mensajes de elección desde la fuente. |
| `quantum_rank` | Malla cuántica dirigida entre participantes, además de la malla clásica. No hay fuente W. |

El hardware supuesto difiere: la fuente y los enlaces de W se contabilizan, no se presume igualdad física. Los nodos son entidades simuladas en un proceso Python; no representan despliegues reales en computadoras independientes.

## 3. Reglas de selección y aceptación

### 3.1 Estado y aceptación comunes

Cada participante conserva su estado por `round_id`: registro local cuando corresponde, disponibilidad, informes, confirmaciones, marcas de medición/evaluación, candidato y buffers de bits. Solo usa su estado local y mensajes ya entregados. El observador global y el diario no suministran decisiones al protocolo.

La secuencia local de avance es: medir cuando la modalidad lo exige y la guarda lo permite; evaluar cuando se reúnen N informes; confirmar solo un candidato único; aceptar cuando se reúnen **N confirmaciones coincidentes, incluida la propia**. La implementación usa `confirmaciones_coinciden(candidato, confirmaciones, N)`. Un empate o cero/varios bits 1 registra `invalid_candidates` y no produce CONFIRM en ese participante.

| Mensaje | Uso |
| --- | --- |
| TOKEN | Solo turno clásico: disponibilidad booleana al sucesor. |
| READY | Recursos compartidos: avisa a los demás que el qubit local llegó; el propio receptor se cuenta disponible sin enviarse un mensaje. |
| REPORT | Bit de candidatura o ticket clásico a los demás participantes. En tickets fotónicos el informe remoto se reconstruye midiendo, sin REPORT clásico. |
| CONFIRM | Candidato propuesto; común a las cuatro variantes. |
| DONE | Recursos compartidos: informa a la fuente que el participante aceptó. No contiene la identidad del líder. |

Los mensajes se enrutan al protocolo `coordination_<destino>`. No existen mensajes FAIL, RETRY, aviso explícito de pérdida o anuncio distribuido de aborto. Los reintentos dependen de un calendario público y de un presupuesto, con estado separado por ronda. Un participante que ya aceptó retorna sin iniciar otra elección.

### 3.2 Candidato único: turno clásico

El primer participante inicia TOKEN disponible. Quien recibe un turno disponible se postula con probabilidad `1/restantes`, donde `restantes` incluye al receptor. Si elige candidatura, el turno continúa ocupado y los sucesores informan cero sin consumir un sorteo. Si nadie se postuló, el último se postula con certeza. Para el participante i, el producto de las probabilidades de que todos los anteriores declinen y de que él acepte es `1/N`.

El nodo guarda su bit, envía TOKEN al sucesor **antes** de difundir REPORT y avanza. El turno recorre los N nodos aunque ya esté ocupado. El orden de tránsito no impone el ganador. Con canales clásicos fiables se completa en una ronda y no se modela recuperación de un TOKEN perdido.

`recibir_turno` exige el origen anterior esperado, un flag de tipo booleano y que ese nodo no haya utilizado su turno en la ronda. Una violación produce `ValueError`, no un mensaje de rechazo. La validación defensiva común del único bit 1 sigue presente, aunque su rama inválida no ocurre bajo estos supuestos.

### 3.3 Candidato único: W distribuido

1. La fuente inicia un intento y espera `preparacion_ps`; un ensayo agregado de probabilidad `probabilidad_generacion` decide si la preparación funciona.
2. Si funciona, crea N claves nuevas y ejecuta el circuito W unitario, sin medir ni seleccionar un índice ganador.
3. Inserta cada clave en un `Photon(use_qm=True, quantum_state=clave)` y reserva una emisión por enlace. El canal aplica tiempo de vuelo y atenuación.
4. Cada participante crea su registro solo al recibir el fotón en su propio nodo y difunde READY.
5. Con registro local y N avisos de disponibilidad contando el propio, mide únicamente su clave en Z. En W ideal existe exactamente un resultado 1.
6. Difunde ese bit con REPORT; al reunir los N resultados propone al emisor del único 1 y difunde CONFIRM.
7. Acepta al reunir N confirmaciones coincidentes y envía DONE sin identidad de líder. La fuente deja de generar cuando ha recibido todos los DONE.

Si falta un fotón, faltan READY y no se mide ese recurso. Una ronda posterior prepara un W nuevo completo; no se clona ni se retransmite el qubit perdido. El agotamiento del presupuesto deja la elección incompleta según el observador, sin acuerdo de aborto comunicado. La fuente conoce destinos y claves del recurso, pero no mide, no calcula la candidatura y no inspecciona ganadores remotos.

### 3.4 Múltiples candidatos: tickets clásicos

Cada nodo sortea un entero en `[0, 2^B)`, con B=32 por defecto, conserva su informe y envía REPORT a los demás. Con N tickets se propone su máximo si pertenece a un solo participante; un máximo empatado exige otra ronda. Nunca se desempata por nombre.

Los tickets son simétricos: condicionado a no empatar el máximo, cada nodo tiene probabilidad `1/N`. Los tickets finitos y el presupuesto finito de rondas impiden afirmar terminación de probabilidad exactamente uno en general. Después de la comparación se aplica la confirmación común.

### 3.5 Múltiples candidatos: tickets fotónicos

Se reutilizan `sortear` y `buscar_candidatos` del clásico. Por cada destinatario y cada bit se prepara un fotón en `|0>` o `|1>`, se reserva su emisión y se transmite por el enlace correspondiente. `round_id` e `indice_bit` son encuadre público; el valor procede de la medición del estado del fotón, no de su nombre.

El receptor mide al llegar y reconstruye el ticket solo cuando dispone de los B bits: `ticket = suma(bit[k] * 2^k)`. El informe propio ya estaba disponible. Las emisiones por enlace no esperan la recepción del bit anterior; puede haber muchos fotones en tránsito y los enlaces operan en paralelo. El nodo evalúa al reconstruir un ticket o recibir una confirmación; no hay una barrera global.

Si falta un bit, ese ticket no entra en los informes completos. Otros nodos pueden enviar CONFIRM, pero nadie acepta sin N confirmaciones. Las nuevas rondas usan tickets y emisiones nuevos; no hay retransmisión selectiva. Un máximo empatado tampoco se confirma.

Este modelo adapta el transporte de prioridades de v2 a tickets aleatorios de v3. No emplea entrelazamiento, fuente compartida, READY, REPORT clásico ni DONE; solo las confirmaciones son mensajes clásicos. `probabilidad_generacion` de W no afecta a esta modalidad.

Con la misma semilla, en la primera ronda ideal el clásico y el fotónico sortean los mismos tickets y eligen el mismo ganador. Con reintentos, las mediciones y el transporte consumen azar y pueden alterar sorteos posteriores. El criterio sigue siendo acuerdo dentro de cada ejecución, no igualdad de trayectorias entre modalidades.

## 4. Recursos cuánticos, diagnóstico y supuestos físicos

### 4.1 Construcción de W

El estado objetivo es:

```text
|W_N> = (|100...0> + |010...0> + ... + |000...1>) / sqrt(N)
```

La fuente inicia `|100...0>`. Para cada par consecutivo i,i+1 usa `theta = 2*acos(1/sqrt(N-i))`, divide la excitación restante mediante RY controlada y transfiere la continuación con CNOT inverso. No se supone una puerta W disponible. `rotar_y` descompone RY en `sdg,h,phase,h,s`; la controlada usa dos RY y dos CNOT. El circuito completo ejecuta `1 + 13*(N-1)` puertas elementales, sin mediciones. La preparación lógica tiene O(N) puertas; su duración individual no está modelada.

La correspondencia con el estado objetivo se comprueba para N=2,3,4,5,6, mediante matrices de densidad para ignorar fase global. Las claves de los qubits se insertan en los fotones transportados; no se prepara un W central, se mide y se reemplaza su resultado por fotones independientes.

### 4.2 Observador y localidad

`crear_observacion` comprueba el estado al prepararse y después de la última llegada a los N destinos distintos, antes de que los participantes midan. El salto clásico de READY permite observar el recurso distribuido antes de consumirlo. El observador tiene acceso al estado interno y verifica matriz objetivo, fidelidad con W, pureza, norma de elementos fuera de la diagonal y negatividad de cada bipartición única.

La negatividad mínima ideal de W es `sqrt(N-1)/N > 0`. Para un estado **puro**, entrelazamiento en todos los cortes permite concluir entrelazamiento multipartito genuino; esa inferencia no basta para un estado mixto. Negatividad cero tampoco prueba separabilidad general: producto y W desfasado son separables por su construcción explícita.

`RegistroLocal` admite solo un fotón ya ubicado en su nodo y permite una medición. Ejecuta un circuito de un qubit sobre `[mi_clave]` con muestra local. El participante no invoca `quantum_manager.get`, no recorre claves ajenas ni lee amplitudes. La evolución y el colapso global son funciones internas del simulador. Las trazas enlazan cada medición con la clave y el token de un fotón realmente recibido en ese extremo.

La auditoría es verificación matemática con acceso interno; no es un test de Bell, un testigo experimental independiente del dispositivo ni una prueba obtenida solo de los resultados Z de elección.

### 4.3 Controles y ablaciones

| Identificador | Preparación/regla | Qué comprueba |
| --- | --- | --- |
| `classical_coin` | Cada nodo se postula con probabilidad 1/N y usa REPORT/CONFIRM. | Ruptura de simetría con azar independiente; puede haber cero o varios candidatos. |
| `product` | Producto de qubits con P(1)=1/N, preparado con puertas y distribuido como W. | Conserva marginales y elimina correlaciones y entrelazamiento. |
| `dephased_w` | Mezcla diagonal uniforme de los N estados de base con una excitación. | Conserva toda la distribución Z y elimina coherencias y entrelazamiento. |
| `ghz` | `(|00...0> + |11...1>)/sqrt(2)`, preparado con H y CNOT. | Conserva entrelazamiento, pero en Z da cero o N postulantes. |

`dephased_w` utiliza `density_matrix` y se inicializa directamente como control; los otros recursos compartidos utilizan `ket_vector`. No se le atribuye el costo de un dispositivo físico de desfasado. Su fidelidad con W es 1/N, su negatividad y sus coherencias son cero, pero sus estadísticas de elección en Z coinciden con W.

La dependencia funcional se refiere a las **correlaciones de una sola excitación**. Producto y monedas pierden la garantía de unicidad; GHZ demuestra que tener entrelazamiento no basta; W desfasado demuestra que la tarea observada no necesita distinguir coherencias cuánticas de correlaciones clásicas compartidas. El protocolo requiere todos los subsistemas y descarta una ronda cuya distribución queda incompleta.

### 4.4 Almacenamiento y generación idealizados

`RegistroLocal` no es `Memory` ni `AbsorptiveMemory`: es almacenamiento fotónico local ideal, con captura/heraldado no destructivos, eficiencia uno, capacidad ilimitada, sin decoherencia y sin duración de captura o medición. Un detector fotónico destructivo ordinario no conserva el qubit para esperar READY. Incorporar transducción y heraldado físicos requiere otro modelo de hardware.

El fallo de fuente es un ensayo agregado al terminar la preparación. No deriva de óptica lineal, BSM, fusión de pares o generación Barrett-Kok. La fuente retiene referencias a los fotones de rondas fallidas para mantener vivas sus claves; no se simula reciclaje físico de memorias. El consumo de recursos crece con las rondas.

## 5. Parámetros, costos y predicciones

### 5.1 Configuración

Todos los tiempos de la API y los CSV están en picosegundos: `1 µs = 1.000.000 ps`.

| Campo de `Configuracion` | Columna CSV | Predeterminado |
| --- | --- | --- |
| `cantidad_nodos` | `nodes` | 3; intervalo admitido 2…6. |
| `distancia_m` | `distance_m` | 1000 m por enlace. |
| `velocidad_fibra_m_ps` | `light_speed_m_ps` | 0,0002 m/ps. |
| `retardo_clasico_ps` | `classical_delay_ps` | 5.000.000 ps = 5 µs. |
| `preparacion_ps` | `preparation_ps` | 1.000.000 ps = 1 µs, tiempo agregado de fuente. |
| `probabilidad_generacion` | `generation_success_probability` | 1. |
| `atenuacion_db_m` | `attenuation_db_m` | 0 dB/m; 0,0002 dB/m equivale a 0,2 dB/km. |
| `frecuencia_hz` | `frequency_hz` | 80.000.000 Hz por enlace cuántico. |
| `maximo_rondas` | `max_rounds` | 5; intervalo admitido 1…100. |
| `intervalo_rondas_ps` | `round_interval_ps` | 100.000.000 ps = 100 µs. |
| `inicio_ps` | `start_ps` | 0. |
| `bits_ticket` | `rank_bits` | 32; intervalo admitido 1…52. |

El vuelo cuántico se obtiene como `round(distancia_m/velocidad_fibra_m_ps)`: 5 µs por defecto. La fidelidad de polarización, las operaciones y las mediciones se suponen ideales. La preparación agregada es una hipótesis configurable, no una medida de dispositivo ni del tiempo de Python.

La configuración rechaza tipos inválidos, booleanos como números, valores no finitos y parámetros fuera de rango. Exige distancia y velocidad positivas, preparación no negativa, atenuación no negativa, generación en [0,1], frecuencia en `(0,10^12]` e inicio no negativo. Los campos discretos deben ser enteros. La semilla de ejecución debe ser un entero no negativo.

Para evitar solapamientos, el intervalo debe superar `preparacion + vuelo + 4*retardo_clasico + ceil(10^12/frecuencia)`. Además, el turno exige superar `(N+1)*retardo_clasico` y el ticket fotónico exige superar `B*ceil(10^12/frecuencia) + vuelo + 2*retardo_clasico`. La validación común se aplica también a las modalidades clásicas. El retardo clásico no puede ser inferior a la propagación calculada con 0,0002 m/ps. El límite temporal de la ejecución es `inicio + maximo_rondas*intervalo + 1`.

Las rondas siguen un calendario público sincronizado; no hay recuperación iniciada por un detector de pérdidas. En el barrido de distancia se usa un intervalo de al menos 200 µs en **todas** las distancias y se modifican los retardos de ambos canales. El barrido de retardo clásico conserva el vuelo cuántico y varía el retardo clásico entre 5 y 10 µs, admitiendo demora de control adicional a la propagación.

### 5.2 Costos de una ronda ideal completa

Sea `d` el retardo clásico, `tq` el vuelo, `p` la preparación, `f` la frecuencia y B el ancho de ticket. Los conteos excluyen el almacenamiento local del informe/confirmación propia, que no envía un mensaje.

| Modelo | Mensajes clásicos | Fotones | Mediciones | Latencia ideal de referencia |
| --- | ---: | ---: | ---: | --- |
| Turno | `(N-1)+2*N*(N-1)` | 0 | 0 | `(N+1)*d`. |
| W | `3*N*(N-1)+N` | N | N | `p+tq+3*d`, más posible redondeo del slot. |
| Tickets clásicos | `2*N*(N-1)` | 0 | 0 | `2*d`. |
| Tickets fotónicos | `N*(N-1)` | `B*N*(N-1)` | `B*N*(N-1)` | Serialización por enlace + vuelo + confirmación; con los valores por defecto, 10,3875 µs. |

W usa N claves, un recurso compartido y `1+13*(N-1)` puertas. Los N DONE se cuentan en el costo aunque se entregan después de la aceptación. El recurso entero se marca consumido desde la primera medición; N mediciones no son N recursos. Los fotones de tickets no se cuentan como recursos W preparados o consumidos.

Los costos incluyen intentos fallidos en cada elección. El paralelismo de enlaces explica tiempos ideales constantes en ciertos modelos, pero no elimina el crecimiento de mensajes, fotones, puertas o del estado interno.

### 5.3 Predicciones analíticas separadas de observaciones

Con `s = 10^(-atenuacion*distancia/10)`, probabilidad agregada de generación g y presupuesto R:

| Modo | Éxito de una ronda q exportado |
| --- | --- |
| `classical_single` | 1 bajo canales clásicos fiables. |
| `classical_rank` | Cota `max(0,1-N*(N-1)/(2*2^B))`; se acota la ausencia de cualquier colisión, no solo del máximo. |
| `quantum_rank` | La cota de tickets multiplicada por `s^(B*N*(N-1))`. |
| `classical_coin` | `(1-1/N)^(N-1)`. |
| `w`, `dephased_w` | `g*s^N`. |
| `product` | `g*s^N*(1-1/N)^(N-1)`. |
| `ghz` | 0 con esta regla y medición Z. |

`theory_success_with_retry_budget = 1-(1-q)^R` aplica el modelo de intentos independientes. `theory_kind` etiqueta tickets como `lower_bound` y los demás como `prediction`. Estas expresiones no sustituyen los resultados ni extienden sus supuestos a un hardware real. Las frecuencias de ganadores con semillas fijas son un control estadístico; la uniformidad teórica proviene del estado o de la regla simétrica, no de igualdad exacta en una muestra finita.

## 6. Ejecución y salidas

### 6.1 Entorno y entradas actuales

La configuración actual declara Python 3.12–3.14 y SeQUeNCe 1.3.1, según [la preparación general](../../../README.md) y [dependencias](../../../dependencias/LEEME.md). Todos los comandos siguientes se ejecutan **desde la raíz del repositorio**, en PowerShell. En Linux el intérprete es `./.venv/bin/python`. `-B` evita generar bytecode.

```powershell
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 --help
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 diagnostico
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 simular --caso candidato_unico --tecnologia clasico --nodos 3 --semilla 42
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 simular --caso candidato_unico --tecnologia hibrido --nodos 3 --semilla 42
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 simular --caso multiples_candidatos --tecnologia clasico --nodos 3 --semilla 42
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 simular --caso multiples_candidatos --tecnologia hibrido --nodos 3 --semilla 42
& ./.venv/Scripts/python.exe -B verificar.py --version 3
& ./.venv/Scripts/python.exe -B verificar.py --version 3 --solo-unitarias
```

`simular` informa elección completa, líder, latencia cuando existe y costos; no guarda CSV. Admite `--nodos`, `--semilla`, `--rondas`, `--atenuacion` en dB/m y `--generacion`. `--caso` y `--tecnologia` deben aparecer juntos y sin `--modelo`. Los alias alternativos son:

| `--modelo` | Identificador interno |
| --- | --- |
| `unico_clasico` | `classical_single` |
| `w` | `w` |
| `tickets` | `classical_rank` |
| `tickets_cuanticos` | `quantum_rank` |
| `monedas`, `producto`, `w_desfasado`, `ghz` | `classical_coin`, `product`, `dephased_w`, `ghz` |

Sin selección explícita se simula W. **`--version 3` es necesario**: el lanzador raíz utiliza v4 por defecto. La consola v3 conserva una etiqueta histórica «vigente» en su ayuda; no cambia ese comportamiento del lanzador. Consultar ayuda y validar parámetros no inicializa las bibliotecas cuánticas; ejecutar exige que la versión instalada sea exactamente 1.3.1.

La API permite parámetros que no expone `simular`. Por ejemplo, desde un script lanzado en la raíz:

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path("versiones/v3_coordinacion_distribuida").resolve()))
from coordinacion.comun.configuracion import Configuracion
from coordinacion.comun.simulacion import ejecutar

configuracion = Configuracion(cantidad_nodos=4, atenuacion_db_m=0.0002, maximo_rondas=5)
metricas, eventos, verificaciones = ejecutar("w", seed=42, configuracion=configuracion)
```

### 6.2 Comparaciones y grupos

El siguiente comando define una comparación ideal y requiere una salida nueva:

```powershell
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 experimentos --grupo ideal --nodos 2 3 4 6 --repeticiones 25 --semilla 42 --rondas 5 --salida versiones/v3_coordinacion_distribuida/resultados/nuevos/mi_lote_ideal_nuevo
```

Los valores por defecto de `experimentos` son grupo `ideal`, N=2,3,4, 100 repeticiones, semilla inicial 42 y cinco rondas. La repetición k usa `semilla+k`. El plan completo se valida antes de abrir salidas y se comprueba la carga de dependencias antes de crear los archivos del lote.

| Grupo | Modos y condiciones |
| --- | --- |
| `ideal` | Las cuatro variantes principales, parámetros base. |
| `candidato_unico` | `classical_single`, `w`. |
| `multiples_candidatos` | `classical_rank`, `quantum_rank`. |
| `controles` | `classical_rank`, `classical_coin`, `w`, `product`, `dephased_w`, `ghz`; una ronda. |
| `perdidas` | `classical_rank`, `w`; atenuación 0,0002 dB/m, una ronda y luego el presupuesto configurado. |
| `generacion` | `classical_rank`, `w`; generación 0,5 y presupuesto configurado. |
| `distancia` | `classical_rank`, `w`; 100, 1000 y 5000 m, atenuación 0,0002 dB/m e intervalo de al menos 200 µs. |
| `retardo` | `classical_rank`, `w`; retardo clásico de 5 y 10 µs. |
| `escalabilidad` | `classical_rank`, `w`; tamaños indicados por `--nodos`. |
| `todos` | Concatena los grupos anteriores, 13 escenarios. No convierte todos los barridos en comparaciones de cuatro modelos. |

La salida debe ser una **subcarpeta** de `versiones/v3_coordinacion_distribuida/resultados/`. `historicos/` está protegido incluso con reemplazo explícito; una salida existente no vacía exige `--reemplazar`. Las instrucciones utilizan carpetas nuevas para preservar los lotes publicados. Los archivos históricos mantienen nombres en inglés; las salidas posteriores usan nombres en español.

### 6.3 Correspondencia de rutas históricas

Los documentos anteriores contenían comandos de `entanglement_coordination` y rutas `entorno-sequence/Scripts/python.exe` o `dependencias/entornos/sequence/Scripts/python.exe`. También nombraban configuraciones de PyCharm. Esas referencias describían el proyecto de origen; las instrucciones actuales utilizan `.venv` y los lanzadores de la raíz, sin depender de aquellos entornos ni herramientas locales.

| Referencia anterior | Ubicación o entrada conservada |
| --- | --- |
| `entanglement_coordination.config.Config` | `coordinacion.comun.configuracion.Configuracion`. |
| `simulation.run` / `resources.py` / `protocols.py` / `source.py` | `coordinacion/comun/simulacion.py`, `recursos.py` y `protocolos.py`, que también contiene la fuente. |
| `test_coordination.py` | Pruebas reorganizadas en los cuatro módulos de `pruebas/`. |
| `--suite ideal/ablations/loss/generation/distance/latency/scaling/all` | `experimentos --grupo ideal/controles/perdidas/generacion/distancia/retardo/escalabilidad/todos`; el grupo ideal actual añade dos variantes. |
| `results/`, `scaling_results/` | `resultados/historicos/experimentos_principales/` y `resultados/historicos/escalabilidad/scaling/`. |

La advertencia histórica de que una suite reemplazaba sus escenarios describe el escritor anterior. El escritor actual impide reemplazar salidas no vacías salvo solicitud explícita y protege siempre los históricos.

## 7. Interpretación de archivos y métricas

| Salida posterior / histórico | Contenido |
| --- | --- |
| `<modo>.csv` | Una fila por elección, con modo, semilla, configuración completa, versión, resultado, tiempos y costos. |
| `<modo>_eventos.csv` / `<modo>_events.csv` | Envíos/recepciones, preparación, temporizadores, muestras, mediciones, reconstrucción y aceptación, con ronda, nodo, par, clave y token cuando corresponde. |
| `verificaciones_estado.csv` / `state_checks.csv` | Diagnósticos en etapas `prepared` y `distributed` de los recursos compartidos. Las modalidades sin recurso compartido no generan esos diagnósticos. |
| `resumen.csv` / `summary.csv` | Tasas, Wilson del 95%, medias, distribución de ganadores y predicciones etiquetadas por modo y N. |
| `manifiesto.json` / `manifest.json` | Escenario, tamaños, repeticiones, semilla inicial, versión de SeQUeNCe, grupo y presupuesto. |

| Campo | Lectura correcta |
| --- | --- |
| `completed` | N aceptaciones del mismo líder. Es el criterio principal de elección completa. |
| `agreement` | No hay líderes aceptados contradictorios; puede ser verdadero sin ninguna aceptación. No equivale a completar. |
| `elected_leader`, `recognized_nodes` | Puede existir un nombre con aceptaciones parciales; revisar `completed` y cuántos nodos reconocieron. |
| `successful_round`, `executed_rounds`, `retries` | Ronda final, rondas efectivamente ejecutadas y adicionales a la primera. Los temporizadores que solo descubren finalización no cuentan como intento. |
| `latency_ps` | Desde `start_ps` hasta la última aceptación, solo si la elección está completa. Incluye preparación, vuelo, esperas y reintentos. Un vacío no es cero. |
| `simulation_end_ps` | Último tiempo de la simulación; puede incluir DONE y un temporizador posterior a la aceptación. |
| `event_queue_drained` | Confirma si se vació la cola antes del límite temporal. |
| `classical_sent/received`, `photons_sent/received`, `measurements` | Contadores de eventos ejecutados; los costos abarcan intentos fallidos. |
| `photons_lost_inferred` | Enviados menos recibidos solo cuando la cola se drenó. Inferencia del observador, no callback disponible al protocolo. |
| `generation_attempts/failures` | Intentos y fallos del modelo agregado de fuente, no registros de BSM o Barrett-Kok. |
| `preparation_gates_executed` | Puertas realmente ejecutadas en la preparación; no una duración física derivada. |
| `resources_prepared`, `resources_fully_distributed` | Recursos compartidos preparados, también separables, y recursos con N llegadas verificadas. |
| `resources_consumed/unconsumed` | Una unidad desde la primera medición de cada recurso; preparados sin medir quedan no consumidos. |
| `entangled_resources_*` | Solo los recursos que el diagnóstico de estado puro identifica como entrelazados. |
| `mean_latency_successes_ps` | Media condicionada a éxito; no añade latencias cero por fracasos. |
| `success_rate`, `success_wilson95_low/high` | Éxitos/repeticiones e incertidumbre muestral, no garantía universal. |
| `winner_counts_json` | Recuentos de ganadores de elecciones completas; control de distribución observada. |
| `theory_*` | Predicciones o cotas analíticas, diferenciadas de la simulación. |

El promedio de costos se calcula sobre todas las filas del grupo, mientras la latencia media solo considera elecciones completas. Comparar únicamente mensajes clásicos oculta el costo cuántico; comparar únicamente latencias exitosas puede ocultar fracasos y consumo desperdiciado.

## 8. Resultados conservados

### 8.1 Comparación posterior de cuatro variantes

El [manifiesto](../resultados/nuevos/cuatro_modelos_20261119/ideal/manifiesto.json) identifica N=2,3,4,6, 25 repeticiones, semillas 42…66, cinco rondas y SeQUeNCe 1.3.1. El [resumen](../resultados/nuevos/cuatro_modelos_20261119/ideal/resumen.csv) tiene 16 combinaciones modo/tamaño; los cuatro CSV individuales contienen 100 elecciones cada uno. Las **400/400 están completas en ronda cero**, sin reintentos, con parámetros ideales.

| N | Turno: µs / mensajes | W: µs / mensajes / fotones | Tickets: µs / mensajes | Tickets fotónicos: µs / mensajes / fotones |
| ---: | --- | --- | --- | --- |
| 2 | 15 / 5 | 21 / 8 / 2 | 10 / 4 | 10,3875 / 2 / 64 |
| 3 | 20 / 14 | 21 / 21 / 3 | 10 / 12 | 10,3875 / 6 / 192 |
| 4 | 25 / 27 | 21 / 40 / 4 | 10 / 24 | 10,3875 / 12 / 384 |
| 6 | 35 / 65 | 21 / 96 / 6 | 10 / 60 | 10,3875 / 30 / 960 |

El turno crece por su tránsito en cadena; W distribuye en paralelo y conserva 21 µs en este modelo. Con N=3, W es algo más lento y envía más mensajes que el turno. Superarlo en latencia para ciertos tamaños de esta comparación no demuestra ventaja frente a todos los protocolos clásicos: la base de tickets tiene otra lógica y registra 10 µs.

Las dos variantes de tickets conservan los ganadores por repetición en el lote ideal porque sus tickets iniciales coinciden. El transporte fotónico reduce a la mitad los mensajes clásicos y añade `B*N*(N-1)` fotones; N=6 requiere 960 por elección. La ligera mayor latencia y el consumo deben leerse conjuntamente. No hay evidencia de ahorro total ni superioridad cuántica.

### 8.2 Experimentos históricos y escalabilidad

Los [experimentos principales](../resultados/historicos/experimentos_principales/) conservan **7.800 elecciones**: 100 repeticiones por combinación, N=2,3,4. El [barrido ampliado](../resultados/historicos/escalabilidad/scaling/summary.csv) agrega **300**: 30 repeticiones por modelo, N=2…6. Son históricos de tickets clásicos, W y controles, no datos de las cuatro variantes. Las ejecuciones internas de pruebas y prototipos no están incluidas en esos totales.

En [ideal](../resultados/historicos/experimentos_principales/ideal/summary.csv), tickets y W completan 100/100 por tamaño. Para N=3: tickets 10 µs, 12 mensajes y cero fotones; W 21 µs, 21 mensajes, tres fotones y un recurso entrelazado consumido. W usa seis READY, seis REPORT, seis CONFIRM y tres DONE. Tickets usa seis REPORT y seis CONFIRM. En la escalabilidad ampliada ambos completan 30/30 hasta N=6; el tiempo constante de W depende del paralelismo y de la ausencia de congestión, no de escalabilidad física ilimitada.

| Histórico | Resultado W observado | Interpretación y comparación |
| --- | --- | --- |
| [Una ronda con atenuación](../resultados/historicos/experimentos_principales/attenuation_one_round/summary.csv) | 85/100, 80/100 y 75/100 para N=2,3,4; 0,0002 dB/m y 1 km. | Una pérdida impide completar la ronda. Tickets clásicos completa 100/100 por N. |
| [Atenuación con reintentos](../resultados/historicos/experimentos_principales/attenuation_retry/summary.csv) | 100/100 por N con hasta cinco intentos; medias de 36,45,54 µs. | Recuperación en esta muestra con mayor tiempo y consumo. Para N=3, 3,72 fotones enviados por elección en promedio. |
| [Generación 0,5](../resultados/historicos/experimentos_principales/generation_retry/summary.csv) | 97/100 por N con hasta cinco intentos; sin pérdidas de canal. | El presupuesto finito no garantiza terminar. Para N=3 la latencia media exitosa es aproximadamente 106,567 µs. Tickets completa 100/100. |
| [Distancia 100 m](../resultados/historicos/experimentos_principales/distance_100m/summary.csv), [1 km](../resultados/historicos/experimentos_principales/distance_1000m/summary.csv), [5 km](../resultados/historicos/experimentos_principales/distance_5000m/summary.csv) | Con N=3: 100/100 en las tres distancias y medias de 9,69,307 µs; con N=4 a 5 km: 93/100. | Se cambia pérdida y propagación y se usa intervalo de 200 µs. Tickets completa 100/100; no aislar un efecto solo de vuelo cuántico. |
| [Retardo clásico 5 µs](../resultados/historicos/experimentos_principales/classical_delay_5000000ps/summary.csv), [10 µs](../resultados/historicos/experimentos_principales/classical_delay_10000000ps/summary.csv) | N=3: 21 y 36 µs; 100/100 en ambos. | Tickets pasa de 10 a 20 µs. La coordinación W también depende de mensajes clásicos. |

Las medias que incluyen reintentos dependen de la espera entre rondas: por eso el barrido de distancia de 1 km no tiene la misma latencia que el de atenuación con intervalo de 100 µs. Estos valores no corresponden al turno ni al transporte fotónico de tickets.

### 8.3 Ablaciones de una ronda

El [resumen de controles](../resultados/historicos/experimentos_principales/ablations_single_round/summary.csv) registra:

| Recurso o mecanismo | N=2 | N=3 | N=4 |
| --- | ---: | ---: | ---: |
| Tickets clásicos | 100/100 | 100/100 | 100/100 |
| Monedas independientes | 58/100 | 41/100 | 32/100 |
| W | 100/100 | 100/100 | 100/100 |
| Producto independiente | 58/100 | 50/100 | 45/100 |
| W desfasado separable | 100/100 | 100/100 | 100/100 |
| GHZ medido en Z | 0/100 | 0/100 | 0/100 |

W evita las colisiones de postulación independiente cuando el recurso completo está disponible. El producto y las monedas comparten probabilidad ideal de éxito por ronda, pero no necesariamente trayectorias de azar ni frecuencias muestrales. GHZ entrelazado no produce unicidad con esta regla. W desfasado conserva la elección y limita la conclusión sobre el entrelazamiento.

### 8.4 Comprobación de refactorización

El lote [verificacion_refactorizacion](../resultados/nuevos/verificacion_refactorizacion/ideal/manifiesto.json) conserva dos repeticiones con N=3 y modos `classical_rank` y `w`, cuatro elecciones en total. Su grupo se llama `ideal`, pero su contenido es anterior a la comparación de cuatro modelos. No debe incorporarse como un lote estadístico de las cuatro variantes.

## 9. Verificación y alcance de las pruebas

### 9.1 Qué cubren las pruebas existentes

| Módulo | Métodos `test_*` | Cobertura identificable en el código |
| --- | ---: | --- |
| [test_unitarias.py](../pruebas/test_unitarias.py) | 26 | Disponibilidad de cuatro entradas y reglas propias, W sin sorteo clásico, empates, confirmaciones, parámetros, planes, archivos protegidos, CSV, Wilson, consola y métricas de aceptación parcial. |
| [test_recursos.py](../pruebas/test_recursos.py) | 4 | Normalización y excitación única de W para N=2…6, negatividad en cortes, W desfasado, producto y GHZ. |
| [test_integracion.py](../pruebas/test_integracion.py) | 12 | Circuitos y estados de SeQUeNCe; localidad, fuente sin medición, distribución real, eventos/tiempos, W/tickets, ablaciones, pérdidas, generación, reintentos y colisiones. |
| [test_cuatro_modelos.py](../pruebas/test_cuatro_modelos.py) | 9 | Cuatro entradas en N=2,3,4,6 y semillas 1,42,91; turno, reconstrucción física de tickets, pérdidas, empates, reproducibilidad y validación específica de intervalos. |

Se identifican **51 métodos de prueba actuales**. La tabla contabiliza métodos, no subpruebas ni ensayos estadísticos independientes. Este inventario describe la cobertura del código existente; no constituye una nueva ejecución de las pruebas.

`verificar.py --version 3` descubre los cuatro archivos. `--solo-unitarias` selecciona `test_unitarias` y `test_recursos` (30 métodos); no ejecuta la integración real de los cuatro modelos. El nombre de esa opción no implica ausencia de toda dependencia numérica.

Entre las verificaciones específicas de los cuatro modelos están: una candidatura en el turno con 90 semillas; TOKEN `n0→n1→n2`; 14 mensajes y 20 µs para N=3; tickets iniciales/reconstruidos iguales en ideal; número de fotones y mediciones correcto; ausencia de recursos compartidos en `quantum_rank`; modificación de estados y nombres de fotones para verificar decodificación física; pérdida total sin líder; pérdidas parciales y empates con recuperación; reproducibilidad y rechazo de rondas superpuestas. Estas pruebas de casos no constituyen un barrido de tasas de éxito bajo pérdidas para las cuatro variantes.

### 9.2 Alcance de las evidencias

Una tasa 25/25 o 100/100 es una observación finita. Los históricos muestran fallos de generación y de distribución; no garantizan probabilidad uno bajo pérdidas. Un líder nombrado o `agreement=True` no demuestra finalización global. Tampoco se ha certificado el recurso desde observaciones experimentales externas al simulador ni comparado contra el mejor protocolo clásico posible.
