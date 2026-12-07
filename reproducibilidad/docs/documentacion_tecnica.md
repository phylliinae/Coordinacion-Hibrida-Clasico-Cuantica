# Documentación técnica de reproducibilidad

El [README](../README.md) describe la instalación y los comandos habituales. Este módulo utiliza los mecanismos y utilidades existentes de v4; sus resultados dependen de las configuraciones simuladas y no constituyen una calibración experimental.

## Planes de simulación

Cada escenario combina `lider_unico`, `multilider` y `leaderless` con `clasico` e `hibrido`. Cada grupo de escenario, mecanismo y tecnología tiene diez ensayos, con semillas 1000–1009.

| Campaña | Escenario | Operaciones por ensayo | Configuración particular |
| --- | --- | ---: | --- |
| `original` | `ideal_1` | 1 | Base. |
| `original` | `ideal_10` | 10 | Base. |
| `original` | `conflictos_10` | 10 | Escrituras sobre una misma clave. |
| `original` | `perdidas_3` | 3 | Atenuación de 0,001 dB/m; hasta tres intentos. |
| `original` | `fallo_fuente` | 1 | Probabilidad de generación cero. |
| `complementos` | `ideal_3` | 3 | Base. |
| `complementos` | `perdidas_3_un_intento` | 3 | Atenuación de 0,001 dB/m y un intento. |

La campaña base se lee desde [los resultados de v4](../../versiones/v4_replicacion/resultados/validacion_w_final_20261123/): 300 ensayos y 1.500 operaciones. Los [complementos](../datos/) contienen 120 ensayos y 360 operaciones. El análisis conjunto comprende 420 ensayos, 1.860 operaciones y 42 grupos; sin complementos son 30 grupos.

La [configuración base de v4](../../versiones/v4_replicacion/entrelazamiento/configuracion.py) utiliza cinco nodos, quórum de tres y dos líderes en multilíder; distancia de 1.000 m y velocidad de 0,0002 m/ps; tasa clásica de 80 Mbit/s y frecuencia de fotones de 80 MHz; atenuación cero y generación con probabilidad uno. La preparación tarda 1.000.000 ps; medición y sorteo, 100.000 ps cada uno. La espera por intento es de 1.000.000.000 ps, con máximo de tres intentos y valores de 32 bits. Las solicitudes de cada carga tienen intervalo cero.

### Factorial de sensibilidad temporal

El factorial cruza los siguientes valores de preparación y medición. Los tiempos se configuran en picosegundos; `1 µs = 1.000.000 ps`.

| Parámetro | Valores en µs | Valores en ps |
| --- | --- | --- |
| Preparación | 0,1; 1; 10 | 100.000; 1.000.000; 10.000.000 |
| Medición | 0,01; 0,1; 1 | 10.000; 100.000; 1.000.000 |

Las nueve celdas se identifican como `p<preparacion_ps>_m<medicion_ps>`. Se ejecuta primero `p1000000_m100000`, que conserva la configuración temporal de referencia. Después se recorre el producto preparación × medición en orden ascendente, omitiendo la referencia ya ejecutada.

Cada celda contiene `ideal_1`, `ideal_3`, `ideal_10` y `perdidas_3`, con 1, 3, 10 y 3 escrituras por ensayo, respectivamente. Solo `perdidas_3` utiliza atenuación de 0,001 dB/m. Se cruzan los tres mecanismos, las dos variantes y las diez semillas 1000–1009: 240 ensayos y 1.020 operaciones por celda; 2.160 ensayos, 9.180 operaciones y 216 condiciones en total. El orden interno es escenario, mecanismo, variante y semilla. No se repiten `conflictos_10`, `fallo_fuente` ni el escenario de un intento de los complementos.

El sorteo clásico permanece en 100.000 ps y los demás parámetros conservan sus valores base. Los niveles describen sensibilidad dentro del modelo; no representan una calibración a hardware. Este análisis se mantiene separado del conjunto base y complementario de 420 ensayos. Las coincidencias de la celda de referencia con esos datos se utilizan para verificar el factorial.

## Parámetros y rutas

| Script | Opciones principales | Salida predeterminada en `resultados_reproducidos/` |
| --- | --- | --- |
| `reproducir_simulaciones.py` | `--repositorio`; `--campana original|complementos`; `--semilla`; `--repeticiones`. | `CAMPANA_TIMESTAMP/` |
| `analizar_resultados.py` | `--repositorio`; `--fuente`; `--fuente-complementaria`; `--sin-complementos`. Las fuentes son carpetas de campaña. | `analisis_TIMESTAMP/` |
| `verificar_tablas.py` | `--analisis` obligatorio; `--fuente`; `--fuente-complementaria`; `--sin-complementos`. Las fuentes admiten JSON o carpeta. | `verificacion_tablas_TIMESTAMP.json` |
| `verificar_ancla.py` | `--repositorio`; `--fuente` como archivo JSON de referencia. | `anclas_TIMESTAMP.json` |
| `ejecutar_sensibilidad.py` | `--repositorio`; `--piloto` para seis casos de referencia. | `sensibilidad_TIMESTAMP/` |
| `analizar_sensibilidad.py` | `--repositorio`; `--fuente` obligatorio como carpeta del factorial completo. | `analisis_sensibilidad_TIMESTAMP/` |
| `graficar_sensibilidad.py` | `--repositorio`; `--fuente` obligatorio como `resumen.json` de sensibilidad. | `graficos_sensibilidad_TIMESTAMP/` |
| `verificar_sensibilidad.py` | `--repositorio`; `--fuente` y `--analisis` obligatorios como carpetas; `--referencia-complementaria` opcional. | `verificacion_sensibilidad_TIMESTAMP.json` |

Todas aceptan `--salida`. La raíz y las fuentes predeterminadas se calculan desde el script; las rutas explícitas relativas se resuelven desde el directorio de trabajo. En el flujo base, las fuentes predeterminadas son la campaña base de v4 y `reproducibilidad/datos/`. `verificar_ancla.py` solo lee `resultados.json` de la primera. `--sin-complementos` excluye la segunda y es incompatible con indicarla expresamente.

La reproducción usa por defecto `--campana complementos`, `--semilla 1000` y `--repeticiones 10`. Se admiten semillas iniciales enteras no negativas y entre 1 y 1000 repeticiones. Cambiar esos valores permite ensayos particulares; el análisis de los planes descritos exige las diez semillas 1000–1009. El orden es escenario, mecanismo, tecnología y semilla.

La ejecución de sensibilidad utiliza el diseño y las semillas fijos descritos arriba. `--piloto` conserva únicamente la celda de referencia, `ideal_1` y semilla 1000, para seis ensayos y seis operaciones. El analizador y el verificador del factorial exigen las nueve celdas completas. Su fuente contiene `diseno.json` y las nueve carpetas de celda directamente en la raíz. También admiten una fuente externa con el formato histórico `datos/<celda>`, que se lee sin copiar ni modificar sus archivos. El verificador utiliza los complementos de `reproducibilidad/datos/` salvo que se indique otra carpeta mediante `--referencia-complementaria`.

El análisis y la reproducción requieren directorios nuevos. Los verificadores requieren archivos nuevos y crean sus directorios padre cuando faltan. Se rechazan salidas dentro de `versiones/` y de todo `reproducibilidad/`; el análisis también las separa de sus fuentes externas. Las salidas existentes no se reemplazan. `resultados_reproducidos/` está excluido de Git.

## Productos del análisis

### Campaña base y complementos

| CSV en `tablas/` | Contenido |
| --- | --- |
| `ensayos_procesados.csv` | Resultados, tiempos y recursos por ensayo. |
| `operaciones_procesadas.csv` | Éxito, motivo de fallo, tiempos y costos de cada escritura. |
| `estadisticos_por_grupo.csv` | Conteos y estadísticas por escenario, mecanismo y tecnología. |
| `costos_por_fase.csv` | Recursos de selección, establecimiento y escrituras. |
| `comparaciones_clasico_hibrido.csv` | Diferencias entre variantes del mismo escenario y mecanismo. |
| `fallos_por_motivo.csv` | Fallos agrupados por causa y condición de inicio. |
| `recursos_y_reintentos.csv` | Recursos cuánticos, generaciones fallidas y reintentos. |
| `condiciones_experimentales.csv` | Configuración y carga de cada escenario. |
| `comparaciones_escenarios_controlados.csv` | Contrastes entre escenarios con la misma semilla; requiere complementos. |

Se generan además seis figuras PNG en `graficos/` y un único `metadatos.json` con descripción, resumen de conteos, comprobaciones, fuentes, entorno y huellas SHA-256 del analizador y sus productos. La caché de Matplotlib utiliza un directorio temporal que se elimina al terminar.

### Sensibilidad temporal

`analizar_sensibilidad.py` genera estos seis CSV en `tablas/`:

| CSV | Contenido |
| --- | --- |
| `ensayos_trazables.csv` | 2.160 ensayos con celda, escenario, mecanismo, variante, semilla e identidad local; tiempos, recursos y rutas de resultados y trazas. |
| `operaciones_trazables.csv` | 9.180 escrituras con éxito, motivo, inicio, fin, latencia exitosa y duración observada. |
| `estadisticos_216_condiciones.csv` | Conteos y estadísticas para cada celda, escenario, mecanismo y variante. |
| `contrastes_hibrido_clasico.csv` | Diferencias de medias y porcentajes respecto al clásico, con número de pares disponibles. |
| `contrastes_por_semilla.csv` | Diferencias híbrido menos clásico para la misma semilla; identifica si ambos lotes se completaron. |
| `cambios_respecto_referencia.csv` | Diferencias de cada condición respecto a su celda de referencia, conservando escenario, mecanismo y variante. |

`resumen.json` contiene el diseño, los 216 grupos, los 108 contrastes entre variantes y comprobaciones numéricas. `metadatos.json` identifica la fuente, sus manifiestos y SHA-256, las 26 fuentes de código, los conteos, el analizador y el entorno. El análisis comprueba los hashes antes de procesar los registros y de nuevo antes de escribir la salida.

`graficar_sensibilidad.py` lee ese `resumen.json` y crea tres PNG de 300 dpi: `01_mapa_delta_cierre_ideal.png`, `02_perfiles_un_factor.png` y `03_perdidas_completitud_y_cierre.png`. Presentan diferencias de cierre en condiciones ideales, perfiles al variar un factor y completitud junto al cierre en presencia de pérdidas. No añaden intervalos de confianza. Su caché de Matplotlib se elimina al terminar.

## Métricas

Los tiempos virtuales se convierten de picosegundos a microsegundos dividiendo por `10**6`. No miden el tiempo de ejecución de Python ni tiempos físicos de un equipo cuántico.

- **Media y DE:** media aritmética y desviación estándar muestral, con denominador `n−1`. La DE queda ausente con menos de dos observaciones. También se exportan tamaño de muestra, mediana, mínimo y máximo.
- **Latencia exitosa:** `latencia_operaciones_us` incluye solo escrituras confirmadas; se comprueba que sea selección más ejecución y final menos inicio. La media de las medias por ensayo se conserva por separado y tiene otra ponderación. Las escrituras de un ensayo comparten recursos.
- **Fallos:** su latencia de éxito queda ausente. La duración observada de los fallos iniciados se calcula por separado de los fallos sin inicio; las ausencias no se convierten en ceros.
- **Arranque y lote:** el arranque incluye selección y establecimiento de roles. La duración del lote utiliza el último instante final de sus operaciones, desde el origen de la simulación. El arranque dividido entre éxitos es una asignación contable y no la duración real del lote.
- **Rondas:** se acumulan por fases y operaciones; expresan trabajo de comunicación, no la profundidad crítica ni la duración del lote concurrente. Mensajes clásicos y subsistemas se contabilizan por separado.
- **Intentos:** incluyen el inicial. Los reintentos reales se extraen de eventos `intento` con índice de sesión mayor que cero. Los intentos agotados y las generaciones fallidas son indicadores distintos.

En sensibilidad, la unidad de réplica es el ensayo identificado por su semilla. `latencia_us` es la media de latencias de las operaciones exitosas de cada ensayo; los estadísticos de grupo se calculan sobre esas medias. `latencia_agrupada_us` reúne por separado todas las operaciones exitosas del grupo. Estas dos medias ponderan de forma diferente los ensayos que tienen distinto número de éxitos. La DE muestral y el tamaño `n` corresponden a los valores disponibles; un ensayo sin éxitos no aporta un cero a la latencia.

Los grupos conservan solicitadas, éxitos, lotes completos, fallos sin inicio y fallos iniciados. `cierre_us` es el máximo `fin_ps` de las operaciones del ensayo dividido por `10**6`, desde el origen temporal de la simulación; no incluye callbacks posteriores a ese último fin. `lote_confirmado_us` toma ese valor solo si todas las operaciones tuvieron éxito. El arranque se informa por separado y queda ausente para `leaderless`, que selecciona dentro de cada operación. Los contrastes por semilla utilizan los pares con ambas métricas disponibles y conservan también el subconjunto en que ambos lotes se completaron.

## Comprobaciones y archivos JSON

El analizador comprueba manifiestos de resultados y código, cobertura de escenarios y semillas, trazas, contabilidad por fases y confirmaciones en el historial. Mantiene la identidad local de cada ensayo y asigna una identidad conjunta a las tablas procesadas. Analizar y verificar el CSV utiliza registros existentes, sin simular.

`verificar_tablas.py` recalcula media y DE de latencia exitosa, arranque, mensajes clásicos, subsistemas emitidos y rondas; contrasta también ensayos, solicitadas, éxitos y fallos en `estadisticos_por_grupo.csv`. Comprueba 42 grupos y 588 valores, o 30 grupos y 420 valores sin complementos. La tolerancia absoluta es `1e-7` y la relativa `1e-10`. Su JSON identifica las fuentes y el CSV mediante SHA-256 y detalla el alcance de las comprobaciones. Una discrepancia produce un error explícito; esta herramienta no verifica los otros CSV ni los gráficos.

`verificar_ancla.py` exige seis referencias únicas `ideal_1`, semilla 1000, y ejecuta una escritura por mecanismo y tecnología con la configuración base. Compara los diccionarios completos canonicalizados mediante JSON, excluyendo solo `escenario` y `ensayo`. Su informe JSON contiene coincidencias, diferencias con rutas JSON Pointer y errores por caso. Devuelve 0 si todos coinciden y 1 si alguno difiere o falla. No compara las trazas ni ejecuta las campañas completas.

Cada campaña `original` o `complementos` nueva produce `resultados.json` con los resultados completos, `resumen.csv`, `operaciones.csv`, la traza `eventos.jsonl.gz` y un informe legible. `manifest.json` identifica mediante SHA-256 el código y los archivos de resultados; `entorno_ejecucion.json` registra Python, plataforma, paquetes, semillas y comando. Las huellas permiten comprobar identidad de archivos; el análisis y las verificaciones comprueban además su contenido numérico.

Los manifiestos admiten separadores de ruta de Windows y Linux. Entre esos entornos, un diagnóstico de negatividad mínima puede variar una unidad de último lugar de coma flotante sin alterar los resultados de la simulación; la igualdad de resultados no implica igualdad binaria de todas las trazas.

### Verificación del factorial

Antes de importar el simulador, `ejecutar_sensibilidad.py` exige las 26 fuentes y sus SHA-256 declarados en el manifiesto de `validacion_w_final_20261123`. La API `entrelazamiento.consola.guardar()` ejecuta los ensayos y crea los seis archivos de cada celda: `resultados.json`, `resumen.csv`, `operaciones.csv`, `eventos.jsonl.gz`, `INFORME.md` y `manifest.json`. La raíz de la campaña contiene solo las nueve carpetas y dos metadatos: `diseno.json` conserva el plan; `entorno_ejecucion.json` registra el entorno, las fuentes verificadas, el estado de ejecución y los tiempos reales de cómputo. Estos últimos no se usan como latencias simuladas. Una salida parcial se conserva y no se reanuda ni sobrescribe.

`verificar_sensibilidad.py` usa la biblioteca estándar y recalcula las estadísticas sin importar el analizador ni ejecutar simulaciones. Comprueba los manifiestos, las 26 fuentes y los 2.160 ensayos con sus 9.180 operaciones. Deriva tiempos y costos desde eventos; comprueba propagación, serialización, cola de fuente, intentos, reintentos, arranque, conservación de recursos y confirmaciones en el historial. Recalcula `resumen.json` y los seis CSV del análisis.

Las 240 anclas corresponden a todos los ensayos de la celda de referencia: 180 de `ideal_1`, `ideal_10` y `perdidas_3` proceden de la campaña base de v4; 60 de `ideal_3` proceden de `reproducibilidad/datos/`. Se comparan los resultados completos, excluyendo solo `ensayo` y `escenario`, y sus trazas. Para cada una de las 120 combinaciones clásicas de escenario, mecanismo y semilla se exige igualdad entre las nueve celdas; solo se excluyen del JSON `ensayo`, `escenario`, `configuracion.preparacion_ps` y `configuracion.medicion_ps`. Sus trazas completas deben coincidir.

Los resultados, tiempos, latencias, contadores y orden de eventos se comparan exactamente. Solo cinco campos numéricos de los eventos `w_preparado` admiten tolerancia absoluta `1e-12` y relativa cero: `trace`, `purity`, `w_fidelity`, `min_cut_negativity` y `off_diagonal_norm`. Son diagnósticos del estado cuántico; esa tolerancia no se aplica a resultados ni a tiempos. El informe JSON registra las comprobaciones y las diferencias de diagnóstico aceptadas. La verificación se calcula desde los archivos indicados en cada invocación.

## Entorno y supuestos

[dependencias/requisitos.txt](../../dependencias/requisitos.txt) fija SeQUeNCe 1.3.1, QuTiP 5.3.1, qutip-qip 0.4.2, NumPy 2.5.4, SciPy 1.18.1 y Matplotlib 3.11.2. Es la única lista de instalación y también alimenta los requisitos de `pyproject.toml`. La verificación de tablas utiliza la biblioteca estándar; `--help` no carga SeQUeNCe.

Los resultados corresponden a los supuestos y contratos de [v4](../../versiones/v4_replicacion/README.md). La confirmación de una escritura mediante historial no acredita permanencia del valor visible ni convergencia global. Las estadísticas describen estas cargas y semillas; no demuestran por sí solas una ventaja cuántica.
