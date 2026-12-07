"""Grafica la sensibilidad temporal desde resumen.json, sin cargar el simulador.

Las diferencias son medias híbridas menos medias clásicas. No se calculan
intervalos de confianza ni se sustituyen observaciones ausentes por ceros.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
MODELOS = ("lider_unico", "multilider", "leaderless")
NOMBRES = {
    "lider_unico": "Líder único",
    "multilider": "Multilíder",
    "leaderless": "Sin líder global",
}
COLORES = {"lider_unico": "#276A9B", "multilider": "#C57B23", "leaderless": "#8754A5"}
MARCAS = {"lider_unico": "o", "multilider": "s", "leaderless": "^"}


def coordenada(x):
    valor = float(x)
    if not math.isfinite(valor) or valor <= 0:
        raise ValueError(f"Tiempo de preparación/medición no positivo: {x!r}")
    return valor


def numero(x, cifras=3, signo=False):
    if x is None or not math.isfinite(float(x)):
        return "—"
    if float(x) == 0:
        return "0"
    formato = f"{float(x):+.{cifras}g}" if signo else f"{float(x):.{cifras}g}"
    return formato.replace(".", ",")


class Datos:
    def __init__(self, contenido):
        self.grupos = {}
        self.contrastes = {}
        for g in contenido["grupos"]:
            clave = (
                g["escenario"],
                g["modelo"],
                g["tecnologia"],
                coordenada(g["preparacion_us"]),
                coordenada(g["medicion_us"]),
            )
            if clave in self.grupos:
                raise ValueError(f"Grupo duplicado: {clave}")
            self.grupos[clave] = g
        for c in contenido.get("contrastes", []):
            clave = (
                c["escenario"],
                c["modelo"],
                coordenada(c["preparacion_us"]),
                coordenada(c["medicion_us"]),
            )
            if clave in self.contrastes:
                raise ValueError(f"Contraste duplicado: {clave}")
            self.contrastes[clave] = c

    def grupo(self, escenario, modelo, tecnologia, preparacion, medicion):
        clave = escenario, modelo, tecnologia, coordenada(preparacion), coordenada(medicion)
        try:
            return self.grupos[clave]
        except KeyError as exc:
            raise ValueError(f"Falta el grupo necesario para graficar: {clave}") from exc

    def delta(self, escenario, modelo, preparacion, medicion, metrica):
        clave = escenario, modelo, coordenada(preparacion), coordenada(medicion)
        contraste = self.contrastes.get(clave, {}).get("metricas", {}).get(metrica)
        if contraste is not None:
            valor = contraste["delta_media"]
            return float(valor) if valor is not None else math.nan
        # Permite regenerar las figuras si solo se conservaron los grupos.
        valores = []
        for tecnologia in ("clasico", "hibrido"):
            g = self.grupo(escenario, modelo, tecnologia, preparacion, medicion)
            valor = g["metricas"][metrica]["media"]
            if valor is None:
                return math.nan
            valores.append(float(valor))
        return valores[1] - valores[0]

    def rejilla(self, escenarios):
        seleccionados = [g for k, g in self.grupos.items() if k[0] in escenarios]
        ps = sorted({coordenada(g["preparacion_us"]) for g in seleccionados})
        ms = sorted({coordenada(g["medicion_us"]) for g in seleccionados})
        if len(ps) != 3 or len(ms) != 3:
            raise ValueError(f"Se espera una rejilla de 3 × 3; encontrados P={ps}, M={ms}")
        for escenario in escenarios:
            for modelo in MODELOS:
                for tecnologia in ("clasico", "hibrido"):
                    for p in ps:
                        for m in ms:
                            self.grupo(escenario, modelo, tecnologia, p, m)
        return ps, ms


def limites_simétricos(matrices):
    finitos = [
        abs(float(v))
        for matriz in matrices
        for fila in matriz
        for v in fila
        if math.isfinite(float(v))
    ]
    return max(finitos, default=0) or 1.0


def ejes_mapa(ax, ps, ms):
    ax.set_xticks(range(len(ps)), [numero(x) for x in ps])
    ax.set_yticks(range(len(ms)), [numero(x) for x in ms])
    ax.set_xlabel("Preparación de W (µs)", labelpad=5)
    ax.set_ylabel("Medición local (µs)", labelpad=5)
    ax.set_xticks([x - 0.5 for x in range(len(ps) + 1)], minor=True)
    ax.set_yticks([x - 0.5 for x in range(len(ms) + 1)], minor=True)
    ax.grid(which="minor", color="white", linewidth=1.1)
    ax.tick_params(which="both", length=0)
    for borde in ax.spines.values():
        borde.set_visible(False)


def anotar_mapa(ax, matriz, textos=None, limite=1.0, secuencial=False):
    for i, fila in enumerate(matriz):
        for j, valor in enumerate(fila):
            finito = math.isfinite(float(valor))
            texto = textos[i][j] if textos is not None else numero(valor, signo=True)
            intensidad = float(valor) / limite if secuencial else abs(float(valor)) / limite
            color = "white" if finito and intensidad > 0.58 else "#202124"
            ax.text(j, i, texto, ha="center", va="center", fontsize=10, color=color)


def guardar(fig, destino, nombre, plt):
    png = destino / f"{nombre}.png"
    fig.savefig(
        png,
        dpi=300,
        bbox_inches="tight",
        metadata={"Software": "Matplotlib; sensibilidad temporal"},
    )
    plt.close(fig)
    return [str(png.resolve())]


def mapas_ideales(datos, destino, plt, np, TwoSlopeNorm, FuncFormatter):
    escenarios = ("ideal_1", "ideal_10")
    ps, ms = datos.rejilla(escenarios)
    matrices = {
        (e, modelo): [[datos.delta(e, modelo, p, m, "cierre_us") for p in ps] for m in ms]
        for e in escenarios
        for modelo in MODELOS
    }
    limite = limites_simétricos(matrices.values())
    norma = TwoSlopeNorm(vmin=-limite, vcenter=0, vmax=limite)
    mapa = plt.get_cmap("RdBu_r").copy()
    mapa.set_bad("#EEEEEE")
    fig = plt.figure(figsize=(10.5, 7.0))
    rejilla = fig.add_gridspec(
        2,
        4,
        width_ratios=(1, 1, 1, 0.045),
        left=0.08,
        right=0.94,
        bottom=0.18,
        top=0.83,
        wspace=0.40,
        hspace=0.62,
    )
    for i, escenario in enumerate(escenarios):
        for j, modelo in enumerate(MODELOS):
            ax = fig.add_subplot(rejilla[i, j])
            matriz = np.asarray(matrices[escenario, modelo], dtype=float)
            imagen = ax.imshow(
                np.ma.masked_invalid(matriz), origin="lower", cmap=mapa, norm=norma, aspect="auto"
            )
            ejes_mapa(ax, ps, ms)
            anotar_mapa(ax, matriz, limite=limite)
            condicion = "1 escritura" if escenario == "ideal_1" else "10 escrituras simultáneas"
            ax.set_title(f"{NOMBRES[modelo]}\n{condicion}", fontsize=10.5, pad=9)
    barra = fig.colorbar(imagen, cax=fig.add_subplot(rejilla[:, 3]))
    barra.set_label("Δ tiempo de cierre (µs)", labelpad=8)
    barra.ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: numero(x)))
    fig.text(
        0.5, 0.955, "Sensibilidad conjunta de preparación y medición", ha="center", fontsize=13
    )
    fig.text(
        0.5,
        0.91,
        "Diferencia entre medias: híbrida − clásica; condiciones sin pérdidas",
        ha="center",
        fontsize=10,
    )
    fig.text(
        0.08,
        0.075,
        "El cierre se mide desde t = 0 hasta el último resultado del lote e incluye el arranque.\n"
        "La escala está centrada en cero: valores positivos indican mayor tiempo en la variante híbrida.\n"
        "Cada anotación corresponde a una condición simulada; — indica una media no disponible.",
        fontsize=8.4,
        linespacing=1.45,
        va="center",
    )
    return guardar(fig, destino, "01_mapa_delta_cierre_ideal", plt)


def perfiles(datos, destino, plt, FuncFormatter):
    ps, ms = datos.rejilla(("ideal_10",))
    p_fijo = next((p for p in ps if p == 1.0), None)
    m_fijo = next((m for m in ms if m == 0.1), None)
    if p_fijo is None or m_fijo is None:
        raise ValueError("Los perfiles requieren preparación de 1 µs y medición de 0,1 µs")
    metricas = (
        ("latencia_us", "Δ latencia por escritura (µs)"),
        ("arranque_us", "Δ arranque (µs)"),
        ("cierre_us", "Δ cierre del lote (µs)"),
    )
    fig, axes = plt.subplots(3, 2, figsize=(10.5, 8.8), sharex="col", sharey="row")
    fig.subplots_adjust(left=0.11, right=0.975, top=0.83, bottom=0.19, hspace=0.33, wspace=0.17)
    for fila, (metrica, etiqueta) in enumerate(metricas):
        for columna, xs in enumerate((ps, ms)):
            ax = axes[fila, columna]
            ax.axhline(0, color="#777777", linewidth=0.8, zorder=0)
            for modelo in MODELOS:
                ys = [
                    datos.delta("ideal_10", modelo, x, m_fijo, metrica)
                    if columna == 0
                    else datos.delta("ideal_10", modelo, p_fijo, x, metrica)
                    for x in xs
                ]
                ax.plot(
                    xs,
                    ys,
                    marker=MARCAS[modelo],
                    color=COLORES[modelo],
                    linewidth=1.6,
                    markersize=5,
                    label=NOMBRES[modelo],
                )
            ax.set_xscale("log")
            ax.set_xticks(xs, [numero(x) for x in xs])
            ax.minorticks_off()
            ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: numero(x)))
            ax.grid(axis="y", color="#DDDDDD", linewidth=0.6)
            ax.spines[["top", "right"]].set_visible(False)
            if columna == 0:
                ax.set_ylabel(etiqueta, labelpad=7)
    axes[0, 0].set_title("Preparación variable; medición fija en 0,1 µs", fontsize=10.4, pad=12)
    axes[0, 1].set_title("Medición variable; preparación fija en 1 µs", fontsize=10.4, pad=12)
    axes[-1, 0].set_xlabel("Preparación de cada W (µs)", labelpad=7)
    axes[-1, 1].set_xlabel("Medición local (µs)", labelpad=7)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.53, 0.91),
        ncol=3,
        frameon=False,
        fontsize=9.5,
    )
    fig.text(
        0.53,
        0.96,
        "Perfiles de un factor: diez escrituras simultáneas sin pérdidas",
        ha="center",
        fontsize=12.5,
    )
    fig.text(
        0.11,
        0.075,
        "Δ = media híbrida − media clásica. La latencia usa las medias por ensayo con escrituras confirmadas.\n"
        "El arranque precede a la carga en los modelos con roles; en leaderless no se establece un liderazgo inicial.\n"
        "El cierre incluye el arranque y la resolución de todo el lote. Las líneas conectan condiciones, sin ajuste ni IC.",
        fontsize=8.3,
        linespacing=1.5,
        va="center",
    )
    return guardar(fig, destino, "02_perfiles_un_factor", plt)


def referencia_clasica(datos, ps, ms):
    etiquetas = {
        "lider_unico": "líder único",
        "multilider": "multilíder",
        "leaderless": "sin líder global",
    }
    partes = []
    for modelo in MODELOS:
        conteos = set()
        proporciones = []
        for p in ps:
            for m in ms:
                g = datos.grupo("perdidas_3", modelo, "clasico", p, m)
                completos, ensayos = int(g["lotes_completos"]), int(g["ensayos"])
                conteos.add((completos, ensayos))
                proporciones.append(100 * completos / ensayos)
        if len(conteos) == 1:
            completos, ensayos = next(iter(conteos))
            valor = f"{completos}/{ensayos}"
        else:
            valor = f"{numero(min(proporciones))}–{numero(max(proporciones))} %"
        partes.append(f"{etiquetas[modelo]}: {valor}")
    return "Referencia clásica, lotes completos por celda: " + "; ".join(partes) + "."


def perdidas(datos, destino, plt, np, TwoSlopeNorm, Normalize, FuncFormatter):
    ps, ms = datos.rejilla(("perdidas_3",))
    cierres = {
        modelo: [[datos.delta("perdidas_3", modelo, p, m, "cierre_us") for p in ps] for m in ms]
        for modelo in MODELOS
    }
    limite = limites_simétricos(cierres.values())
    norma = TwoSlopeNorm(vmin=-limite, vcenter=0, vmax=limite)
    divergente = plt.get_cmap("RdBu_r").copy()
    divergente.set_bad("#EEEEEE")
    fig = plt.figure(figsize=(10.8, 7.4))
    rejilla = fig.add_gridspec(
        2,
        4,
        width_ratios=(1, 1, 1, 0.045),
        left=0.08,
        right=0.935,
        bottom=0.23,
        top=0.81,
        wspace=0.40,
        hspace=0.65,
    )
    for j, modelo in enumerate(MODELOS):
        proporcion, textos = [], []
        for m in ms:
            fila, etiquetas = [], []
            for p in ps:
                g = datos.grupo("perdidas_3", modelo, "hibrido", p, m)
                completos, ensayos = int(g["lotes_completos"]), int(g["ensayos"])
                if not 0 <= completos <= ensayos or ensayos < 1:
                    raise ValueError(f"Conteo de lotes inválido: {g}")
                fila.append(100 * completos / ensayos)
                etiquetas.append(f"{completos}/{ensayos}")
            proporcion.append(fila)
            textos.append(etiquetas)
        ax = fig.add_subplot(rejilla[0, j])
        imagen_exito = ax.imshow(
            np.asarray(proporcion),
            origin="lower",
            cmap="Blues",
            norm=Normalize(0, 100),
            aspect="auto",
        )
        ejes_mapa(ax, ps, ms)
        anotar_mapa(ax, proporcion, textos=textos, limite=100, secuencial=True)
        ax.set_title(f"{NOMBRES[modelo]}\nLotes confirmados", fontsize=10.2, pad=10)
        ax = fig.add_subplot(rejilla[1, j])
        matriz = np.asarray(cierres[modelo], dtype=float)
        imagen_cierre = ax.imshow(
            np.ma.masked_invalid(matriz), origin="lower", cmap=divergente, norm=norma, aspect="auto"
        )
        ejes_mapa(ax, ps, ms)
        etiquetas_cierre = [
            [f"{int(round(valor)):+d}" if math.isfinite(float(valor)) else "—" for valor in fila]
            for fila in matriz
        ]
        anotar_mapa(ax, matriz, textos=etiquetas_cierre, limite=limite)
        ax.set_title("Δ cierre: híbrida − clásica", fontsize=10.3, pad=10)
    barra_exito = fig.colorbar(imagen_exito, cax=fig.add_subplot(rejilla[0, 3]), ticks=(0, 50, 100))
    barra_exito.set_label("Lotes completos (%)", labelpad=8)
    barra_cierre = fig.colorbar(imagen_cierre, cax=fig.add_subplot(rejilla[1, 3]))
    barra_cierre.set_label("Δ tiempo de cierre (µs)", labelpad=8)
    barra_cierre.ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: numero(x)))
    fig.text(
        0.5, 0.955, "Pérdidas: completitud del lote y tiempo de cierre", ha="center", fontsize=13
    )
    fig.text(
        0.5,
        0.91,
        "Tres escrituras simultáneas; arriba, lotes completos / ensayos; abajo, diferencia de medias",
        ha="center",
        fontsize=9.6,
    )
    fig.text(0.08, 0.14, referencia_clasica(datos, ps, ms), fontsize=8.2, va="center")
    fig.text(
        0.08,
        0.075,
        "El cierre incluye resultados exitosos y fallidos de todos los ensayos, incluso cargas no iniciadas por fallo de selección.\n"
        "No equivale a latencia de éxito. Los fallos no reciben latencia cero; la completitud se informa por separado.\n"
        "Δ cierre: etiquetas redondeadas a 1 µs; los CSV conservan los valores exactos. — indica una media no definida.",
        fontsize=8.3,
        linespacing=1.5,
        va="center",
    )
    return guardar(fig, destino, "03_perdidas_completitud_y_cierre", plt)


def validar_salida(salida, fuente, repositorio):
    salida = salida.resolve()
    if salida.exists():
        raise ValueError(f"La salida debe ser una carpeta nueva: {salida}")
    protected = [fuente.parent] + [
        repositorio / name for name in ("versiones", "reproducibilidad", "dependencias", ".git")
    ]
    for path in protected:
        path = path.resolve()
        if salida.is_relative_to(path) or path.is_relative_to(salida):
            raise ValueError(f"La salida se solapa con una ruta protegida: {path}")
    return salida


def graficar(fuente, salida=None, repositorio=ROOT):
    fuente, repositorio = Path(fuente).resolve(), Path(repositorio).resolve()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    salida = validar_salida(
        Path(salida)
        if salida is not None
        else repositorio / "resultados_reproducidos" / f"graficos_sensibilidad_{stamp}",
        fuente,
        repositorio,
    )

    def rechazar_constante(value):
        raise ValueError(f"Número JSON no finito: {value}")

    datos = Datos(json.loads(fuente.read_text(encoding="utf-8"), parse_constant=rechazar_constante))
    # Comprobar todas las condiciones y métricas antes de crear las figuras.
    ps, ms = datos.rejilla(("ideal_1", "ideal_3", "ideal_10", "perdidas_3"))
    if 1.0 not in ps or 0.1 not in ms:
        raise ValueError("Faltan los niveles de referencia P=1 µs o M=0,1 µs")
    for escenario in ("ideal_1", "ideal_10", "perdidas_3"):
        for modelo in MODELOS:
            for p in ps:
                for m in ms:
                    for metrica in ("latencia_us", "arranque_us", "cierre_us"):
                        datos.delta(escenario, modelo, p, m, metrica)
                    for tecnologia in ("clasico", "hibrido"):
                        grupo = datos.grupo(escenario, modelo, tecnologia, p, m)
                        completos, ensayos = grupo["lotes_completos"], grupo["ensayos"]
                        if (
                            type(completos) is not int
                            or type(ensayos) is not int
                            or not 0 <= completos <= ensayos
                            or ensayos < 1
                        ):
                            raise ValueError(f"Conteo de lotes inválido: {grupo}")

    previous_cache = os.environ.get("MPLCONFIGDIR")
    # La caché se crea fuera del repositorio y se elimina incluso si falla un gráfico.
    with TemporaryDirectory(prefix="matplotlib-sensibilidad-") as cache:
        os.environ["MPLCONFIGDIR"] = cache
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            import numpy as np
            from matplotlib.colors import Normalize, TwoSlopeNorm
            from matplotlib.ticker import FuncFormatter

            plt.rcParams.update(
                {
                    "font.family": "DejaVu Sans",
                    "font.size": 9,
                    "axes.unicode_minus": True,
                }
            )
            salida.mkdir(parents=True, exist_ok=False)
            try:
                archivos = []
                archivos += mapas_ideales(datos, salida, plt, np, TwoSlopeNorm, FuncFormatter)
                archivos += perfiles(datos, salida, plt, FuncFormatter)
                archivos += perdidas(datos, salida, plt, np, TwoSlopeNorm, Normalize, FuncFormatter)
            finally:
                plt.close("all")
        finally:
            if previous_cache is None:
                os.environ.pop("MPLCONFIGDIR", None)
            else:
                os.environ["MPLCONFIGDIR"] = previous_cache
    return {
        "fuente": str(fuente),
        "figuras": archivos,
        "png_dpi": 300,
        "simulaciones_ejecutadas": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fuente",
        type=Path,
        required=True,
        help="resumen.json producido por analizar_sensibilidad.py",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help="Carpeta nueva; por defecto resultados_reproducidos/graficos_sensibilidad_TIMESTAMP",
    )
    parser.add_argument(
        "--repositorio",
        type=Path,
        default=ROOT,
        help="Raíz del repositorio para salida predeterminada y protección",
    )
    args = parser.parse_args()
    try:
        result = graficar(args.fuente, args.salida, args.repositorio)
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
