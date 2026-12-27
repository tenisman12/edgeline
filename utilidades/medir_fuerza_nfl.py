# -*- coding: utf-8 -*-
"""
Mide nucleo/fuerza_nfl.py temporada por temporada (los pesos de cada una salen solo de las anteriores) contra la casa, contra
modelos/americano.py y contra el motor de puntos, en los MISMOS partidos. Con --guardar escribe modelos/fuerza_nfl.json con
los pesos ajustados hasta la temporada anterior. Baja de nflverse los partidos desde 2012 y el EPA desde 2014. Usa numpy, fuera de Actions.

    python utilidades/medir_fuerza_nfl.py [--guardar]
"""
import argparse, csv, datetime as dt, io as _io, json, math, os, sys, tempfile, urllib.request

import numpy as np

CODIGO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CODIGO); sys.path.insert(0, os.path.join(CODIGO, "utilidades"))
from nucleo import fuerza_nfl as F, motor_puntos as MP  # noqa: E402

URL = "https://github.com/nflverse/nflverse-data/releases/download/"
CACHE = os.path.join(tempfile.gettempdir(), "edgeline_nflverse")
PRUEBA = 2019
F.resolver = lambda A, b: np.linalg.solve(np.array(A), np.array(b)).tolist()


def bajar(ruta):
    os.makedirs(CACHE, exist_ok=True); p = os.path.join(CACHE, os.path.basename(ruta))
    if not os.path.exists(p):
        urllib.request.urlretrieve(URL + ruta, p)
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def ajustar(X, y, castigo=20.0):
    sd = X.std(0) + 1e-9; Z = X / sd
    return np.linalg.solve(Z.T @ Z + castigo * np.eye(X.shape[1]), Z.T @ y) / sd


def nv(h, a):
    i = lambda m: -m / (100 - m) if m < 0 else 100 / (100 + m)
    return i(h) / (i(h) + i(a))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--guardar", action="store_true"); arg = ap.parse_args()
    filas = [r for r in bajar("schedules/games.csv") if int(r["season"]) >= 2012]
    hoy = max(int(r["season"]) for r in filas if r["home_score"])
    epa = {}
    for y in range(2014, hoy + 1):
        for r in bajar("stats_team/stats_team_week_%d.csv" % y):
            epa[(r["game_id"], F.equipo(r["team"]))] = (F._f(r["passing_epa"]) or 0) + (F._f(r["rushing_epa"]) or 0)
    G = F.armar(filas, epa); L = {r["game_id"]: r for r in filas}
    por = {}
    for g in G:
        if g["season"] >= 2015 and g["real"] is not None:
            por.setdefault((g["season"], g["t"]), []).append(g)
    P = []
    for (s, t), gs in sorted(por.items()):
        C = [F.calificar(G, t, s, c) for c in F.CAL]
        if all(C):
            P += [(g, [F.margen(c, g["h"], g["a"], g["qh"], g["qa"], g["neutral"]) for c in C]) for g in gs]
    X = np.array([p[1] for p in P]); y = np.array([p[0]["real"] for p in P]); S = np.array([p[0]["season"] for p in P])
    pred = {}; resid = []
    for s in range(2018, hoy + 1):
        w = ajustar(X[S < s], y[S < s]); m = X[S == s] @ w
        if s >= PRUEBA:
            sd = float(np.std(np.concatenate(resid)))
            for i, v in zip(np.where(S == s)[0], m):
                pred[P[i][0]["id"]] = (v, F.cdf(v / sd))
        resid.append(y[S == s] - m)
    if arg.guardar:
        w = ajustar(X[S < hoy], y[S < hoy]); sd = float(np.std(np.concatenate(resid[:-1])))
        with open(os.path.join(CODIGO, "modelos", "fuerza_nfl.json"), "w", encoding="utf-8") as fh:
            json.dump({"generado": dt.date.today().isoformat(), "fuente": "utilidades/medir_fuerza_nfl.py --guardar",
                       "entrenado": "2015-%d, n %d" % (hoy - 1, int((S < hoy).sum())),
                       "pesos": {c[0]: round(float(v), 4) for c, v in zip(F.CAL, w)}, "sd": round(sd, 3)}, fh, indent=1)
    import medir_capa_nfl_ganador as MC
    am = {r["id"]: r["p0"] for r in MC.predicciones()}
    c = MP.cfg_liga("nfl"); pr = MP.correr(MP.juegos("NFL"), c["parametros"])
    pr = pr[0] if isinstance(pr, tuple) else pr
    mo = {k: F.cdf((v[0] - v[1]) / c["sd_m"]) for k, v in pr.items()}
    R = []
    for g, _ in P:
        x = L[g["id"]]
        if g["id"] in pred and g["real"] != 0 and x["home_moneyline"] and g["id"] in am and g["id"] in mo:
            R.append((g["season"], g["real"] > 0, {"casa": nv(float(x["home_moneyline"]), float(x["away_moneyline"])),
                      "fuerza": pred[g["id"]][1], "americano": am[g["id"]], "motor": mo[g["id"]]},
                      pred[g["id"]][0], g["real"], float(x["spread_line"])))
    ll = lambda p, w: -math.log(max(p if w else 1 - p, 1e-6))
    out = {"n": len(R), "temporadas": "%d-%d" % (PRUEBA, hoy), "modelos": {}, "por_temporada": {}}
    for k in ("casa", "fuerza", "motor", "americano"):
        out["modelos"][k] = {"acierto": round(float(np.mean([(r[2][k] > .5) == r[1] for r in R])), 4),
                             "log_loss": round(float(np.mean([ll(r[2][k], r[1]) for r in R])), 5)}
    for k in ("casa", "motor", "americano"):
        for nom, sel in (("todo", R), ("mitad 1", R[:len(R) // 2]), ("mitad 2", R[len(R) // 2:])):
            d = np.array([ll(r[2][k], r[1]) - ll(r[2]["fuerza"], r[1]) for r in sel])
            out["modelos"][k]["fuerza_mejora_" + nom.replace(" ", "")] = {"milesimas": round(1000 * float(d.mean()), 2),
                                                                         "z": round(float(d.mean() / d.std() * len(d) ** .5), 2)}
    for s in range(PRUEBA, hoy + 1):
        out["por_temporada"][s] = dict(n=sum(r[0] == s for r in R), **{k: round(float(np.mean([(r[2][k] > .5) == r[1] for r in R if r[0] == s])), 3)
                                                                      for k in ("casa", "fuerza", "motor", "americano")})
    a = [(r[3] > r[5]) == (r[4] > r[5]) for r in R if r[4] != r[5]]
    out["spread_en_la_linea"] = {"n": len(a), "acierto": round(float(np.mean(a)), 4)}
    b = [(abs(r[3] - r[5]), (r[3] > r[5]) == (r[4] > r[5])) for r in R if r[4] != r[5]]
    for u in (2, 3, 4):
        z = [q for d, q in b if d >= u]; out["spread_en_la_linea"]["dif_%d+" % u] = {"n": len(z), "acierto": round(float(np.mean(z)), 4)}
    with open(os.path.join(CODIGO, "trabajo", "minar", "2026-12-27_fuerza_nfl.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
