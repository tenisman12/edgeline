# -*- coding: utf-8 -*-
"""
utilidades/medir_handicap_tenis.py - mide el handicap de tenis (nucleo/handicap_tenis.py) con partidos que no vio. Necesita numpy.

Cada partido se predice con la historia anterior a su ronda y con coeficientes entrenados antes de su ano. Compara contra:
  1. tasa historica con que cubre el mejor ranking,  2. lo que se deduce de modelos/tenis.py,
  3. las lineas de handicap capturadas (salida/cuotas_sharp_<ano>.csv), ultima foto antes del inicio.

    cd C:\\Edgeline_repo; $env:EDGELINE_BASE = "C:\\Edgeline_repo"; python utilidades\\medir_handicap_tenis.py [--desde 2022 --hasta 2026]
"""
import argparse, csv, glob, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from modelos import tenis as T
from nucleo import equipos, handicap_tenis as H, io

KM = 23; K = range(-KM, KM + 1)


def vigente(h1, h2, pset, bo):
    """Diferencia de games que se deduce del modelo de siempre: sets con su factor comun y marcador de cada set desde los holds."""
    S = {}
    for primero in (0, 1):
        pr = {(0, 0): 0.5}
        for g in range(12):
            nu = {}
            for (a, b), q in pr.items():
                p = h1 if g % 2 == primero else 1 - h2
                for s, v in (((a + 1, b), q * p), ((a, b + 1), q * (1 - p))):
                    fin = (max(s) == 6 and min(s) <= 4) or max(s) == 7
                    (S if fin else nu)[s] = (S if fin else nu).get(s, 0.0) + v
            pr = nu
        t = min(max(0.5 + 0.35 * (h1 - h2), 0.05), 0.95)
        for s, v in (((7, 6), pr[(6, 6)] * t), ((6, 7), pr[(6, 6)] * (1 - t))):
            S[s] = S.get(s, 0.0) + v
    W, L = np.zeros(2 * KM + 1), np.zeros(2 * KM + 1)
    for (a, b), v in S.items():
        (W if a > b else L)[KM + a - b] += v
    W, L = W / W.sum(), L / L.sum(); need = 3 if bo == 5 else 2; out = np.zeros(2 * KM + 1)
    for d in (-T.D_SET, T.D_SET):
        q = min(max(pset + d, 1e-4), 1 - 1e-4)
        c = np.zeros(2 * KM + 1); c[KM] = 0.5; st = {(0, 0): c}
        while st:
            nu = {}
            for (a, b), P in st.items():
                for s, R in (((a + 1, b), q * np.convolve(P, W, "same")), ((a, b + 1), (1 - q) * np.convolve(P, L, "same"))):
                    if max(s) == need: out += R
                    else: nu[s] = nu.get(s, 0) + R
            st = nu
    return out / out.sum()


def rps(p, m):
    F = np.cumsum(p); return float(sum((F[i] - (k >= m)) ** 2 for i, k in enumerate(K)))


def z(d):
    d = np.asarray(d, float); return d.mean() / d.std(ddof=1) * math.sqrt(len(d)) if len(d) > 2 and d.std() > 0 else 0.0


def cubre(p, L):
    """P(cubre la linea L) sin contar el push."""
    s = sum(p[i] for i, k in enumerate(K) if k + L > 1e-9); n = sum(p[i] for i, k in enumerate(K) if k + L < -1e-9); return s / (s + n)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--desde", type=int, default=2022); ap.add_argument("--hasta", type=int, default=2100)
    ap.add_argument("--sin-casa", action="store_true"); a = ap.parse_args()
    filas = H.leer(io.ruta("datos", "tenis.csv")); car, tot, hist, R = {}, {}, {}, {}
    pred = {id(r): x for r, x in H.recorrer(filas, "2010")}
    i = 0
    while i < len(filas):
        j = i
        while j < len(filas) and (filas[j]["fecha"], filas[j]["ronda"]) == (filas[i]["fecha"], filas[i]["ronda"]):
            j += 1
        for r in filas[i:j]:
            ano = int(r["fecha"][:4]); x = pred.get(id(r)); m = H.coeficientes(r["tour"], r["bo"], ano) if x and a.desde <= ano <= a.hasta else None
            if not m:
                continue
            g = (r["tour"], r["bo"]); s = -1 if r["w"] > r["l"] else 1; j1, j2 = (r["w"], r["l"]) if s == 1 else (r["l"], r["w"])
            x = ([s * v for v in x[0]], x[1]); D, S = H.distribucion(m, x), H.distribucion(m, x, "sets")
            p = np.array([D.get(k, 0.0) for k in K]); mar = s * sum(u - v for u, v in r["sets"]); sm = s * (2 * sum(u > v for u, v in r["sets"]) - len(r["sets"]))
            fav = 1 if x[0][1] >= 0 else -1; h = np.bincount(np.array(hist[g]) + KM, minlength=2 * KM + 1) + 1e-6; h = h / h.sum()
            c1, c2, t = car[j1], car[j2], tot[r["tour"]]
            v = T.predecir({"spw": c1[1] / c1[0], "rpw": c1[3] / c1[2]}, {"spw": c2[1] / c2[0], "rpw": c2[3] / c2[2]}, r["sup"], r["bo"], t[1] / t[0], 22.5,
                           c1[4].get(r["sup"], 1500.0), c2[4].get(r["sup"], 1500.0))
            o = {"r": r, "s": s, "mar": mar, "sm": sm, "p": p, "S": S, "base": h if fav == 1 else h[::-1], "fav": fav, "vig": vigente(v["_h"][0], v["_h"][1], v["_h"][2], r["bo"]),
                 "pv": v["p1"], "pg": H.p_linea(S, 0)[0], "j": (j1, j2)}
            R.setdefault(g, []).append(o)
        for r in filas[i:j]:
            if r["sets"] and all(q for q in r["rank"]):
                hist.setdefault((r["tour"], r["bo"]), []).append((1 if r["rank"][0] <= r["rank"][1] else -1) * sum(u - v for u, v in r["sets"]))
            if r["saque"]:
                q = r["saque"]; cw, cl = (car.setdefault(n, [0.0, 0.0, 0.0, 0.0, {}]) for n in (r["w"], r["l"]))
                for c, (n1, g1, n2, g2) in ((cw, q), (cl, q[2:] + q[:2])):
                    c[0] += n1; c[1] += g1; c[2] += n2; c[3] += n2 - g2
                ew, el = cw[4].get(r["sup"], 1500.0), cl[4].get(r["sup"], 1500.0); d = 24 * (1 - 1 / (1 + 10 ** ((el - ew) / 400)))
                cw[4][r["sup"]] = ew + d; cl[4][r["sup"]] = el - d
                t = tot.setdefault(r["tour"], [0.0, 0.0]); t[0] += q[0] + q[2]; t[1] += q[1] + q[3]
        i = j
    for g, V in sorted(R.items()):
        q = {k: np.array([rps(o[k], o["mar"]) for o in V]) for k in ("p", "vig", "base")}; n = len(V); h = n // 2
        print("\n%s al mejor de %d | n %d (%s a %s)" % (g[0], g[1], n, V[0]["r"]["fecha"], V[-1]["r"]["fecha"]))
        print("  RPS diferencia de games: tasa historica %.4f | vigente %.4f | nuevo %.4f" % (q["base"].mean(), q["vig"].mean(), q["p"].mean()))
        for k, nom in (("base", "tasa historica"), ("vig", "vigente")):
            d = q[k] - q["p"]; print("    contra %-15s z %6.2f | mitades %+.4f / %+.4f | por ano %s" % (nom, z(d), d[:h].mean(), d[h:].mean(),
                  " ".join("%d %+.3f" % (y, np.mean([u for u, o in zip(d, V) if o["r"]["fecha"][:4] == str(y)])) for y in sorted({int(o["r"]["fecha"][:4]) for o in V}))))
        me = {k: [abs(sum(u * w for u, w in zip(o[k], K)) - o["mar"]) for o in V] for k in ("p", "vig")}
        print("  MAE de la diferencia: vigente %.3f | nuevo %.3f | sesgo del favorito %+.3f" % (np.mean(me["vig"]), np.mean(me["p"]),
              np.mean([o["fav"] * (sum(u * w for u, w in zip(o["p"], K)) - o["mar"]) for o in V])))
        for L in ((-1.5, -3.5, -5.5) if g[1] == 3 else (-3.5, -6.5, -9.5)):      # el mejor ranking da L games
            pp = np.array([cubre(o["p"][::o["fav"]], L) for o in V]); pv = np.array([cubre(o["vig"][::o["fav"]], L) for o in V]); y = np.array([o["fav"] * o["mar"] + L > 0 for o in V]) * 1.0
            pb = np.array([cubre(o["base"][::o["fav"]], L) for o in V])
            print("  mejor ranking %+.1f games: Brier base %.4f vigente %.4f nuevo %.4f (z %.1f) | acierto %.1f %% (vigente %.1f, base %.1f) | p media %.3f real %.3f" % (
                  L, ((pb - y) ** 2).mean(), ((pv - y) ** 2).mean(), ((pp - y) ** 2).mean(), z((pb - y) ** 2 - (pp - y) ** 2), 100 * ((pp > .5) == y).mean(), 100 * ((pv > .5) == y).mean(), 100 * ((pb > .5) == y).mean(), pp.mean(), y.mean()))
        for L in ((-1.5,) if g[1] == 3 else (-1.5, -2.5)):
            pp = np.array([sum(v for k, v in o["S"].items() if k * o["fav"] + L > 0) for o in V]); y = np.array([o["fav"] * o["sm"] + L > 0 for o in V]) * 1.0; b = y.mean()
            print("  mejor ranking %+.1f sets:  Brier base %.4f nuevo %.4f (z %.1f) | acierto %.1f %% | p media %.3f real %.3f" % (L, b * (1 - b), ((pp - y) ** 2).mean(), z((b - y) ** 2 - (pp - y) ** 2), 100 * ((pp > .5) == y).mean(), pp.mean(), b))
        y = np.array([o["mar"] is not None and o["sm"] > 0 for o in V]) * 1.0; a1, a2 = np.array([o["pv"] for o in V]), np.array([o["pg"] for o in V])
        print("  ganador: Brier vigente %.4f nuevo %.4f (z %.1f) | acierto %.1f -> %.1f %%" % (((a1 - y) ** 2).mean(), ((a2 - y) ** 2).mean(), z((a1 - y) ** 2 - (a2 - y) ** 2), 100 * ((a1 > .5) == y).mean(), 100 * ((a2 > .5) == y).mean()))
        # calibracion del lado que elige a -3.5 / +3.5 desde los dos lados
        pr = np.array([cubre(o["p"], L) for o in V for L in (-3.5, 3.5)]); y = np.array([o["mar"] + L > 0 for o in V for L in (-3.5, 3.5)]) * 1.0
        print("  calibracion a -3.5/+3.5: " + " | ".join("%d-%d %%: dice %.1f sale %.1f (n %d)" % (100 * u, 100 * u + 10, 100 * pr[(pr >= u) & (pr < u + .1)].mean(), 100 * y[(pr >= u) & (pr < u + .1)].mean(), ((pr >= u) & (pr < u + .1)).sum())
              for u in np.arange(0, 1, .1) if ((pr >= u) & (pr < u + .1)).sum() > 30))
    if not a.sin_casa:
        contra_casa(R)


def contra_casa(R):
    """Lineas de handicap de Pinnacle o consenso: probabilidad sin margen contra la del modelo, mismo partido y misma linea."""
    F = {}
    for ruta in sorted(glob.glob(io.ruta("salida", "cuotas_sharp_*.csv"))):
        with open(ruta, encoding="utf-8-sig", newline="") as fh:
            for q in csv.DictReader(fh):
                if q["sport"].startswith("tennis") and q["mercado"] in ("spreads", "h2h") and q["ts_utc"] < q["commence_time"]:
                    F.setdefault((q["event_id"], q["mercado"]), {}).setdefault(q["ts_utc"], {})[q["lado"]] = q
    partidos = [(g, o) for g, V in R.items() for o in V if o["r"]["fecha"] >= "20260925"]
    emp = equipos.EmparejadorJugadores(sorted({n for _, o in partidos for n in o["j"]})); idx = {}
    for g, o in partidos:
        idx.setdefault((g[0], frozenset(o["j"])), []).append(o)
    out, vistos, sin = [], 0, 0
    for (ev, mk), fotos in F.items():
        if mk != "spreads":
            continue
        q = fotos[max(fotos)]; vistos += 1
        if "home" not in q or q["home"]["linea"] in ("", None):
            sin += 1; continue
        f = q["home"]; h, w = emp.buscar(f["home"])[0], emp.buscar(f["away"])[0]
        c = [o for o in idx.get(("ATP" if "_atp_" in f["sport"] else "WTA", frozenset((h, w))), [])]
        if len(c) != 1:
            sin += 1; continue
        o = c[0]; L = float(f["linea"]); lado = 1 if o["j"][0] == h else -1; mar = lado * o["mar"]
        if mar + L == 0:
            continue
        gan = F.get((ev, "h2h")); gan = gan[max(gan)] if gan else {}
        out.append({"tour": o["r"]["tour"], "fecha": f["commence_time"], "fuente": f["fuente"], "L": L, "y": 1.0 * (mar + L > 0), "pc": float(f["p_sharp"]), "pm": cubre(o["p"][::lado], L), "pv": cubre(o["vig"][::lado], L),
                    "cuotas": [q[x]["mejor_cuota"] if x in q else None for x in ("home", "away")], "mu": sum(k * v for k, v in zip(K, o["p"][::lado])), "mar": mar})
    out.sort(key=lambda o: o["fecha"])
    print("\nCONTRA LA CASA (handicap de games, ultima foto antes del inicio): %d partidos con linea, %d casados con resultado, %d sin casar" % (vistos, len(out), sin))
    for nom, S in (("todos", out), ("Pinnacle", [o for o in out if o["fuente"] == "pinnacle"]), ("consenso", [o for o in out if o["fuente"] != "pinnacle"]),
                   ("ATP", [o for o in out if o["tour"] == "ATP"]), ("WTA", [o for o in out if o["tour"] == "WTA"])):
        if len(S) < 10:
            continue
        y, pc, pm, pv = (np.array([o[k] for o in S]) for k in ("y", "pc", "pm", "pv")); ll = lambda p: -np.log(np.where(y == 1, p, 1 - p))
        lado = pm >= pc; ac = np.where(lado, y, 1 - y)
        print("  %-9s n %3d | Brier casa %.4f, nuevo %.4f, vigente %.4f | log loss casa - nuevo %+.4f (z %.2f) | el lado que prefiere el modelo cubre %.1f %% (z contra 50 %%: %.2f) | MAE linea %.2f, modelo %.2f" % (
              nom, len(S), ((pc - y) ** 2).mean(), ((pm - y) ** 2).mean(), ((pv - y) ** 2).mean(), (ll(pc) - ll(pm)).mean(), z(ll(pc) - ll(pm)), 100 * ac.mean(), (ac.mean() - .5) * 2 * math.sqrt(len(S)),
              np.mean([abs(-o["L"] - o["mar"]) for o in S]), np.mean([abs(o["mu"] - o["mar"]) for o in S])))
    dec = lambda c: 1 + (float(c) / 100 if float(c) > 0 else 100 / -float(c))
    for u in (0.0, 0.03, 0.05, 0.08):
        g = []
        for o in out:
            for p, c, y in ((o["pm"], o["cuotas"][0], o["y"]), (1 - o["pm"], o["cuotas"][1], 1 - o["y"])):
                if c not in (None, "") and p * dec(c) - 1 > u:
                    g.append(dec(c) - 1 if y else -1.0)
        if g:
            print("  apostar con EV del modelo > %.0f %%: n %d, aciertos %d, %+.2f u, ROI %+.1f %% (z %.2f)" % (100 * u, len(g), sum(v > 0 for v in g), sum(g), 100 * np.mean(g), z(g)))


if __name__ == "__main__":
    main()
