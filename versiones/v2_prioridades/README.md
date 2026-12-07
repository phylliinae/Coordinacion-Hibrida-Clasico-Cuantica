# Versión 2: elección distribuida por máxima prioridad

Esta versión histórica compara dos formas de transportar las prioridades de una misma elección: mensajes clásicos o fotones. Cada participante tiene una prioridad entera distinta y todos deben reconocer al de mayor prioridad. La implementación definitiva está en [v4](../v4_replicacion/README.md).

## Funcionamiento general

En el modelo **clásico**, cada nodo envía su prioridad a los demás, reúne todas las prioridades y calcula el máximo localmente. Después intercambia confirmaciones y acepta al líder al reunir todas las confirmaciones coincidentes, incluida la propia.

El **híbrido** envía cada prioridad bit a bit mediante fotones. El receptor mide los estados recibidos y reconstruye el número; después aplica la misma comparación y confirmación clásica. Transporta información clásica con estados cuánticos distinguibles: **no usa W ni entrelazamiento y no tiene reintentos**. Un observador comprueba el resultado después de la simulación, sin entregar la respuesta a los participantes.

## Estructura

| Ubicación | Contenido |
| --- | --- |
| [comparacion_prioridades/modelo.py](comparacion_prioridades/modelo.py) | Configuración, nodos, protocolos y métricas de una elección. |
| [comparacion_prioridades/experimentos.py](comparacion_prioridades/experimentos.py) | Lotes con las mismas prioridades para ambos modelos y exportación CSV. |
| [comparacion_prioridades/test_modelos.py](comparacion_prioridades/test_modelos.py) | Seis pruebas de integración; `__init__.py` identifica el paquete. |
| [resultados/ideal/](resultados/ideal/) | Registros históricos sin pérdidas. |
| [resultados/attenuation/](resultados/attenuation/) | Registros históricos con atenuación cuántica. |
| [docs/documentacion_tecnica.md](docs/documentacion_tecnica.md) | Implementación, parámetros, métricas, fórmulas, auditoría, antecedentes y referencias. |

## Ejecutar desde la raíz del repositorio

La instalación de SeQUeNCe 1.3.1 en `.venv` se describe en el [README del proyecto](../../README.md). V2 conserva su entrada como módulo; `ejecutar.py` y `verificar.py` atienden v3/v4.

El comando de PowerShell utiliza una salida nueva dentro de `versiones/v2_prioridades/resultados/`:

```powershell
$salidaV2 = "versiones/v2_prioridades/resultados/ejecuciones_locales/ensayo_$(Get-Date -Format 'yyyyMMdd_HHmmss_fff')"
if (Test-Path -LiteralPath $salidaV2) { throw "La salida ya existe; elige una nueva." }
& ./.venv/Scripts/python.exe -B -m versiones.v2_prioridades.comparacion_prioridades.experimentos --sizes 3 --repetitions 10 --output $salidaV2
```

El comando agrega `ideal/` a la salida. La opción `--attenuation 0.0002` selecciona el escenario con pérdidas y agrega `attenuation/`. Se requiere una salida distinta en cada ejecución: el exportador reemplaza los CSV de una ruta existente y su salida predeterminada coincide con los registros históricos.

## Resultados principales verificados

En [ideal/summary.csv](resultados/ideal/summary.csv), ambos modelos completaron las 10 repeticiones por tamaño: **80 elecciones correctas de 80**.

| Nodos | Mensajes clásicos: clásico | Mensajes clásicos: híbrido | Fotones: híbrido | Latencia: clásico | Latencia: híbrido |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 | 12 | 6 | 48 | 10 µs | 10,0875 µs |
| 5 | 40 | 20 | 160 | 10 µs | 10,0875 µs |
| 7 | 84 | 42 | 336 | 10 µs | 10,0875 µs |
| 10 | 180 | 90 | 720 | 10 µs | 10,0875 µs |

El híbrido sustituye los mensajes de prioridad por transmisiones fotónicas. La latencia incluye la emisión sucesiva de bits; los enlaces operan en paralelo.

En [attenuation/summary.csv](resultados/attenuation/summary.csv), con 1 km y 0,0002 dB/m —0,2 dB/km—, el clásico completó **80/80** elecciones y el híbrido **0/80**: 20 repeticiones por tamaño y modelo. El protocolo no recupera bits perdidos.

Los resúmenes, registros individuales y trazas conservan las mediciones originales. La latencia vacía corresponde a una elección incompleta. Las unidades y los criterios de finalización se detallan en la [documentación técnica](docs/documentacion_tecnica.md#archivos-de-salida-y-métricas).

## Límites

Se suponen participantes honestos, membresía fija, canales clásicos fiables y detección ideal. No se modelan recuperación, fallos de nodos ni particiones. El conteo de mensajes clásicos excluye los fotones, y los tiempos son virtuales. La reducción de mensajes clásicos no establece una reducción del costo total ni una ventaja cuántica.
