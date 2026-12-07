# Reproducción y análisis de resultados de v4

Herramientas para ejecutar campañas, analizar sus resultados y verificar las cifras obtenidas con los mecanismos de [v4](../versiones/v4_replicacion/README.md). Los datos de entrada se conservan y los resultados nuevos se guardan en `resultados_reproducidos/`, ignorado por Git.

## Herramientas y estructura

| Script en `scripts/` | Función |
| --- | --- |
| [reproducir_simulaciones.py](scripts/reproducir_simulaciones.py) | Ejecuta la campaña `original` o `complementos` mediante v4. |
| [analizar_resultados.py](scripts/analizar_resultados.py) | Calcula estadísticas y genera tablas, gráficos y metadatos a partir de los registros. |
| [verificar_tablas.py](scripts/verificar_tablas.py) | Recalcula cinco indicadores y cuatro conteos del CSV de grupos; guarda un informe JSON. |
| [verificar_ancla.py](scripts/verificar_ancla.py) | Reejecuta seis casos fijos y compara sus resultados completos; guarda un informe JSON. |
| [ejecutar_sensibilidad.py](scripts/ejecutar_sensibilidad.py) | Ejecuta el factorial temporal 3 × 3 mediante v4; permite un piloto de seis casos. |
| [analizar_sensibilidad.py](scripts/analizar_sensibilidad.py) | Recalcula las estadísticas del factorial desde sus resultados y trazas. |
| [graficar_sensibilidad.py](scripts/graficar_sensibilidad.py) | Genera tres PNG desde el resumen del análisis de sensibilidad. |
| [verificar_sensibilidad.py](scripts/verificar_sensibilidad.py) | Verifica las trazas, 240 anclas, controles clásicos y estadísticas del factorial sin simular. |

La [campaña base](../versiones/v4_replicacion/resultados/validacion_w_final_20261123/) contiene 300 ensayos y 1.500 operaciones. [datos/](datos/) contiene 120 ensayos y 360 operaciones adicionales. El conjunto abarca 42 grupos y diez semillas por grupo. Los parámetros y métricas se detallan en [docs/documentacion_tecnica.md](docs/documentacion_tecnica.md); las pruebas de las herramientas están en [pruebas/](pruebas/).

Ambas campañas conservan un informe legible, como [datos/INFORME.md](datos/INFORME.md). El factorial de sensibilidad se procesa por separado: sus nueve celdas no se agregan al análisis conjunto de la campaña base y los complementos.

## Instalación

Desde la raíz del repositorio, con Python 3.12–3.14. Si ya existe `.venv`, solo es necesario instalar los requisitos:

```powershell
py -3.12 -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r dependencias/requisitos.txt
```

Las dependencias se centralizan en [dependencias/requisitos.txt](../dependencias/requisitos.txt). En Linux se crea el entorno con `python3 -m venv .venv` y se utiliza `.venv/bin/python`.

## Campaña base y complementos

Análisis de los datos disponibles y verificación del CSV de grupos:

```powershell
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/analizar_resultados.py --salida resultados_reproducidos/analisis_01
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/verificar_tablas.py --analisis resultados_reproducidos/analisis_01 --salida resultados_reproducidos/tablas_01.json
```

El análisis produce `tablas/`, `graficos/` con seis PNG y `metadatos.json`. El conjunto completo genera nueve CSV; sin complementos, ocho. Analizar registros y verificar tablas no ejecuta simulaciones.

Verificación de seis anclas y ejecución de las campañas completas:

```powershell
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/verificar_ancla.py --salida resultados_reproducidos/anclas_01.json
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/reproducir_simulaciones.py --campana original --salida resultados_reproducidos/original_01
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/reproducir_simulaciones.py --campana complementos --salida resultados_reproducidos/complementos_01
```

Las campañas utilizan por defecto diez repeticiones y semillas 1000–1009. Para analizar estas nuevas ejecuciones:

```powershell
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/analizar_resultados.py --fuente resultados_reproducidos/original_01 --fuente-complementaria resultados_reproducidos/complementos_01 --salida resultados_reproducidos/analisis_reproduccion_01
```

## Sensibilidad temporal

El diseño cruza preparación de 0,1, 1 y 10 µs con medición de 0,01, 0,1 y 1 µs. Cada celda contiene `ideal_1`, `ideal_3`, `ideal_10` y `perdidas_3`, tres mecanismos, dos variantes y diez semillas 1000–1009: 240 ensayos por celda; 2.160 ensayos y 9.180 operaciones en total. La referencia de 1/0,1 µs se ejecuta primero. Se conserva el sorteo clásico de 0,1 µs y el resto de los parámetros de v4.

Flujo completo desde la raíz del repositorio:

```powershell
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/ejecutar_sensibilidad.py --salida resultados_reproducidos/sensibilidad_01
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/analizar_sensibilidad.py --fuente resultados_reproducidos/sensibilidad_01 --salida resultados_reproducidos/analisis_sensibilidad_01
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/graficar_sensibilidad.py --fuente resultados_reproducidos/analisis_sensibilidad_01/resumen.json --salida resultados_reproducidos/graficos_sensibilidad_01
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/verificar_sensibilidad.py --fuente resultados_reproducidos/sensibilidad_01 --analisis resultados_reproducidos/analisis_sensibilidad_01 --salida resultados_reproducidos/verificacion_sensibilidad_01.json
```

La ejecución comprueba las 26 fuentes contra el manifiesto original de v4 antes de simular. Guarda `diseno.json`, `entorno_ejecucion.json` y las nueve carpetas de celda directamente en `sensibilidad_01/`; cada celda contiene los seis archivos generados por la API `guardar()` de v4. `--piloto` limita la ejecución a la referencia, `ideal_1` y semilla 1000: seis casos. El análisis y la verificación del factorial requieren las nueve celdas completas.

El análisis genera seis CSV en `tablas/`, `resumen.json` y `metadatos.json`; el graficador produce tres PNG en la salida indicada. El verificador recalcula las estadísticas y contrasta 240 anclas de la celda de referencia con la campaña base y `reproducibilidad/datos/`, además de comprobar los controles clásicos entre celdas. Estas tres herramientas leen archivos existentes y no ejecutan simulaciones. Las métricas y el alcance exacto de las comparaciones se detallan en la [documentación técnica](docs/documentacion_tecnica.md).

También se puede indicar con `--fuente` una campaña externa que ya exista. Se admite el formato histórico `datos/<celda>` para lectura; no es necesario copiar sus datos al repositorio.

## Rutas y pruebas

Cada directorio o archivo de salida debe ser nuevo. Sin `--salida` se utiliza un nombre con fecha y hora en `resultados_reproducidos/`. Los valores predeterminados se calculan desde la ubicación del script; las rutas relativas explícitas dependen del directorio de trabajo. Los ejemplos parten de la raíz. `--help` funciona sin cargar SeQUeNCe.

Las pruebas se ejecutan con `python -B -m unittest discover -s reproducibilidad/pruebas -v`.
