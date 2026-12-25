# -*- coding: utf-8 -*-
"""
utilidades/entrenar_breaks_tenis.py - ajusta el modelo de breaks de tenis (nucleo/breaks_tenis.py) y escribe
modelos/breaks_tenis.json. Necesita numpy; no corre en Actions. Repetir una vez al ano, al cerrar la temporada.

Para cada ano Y ajusta con los partidos completos de antes de Y (vida media del peso: 6 anos): logistica del numero de sets y,
por numero de sets, regresion de Poisson y dispersion COM-Poisson. Castigo L2 = 300 sobre rasgos estandarizados.

    cd C:\\Edgeline_repo; $env:EDGELINE_BASE = "C:\\Edgeline_repo"; python utilidades\\entrenar_breaks_tenis.py
"""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from nucleo import breaks_tenis as B, io

L2, HL_ANOS = 300.0, 6.0
DESDE = {"ATP": 2008, "WTA": 2016}
GRUPOS = (("ATP", 3), ("ATP", 5), ("WTA", 3))
PRIMERO = 2022
KK = np.arange(B.KMAX + 1)
LF = np.array(B._LF)


def _ajustar(Z, y, w, tipo):
    """Newton con castigo; Z ya trae la columna de unos."""
    b = np.zeros(Z.shape[1]); P = np.eye(len(b)) * L2; P[0, 0] = 0
    if tipo == "poisson":
        b[0] = math.log(np.average(y, weights=w))
    for _ in range(25):
        e = Z @ b
        mu = np.exp(e) if tipo == "poisson" else 1 / (1 + np.exp(-e))
        v = mu if tipo == "poisson" else mu * (1 - mu)
        d = np.linalg.solve((Z * (w * v)[:, None]).T @ Z + P, Z.T @ (w * (y - mu)) - P @ b)
        b += d
        if abs(d).max() < 1e-8:
            break
    return b


def _perdida(mu, y, nu):
    ll = nu * np.log(np.clip(mu + (nu - 1) / (2 * nu), 0.05, None))
    for _ in range(8):
        lp = KK * ll[:, None] - nu * LF; p = np.exp(lp - lp.max(1, keepdims=True)); p /= p.sum(1, keepdims=True)
        m = p @ KK; ll = ll + np.clip((mu - m) / (p @ KK ** 2 - m * m), -1, 1)
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-9, None)).mean()


def _dispersion(mu, y):
    """nu de maxima verosimilitud en [0.5, 3.5] por seccion aurea, con hasta 5,000 partidos."""
    s = np.random.default_rng(0).permutation(len(y))[:5000]; mu, y = mu[s], y[s]
    r = (5 ** 0.5 - 1) / 2; a, b = 0.5, 3.5
    c, d = b - r * (b - a), a + r * (b - a); fc, fd = _perdida(mu, y, c), _perdida(mu, y, d)
    while b - a > 0.01:
        if fc < fd:
            b, d, fd = d, c, fc; c = b - r * (b - a); fc = _perdida(mu, y, c)
        else:
            a, c, fc = c, d, fd; d = a + r * (b - a); fd = _perdida(mu, y, d)
    return (a + b) / 2


def entrenar(X, y, n, anos, bo, antes_de):
    q = anos < antes_de; X, y, n = X[q], y[q], n[q]; w = 0.5 ** ((antes_de - 1 - anos[q]) / HL_ANOS)
    m, s = X.mean(0), X.std(0); s[s < 1e-6] = 1.0            # rasgo constante en el grupo (Grand Slam en ATP al mejor de 3)
    Z = np.c_[np.ones(len(X)), (X - m) / s]; need = 3 if bo == 5 else 2
    sets = [_ajustar(Z, (n > need) * 1.0, w, "logit")]
    if bo == 5:
        t = n > 3; sets.append(_ajustar(Z[t], (n[t] == 5) * 1.0, w[t], "logit"))
    conteo = []
    for k in range(need, bo + 1):
        t = n == k; b = _ajustar(Z[t], y[t] * 1.0, w[t], "poisson")
        conteo.append({"b": [round(v, 6) for v in b], "nu": round(_dispersion(np.exp(Z[t] @ b), y[t]), 4)})
    red = lambda v: [round(float(u), 6) for u in v]
    return {"n": int(q.sum()), "media": red(m), "desv": red(s), "min": red(X.min(0)), "max": red(X.max(0)),
            "sets": [red(b) for b in sets], "conteo": conteo}


def main():
    filas = B.leer(io.ruta("datos", "tenis.csv")); G = {g: [] for g in GRUPOS}
    for r, x in B.recorrer(filas, str(min(DESDE.values()))):
        g = (r["tour"], r["bo"])
        if g in G and int(r["fecha"][:4]) >= DESDE[g[0]] and r["breaks"] is not None and r["games"] >= 12:
            ns = min(max(r["sets"], 3 if r["bo"] == 5 else 2), r["bo"])
            G[g].append((x, r["breaks"], ns, int(r["fecha"][:4])))
    ult = int(filas[-1]["fecha"][:4]); out = {"rasgos": B.RASGOS, "hasta": filas[-1]["fecha"], "grupos": {}}
    for (tour, bo), v in G.items():
        X = np.array([a[0] for a in v]); y, n, anos = (np.array([a[i] for a in v]) for i in (1, 2, 3))
        d = out["grupos"]["%s_%d" % (tour, bo)] = {}
        for ano in range(PRIMERO, ult + 2):
            d[str(ano)] = entrenar(X, y, n, anos, bo, ano)
        u = d[str(ult + 1)]; print("%s bo%d: n %d, nu %s" % (tour, bo, u["n"], [c["nu"] for c in u["conteo"]]))
    ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modelos", "breaks_tenis.json")
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    print("->", ruta)


if __name__ == "__main__":
    main()
