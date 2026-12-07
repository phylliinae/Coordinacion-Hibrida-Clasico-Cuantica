# V1 · Prototipos y exploración inicial

Primeros experimentos de elección de líder, medición de W y transmisión de fotones con SeQUeNCe. Se conservan como antecedentes del proyecto. La implementación definitiva está en [v4](../v4_replicacion/README.md).

## Funcionamiento general

El clásico intercambia propuestas y anuncios entre todos los participantes y elige el mayor identificador. Los híbridos preparan y miden W **centralmente, antes de enviar fotones independientes** desde A a los demás nodos; después A anuncia el resultado por canales clásicos. Esos fotones no transportan los subsistemas del W medido. Los experimentos auxiliares estudian por separado estadísticas de W, tiempos de Python y pérdidas del canal.

## Estructura

| Ruta | Contenido |
| --- | --- |
| [codigo/](codigo/) | Siete scripts independientes y un `__init__.py` vacío. |
| [resultados/](resultados/) | Seis CSV históricos de los experimentos. |
| [diagramas/](diagramas/) | Esquema del clásico y del híbrido básico. |
| [docs/documentacion_tecnica.md](docs/documentacion_tecnica.md) | Parámetros, algoritmos, fórmulas, significado de las métricas y resultados detallados. |

## Ejecución

La instalación se describe en la [raíz del proyecto](../../README.md). Los scripts ejecutan experimentos al importarse y escriben CSV en el directorio de trabajo. El siguiente comando de PowerShell, desde la raíz, utiliza una salida nueva:

```powershell
$raizV1 = (Get-Location).Path
$pythonV1 = Join-Path $raizV1 '.venv\Scripts\python.exe'
$scriptV1 = Join-Path $raizV1 'versiones\v1_prototipos\codigo\eleccion_clasica_basica.py'
$salidaV1 = Join-Path $raizV1 ('output\v1_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $salidaV1 -ErrorAction Stop | Out-Null
Push-Location -LiteralPath $salidaV1
try { & $pythonV1 -B $scriptV1 } finally { Pop-Location }
```

El CSV se guarda en `$salidaV1`. Los demás scripts y sus parámetros se enumeran en el [catálogo técnico](docs/documentacion_tecnica.md#scripts-y-parámetros).

## Resultados principales

Datos leídos de los CSV conservados:

- [Clásico](resultados/resultados_eleccion.csv): seis tamaños entre 3 y 20 nodos, elecciones completas, de 12 a 760 mensajes enviados y 2 ms de latencia virtual.
- [Híbrido ideal](resultados/resultados_hibrido_sin_perdidas.csv): para 3, 5 y 7 nodos llegaron todos los fotones; se enviaron 2, 4 y 6 anuncios clásicos. El [híbrido con pérdidas](resultados/resultados_hibrido.csv) logró la transmisión a todos solo con 3 nodos en las ejecuciones guardadas.
- [Mediciones de W](resultados/estadisticas_estado_w.csv): 1.000 mediciones válidas por tamaño para 3, 5 y 7 nodos. En el [ensayo de pérdidas](resultados/resultados_perdidas_cuanticas.csv), con 0,2 dB/m la recepción bajó de 62,61 % a 10 m a 9,81 % a 50 m.

## Limitaciones

Las reglas de elección y las condiciones de terminación difieren entre el clásico y los híbridos; sus cifras no establecen una comparación entre protocolos equivalentes. Los híbridos usan una muestra fija de medición y carecen de reintentos y confirmaciones mediante acuses. Los tiempos de Python corresponden a la ejecución local y los tiempos de SeQUeNCe son virtuales. Las [condiciones de interpretación](docs/documentacion_tecnica.md#interpretación-y-límites) detallan estas restricciones y el alcance de la revisión.
