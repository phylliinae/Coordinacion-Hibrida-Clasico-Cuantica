# Documentación técnica de v4

## Alcance y organización

V4 implementa escrituras con líder único, múltiples líderes y sin líder global. Cada mecanismo comparte reglas de almacenamiento y confirmación entre su variante clásica y su variante híbrida. La distribución física se abstrae mediante entidades y eventos de SeQUeNCe; todas las réplicas, el solicitante y la fuente pertenecen al mismo entorno de simulación.

| Módulo en `entrelazamiento/` | Responsabilidad |
| --- | --- |
| [configuracion.py](../entrelazamiento/configuracion.py) | Parámetros, restricciones y conversión del tiempo de propagación. |
| [almacenamiento.py](../entrelazamiento/almacenamiento.py) | Escrituras, codificación, carga, historial y resolución de conflictos. |
| [red.py](../entrelazamiento/red.py) | Nodos, mensajes, colas clásicas y registro de eventos. |
| [seleccion.py](../entrelazamiento/seleccion.py) | Fuente W, selección sin reemplazo, mediciones y reintentos. |
| [escrituras.py](../entrelazamiento/escrituras.py) | Selección de roles, solicitudes, propagación, acuses y resultados del cliente. |
| [simulacion.py](../entrelazamiento/simulacion.py) | Construcción de la red y ejecución de la línea temporal. |
| [resultados.py](../entrelazamiento/resultados.py) | Cálculo posterior de métricas y comprobación de escrituras confirmadas. |
| [consola.py](../entrelazamiento/consola.py) | Interfaz, escenarios y exportación de resultados. |

Se importan `preparar_recurso`, `RegistroLocal` y `diagnosticar` de [recursos.py de v3](../../v3_coordinacion_distribuida/coordinacion/comun/recursos.py), y `programar` de [protocolos.py de v3](../../v3_coordinacion_distribuida/coordinacion/comun/protocolos.py). La conservación de ambas versiones es necesaria para estos imports.

## Selección de participantes

`Selector` gestiona una sesión que requiere uno o varios participantes. Cada selección excluye a quienes ya fueron elegidos y utiliza un presupuesto propio de intentos. Las sesiones, selecciones sucesivas e intentos disponen de identificadores separados. Las confirmaciones tardías no completan un intento posterior. El agotamiento devuelve fallo, sin selección clásica de respaldo.

### Variante clásica

El gestor envía `INICIO` a los candidatos, realiza un sorteo uniforme, comunica `PROPUESTA` y reúne `CONFIRM` coincidentes. Su participación y confirmación propias se procesan localmente. Ser gestor no determina el resultado. La finalización exige las confirmaciones de todos los participantes de esa selección.

### Variante híbrida

`FuenteW` recibe `GENERAR`, espera disponibilidad, reserva el costo de preparación y decide si la generación tiene éxito. Si tiene éxito, prepara un estado W mediante el administrador cuántico y distribuye sus claves en objetos `Photon` a través de los canales cuánticos.

Para N participantes se representa:

\[
|W_N\rangle=\frac{1}{\sqrt{N}}\sum_{j=1}^{N}|0\cdots 1_j\cdots0\rangle.
\]

Cada participante necesita su subsistema y los mensajes `READY` de todos para medir. Tras el retardo local configurado, mide y distribuye `REPORT`. Con todos los informes identifica el único resultado uno y envía `CONFIRM` al gestor. La fuente prepara y distribuye; no determina el ganador.

Cada nueva selección o reintento prepara un recurso nuevo. Con la configuración de referencia, multilíder utiliza W₅ seguido de W₄; un quórum de tres requiere W₅, W₄ y W₃. El recurso medido no se reutiliza.

Ambas variantes definen una selección uniforme en condiciones ideales. Una misma semilla no fuerza los mismos ganadores, pues el consumo de aleatoriedad y el calendario de eventos son diferentes. Se asumen gestores y fuente fiables, sin participantes maliciosos.

## Roles, escrituras y almacenamiento

En líder único y multilíder, n0 gestiona la selección inicial. Los roles se notifican con `ESTABLECER` y se reúnen los `ROL_ACK` del solicitante y las réplicas, incluido el acuse local. `LISTO` habilita la carga. Si la selección no completa el conjunto, `SIN_ROLES` informa el fallo y las escrituras no se inician.

Los líderes permanecen activos durante el lote. El solicitante determina el receptor por la posición `identificador mod cantidad_de_lideres`. Cada líder receptor propaga `GUARDAR` a todas las réplicas y espera N acuses `ACK_ESCRITURA`, incluido el propio, antes de enviar `CONFIRMAR`.

Sin líder global, una réplica recibe la solicitud y selecciona Q integrantes para esa operación. Si no completa el conjunto, informa `FALLO` sin propagar a un quórum parcial. Si completa, reúne los Q acuses. El receptor solo almacena y registra un acuse local si pertenece al conjunto elegido; no se incorpora obligatoriamente.

Las seis variantes utilizan almacenamiento idempotente por identificador y conservan historial. El valor visible de una clave se resuelve por el máximo `(versión lógica, identificador)`, con independencia del orden de llegada. Un acuse acredita presencia en el historial, aunque otra escritura concurrente sea visible. Reutilizar un identificador con contenido distinto se rechaza.

Los quórums de tres sobre cinco réplicas se intersectan, pero no implementan consenso. Solo las réplicas que reciben el mismo conjunto de escrituras resuelven el mismo valor visible. No se implementan lecturas ni reparación para asegurar convergencia global.

## Red y costos temporales

Se emplean `Timeline`, `ClassicalChannel`, `QuantumChannel`, `Photon` y el administrador cuántico de SeQUeNCe 1.3.1, con representación por vector de estado. La red clásica es una malla dirigida; la variante híbrida añade una estrella cuántica desde la fuente hacia las réplicas.

Los mensajes se serializan por enlace dirigido antes de su propagación. Las operaciones locales no generan transmisiones de red. Para un mensaje de B bits, la serialización utiliza `ceil(B × 10¹² / tasa_bps)` picosegundos; el tiempo de propagación se obtiene de distancia/velocidad. Los controles ocupan 128 bits abstractos; los mensajes de datos y listas añaden los campos declarados. No se modelan paquetes TCP/IP.

La fuente compartida serializa las preparaciones. Los canales reservan ventanas de emisión. Las mediciones de sesiones diferentes pueden solaparse; no se impone una cola de detector ni una capacidad finita de memoria.

| Parámetro predeterminado | Valor |
| --- | ---: |
| Réplicas / quórum / líderes | 5 / 3 / 2 |
| Distancia de enlace | 1000 m |
| Velocidad de propagación | 0,0002 m/ps |
| Propagación por enlace | 5 µs |
| Tasa clásica | 80 Mbit/s |
| Frecuencia de emisión cuántica | 80 MHz |
| Preparación agregada | 1 µs |
| Medición local | 0,1 µs |
| Sorteo clásico | 0,1 µs |
| Plazo por intento | 1000 µs |
| Intentos máximos por selección de un participante | 3 |
| Atenuación / probabilidad de generación ideal | 0 dB/m / 1 |
| Tamaño de valor | 32 bits, además de 96 bits de identidad, clave y versión |

`Configuracion.validar()` admite de tres a seis réplicas y valida quórum, líderes y costos positivos. Los retardos locales son parámetros agregados del modelo, sin calibración con equipos físicos ni duración por puerta. El cálculo numérico del circuito no determina por sí mismo el tiempo virtual.

## Métricas y archivos de salida

### Latencia y fases

La latencia de una escritura exitosa es `fin_ps − inicio_ps`. En los mecanismos con liderazgo comienza después de habilitar la carga; la selección y el establecimiento de roles se informan como arranque separado. Sin líder global incluye la selección del quórum de esa escritura.

Las operaciones fallidas tienen `latencia_ps = null`. Se conserva su duración observada cuando llegaron a iniciarse; un fallo de roles identifica escrituras no iniciadas. `ejecucion_ps` resta la selección de la operación cuando corresponde.

El tiempo hasta el último resultado del lote puede obtenerse como `max(fin_ps)` desde el origen de la simulación. Solo corresponde a confirmación completa si todas las escrituras tuvieron éxito. No equivale al tiempo que tarda Python, a la suma de latencias ni al instante de drenaje de la cola de eventos. El arranque dividido por escrituras exitosas es una asignación contable, no una duración observada del lote.

### Mensajes y recursos

`mensajes_clasicos` cuenta cada envío clásico por enlace. Una difusión a cuatro destinatarios cuenta cuatro mensajes. Las preparaciones, puertas, mediciones y los subsistemas emitidos, recibidos y perdidos se contabilizan aparte. `intercambios_totales` suma mensajes y subsistemas como volumen de transmisiones, sin equivalencia física entre ambos.

### Rondas, intentos y costos acumulados

El cálculo de rondas toma el máximo nivel causal de `mensaje` y `foton_emitido` para cada pareja `(fase, sesión)` y suma los valores. Los envíos paralelos de un mismo nivel se contabilizan juntos. Se incluyen los intentos fallidos y la distribución cuántica; preparar, medir o esperar un plazo no agrega por sí mismo otra ronda.

En condiciones ideales, cada selección individual requiere dos rondas clásicas o cinco híbridas. Establecer roles requiere tres y escribir, cuatro. Sin líder global utiliza diez o diecinueve por operación para un quórum de tres. La suma de operaciones concurrentes representa trabajo acumulado y no profundidad temporal del lote.

`intentos_agotados` cuenta vencimientos, incluido el último sin recuperación posterior. Los reintentos efectivos se identifican en los eventos `intento` cuyo identificador termina en `/i1` o superior. Las sumas de preparación, medición y espera de fuente son costos acumulados; pueden solaparse temporalmente.

### Salidas

`guardar()` crea exclusivamente directorios nuevos y exporta `resultados.json`, `resumen.csv`, `operaciones.csv`, `eventos.jsonl.gz`, `INFORME.md` y `manifest.json`. El JSON conserva las fases y operaciones; las trazas registran eventos y el manifiesto contiene hashes SHA-256 de fuentes y resultados. Las métricas globales se calculan después de simular y no deciden el protocolo.

## Supuestos y fallos

Los canales clásicos no pierden mensajes. La preparación probabilística agregada y la atenuación del canal cuántico pueden impedir completar la selección. La generación fallida se registra y el gestor agota el intento por vencimiento del plazo. Si falta un subsistema, no se completan los `READY` y no se mide el recurso incompleto.

No se modelan decoherencia, errores de medición, pérdidas de memoria, detector físico, purificación, repetidores ni recuperación parcial de W. Un plazo corto respecto de las colas puede causar vencimientos aunque el recurso llegue después. Los eventos tardíos se contabilizan sin convertirse en confirmaciones válidas del intento siguiente. Los registros cuánticos se conservan hasta finalizar el ensayo, por lo que el tamaño de la carga afecta el uso de memoria del simulador.

No se modelan caídas de nodos, persistencia en disco, particiones de la red clásica ni fallos bizantinos. La confirmación de almacenamiento no acredita consenso, consistencia fuerte ni autoridad permanente de los participantes elegidos.

## Validación y resultados conservados

La referencia es [resultados/validacion_w_final_20261123](../resultados/validacion_w_final_20261123/). Incluye 300 ensayos, 1500 operaciones y semillas 1000–1009 para cada combinación de mecanismo, variante y escenario. Los escenarios son `ideal_1`, `ideal_10`, `conflictos_10`, `perdidas_3` y `fallo_fuente`. El directorio [validacion_w_20261123](../resultados/validacion_w_20261123/) se conserva como registro previo y no sustituye la referencia final.

En una escritura aislada, el arranque clásico/híbrido es 35,0/52,7 µs con líder único y 50,2/85,6 µs con multilíder. La latencia de escritura posterior es 31,6 µs en ambas variantes. Sin líder global, la selección forma parte de los 75,2/128,3 µs observados. Repartir el arranque multilíder entre diez escrituras produce 5,02/8,56 µs por escritura, exclusivamente como amortización contable.

Con atenuación de 0,001 dB/m y tres intentos, las confirmaciones híbridas son 24/30, 21/30 y 14/30 para líder único, multilíder y sin líder global. Las clásicas confirman 30/30 por mecanismo. La probabilidad de generación cero impide completar las selecciones híbridas. Estos conteos corresponden a los registros conservados y no a nuevas ejecuciones de esta revisión documental.

Los dos escenarios complementarios y las herramientas para repetir, analizar y verificar las ejecuciones se describen en [reproducibilidad](../../../reproducibilidad/README.md). Cada campaña se identifica mediante su manifiesto y configuración.

### Comprobaciones funcionales y cuánticas

Las pruebas de [pruebas/](../pruebas/) comprueban selección, roles, escrituras, idempotencia, conflictos, quórums, dos líderes activos, fallos, reproducibilidad y contabilidad de fases. El registro [documentacion/validacion.json](../documentacion/validacion.json) informa 24 pruebas de v4 y 51 de v3, así como la conservación de las huellas de 22 archivos Python de v3. Es una evidencia histórica; la reorganización documental no ejecuta esas campañas ni modifica ese registro.

Cada preparación verifica fidelidad respecto de W, pureza y negatividad en todas las biparticiones. Se comprueba que las mediciones ideales producen una única excitación. El control desfasado permite distinguir el W coherente de una mezcla separable con las mismas probabilidades en la base computacional. Por ello, preparar W entrelazado y obtener una selección válida no demuestra ventaja cuántica ni que el entrelazamiento sea necesario para reproducir esa distribución de resultados.

## Trazabilidad documental

Este documento consolida el antiguo LEEME de v4. Los protocolos, parámetros y resultados descritos corresponden al contenido de `entrelazamiento/`, `pruebas/` y la validación final conservada. El registro `documentacion/validacion.json` mantiene una ruta de respaldo del entorno original y antecedentes de una implementación previa que no está incluida en este árbol; no es una ruta de ejecución ni un componente requerido.

La [documentación técnica de v3](../../v3_coordinacion_distribuida/docs/documentacion_tecnica.md) describe los protocolos y recursos reutilizados por v4.
