# -*- coding: utf-8 -*-
"""
utilidades/entrenar_handicap_tenis.py - ajusta el handicap de tenis (nucleo/handicap_tenis.py) y escribe
modelos/handicap_tenis.json. Necesita numpy; no corre en Actions. Repetir una vez al ano, al cerrar la temporada.

Para cada ano Y usa los partidos completos de antes de Y (vida media del peso: 6 anos). Paso 1: minimos cuadrados con castigo de
la diferencia de games contra los RASGOS. Paso 2: una logistica por cada k de P(diferencia > k), en games y en sets.

    cd C:\\Edgeline_repo; $env:EDGELINE_BASE = "C:\\Edgeline_repo"; python utilidades\\entrenar_handicap_tenis.py
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from nucleo import handicap_tenis as H, io

DESDE = {("ATP", 3): 2008, ("ATP", 5): 2008, ("WTA", 3): 2012}
PRIMERO, HL_ANOS, L2_PESO, L2_LOGIT, MIN_TASA = 2018, 6.0, 100.0, 5.0, 0.001


def _logit(Z, y, w):
    b = np.zeros(Z.shape[1]); P = np.eye(len(b)) * L2_LOGIT; P[0, 0] = 0
    for _ in range(15):
        mu = 1 / (1 + np.exp(-np.clip(Z @ b, -30, 30))); v = w * mu * (1 - mu)
        d = np.linalg.solve((Z * v[:, None]).T @ Z + P, Z.T @ (w * (y - mu)) - P @ b); b += d
        if abs(d).max() < 1e-7:
            break
    return b


def _base(e, S):
    return np.c_[np.ones(len(e)), e, e * e, e ** 3, S[:, 0], S[:, 0] * e, S[:, 1], S[:, 2], S[:, 1] * e, S[:, 2] * e]


def entrenar(X, S, games, sets, anos, bo, antes_de):
    q = anos < antes_de; X, S, games, sets = X[q], S[q], games[q], sets[q]; w = 0.5 ** ((antes_de - 1 - anos[q]) / HL_ANOS)
    sd = np.sqrt((X ** 2).mean(0)); A = np.clip(X / sd, -H.TOPE, H.TOPE)
    b = np.linalg.solve((A * w[:, None]).T @ A + np.eye(A.shape[1]) * L2_PESO, A.T @ (w * games)) / (4.0 if bo == 5 else 3.0)
    e = A @ b; Z = np.r_[_base(e, S), _base(-e, S)]; ww = np.r_[w, w] / 2          # cada partido visto desde los dos lados
    red = lambda v: [round(float(u), 5) for u in v]
    def tabla(d):
        d = np.r_[d, -d]; out = []
        while (d > len(out)).mean() > MIN_TASA:
            out.append(red(_logit(Z, (d > len(out)) * 1.0, ww)))
        return out
    return {"n": int(q.sum()), "desv": red(sd), "peso": red(b), "games": tabla(games), "sets": tabla(sets)}


def main():
    filas = H.leer(io.ruta("datos", "tenis.csv")); G = {g: [] for g in DESDE}
    for r, (x, s) in H.recorrer(filas, str(min(DESDE.values()))):
        g = (r["tour"], r["bo"])
        if g in G and int(r["fecha"][:4]) >= DESDE[g]:
            signo = -1 if r["w"] > r["l"] else 1              # orden alfabetico, sin relacion con quien gano
            gano = sum(a > b for a, b in r["sets"])
            G[g].append(([signo * v for v in x], s, signo * sum(a - b for a, b in r["sets"]), signo * (2 * gano - len(r["sets"])), int(r["fecha"][:4])))
    ult = int(filas[-1]["fecha"][:4]); out = {"rasgos": H.RASGOS, "hasta": filas[-1]["fecha"], "grupos": {}}
    for (tour, bo), v in G.items():
        X, S, games, sets, anos = (np.array([a[i] for a in v], dtype=float) for i in range(5))
        d = out["grupos"]["%s_%d" % (tour, bo)] = {str(y): entrenar(X, S, games, sets, anos, bo, y) for y in range(PRIMERO, ult + 2)}
        u = d[str(ult + 1)]; print("%s bo%d: n %d, pesos %s" % (tour, bo, u["n"], dict(zip(H.RASGOS, u["peso"]))))
    ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modelos", "handicap_tenis.json")
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    print("->", ruta)


if __name__ == "__main__":
    main()
