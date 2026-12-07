# V4. Coordinación y replicación con selección clásica o mediante W

Implementación definitiva de la prueba de concepto. Compara líder único, multilíder y coordinación sin líder global (*leaderless*), cada uno con selección clásica o mediante un recurso W distribuido.

## Funcionamiento general

| Mecanismo | Selección | Almacenamiento y confirmación |
| --- | --- | --- |
| Líder único | Un participante al comienzo del lote. | El líder propaga cada escritura y reúne los acuses de todas las réplicas. |
| Multilíder | Varios participantes sin reemplazo al comienzo del lote. | Cada líder receptor propaga la escritura y reúne los acuses de todas las réplicas. |
| Sin líder global | Un conjunto sin reemplazo para cada escritura. | La réplica receptora reúne los acuses de los integrantes del quórum seleccionado. |

La variante clásica realiza sorteos uniformes. La híbrida distribuye subsistemas de W, realiza mediciones locales y confirma el participante seleccionado mediante mensajes clásicos. Los datos de las escrituras se transmiten clásicamente en ambas variantes. V4 reutiliza utilidades de v3.

## Estructura

| Ruta | Contenido |
| --- | --- |
| [entrelazamiento/](entrelazamiento/) | Configuración, red, selección, almacenamiento, escrituras, métricas e interfaz. |
| [pruebas/](pruebas/) | Comprobaciones de selección, roles, escrituras y métricas. |
| [resultados/validacion_w_final_20261123/](resultados/validacion_w_final_20261123/) | Campaña de validación final y sus trazas. |
| [docs/documentacion_tecnica.md](docs/documentacion_tecnica.md) | Protocolos, parámetros, métricas, supuestos y trazabilidad. |

## Ejecución

Desde la raíz del repositorio, con el [entorno preparado](../../README.md#instalación):

```powershell
& ./.venv/Scripts/python.exe -B ejecutar.py --version 4 comparar --escrituras 10
& ./.venv/Scripts/python.exe -B ejecutar.py --version 4 simular --modelo leaderless --tecnologia hibrido
& ./.venv/Scripts/python.exe -B verificar.py --version 4
```

`--help` presenta las opciones. Las ejecuciones crean una carpeta nueva; una salida existente no se sobrescribe.

## Resultados principales

La [validación final](resultados/validacion_w_final_20261123/INFORME.md) contiene 300 ensayos y 1500 operaciones: cinco escenarios, seis combinaciones y diez semillas por combinación. En condiciones ideales se confirmaron todas las operaciones. Para una escritura aislada, las medias de latencia son:

| Mecanismo | Clásica (µs) | Híbrida (µs) |
| --- | ---: | ---: |
| Líder único | 31,6 | 31,6 |
| Multilíder | 31,6 | 31,6 |
| Sin líder global | 75,2 | 128,3 |

En los mecanismos con liderazgo, estas latencias excluyen el arranque, que se registra por separado. Sin líder global incluyen la selección del quórum. Con pérdidas de 0,001 dB/m y hasta tres intentos por selección, las híbridas confirmaron 24/30, 21/30 y 14/30 escrituras, respectivamente; las clásicas confirmaron 30/30 en cada mecanismo.

## Limitaciones

Los tiempos son simulados y dependen de los parámetros configurados. Se asumen canales clásicos fiables, participantes honestos y almacenamiento en memoria. El recurso cuántico y sus mediciones son ideales salvo los fallos de preparación y pérdidas modelados. No se implementan lecturas, recuperación de nodos, reparación global ni consenso. La confirmación de almacenamiento no implica consistencia fuerte ni demuestra ventaja cuántica.
