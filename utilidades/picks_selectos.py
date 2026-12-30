# -*- coding: utf-8 -*-
"""
utilidades/picks_selectos.py - LISTA SELECTA: picks con 60 % o mas de probabilidad que pagan 1.80 o mas (27-dic-2026, Alejandro:
"60% de acierto con momios a partir de 1.75"; el 29-dic-2026 subio el piso a 1.80).

Un pick entra solo si pasa TODOS los filtros, en este orden:
  1. mercado donde la regla llego a 60 % fuera de muestra. Hoy solo uno: totales de LMP (MERCADOS). NFL no llega con ningun mercado.
  2. linea y momio de ESE juego (no la copia del juego anterior de la serie). Sin linea: EN ESPERA, y se dice desde que linea entraria.
  3. los dos abridores con datos en LMP. Si falta uno: EN ESPERA.
  4. probabilidad (modelo bayesiano + mercado, utilidades/bayes_lmp_sombra.py) >= 0.60.
  5. momio >= 1.80.
Los que llegan a 0.65 llevan ademas "fuerte": true (29-dic-2026, Alejandro: "Si hazlo"): 2023-26 41 de 52 contra 102 de 177 los de 0.60 a 0.65
(trabajo/minar/2026-12-29_super_learner.md). Es una marca: no cambia que picks entran ni el monto.
Los juegos a 7 entradas (dobles carteleras) quedan fuera: la prueba no los cuenta y la linea a veces es de 9.
Lo que no pasa queda FUERA de la selecta y conserva su pick de partido de siempre (nucleo/pick_partido.py).
Osciladores, angulos y marcadores recientes no votan: medidos, no suben el acierto.

    python utilidades/bayes_lmp_sombra.py --dias 1.5          # primero: escribe salida/bayes_lmp.json
    python utilidades/picks_selectos.py                       # lista de los proximos juegos y marca en vivo
    python utilidades/picks_selectos.py --linea "Mayos,10.5,1.85,1.87"     # local, linea, momio Over, momio Under (la casa del usuario)
    python utilidades/picks_selectos.py --medir res.csv       # prueba historica; res.csv sale de minar_bayes_lmp.py --salida res.json
Solo stdlib.
"""
import argparse, csv, datetime as dt, json, math, os, re, sys

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P_MIN, CUOTA_MIN = 0.60, 1.80
P_FUERTE = 0.65
MERCADOS = {("lmp", "Total")}
# alto: con 30 picks calificados o mas, si el acierto cae debajo del equilibrio de sus momios la regla deja de dar picks
N_ALTO = 30


def _f(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _lg(p):
    p = min(max(p, 1e-5), 1 - 1e-5)
    return math.log(p / (1 - p))


def mezcla(p_over, over, under, w):
    """p del Over: modelo + mercado sin margen, con los pesos medidos."""
    pm = (1 / over) / (1 / over + 1 / under)
    return 1 / (1 + math.exp(-(w[0] + w[1] * _lg(pm) + w[2] * _lg(p_over))))


def lado(p_over, over, under):
    return ("Over", p_over, over) if p_over >= 0.5 else ("Under", 1 - p_over, under)


def pasa(p, cuota):
    return p >= P_MIN and cuota >= CUOTA_MIN


def entraria(dist, w):
    """Con momios parejos: el Over entra hasta tal linea y el Under desde tal linea."""
    q = sorted((float(l), mezcla(p, 1.87, 1.87, w)) for l, p in dist.items())
    o, u = [l for l, p in q if p >= P_MIN], [l for l, p in q if 1 - p >= P_MIN]
    return "Over hasta %s | Under desde %s" % (max(o) if o else "-", min(u) if u else "-")


def p_linea(dist, ln, o, u, w):
    """p del Over en esa linea, modelo y mercado juntos. Linea entera: promedio de las .5 vecinas (el push se devuelve)."""
    v = [dist.get(str(k)) for k in ((ln,) if ln % 1 else (ln - .5, ln + .5))]
    if None in v:
        return None
    return mezcla(v[0] if len(v) == 1 else v[1] / (1 - (v[0] - v[1])), o, u, w)


def _dec(am):
    a = _f(am)
    return None if not a else round(1 + (a / 100 if a > 0 else 100 / -a), 3)


def referencia(r, w):
    """Mientras no sale la linea de hoy: la ultima de Pinnacle a 9 entradas de esta misma serie, en este parque (5 dias o menos), con momios parejos.
    Solo sirve para decir de que lado va el total; nunca hace SELECTO."""
    f = os.path.join(BASE, "salida", "lmp_apertura_cierre.csv")
    if r["entradas"] != 9 or not os.path.exists(f):
        return None
    clave = lambda t: re.sub("[^a-z]", "", t.lower())[:8]
    hoy = dt.date.fromisoformat(r["fecha"]); L = []
    for x in csv.DictReader(open(f, encoding="utf-8-sig")):
        ln = _f(x.get("total_ci"))
        if ln and "nning" not in x["local"] and (clave(x["local"]), clave(x["visita"])) == (clave(r["local"]), clave(r["visita"])) \
                and 0 < (hoy - dt.date.fromisoformat(x["fecha_cdmx"])).days <= 5:
            L.append((x["fecha_cdmx"], ln, _dec(x.get("ml_local_ci")), _dec(x.get("ml_visita_ci"))))
    if not L:
        return None
    d, ln, ml, mv = max(L, key=lambda t: t[0]); p = p_linea(r["p_over_por_linea"], ln, 1.87, 1.87, w)
    return None if p is None else {"pick": "%s %g" % ("Over" if p >= .5 else "Under", ln), "p": round(max(p, 1 - p), 4), "de": d,
                                 "ml_home": ml, "ml_away": mv}


def decidir(r, w, manual=None):
    dist = r["p_over_por_linea"]
    x = {"id": r["id"], "fecha": r["fecha"], "hora": r["hora"], "partido": "%s @ %s" % (r["visita"], r["local"]),
         "total_esperado": r["total"], "entradas": r["entradas"], "abridores": [r["abridor_visita"], r["abridor_local"]], "entraria": entraria(dist, w)}
    ln, o, u, p = _f(r["linea"]), _f(r["over"]), _f(r["under"]), _f(r["p_over_mezcla"])
    if manual:
        ln, o, u = manual
        p = p_linea(dist, ln, o, u, w)
    if None in (ln, o, u, p):
        return dict(x, estado="EN ESPERA", razon="sin linea y momio de este juego", referencia=referencia(r, w))
    l, pl, c = lado(p, o, u)
    x.update(pick="%s %g" % (l, ln), p=round(pl, 4), cuota=round(c, 3), ev=round(pl * c - 1, 4))
    if any(not a or "sin cruce" in a for a in x["abridores"]):
        return dict(x, estado="EN ESPERA", razon="falta un abridor con datos en LMP")
    if r["entradas"] != 9:
        return dict(x, estado="FUERA", razon="juego a 7 entradas")
    if pl < P_MIN:
        return dict(x, estado="FUERA", razon="probabilidad %.1f %%, pide 60 %%" % (100 * pl))
    if c < CUOTA_MIN:
        return dict(x, estado="FUERA", razon="paga %.2f, pide %.2f" % (c, CUOTA_MIN))
    return dict(x, estado="SELECTO", fuerte=pl >= P_FUERTE, razon="pasa todos los filtros")


def marca(F):
    """F: [(p, cuota, gano)]"""
    n = len(F)
    if not n:
        return {"n": 0}
    a = sum(g for _, _, g in F) / n; q = sum(1 / c for _, c, _ in F) / n
    return {"n": n, "ganados": sum(g for _, _, g in F), "acierto": round(a, 4), "error": round(1.96 * math.sqrt(a * (1 - a) / n), 4),
            "prometia": round(sum(p for p, _, _ in F) / n, 4), "equilibrio": round(q, 4),
            "momio_medio": round(sum(c for _, c, _ in F) / n, 3), "roi": round(sum(g * c - 1 for _, c, g in F) / n, 4)}


def calificados(filas, linea, over, under, p, rh, ra):
    for r in filas:
        v = [_f(r.get(k)) for k in (linea, over, under, p, rh, ra)]
        if None in v or v[4] + v[5] == v[0]:
            continue
        l, pl, c = lado(v[3], v[1], v[2])
        yield r, l, pl, c, int((v[4] + v[5] > v[0]) == (l == "Over"))


def en_vivo():
    f = os.path.join(BASE, "salida", "historial_bayes_lmp.csv")
    if not os.path.exists(f):
        return {"n": 0, "fuerte": {"n": 0}, "resto": {"n": 0}}
    R = [r for r in csv.DictReader(open(f, encoding="utf-8-sig", newline=""))
         if r["abridor_local"] and r["abridor_visita"] and "sin cruce" not in r["abridor_local"] + r["abridor_visita"]
         and _f(r["entradas"]) == 9]
    F = [(p, c, g) for _, _, p, c, g in calificados(R, "linea", "over", "under", "p_over_mezcla", "real_local", "real_visita") if pasa(p, c)]
    return dict(marca(F), fuerte=marca([x for x in F if x[0] >= P_FUERTE]), resto=marca([x for x in F if x[0] < P_FUERTE]))


def medir(ruta):
    """Fuera de muestra: cada temporada se predice con parametros y pesos de las anteriores. Sin dobles carteleras."""
    R = list(csv.DictReader(open(ruta, encoding="utf-8")))
    k = [(r["fecha"], r["h"], r["a"]) for r in R]; dob = {x for x in k if k.count(x) > 1}
    T = [(int(r["temp_"]), l, p, c, g) for r, l, p, c, g in
         calificados([r for r, x in zip(R, k) if x not in dob], "lin", "co", "cu", "todo_mo", "rh", "ra") if c >= CUOTA_MIN]
    out = {"curva": {}, "por_temporada": {}, "por_lado": {}}
    for nm, a, b in (("2017-2022", 2017, 2022), ("2023-2026", 2023, 2026)):
        for q in (.50, .55, .60, .65):
            out["curva"]["%s p>=%.2f" % (nm, q)] = marca([(p, c, g) for t, _, p, c, g in T if a <= t <= b and p >= q])
    S = [x for x in T if x[2] >= P_MIN]
    for t in sorted({x[0] for x in S}):
        out["por_temporada"][t] = marca([x[2:] for x in S if x[0] == t])
    for l in ("Over", "Under"):
        out["por_lado"][l] = marca([x[2:] for x in S if x[1] == l])
    out["total"] = marca([x[2:] for x in S])
    return out


def main():
    a = argparse.ArgumentParser(); a.add_argument("--medir"); a.add_argument("--linea", action="append", default=[]); a = a.parse_args()
    if a.medir:
        print(json.dumps(medir(a.medir), ensure_ascii=False, indent=1)); return
    f = os.path.join(BASE, "salida", "bayes_lmp.json")
    if not os.path.exists(f):
        sys.exit("Falta salida/bayes_lmp.json: corre antes utilidades/bayes_lmp_sombra.py")
    D = json.load(open(f, encoding="utf-8"))
    w = json.load(open(os.path.join(BASE, "modelos", "bayes_lmp.json"), encoding="utf-8"))["mezcla_total"]
    M = {}
    for t in a.linea:
        e, *v = [x.strip() for x in t.split(",")]
        c = [r["id"] for r in D["partidos"] if e.lower() in r["local"].lower()]
        if len(c) != 1 or len(v) != 3:
            sys.exit("--linea '%s': va local,linea,momio over,momio under (decimal) y el local debe tener un solo juego" % t)
        M[c[0]] = tuple(float(x) for x in v)
    viva = en_vivo(); alto = viva["n"] >= N_ALTO and viva["acierto"] < viva["equilibrio"]
    P = [decidir(r, w, M.get(r["id"])) for r in D["partidos"]]
    if alto:
        for x in P:
            if x["estado"] == "SELECTO":
                x.update(estado="FUERA", fuerte=False, razon="regla en alto: en vivo acierta menos que el equilibrio")
    P.sort(key=lambda x: ({"SELECTO": 0, "EN ESPERA": 1, "FUERA": 2}[x["estado"]], -(x.get("p") or 0)))
    json.dump({"generado": D["generado"], "regla": {"p_min": P_MIN, "p_fuerte": P_FUERTE, "cuota_min": CUOTA_MIN, "mercados": [list(m) for m in MERCADOS]}, "en_alto": alto,
               "en_vivo": viva, "partidos": P}, open(os.path.join(BASE, "salida", "picks_selectos.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for x in P:
        print("%-9s | %s %s | %s | espera %.1f | %s | %s | %s" % (x["estado"] + (" *" if x.get("fuerte") else ""), x["fecha"], x["hora"], x["partido"], x["total_esperado"],
              "%s a %.2f, p %.1f %%" % (x["pick"], x["cuota"], 100 * x["p"]) if "pick" in x else "sin linea", x["razon"], x["entraria"]))
    print("En vivo:", viva)


if __name__ == "__main__":
    main()
