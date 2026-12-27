# -*- coding: utf-8 -*-
"""
utilidades/minar_osciladores_afinados.py - osciladores actuales contra afinados, solos, sobre el modelo y sobre la casa.
Hipotesis y resultados: trabajo/minar/2026-12-27_osciladores_afinados.md. Necesita numpy, pandas, scipy, scikit-learn y numba
(solo medicion, fuera de Actions). LMP usa utilidades/minar_bayes_lmp.py (rama bayes-jerarquico-lmp) como modelo base.

    cd C:\\Edgeline_repo
    $env:EDGELINE_BASE = "C:\\Edgeline_repo"
    python utilidades\\minar_osciladores_afinados.py --ligas lmp nfl nba nhl mlb
"""
import argparse, json, math, os, sys
from collections import defaultdict
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "utilidades"))
from nucleo import io, lineas_hist as LH  # noqa: E402

BASE_N = {"lmp": 60, "mlb": 60, "nhl": 40, "nba": 40, "nfl": 17}
PIT = {"lmp": 1.83, "mlb": 1.83, "nhl": 1.93, "nba": 14.0, "nfl": 2.37}
K_ELO = {"lmp": 6, "mlb": 6, "nhl": 8, "nba": 20, "nfl": 20}
HFA = {"lmp": 24, "mlb": 24, "nhl": 30, "nba": 60, "nfl": 45}
MEM = {"lmp": 30, "mlb": 40, "nhl": 30, "nba": 25, "nfl": 10}      # memoria (juegos) de ataque / defensa


def lg(p): p = np.clip(p, 1e-5, 1 - 1e-5); return np.log(p / (1 - p))
def sg(x): return 1 / (1 + np.exp(-np.clip(x, -30, 30)))
def ll(p, y): p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def par(d):
    d = np.asarray(d, float); n = len(d); h = n // 2
    if n < 50: return dict(n=n)
    return dict(n=n, mejora=round(float(1000 * d.mean()), 2), z=round(float(d.mean() / (d.std(ddof=1) or 1e-9) * n ** .5), 2),
                mitades=[round(float(1000 * d[:h].mean()), 2), round(float(1000 * d[h:].mean()), 2)])


# ------------------------------------------------------------------ datos: g con fecha, s (temporada), h, a, gh, ga, p_mod, t_mod, q, lin, qo
def leer_generico(liga):
    J = {}
    for r in io.cargar_juegos({"nba": "nba", "nhl": "hockey", "mlb": "beisbol"}[liga], liga):
        if str(r.get("is_home")) in ("1", "1.0", "True"): J[r["gamePk"]] = r
    c = {"nba": "points", "nhl": "goals", "mlb": "runs"}[liga]; L = LH.cargar(liga); F = []
    for gp, r in J.items():
        try: x, y = float(r[c]), float(r[c + "_opp"])
        except (TypeError, ValueError): continue
        f = r["game_date"][:10]; m = L.get(gp, f, r["team"], r["opp"]) or {}
        F.append((gp, f, int(f[:4]) - (0 if liga == "mlb" or int(f[5:7]) >= 8 else 1), r["team"], r["opp"], x, y, m.get("q_home"), m.get("total"), m.get("q_over")))
    g = pd.DataFrame(F, columns=["gp", "fecha", "s", "h", "a", "gh", "ga", "q", "lin", "qo"])
    g["fecha"] = pd.to_datetime(g.fecha); return g.sort_values(["fecha", "gp"]).reset_index(drop=True)


def leer_nfl():
    import medir_fuerza_nfl as M
    from nucleo import fuerza_nfl as F, motor_puntos as MP
    filas = [r for r in M.bajar("schedules/games.csv") if int(r["season"]) >= 2012 and r["home_score"]]
    epa = {}
    for y in range(2014, 2027):
        for r in M.bajar("stats_team/stats_team_week_%d.csv" % y):
            epa[(r["game_id"], F.equipo(r["team"]))] = (F._f(r["passing_epa"]) or 0) + (F._f(r["rushing_epa"]) or 0)
    G = F.armar(filas, epa); L = {r["game_id"]: r for r in filas}; por = defaultdict(list)
    for x in G:
        if x["season"] >= 2015: por[(x["season"], x["t"])].append(x)
    P = []
    for (s, t), gs in sorted(por.items()):
        C = [F.calificar(G, t, s, c) for c in F.CAL]
        if all(C): P += [(x["id"], s, x["real"], [F.margen(c, x["h"], x["a"], x["qh"], x["qa"], x["neutral"]) for c in C]) for x in gs]
    X = np.array([p[3] for p in P]); y = np.array([p[2] for p in P]); S = np.array([p[1] for p in P]); pm = {}
    for s in range(2017, S.max() + 1):
        w = M.ajustar(X[S < s], y[S < s]); sd = np.std(y[S < s] - X[S < s] @ w)
        for i in np.where(S == s)[0]: pm[P[i][0]] = F.cdf(float(X[i] @ w) / sd)
    mo = MP.correr(MP.juegos("NFL"), MP.cfg_liga("nfl")["parametros"]); mo = mo[0] if isinstance(mo, tuple) else mo
    f = lambda v: F._f(v)
    g = pd.DataFrame([(x["id"], x["f"], x["season"], x["h"], x["a"], f(L[x["id"]]["home_score"]), f(L[x["id"]]["away_score"]),
                       LH.sin_vig(L[x["id"]]["home_moneyline"], L[x["id"]]["away_moneyline"]), f(L[x["id"]]["total_line"]),
                       LH.sin_vig(L[x["id"]]["over_odds"], L[x["id"]]["under_odds"]) or (.5 if L[x["id"]]["total_line"] else None),
                       pm.get(x["id"]), sum(mo[x["id"]][:2]) if x["id"] in mo else None) for x in G],
                     columns=["gp", "fecha", "s", "h", "a", "gh", "ga", "q", "lin", "qo", "p_mod", "t_mod"])
    g["fecha"] = pd.to_datetime(g.fecha); return g.sort_values(["fecha", "gp"]).reset_index(drop=True)


def leer_lmp():
    import multiprocessing as mp, minar_bayes_lmp as B
    b, L = B.cargar(os.path.join(REPO, "trabajo", "datos", "datos")); D = B.Datos(b, B.rasgos(b, L)); T = b.temp_.values
    S = list(range(2016, T.max() + 1)); corte = {s: int(np.argmax(T == s)) for s in S}; i15 = int(np.argmax(T == 2015)); B._D = D
    with mp.get_context("fork").Pool(4) as P: TH = dict(zip(S, P.starmap(B._aj, [(corte[s], i15 // 2) for s in S], chunksize=1)))
    p, t = np.full(len(b), np.nan), np.full(len(b), np.nan); tr = []
    for s in S:
        fin = corte.get(s + 1, len(b)); o = D.correr(["parque", "abridor", "bullpen", "clima"], TH[s], fin)[0]
        tr += [(j, o[j], math.exp(TH[s][7])) for j in range(corte[s], fin)]
    with mp.get_context("fork").Pool(4) as P: R = P.starmap(B.dist, [x[1:] for x in tr], chunksize=100)
    for (j, _, _), (a, Q) in zip(tr, R): p[j], t[j] = a, Q @ np.arange(81)
    q = B.cuotas(b); im = lambda x, y: (1 / x) / (1 / x + 1 / y)
    return pd.DataFrame(dict(gp=b.gp, fecha=b.fecha, s=b.temp_, h=b.h, a=b.a, gh=b.rh.astype(float), ga=b.ra.astype(float), q=im(q.ml_h, q.ml_a),
                             lin=q.lin, qo=im(q.co, q.cu), p_mod=p, t_mod=t)), dict(co=q.co.values, cu=q.cu.values, ch=q.ml_h.values, ca=q.ml_a.values)


# ------------------------------------------------------------------ fuerza as-of (rival y base generica)
def fuerza(g, liga):
    n = len(g); E = np.full((n, 2), np.nan); el = np.zeros((n, 2)); at, de, elo = defaultdict(float), defaultdict(float), defaultdict(lambda: 1500.)
    sea = {}; m = [np.nanmean(g.gh[:200]), np.nanmean(g.ga[:200])]; k = 1 / MEM[liga]; pend = []; dia = None
    for i, r in enumerate(g.itertuples()):
        if r.fecha != dia:
            for j, h, a, x, y in pend:
                dh, da = x - E[j, 0], y - E[j, 1]
                at[h] += k * dh; de[a] += k * dh; at[a] += k * da; de[h] += k * da
                m[0] += .002 * (x - m[0]); m[1] += .002 * (y - m[1])
                w = K_ELO[liga] * ((1. if x > y else .5 if x == y else 0.) - sg((el[j, 0] + HFA[liga] - el[j, 1]) * math.log(10) / 400)); elo[h] += w; elo[a] -= w
            pend, dia = [], r.fecha
        for e in (r.h, r.a):
            if sea.get(e, r.s) != r.s: at[e] *= .6; de[e] *= .6; elo[e] = 1500 + .7 * (elo[e] - 1500)
            sea[e] = r.s
        E[i] = m[0] + at[r.h] + de[r.a], m[1] + at[r.a] + de[r.h]; el[i] = elo[r.h], elo[r.a]
        pend.append((i, r.h, r.a, r.gh, r.ga))
    return E, el


# ------------------------------------------------------------------ osciladores
def ema(x, n):
    k = 2 / (n + 1); o = np.zeros(len(x)); e = x[0] if len(x) else 0.
    for i, v in enumerate(x): e = v * k + e * (1 - k); o[i] = e
    return o


def osciladores(g, E, el, liga, version, rec=None, nb=None):
    """-> {nombre: matriz n x 2 (local, visita)} con juegos de fechas anteriores."""
    nb = nb or BASE_N[liga]; largo = rec or (10 if version == "actual" or liga != "nfl" else 5); corto = max(3, largo // 2); n = len(g); O = {}
    mad = 1.0 * np.nanstd(g.gh - g.ga)
    H, A = g.h.values, g.a.values; fe = g.fecha.values.astype("datetime64[D]").astype(int); S = g.s.values; GH, GA = g.gh.values, g.ga.values
    lin = np.nanmean(GH + GA)
    for e in sorted(set(H) | set(A)):
        ix = np.where((H == e) | (A == e))[0]; loc = H[ix] == e; f = np.where(loc, GH[ix], GA[ix]); c = np.where(loc, GA[ix], GH[ix])
        ef = np.where(loc, E[ix, 0], E[ix, 1]); ec = np.where(loc, E[ix, 1], E[ix, 0]); w = np.where(f > c, 1., np.where(f == c, .5, 0.))
        el_ = np.where(loc, el[ix, 0], el[ix, 1]); d = f - c; dd = d
        if version == "rival": w = w - sg(1.7 * (ef - ec) / mad); d = d - (ef - ec); f_, c_ = f - ef, c - ec
        else: f_, c_ = f, c
        ov = (f + c > lin) * 1.
        cs = {k: np.r_[0, np.cumsum(v)] for k, v in dict(w=w, f=f_, c=c_, d=d, ov=ov, pf=f, pc=c, wr=np.where(f > c, 1., np.where(f == c, .5, 0.)), up=np.maximum(d, 0), dn=np.maximum(-d, 0)).items()}
        c2 = {k: np.r_[0, np.cumsum(v ** 2)] for k, v in dict(w=w, f=f_, c=c_, d=d, ov=ov).items()}
        mc = ema(d, 5) - ema(d, 20); hist = np.r_[0, mc - ema(mc, 9)]
        i = np.searchsorted(fe[ix], fe[ix], "left"); ini = np.searchsorted(S[ix], S[ix], "left")        # juegos ya cerrados; inicio de temporada
        md = lambda k, a, b: (cs[k][b] - cs[k][a]) / np.maximum(b - a, 1)
        F = {}
        if version == "actual":
            a10, a5 = np.maximum(i - largo, 0), np.maximum(i - corto, 0); hay = i - ini >= 5
            a10, a5 = np.where(hay, np.maximum(a10, ini), a10), np.where(hay, np.maximum(a5, ini), a5); b0 = np.maximum(i - nb, 0)
            F["forma"] = md("w", a10, i) - md("w", b0, i)
            for k, v in (("ataque", "f"), ("defensa", "c")): F[k] = md(v, a10, i) / np.maximum(md(v, b0, i), .3) - 1
            F["dif5"] = md("d", a5, i) - md("d", b0, i); F["dif10"] = md("d", a10, i) - md("d", b0, i); F["ou"] = md("ov", a10, i) - md("ov", b0, i)
            F["macd"] = hist[i]
        else:
            a10, a5 = np.maximum(i - largo, 0), np.maximum(i - corto, 0)
            def z(k, a):
                b0 = np.maximum(a - nb, 0); nr, nn = i - a, a - b0; mb = md(k, b0, a); v = np.maximum((c2[k][a] - c2[k][b0]) / np.maximum(nn, 1) - mb ** 2, 0)
                gl = np.var({"w": w, "f": f_, "c": c_, "d": d, "ov": ov}[k][:max(20, len(f) // 4)]); v = (v * nn + 20 * gl) / (nn + 20)
                return np.clip((md(k, a, i) - mb) / np.sqrt(np.maximum(v, 1e-6) * (1 / np.maximum(nr, 1) + 1 / np.maximum(nn, 1))), -3, 3)
            F = {"forma": z("w", a10), "ataque": z("f", a10), "defensa": z("c", a10), "dif5": z("d", a5), "dif10": z("d", a10), "ou": z("ov", a10)}
            F["macd"] = np.clip(hist[i] / (np.std(d[:max(20, len(d) // 4)]) or 1) * 4, -3, 3)
        a10 = np.maximum(i - largo, 0); up, dn = md("up", a10, i), md("dn", a10, i); F["rsi"] = np.where(up + dn > 0, up / np.maximum(up + dn, 1e-9), .5) - .5
        b0 = np.maximum(i - nb, 0); x, y = np.maximum(md("pf", b0, i), .1) ** PIT[liga], np.maximum(md("pc", b0, i), .1) ** PIT[liga]
        F["res_pit"] = md("wr", b0, i) - x / (x + y)
        j10 = np.maximum(np.arange(len(ix)) - 10, 0); F["elo_mom"] = (el_ - el_[j10]) / 25
        r14 = np.array([(el_[max(0, j - 13):j + 1].min(), el_[max(0, j - 13):j + 1].max()) for j in range(len(ix))])
        F["estoc"] = np.where(r14[:, 1] > r14[:, 0], (el_ - r14[:, 0]) / np.maximum(r14[:, 1] - r14[:, 0], 1e-9), .5) - .5
        ok = i >= largo + 10
        for k, v in F.items(): O.setdefault(k, np.full((n, 2), np.nan))[ix, np.where(loc, 0, 1)] = np.where(ok, v, np.nan)
    return O


# ------------------------------------------------------------------ ajuste walk-forward
def logistica(X, y, off, l2):
    b = np.zeros(X.shape[1])
    for _ in range(25):
        p = sg(off + X @ b); b = b - np.linalg.solve(X.T @ (X * (p * (1 - p))[:, None]) + np.diag(l2), X.T @ (p - y) + l2 * b)
    return b


def caminar(X, y, off, T, ok, tipo, metodo, desde):
    """tipo 'p' (offset logit) o 'm' (offset en unidades). Devuelve prediccion por temporada con lo anterior."""
    out = np.full(len(y), np.nan)
    for s in np.unique(T):
        a, b = ok & (T < s), ok & (T == s)
        if s < desde or a.sum() < 400 or not b.any(): continue
        mu, sd = X[a].mean(0), X[a].std(0) + 1e-9; Z, Zb = (X[a] - mu) / sd, (X[b] - mu) / sd; o = off[a]; r = y[a] - (sg(o) if tipo == "p" else o)
        if metodo == "lineal":
            if tipo == "p": out[b] = sg(off[b] + Zb @ logistica(Z, y[a], o, np.full(X.shape[1], 25.)))
            else: out[b] = off[b] + Zb @ np.linalg.solve(Z.T @ Z + 100 * np.eye(X.shape[1]), Z.T @ r)
        else:                           # combinaciones: arboles sobre lo que falla la base, con el nivel de la base como variable
            m = HistGradientBoostingRegressor(max_iter=80, learning_rate=.04, max_leaf_nodes=6, min_samples_leaf=max(40, a.sum() // 40), l2_regularization=50, random_state=7)
            m.fit(np.c_[X[a], o], r); v = m.predict(np.c_[X[b], off[b]]); out[b] = np.clip(sg(off[b]) + v, .02, .98) if tipo == "p" else off[b] + v
    return out


def medir(liga, res):
    pr = None
    if liga == "lmp": g, pr = leer_lmp()
    elif liga == "nfl": g = leer_nfl()
    else: g = leer_generico(liga)
    E, el = fuerza(g, liga); T = g.s.values; n = len(g); tot = (g.gh + g.ga).values; y = np.where(g.gh == g.ga, np.nan, (g.gh > g.ga) * 1.)
    jug = np.isfinite(tot)
    if "p_mod" not in g:                # base generica: ELO + margen de ataque/defensa; total de ataque/defensa
        X = np.c_[np.ones(n), (el[:, 0] - el[:, 1]) / 100, (E[:, 0] - E[:, 1]) / np.std(tot)]; p = np.full(n, np.nan); t = np.full(n, np.nan); Xt = np.c_[np.ones(n), E.sum(1)]
        for s in np.unique(T)[1:]:
            a, b = (T < s) & np.isfinite(y), T == s; p[b] = sg(X[b] @ logistica(X[a], y[a], np.zeros(a.sum()), np.array([1e-6, 1., 1.])))
            a = (T < s) & (T >= s - 3); w = np.linalg.lstsq(Xt[a], tot[a], rcond=None)[0]; t[b] = Xt[b] @ w
        g["p_mod"], g["t_mod"] = p, t
    cols = {c: g[c].astype(float).values for c in ("p_mod", "t_mod", "q", "lin", "qo")}
    tasa = np.array([np.nan if s == T.min() else 0. for s in T]); med = tasa.copy()
    for s in np.unique(T)[1:]: tasa[T == s] = np.nanmean(y[T < s]); med[T == s] = np.nanmean(tot[(T < s) & (T >= s - 2)])
    yo = np.where(np.isfinite(cols["lin"]) & (tot != cols["lin"]), (tot > cols["lin"]) * 1., np.nan)
    print("\n##### %s: %d juegos, %s a %s, con cuota %d" % (liga.upper(), n, g.fecha.min().date(), g.fecha.max().date(), np.isfinite(cols["q"]).sum()), flush=True)
    R = res[liga] = {"juegos": n, "hasta": str(g.fecha.max().date()), "celdas": {}}; pares = {}
    GAN, TOTAL = ["forma", "ataque", "defensa", "dif5", "dif10", "rsi", "macd", "res_pit", "elo_mom", "estoc"], ["ataque", "defensa", "ou", "dif10"]
    def bases(): return (("ganador", "solos", y, lg(tasa), "p"), ("ganador", "sobre modelo", y, lg(cols["p_mod"]), "p"), ("ganador", "sobre casa", y, lg(cols["q"]), "p"),
                         ("total", "solos", tot, med, "m"), ("total", "sobre modelo", tot, cols["t_mod"], "m"), ("total", "sobre casa", yo, lg(cols["qo"]), "p"))
    def matriz(O, merc, metodo):
        if metodo == "lineal": return np.stack([O[k][:, 0] - O[k][:, 1] for k in GAN], 1) if merc == "ganador" else np.stack([O[k].sum(1) for k in TOTAL], 1)
        return np.c_[tuple(O[k] for k in (GAN if merc == "ganador" else TOTAL + ["rsi", "macd"]))]
    def err(v, o, yy, tipo): return (ll(sg(o), yy) - ll(v, yy)) if tipo == "p" else ((o - yy) ** 2 - (v - yy) ** 2) / np.nanvar(tot)
    OS = {v: osciladores(g, E, el, liga, v) for v in ("actual", "afinado", "rival")}
    comun = jug & np.all([np.isfinite(O[k]).all(1) for O in OS.values() for k in O], 0)
    for merc, sobre, yy, o, tipo in bases():
        ok = comun & np.isfinite(yy) & np.isfinite(o); base = None
        for v, O in OS.items():
            for metodo in ("lineal", "combinaciones"):
                X = matriz(O, merc, metodo); pz = caminar(X, yy, o, T, ok, tipo, metodo, 0); k = np.isfinite(pz); d = err(pz[k], o[k], yy[k], tipo); r = par(d)
                if tipo == "p": r["calibracion"] = [round(float(pz[k].mean()), 3), round(float(yy[k].mean()), 3)]
                r["pasa"] = bool(r["n"] >= 300 and r.get("z", 0) >= 2 and min(r["mitades"]) > 0)
                if pr is not None and sobre == "sobre casa":
                    c1, c2 = (pr["ch"], pr["ca"]) if merc == "ganador" else (pr["co"], pr["cu"]); e1, e2 = pz[k] * c1[k] - 1, (1 - pz[k]) * c2[k] - 1; l1 = e1 >= e2; e = np.where(l1, e1, e2)
                    u = np.where(l1 == (yy[k] == 1), np.where(l1, c1[k], c2[k]) - 1, -1.)[e >= .04]; r["roi_ev4"] = [len(u), round(100 * float(u.mean()), 1) if len(u) else None]
                R["celdas"]["%s | %s | %s | %s" % (merc, sobre, v, metodo)] = r; pares[(merc, sobre, v, metodo)] = (k, d)
                print("%-8s %-13s %-8s %-14s %s" % (merc, sobre, v, metodo, r), flush=True)
        if sobre == "solos":             # cuanto da el modelo contra la misma tasa, en los mismos juegos
            k = pares[(merc, sobre, "actual", "lineal")][0]; m = cols["p_mod" if tipo == "p" else "t_mod"]; k = k & np.isfinite(m)
            r = par(err(m[k], o[k], yy[k], tipo)); R["celdas"]["%s | modelo contra tasa" % merc] = r; print("%-8s MODELO contra la misma tasa: %s" % (merc, r))
        for v in ("afinado", "rival"):
            k1, d1 = pares[(merc, sobre, "actual", "lineal")]; k2, d2 = pares[(merc, sobre, v, "lineal")]
            r = par(d2 - d1) if (k1 == k2).all() else None; R["celdas"]["%s | %s | %s menos actual" % (merc, sobre, v)] = r; print("   %s contra actual (lineal): %s" % (v, r))
    # sintonizar ventana y base en el 70 % antiguo
    C = [(a, b) for a in (3, 5, 10, 15) for b in ((20, 40, 60) if liga != "nfl" else (10, 17, 34))]
    OC = {c: osciladores(g, E, el, liga, "afinado", *c) for c in C}; com = jug & np.all([np.isfinite(O[k]).all(1) for O in OC.values() for k in O], 0)
    for merc, sobre, yy, o, tipo in bases():
        if sobre == "solos": continue
        ok = com & np.isfinite(yy) & np.isfinite(o); D = {}
        for c, O in OC.items():
            pz = caminar(matriz(O, merc, "lineal"), yy, o, T, ok, tipo, "lineal", 0); k = np.isfinite(pz); D[c] = err(pz[k], o[k], yy[k], tipo)
        h = int(.7 * len(D[C[0]])); mej = max(C, key=lambda c: D[c][:h].mean()); r = dict(ventana=mej[0], base=mej[1], explorar=round(1000 * float(D[mej][:h].mean()), 2), prueba=par(D[mej][h:]))
        R["celdas"]["%s | %s | sintonizado" % (merc, sobre)] = r; print("SINTONIZADO %-8s %-13s %s" % (merc, sobre, r), flush=True)
    c = [np.corrcoef(OS["actual"][k][comun, 0], OS["afinado"][k][comun, 0])[0, 1] for k in ("forma", "ataque", "defensa", "dif10")]
    R["corr_actual_afinado"] = np.round(c, 3).tolist(); print("correlacion actual/afinado forma, ataque, defensa, dif10:", R["corr_actual_afinado"])


def main():
    a = argparse.ArgumentParser(); a.add_argument("--ligas", nargs="+", default=["lmp", "nfl", "nba", "nhl", "mlb"]); a.add_argument("--salida", default=""); a = a.parse_args(); res = {}
    for l in a.ligas: medir(l, res)
    if a.salida: json.dump(res, open(a.salida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
