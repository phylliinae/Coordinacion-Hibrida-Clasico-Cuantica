# V3 — Coordinación distribuida

Antecedente histórico de elección aleatoria de un líder con comunicación clásica y recursos cuánticos simulados en SeQUeNCe 1.3.1. La versión definitiva del proyecto es [v4 — replicación](../v4_replicacion/README.md); v4 reutiliza utilidades de v3, por lo que ambas carpetas deben conservarse juntas.

## Propósito y funcionamiento

V3 compara cuatro modelos que separan la generación de candidaturas de la aceptación distribuida. **Los cuatro reconocen un solo líder final**; múltiples candidatos significa que varios participantes compiten, no que se elijan varios líderes.

| Caso | Clásico | Híbrido |
| --- | --- | --- |
| Candidato único | Un turno selecciona una candidatura uniforme sin comparar números. | Una fuente distribuye W; las mediciones locales producen una candidatura. |
| Múltiples candidatos | Cada nodo comunica un ticket aleatorio y se propone el máximo único. | Los mismos tickets se transmiten bit a bit mediante fotones, sin entrelazamiento. |

Cada participante acepta al candidato después de reunir todas las confirmaciones coincidentes. W exige además recibir todos los avisos de disponibilidad antes de medir. La pérdida de un subsistema W, de un bit de ticket o un empate pueden exigir una ronda nueva; el canal clásico se supone fiable.

## Estructura

| Ruta | Contenido |
| --- | --- |
| [coordinacion/candidato_unico/](coordinacion/candidato_unico/) | Turno clásico y W distribuido. |
| [coordinacion/multiples_candidatos/](coordinacion/multiples_candidatos/) | Tickets clásicos y transporte fotónico de tickets. |
| [coordinacion/comun/](coordinacion/comun/) | Parámetros, red, protocolos, recursos, métricas y archivos. |
| [pruebas/](pruebas/) | Reglas, recursos y pruebas de integración de las cuatro variantes. |
| [resultados/](resultados/) | Lotes históricos y comparación posterior de cuatro modelos. |
| [docs/documentacion_tecnica.md](docs/documentacion_tecnica.md) | Protocolos, parámetros, fórmulas, ejecución, resultados y pruebas. |

## Ejecutar desde la raíz del repositorio

La instalación de `.venv` se describe en el [README general](../../README.md). Desde la raíz, en PowerShell:

```powershell
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 --help
& ./.venv/Scripts/python.exe -B ejecutar.py --version 3 simular --caso candidato_unico --tecnologia hibrido --nodos 3
& ./.venv/Scripts/python.exe -B verificar.py --version 3
```

`simular` muestra una elección en consola. `--caso` admite `candidato_unico` o `multiples_candidatos`, y `--tecnologia`, `clasico` o `hibrido`. La exportación de comparaciones se describe en la [guía técnica](docs/documentacion_tecnica.md#6-ejecución-y-salidas).

## Resultados principales

El [lote ideal de cuatro modelos](resultados/nuevos/cuatro_modelos_20261119/ideal/resumen.csv) registra 25 repeticiones por modelo para N=2, 3, 4 y 6: **400 elecciones completas de 400**. Para N=3:

| Modelo | Tiempo medio | Mensajes clásicos | Fotones |
| --- | ---: | ---: | ---: |
| Turno clásico | 20 µs | 14 | 0 |
| W distribuido | 21 µs | 21 | 3 |
| Tickets clásicos | 10 µs | 12 | 0 |
| Tickets fotónicos | 10,3875 µs | 6 | 192 |

Parámetros: enlaces de 1 km, retardo clásico de 5 µs, preparación W de 1 µs, emisión de 80 MHz y ausencia de pérdidas. Entre N=2 y N=6, el turno pasa de 15 a 35 µs y W permanece en 21 µs por el paralelismo supuesto. Los tickets fotónicos conservan la elección inicial del clásico, con menos mensajes clásicos y más consumo fotónico.

Los [históricos de pérdidas y controles](docs/documentacion_tecnica.md#8-resultados-conservados) comparan principalmente tickets clásicos y W. No validan estadísticamente las cuatro variantes bajo pérdidas. W desfasado, un control separable, conserva la distribución de elección: estos resultados no prueban necesidad del entrelazamiento ni ventaja cuántica.

## Límites

Membresía fija de 2 a 6 participantes honestos, canales clásicos fiables, almacenamiento y medición ideales, sin fallos de nodos ni particiones. Un presupuesto finito puede agotarse ante pérdidas o fallos de generación. Los tiempos son virtuales y dependen de los parámetros del modelo. La [documentación técnica](docs/documentacion_tecnica.md) distingue los supuestos y el alcance de las evidencias disponibles.
