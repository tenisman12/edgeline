# -*- coding: utf-8 -*-
"""
utilidades/minar_literatura.py - ideas de la literatura medidas con los datos de Edgeline (28-dic-2026). No cambia modelos.

A) Comision: probabilidad del ganador con Shin contra la proporcional, sobre la misma cuota (sin parametros que ajustar).
B) Fuerza de equipo sacada SOLO de momios de partidos pasados (Wunderlich y Memmert 2018), contra la casa. Cada temporada se
   predice con lo elegido en las anteriores. Con --produccion compara ademas con el modelo; ese archivo lo escribe el validador:
   {liga: [[fecha, gamePk, bloque, cal, mercado, p_modelo, ...]]}.

    $env:EDGELINE_BASE = "C:\\Edgeline_repo"
    python utilidades/minar_literatura.py [--produccion linea_nba.json]

Necesita numpy y la rama datos. Medida: mejora de log loss en milesimas, z y las dos mitades. Resumen: trabajo/minar/2026-12-28_literatura.md
"""
import json, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nucleo import io, lineas_hist as LH, mercado

LIGAS = {"nba": ("nba", "points"), "ncaamb": ("nba", "points"), "nfl": ("americano", "points"),
         "ncaafb": ("americano", "points"), "nhl": ("hockey", "goals"), "mlb": ("beisbol", "runs")}
REJILLA = [(k, r) for k in (.1, .2, .3) for r in (.5, .7, .9)]      # paso del rating y cuanto se conserva entre temporadas


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def logistica(X, y, castigo=1e-3):
    X = np.column_stack([np.ones(len(y)), X]); w = np.zeros(X.shape[1])
    for _ in range(30):
        p = 1 / (1 + np.exp(-X @ w)); H = (X * (p * (1 - p))[:, None]).T @ X + castigo * np.eye(len(w))
        w = w + np.linalg.solve(H, X.T @ (y - p) - castigo * w)
    return w


def predecir(w, X):
    return 1 / (1 + np.exp(-np.column_stack([np.ones(len(X)), X]) @ w))


def mejora(antes, despues):
    d = antes - despues; n = len(d); h = n // 2
    return "n %d | %+.2f milesimas, z %+.2f | mitades %+.2f / %+.2f" % (
        n, 1000 * d.mean(), d.mean() / d.std(ddof=1) * n ** .5, 1000 * d[:h].mean(), 1000 * d[h:].mean())


def shin_2(a, b):
    x, y = LH._imp(a), LH._imp(b)
    return None if x is None or y is None or not 0.98 <= x + y <= 1.20 else mercado.sin_vig_shin([x, y])[0]


def cargar(liga):
    """[(fecha, local, visita, gano_local, q proporcional, q Shin, temporada, gamePk)] en orden, solo juegos con ganador."""
    dep, col = LIGAS[liga]; original = LH.sin_vig; L = {}
    for nombre, f in (("prop", original), ("shin", shin_2)):
        LH._CACHE.clear(); LH.sin_vig = f; L[nombre] = LH.cargar(liga)
    LH._CACHE.clear(); LH.sin_vig = original
    out = set()
    for r in io.cargar_juegos(dep, liga):
        a, b = LH._f(r.get(col)), LH._f(r.get(col + "_opp"))
        if str(r.get("is_home")) not in ("1", "1.0") or a is None or b is None or a == b:
            continue
        f, h, v, g = r["game_date"][:10], r["team"], r.get("opp") or r.get("opponent"), str(r["gamePk"])
        q = [(L[n].get(g, f, h, v) or {}).get("q_home") for n in ("prop", "shin")]
        q = [np.nan if x is None else x for x in q]
        temporada = int(f[:4]) + (liga != "mlb" and int(f[5:7]) >= 8)
        out.add((f, g, h, v, float(a > b), q[0], q[1], temporada))
    return sorted(out, key=lambda x: x[:2])


def rating(R, k, conserva):
    """logit del local segun la fuerza que las cuotas de partidos anteriores le daban a cada equipo, y juegos con linea del que
    menos trae. Los juegos de un dia se aplican al terminar el dia."""
    fuerza, n, casa, dia, temp, pend = {}, {}, .2, None, None, []
    o, minimo = np.zeros(len(R)), np.zeros(len(R))
    for i, (f, g, h, v, y, qp, qs, t) in enumerate(R):
        if f != dia:
            for a, b, e in pend:
                fuerza[a] = fuerza.get(a, 0) + k * e; fuerza[b] = fuerza.get(b, 0) - k * e; casa += .002 * e
                n[a] = n.get(a, 0) + 1; n[b] = n.get(b, 0) + 1
            pend, dia = [], f
        if t != temp:
            temp = t; fuerza = {x: s * conserva for x, s in fuerza.items()}
        o[i] = fuerza.get(h, 0) - fuerza.get(v, 0) + casa; minimo[i] = min(n.get(h, 0), n.get(v, 0))
        if np.isfinite(qs):
            pend.append((h, v, float(logit(qs)) - o[i]))
    return o, minimo


def medir_rating(liga, R, prod):
    y, q, t = (np.array([x[i] for x in R], float) for i in (4, 6, 7))
    pm = np.array([prod.get(x[1], np.nan) for x in R], float)
    O = {g: rating(R, *g) for g in REJILLA}; listo = np.isfinite(q) & (O[REJILLA[0]][1] >= 5)
    p, mz = np.full(len(R), np.nan), np.full(len(R), np.nan)
    for s in sorted(set(t)):
        tr, te = listo & (t < s), listo & (t == s)
        if tr.sum() < 700 or not te.sum():
            continue
        mejor = min(REJILLA, key=lambda g: ll(1 / (1 + np.exp(-O[g][0][tr])), y[tr]).mean()); o = O[mejor][0][:, None]
        p[te] = predecir(logistica(o[tr], y[tr]), o[te])
        tr, te = tr & np.isfinite(pm), te & np.isfinite(pm)
        if tr.sum() >= 500 and te.sum():
            X = np.column_stack([logit(np.where(np.isfinite(pm), pm, .5)), o[:, 0]]); mz[te] = predecir(logistica(X[tr], y[tr]), X[te])
    acierto = lambda v, k: 100 * ((v[k] > .5) == (y[k] > .5)).mean()
    k = np.isfinite(p) & (np.isfinite(pm) if prod else True)
    if not k.sum():
        return print("  sin temporadas suficientes")
    print("  acierto: momios pasados %.1f, casa %.1f%s" % (acierto(p, k), acierto(q, k), ", modelo %.1f" % acierto(pm, k) if prod else ""))
    print("  casa contra momios pasados:  ", mejora(ll(p[k], y[k]), ll(q[k], y[k])))
    if prod:
        print("  momios pasados contra modelo:", mejora(ll(pm[k], y[k]), ll(p[k], y[k])))
        k = np.isfinite(mz)
        if k.sum():
            print("  los dos contra el modelo:    ", mejora(ll(pm[k], y[k]), ll(mz[k], y[k])), "| acierto %.1f contra %.1f" % (acierto(mz, k), acierto(pm, k)))


def medir_futbol():
    F = []
    for r in LH._filas("mercado", "futbol_cuotas.csv"):
        c = [LH._f(r.get(x)) for x in ("fd_AvgCH", "fd_AvgCD", "fd_AvgCA")]
        a, b = (LH._f(r.get(x)) if LH._f(r.get(x)) is not None else LH._f(r.get(z)) for x, z in (("fd_FTHG", "fd_HG"), ("fd_FTAG", "fd_AG")))
        if a is None or b is None or any(x is None or x <= 1 for x in c) or not 1 < sum(1 / x for x in c) < 1.25:
            continue
        i = 0 if a > b else 1 if a == b else 2; ps = [1 / x for x in c]
        F.append((r["game_date"], mercado.sin_vig(ps)[i], mercado.sin_vig_shin(ps)[i]))
    F.sort(key=lambda x: x[0]); u = np.ones(len(F))
    print("futbol 1X2 (promedio de cierre)\n  Shin contra proporcional:    ", mejora(ll(np.array([x[1] for x in F]), u), ll(np.array([x[2] for x in F]), u)))


def main():
    if not os.path.exists(os.path.join(io.BASE, "datos", "mercado", "espn_cuotas.csv")):
        sys.exit("Falta la rama datos: no esta datos/mercado/espn_cuotas.csv en %s" % io.BASE)
    prod = {}
    if "--produccion" in sys.argv:
        with open(sys.argv[sys.argv.index("--produccion") + 1], encoding="utf-8") as fh:
            prod = {l: {str(r[1]): r[5] for r in R if r[4] == "Ganador"} for l, R in json.load(fh).items()}
    for liga in ([l for l in LIGAS if l in prod] if prod else LIGAS):
        R = cargar(liga); C = [x for x in R if np.isfinite(x[5]) and np.isfinite(x[6])]
        y, a, b = (np.array([x[i] for x in C]) for i in (4, 5, 6))
        print("%s\n  Shin contra proporcional:    " % liga, mejora(ll(a, y), ll(b, y)))
        for lo, hi in ((.8, .9), (.9, .95), (.95, 1.01)):
            fav = np.maximum(a, 1 - a); k = (fav >= lo) & (fav < hi)
            if k.sum() >= 300:
                gano = np.where(a >= .5, y, 1 - y)
                print("  favorito %2.0f-%3.0f %%: proporcional %.1f, Shin %.1f, gano %.1f (n %d)" % (
                    100 * lo, min(100, 100 * hi), 100 * fav[k].mean(), 100 * np.maximum(b, 1 - b)[k].mean(), 100 * gano[k].mean(), k.sum()))
        medir_rating(liga, R, prod.get(liga, {}))
    if not prod:
        medir_futbol()


if __name__ == "__main__":
    main()
