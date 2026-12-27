# -*- coding: utf-8 -*-
"""
nucleo/pick_partido.py - EL PICK DE CADA PARTIDO: lo que arrojan los modelos, siempre (27-dic-2026, Alejandro:
"siempre hay picks, solo manda lo que arrojen los modelos").

La lista oficial (`picks` de picks_del_dia.json) exige EV y puede salir vacia. Aqui ningun partido con modelo o precio
se queda sin pick: se elige la opcion mas probable y solida entre ganador, total y handicap. No cambia ninguna
probabilidad, ni la lista oficial, ni su track record. Cada pick dice su EV y la cuota desde la que paga, tal cual.

Orden de eleccion:
  1. si el partido tiene pick oficial, es ese (el de mayor EV);
  2. lado con p >= 50 % y cuota >= 1.50; luego sin cuota todavia; luego el resto;
  3. el ganador pide p >= 55 % (un moneyline solo se sugiere cuando es claro); si nada mas queda, tambien entra;
  4. sin cuota, primero los mercados donde el modelo le gana a la tasa historica;
  5. a igualdad, la probabilidad mas alta.
Solo stdlib.
"""
import math

CUOTA_PISO = 1.50        # un favorito mas barato que esto solo sale si no hay otra opcion
P_GANADOR_CLARO = 0.55
MAX_DIA = 4
SIN_VENTAJA = ("solo_mercado", "no_validado")


def _dec(am):
    try:
        am = float(am)
    except (TypeError, ValueError):
        return None
    if am == 0:
        return None
    return 1 + (am / 100.0 if am > 0 else 100.0 / -am)


def _am(dec):
    return int(round(100 * (dec - 1))) if dec >= 2 else int(round(-100 / (dec - 1)))


def _opcion(mercado, lado, texto, p, cuota, casa=None, solido=True):
    if p is None or not 0 < float(p) < 1:
        return None
    p, dec = float(p), _dec(cuota)
    # cuota de equilibrio redondeada hacia arriba: a ese precio o mejor el EV no es negativo
    minima = max(1.01, math.ceil(100 / p - 1e-9) / 100.0)
    return {"mercado": mercado, "lado": lado, "pick": texto, "p": round(p, 4), "cuota": cuota if dec else None,
            "decimal": round(dec, 3) if dec else None, "casa": casa if dec else None,
            "ev": round(p * dec - 1, 4) if dec else None,
            "cuota_min": minima, "cuota_min_americana": _am(minima), "_solido": solido}


def opciones(rec, fila, malos=()):
    """Todas las lecturas del partido: el lado mas probable de ganador, total y handicap."""
    out, v2 = [], fila.get("decision_v2") or {}
    g = fila.get("ganador")
    if g:
        d = v2.get("ganador") or {}
        lado = next((e for e in d.get("lados") or [] if e.get("lado") == g["lado"]), {})
        solido = (rec.get("liga"), "Ganador") not in malos and d.get("confianza") not in SIN_VENTAJA
        out.append(_opcion("Ganador", g["lado"], g["nombre"], g["p"], g.get("cuota") or lado.get("cuota"), lado.get("casa"), solido))
    t = fila.get("total")
    if t and t.get("linea") is not None:
        d = v2.get("total") or {}
        lados = [e for e in d.get("lados") or [] if e.get("p_final") is not None]
        e = max(lados, key=lambda x: x["p_final"]) if lados else {"lado": t["lado"], "p_final": t["p"], "cuota": t.get("cuota")}
        linea = (e.get("mercado") or "Total %s" % t["linea"]).split()[-1]
        solido = (rec.get("liga"), "Total") not in malos and d.get("confianza") not in SIN_VENTAJA
        out.append(_opcion("Total %s" % linea, e["lado"], "%s %s" % (e["lado"].capitalize(), linea), e["p_final"],
                           e.get("cuota"), e.get("casa"), solido))
    for k in rec.get("picks") or []:
        mk = k.get("mercado") or ""
        # ganador y total ya salieron de la decision del partido; aqui solo completan cuando esa decision falta
        if mk.startswith("Spread") or (mk == "Ganador" and not g) or (mk.startswith("Total") and not t):
            texto = k.get("texto") or ""
            if mk.startswith("Spread") and k.get("lado") in ("home", "away"):
                texto = "%s %s" % (rec[k["lado"]]["nombre"], mk.split()[-1])
            out.append(_opcion(mk, k.get("lado"), texto, k.get("p_final"), k.get("cuota"), k.get("casa")))
    return [o for o in out if o]


def _orden(o):
    dec, p = o["decimal"], o["p"]
    if p < 0.5 or (o["mercado"] == "Ganador" and p < P_GANADOR_CLARO):
        grupo = 2
    elif dec is None:
        grupo = 1
    else:
        grupo = 0 if dec >= CUOTA_PISO else 2
    return (grupo, 0 if (dec is not None or o["_solido"]) else 1, -p)


def _stake(o):
    if o["ev"] is not None and o["ev"] >= 0:
        return "1 u"
    return "1 u solo a %.2f (%+d) o mejor" % (o["cuota_min"], o["cuota_min_americana"])


def elegir(rec, fila, oficiales=(), malos=()):
    """El pick del partido. None solo si no hay ni modelo ni precio (todavia no hay dato que leer)."""
    if oficiales:
        c = max(oficiales, key=lambda x: x.get("ev") or 0)
        o = _opcion(c["mercado"], c["lado"], c["pick"], c["p"], c["cuota"], c.get("casa"))
        if o:
            o.pop("_solido")
            if c.get("ev") is not None:
                o["ev"] = c["ev"]
            return dict(o, nivel="oficial", stake="1 u")
    ops = opciones(rec, fila, malos)
    if not ops:
        return None
    o = min(ops, key=_orden)
    otras = [{k: v for k, v in x.items() if k != "_solido"} for x in sorted(ops, key=_orden) if x is not o]
    stake = _stake(o)
    return dict({k: v for k, v in o.items() if k != "_solido"}, nivel="modelo", stake=stake, otras=otras)


def mejores(filas, n=MAX_DIA):
    """{fecha: hasta n picks}: oficiales primero, luego con cuota, luego por probabilidad. Solo partidos sin empezar."""
    dias = {}
    for f in filas:
        k = f.get("pick_partido")
        if k and not f.get("empezado") and not f.get("pretemporada"):
            dias.setdefault(f["fecha"], []).append(dict(
                {x: f.get(x) for x in ("liga", "id", "fecha", "hora", "home", "away")},
                **{x: v for x, v in k.items() if x != "otras"}))

    def orden(k):
        dec = k["decimal"]
        return (k["nivel"] != "oficial", dec is None or dec < CUOTA_PISO, -k["p"])
    return {d: sorted(ks, key=orden)[:n] for d, ks in sorted(dias.items())}


def texto(k):
    precio = "sin cuota todavia" if k["cuota"] is None else "cuota %.2f (%+d)" % (k["decimal"], int(float(k["cuota"])))
    ev = "" if k["ev"] is None else " | EV %+.1f%%" % (100 * k["ev"])
    nombre = k["pick"] + (" gana" if k["mercado"] == "Ganador" else "")
    return "%s | p %.1f%% | %s%s | paga desde %.2f (%+d) | stake %s" % (
        nombre, 100 * k["p"], precio, ev, k["cuota_min"], k["cuota_min_americana"], k["stake"])
