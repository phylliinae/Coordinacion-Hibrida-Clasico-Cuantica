# Dependencias

[requisitos.txt](requisitos.txt) es la única lista de instalación del proyecto.
Incluye las bibliotecas necesarias para la simulación y el análisis de resultados.

Desde la raíz, con el entorno de Python preparado:

```powershell
& ./.venv/Scripts/python.exe -m pip install -r dependencias/requisitos.txt
```

`pip` instala también las dependencias requeridas por estas bibliotecas.
`pyproject.toml` utiliza este mismo archivo para los requisitos del paquete.
La creación del entorno se describe en el [README general](../README.md#instalación).
