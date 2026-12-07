# Hybrid Quantum Coordination

Prueba de concepto de coordinación distribuida mediante comunicación clásica y recursos cuánticos simulados con SeQUeNCe. **La implementación definitiva es v4:** incluye líder único, multilíder y coordinación sin líder global, con selección clásica o mediante W. Las escrituras y sus acuses utilizan comunicación clásica.

## Organización

```text
HybridQuantumCoordination/
├── dependencias/
├── versiones/
│   ├── v1_prototipos/
│   ├── v2_prioridades/
│   ├── v3_coordinacion_distribuida/
│   └── v4_replicacion/
├── reproducibilidad/
│   ├── scripts/
│   ├── datos/
│   ├── docs/
│   └── pruebas/
├── resultados_reproducidos/
├── .gitignore
├── ejecutar.py
├── verificar.py
├── pyproject.toml
└── README.md
```

| Versión | Contenido |
| --- | --- |
| [v1: prototipos](versiones/v1_prototipos/README.md) | Exploración de mensajes, medición central de W y transmisión de fotones. |
| [v2: prioridades](versiones/v2_prioridades/README.md) | Selección del participante de máxima prioridad mediante dos formas de comunicación. |
| [v3: coordinación distribuida](versiones/v3_coordinacion_distribuida/README.md) | Selección aleatoria con candidatura única o múltiples candidatos; distribución de W y mediciones locales. |
| [v4: replicación](versiones/v4_replicacion/README.md) | Tres mecanismos de coordinación y escritura, con variantes clásica e híbrida. |

V1–v3 son antecedentes con tareas y condiciones propias; sus resultados no constituyen comparaciones experimentales equivalentes entre versiones. V4 reutiliza utilidades de v3, por lo que ambas carpetas deben mantenerse juntas. Cada versión documenta su código, parámetros y resultados en su README y documentación técnica.

[reproducibilidad/](reproducibilidad/README.md) reúne scripts de campañas y análisis, datos complementarios, documentación y pruebas de esas herramientas. `resultados_reproducidos/` se crea al ejecutar las herramientas y contiene las ejecuciones y productos generados localmente; está excluido de Git.

## Instalación

Se requiere Python 3.12–3.14. Desde la raíz del repositorio, en PowerShell:

```powershell
py -3.12 -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r dependencias/requisitos.txt
```

[dependencias/requisitos.txt](dependencias/requisitos.txt) es la única lista de instalación de las seis bibliotecas de simulación y análisis. [pyproject.toml](pyproject.toml) declara la configuración del paquete, las versiones de Python admitidas y los comandos instalables; obtiene sus dependencias de esa misma lista. La [guía de dependencias](dependencias/LEEME.md) detalla el entorno. En Linux se crea `.venv` con `python3 -m venv .venv` y se utiliza `.venv/bin/python`.

## Simulación y pruebas

[ejecutar.py](ejecutar.py) inicia la consola de simulación de v4 por defecto; `--version 3` selecciona v3. [verificar.py](verificar.py) ejecuta las pruebas automáticas de los mecanismos de la versión elegida.

```powershell
& ./.venv/Scripts/python.exe -B ejecutar.py simular --modelo lider_unico --tecnologia hibrido --escrituras 3 --salida resultados_reproducidos/simulacion_01
& ./.venv/Scripts/python.exe -B ejecutar.py comparar --escrituras 10 --salida resultados_reproducidos/comparacion_01
& ./.venv/Scripts/python.exe -B verificar.py
& ./.venv/Scripts/python.exe -B verificar.py --version 3
```

Cada salida debe ser nueva. V1 y v2 mantienen entradas propias, descritas en sus guías. Los tiempos son virtuales del simulador; los supuestos, las métricas y las condiciones de confirmación se detallan en la [documentación técnica de v4](versiones/v4_replicacion/docs/documentacion_tecnica.md).

## Reproducción y análisis

Las herramientas de [reproducibilidad](reproducibilidad/README.md) permiten repetir campañas, generar tablas y gráficos y verificar las cifras de los registros. La verificación de tablas y el análisis utilizan los datos existentes; las anclas y la reproducción ejecutan simulaciones. El módulo incluye un flujo separado de sensibilidad temporal 3 × 3, con scripts para ejecutar, analizar, graficar y verificar sus 2.160 ensayos y 9.180 operaciones.

```powershell
& ./.venv/Scripts/python.exe -B reproducibilidad/scripts/analizar_resultados.py --salida resultados_reproducidos/analisis_01
```

La guía del módulo describe los scripts de `reproducibilidad/scripts/`, las fuentes de datos y los flujos de trabajo. Las pruebas de esas herramientas se encuentran en `reproducibilidad/pruebas/`, separadas de las pruebas de mecanismos que ejecuta `verificar.py`.

## Uso de herramientas de inteligencia artificial

Durante el desarrollo de este repositorio se utilizó OpenAI Codex como herramienta de apoyo para la implementación, revisión, refactorización, limpieza y documentación del código.

Su utilización estuvo acompañada de un proceso continuo de supervisión, retroalimentación y verificación por parte de la autora, procurando que las modificaciones fueran coherentes con los fundamentos teóricos, las decisiones metodológicas y los objetivos de la investigación.

Las propuestas generadas fueron revisadas, corregidas o descartadas según su pertinencia, considerando tanto la coherencia conceptual como el funcionamiento de la implementación. De esta manera, el uso de inteligencia artificial constituyó un recurso de apoyo al desarrollo, sin sustituir el criterio técnico ni la responsabilidad de la autora sobre el contenido del repositorio.