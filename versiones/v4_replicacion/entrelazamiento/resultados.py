"""Métricas post mortem: ningún dato global decide el protocolo."""

from dataclasses import asdict


def costos(eventos):
    # Cada intento es un subprotocolo secuencial. El máximo nivel causal cuenta
    # sus intercambios paralelos una sola vez; los intentos se suman.
    niveles = {}
    for e in eventos:
        if e["evento"] in ("mensaje", "foton_emitido"):
            clave = (e["fase"], e["sesion"])
            niveles[clave] = max(niveles.get(clave, 0), e["ronda"])
    clasicos = sum(e["evento"] == "mensaje" for e in eventos)
    fotones = sum(e["evento"] == "foton_emitido" for e in eventos)
    recibidos = sum(e["evento"] == "foton_recibido" for e in eventos)
    return dict(
        mensajes_clasicos=clasicos,
        subsistemas_emitidos=fotones,
        intercambios_totales=clasicos + fotones,
        subsistemas_recibidos=recibidos,
        subsistemas_perdidos=fotones - recibidos,
        bits_clasicos=sum(e.get("bits", 0) for e in eventos if e["evento"] == "mensaje"),
        rondas=sum(niveles.values()),
        preparaciones=sum(e["evento"] == "preparacion_programada" for e in eventos),
        estados_w=sum(e["evento"] == "w_preparado" for e in eventos),
        puertas=sum(e.get("puertas", 0) for e in eventos),
        mediciones=sum(e["evento"] == "medicion" for e in eventos),
        intentos=sum(e["evento"] == "intento" for e in eventos),
        intentos_agotados=sum(e["evento"] == "intento_agotado" for e in eventos),
        preparacion_acumulada_ps=sum(
            e.get("duracion_ps", 0) for e in eventos if e["evento"] == "preparacion_programada"
        ),
        medicion_acumulada_ps=sum(
            e.get("duracion_ps", 0) for e in eventos if e["evento"] == "medicion"
        ),
        espera_fuente_acumulada_ps=sum(e.get("espera_ps", 0) for e in eventos),
    )


def resumir(modelo, tecnologia, config, semilla, carga, nodos, eventos):
    operaciones = []
    cliente = nodos["cliente"].escrituras
    roles_eventos = [e for e in eventos if e["sesion"].startswith("roles")]
    seleccion_roles = [e for e in roles_eventos if e["fase"] == "seleccion"]
    establecer = [e for e in roles_eventos if e["fase"] == "roles"]
    fin_sel = next((e["tiempo_ps"] for e in seleccion_roles if e["evento"] == "fin_seleccion"), 0)
    fin_roles = (
        cliente.inicio_carga
        if cliente.inicio_carga is not None
        else max((e["tiempo_ps"] for e in roles_eventos), default=0)
    )
    arranque = dict(
        seleccion=costos(seleccion_roles),
        establecimiento=costos(establecer),
        seleccion_ps=fin_sel,
        establecimiento_ps=max(0, fin_roles - fin_sel),
        total_ps=fin_roles,
        roles=cliente.roles,
        exito=modelo == "leaderless" or bool(cliente.roles),
    )
    for _, escritura in carga:
        sesion = f"op:{escritura.identificador}"
        propios = [
            e for e in eventos if e["sesion"] == sesion or e["sesion"].startswith(sesion + "/")
        ]
        seleccion = [e for e in propios if e["fase"] == "seleccion"]
        ejecucion = [e for e in propios if e["fase"] == "escritura"]
        r = dict(cliente.resultados[sesion])
        fin = next((e["tiempo_ps"] for e in seleccion if e["evento"] == "fin_seleccion"), None)
        inicio = next(
            (e["tiempo_ps"] for e in seleccion if e["evento"] == "inicio_seleccion"), None
        )
        duracion_sel = fin - inicio if fin is not None and inicio is not None else 0
        duracion = r["fin_ps"] - r["inicio_ps"] if r["inicio_ps"] is not None else None
        r.update(
            id=escritura.identificador,
            seleccion_ps=duracion_sel,
            duracion_observada_ps=duracion,
            latencia_ps=duracion if r["exito"] else None,
            ejecucion_ps=duracion - duracion_sel if duracion is not None else None,
            seleccion=costos(seleccion),
            escritura=costos(ejecucion),
            costos=costos(propios),
        )
        if r["exito"]:
            for nombre in r["replicas"]:
                if nodos[nombre].historial.get(escritura.identificador) != escritura:
                    raise AssertionError("Confirmación sin almacenamiento")
            esperado = config.quorum if modelo == "leaderless" else config.nodos
            if len(set(r["replicas"])) != esperado:
                raise AssertionError("Confirmación con número incorrecto de réplicas")
        operaciones.append(r)
    exitos = sum(o["exito"] for o in operaciones)
    costo_roles = costos(roles_eventos)
    # Rondas globales como volumen de trabajo, NO profundidad de un lote concurrente.
    return dict(
        modelo=modelo,
        tecnologia=tecnologia,
        semilla=semilla,
        configuracion=asdict(config),
        arranque=arranque,
        operaciones=operaciones,
        exitos=exitos,
        fallos=len(operaciones) - exitos,
        costos_totales=costos(eventos),
        amortizacion=dict(
            operaciones_confirmadas=exitos,
            arranque_ps_por_exito=fin_roles / exitos if exitos else None,
            mensajes_por_exito=costo_roles["mensajes_clasicos"] / exitos if exitos else None,
            rondas_por_exito=costo_roles["rondas"] / exitos if exitos else None,
        ),
        almacenamiento={
            nombre: dict(
                historial=sorted(n.historial), visibles={k: asdict(v) for k, v in n.almacen.items()}
            )
            for nombre, n in nodos.items()
            if nombre.startswith("n")
        },
    )
