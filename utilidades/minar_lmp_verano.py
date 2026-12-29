# -*- coding: utf-8 -*-
"""
utilidades/minar_lmp_verano.py - verano de los jugadores y turno por turno de LMP en el modelo bayesiano de totales (29-dic-2026).

Hipotesis (escritas antes de correr), sobre el modelo vigente (los 10 grupos + parque), k = 5:
  ver_abridor  K-BB% del abridor rival en verano (MLB, menores, LMB; este ano y el anterior), llevado a escala LMP
  ver_bateo    ofensiva de verano de los nueve titulares, llevada a escala LMP
  ver_relevo   K-BB% de verano del resto de los lanzadores que el rival uso en sus ultimos 10 juegos
  lanzamiento  % de swings fallados y % de roletazos del abridor rival, y % de swings fallados del que batea (LMP, as-of)
  mano         cuantos de los nueve titulares batean con ventaja de mano contra el abridor
Escala: cada liga de verano se corrige con jugadores que la jugaron y despues jugaron LMP, solo con temporadas anteriores.
Criterio: n >= 300, z >= 2, las dos mitades; y la lista p >= 0.60 a 1.75+ no baja.
    python utilidades/minar_lmp_verano.py --lmp <carpeta con lmp_turnos.csv.gz y verano_*.csv> [--datos trabajo/datos/datos]
"""
import argparse, math, multiprocessing as mp, os, sys
from collections import defaultdict, deque
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import minar_bayes_lmp as B

NUEVOS = {"ver_abridor": ["v_ab"], "ver_bateo": ["v_al"], "ver_relevo": ["v_bp"], "lanzamiento": ["ab_sw", "ab_gb", "ba_sw"], "mano": ["mano"]}


def verano(ruta, tipo):
    """{(jugador, temporada LMP): [n, valor*n]} con cada liga corregida; tasa = K-BB (lanzador) o valor ofensivo por PA (bateador)."""
    v = pd.read_csv(os.path.join(ruta, "verano_%s.csv" % tipo), low_memory=False)
    pa = v.battersFaced if tipo == "pitching" else v.plateAppearances
    if tipo == "pitching": x = v.strikeOuts - v.baseOnBalls
    else: x = .7 * (v.baseOnBalls + v.hitByPitch) + .9 * (v.hits - v.doubles - v.triples - v.homeRuns) + 1.25 * v.doubles + 1.6 * v.triples + 2 * v.homeRuns
    d = pd.DataFrame({"p": v.player_id, "s": v.season, "l": v.liga.fillna("?"), "n": pa, "x": x}).dropna(); d = d[d.n > 0]
    return d.groupby(["p", "s", "l"], as_index=False)[["n", "x"]].sum()


def escalar(d, lmp, T, K):
    """lmp: DataFrame p, s, n, x de LMP. Para cada temporada T: desfase por liga aprendido en LMP < T."""
    M = lmp.merge(d, on=["p", "s"], suffixes=("_lmp", "")); out = {}
    for t in T:
        a = M[M.s < t]; g0 = lmp[lmp.s < t]; base = g0.x.sum() / g0.n.sum() if len(g0) else lmp.x.sum() / lmp.n.sum()
        of = {}
        for l, q in a.groupby("l"):
            w = np.minimum(q.n, q.n_lmp); of[l] = ((w * (q.x_lmp / q.n_lmp - q.x / q.n)).sum()) / (w.sum() + 1500)
        z = d[d.s.isin([t, t - 1])]; w = np.where(z.s == t, 1.0, .5); o = z.l.map(of).fillna(0.0)
        q = pd.DataFrame({"p": z.p, "n": w * z.n, "x": w * (z.x + o * z.n - base * z.n)}).groupby("p").sum()
        # escala LMP vieja contra liga nueva: diferencia contra la media de LMP, encogida K
        out[t] = {p: x / (n + K) for p, n, x in q.itertuples()}
    return out


def nuevos(g, L, ruta):
    T = sorted(set(g.temp_)); X = np.zeros((len(g), 2, 7))
    lz = pd.concat(L.values()); lz["p"] = lz.player_id; pl = lz.assign(x=lz.k - lz.bb).groupby(["p", "season"], as_index=False)[["bf", "x"]].sum(); pl.columns = ["p", "s", "n", "x"]; pl = pl[pl.n > 0]
    b = pd.read_csv(os.path.join(B.REPO, "semillas", "lmp_bateadores.csv"), encoding="utf-8-sig"); b = b[b.game_id.isin(g.gp)].fillna(0)
    b["s"] = b.game_id.map(dict(zip(g.gp, g.temp_)))
    b["x"] = .7 * (b.bb + b.hbp) + .9 * (b.h - b.d2 - b.d3 - b.hr) + 1.25 * b.d2 + 1.6 * b.d3 + 2 * b.hr
    bl = b.groupby(["player_id", "s"], as_index=False)[["pa", "x"]].sum(); bl.columns = ["p", "s", "n", "x"]; bl = bl[bl.n > 0]
    VP, VB = escalar(verano(ruta, "pitching"), pl, T, 120), escalar(verano(ruta, "hitting"), bl, T, 200)
    nueve = {k: list(d.player_id) for k, d in b[b.titular == 1].groupby(["game_id", "es_local"]) if len(d) == 9}
    t = pd.read_csv(os.path.join(ruta, "lmp_turnos.csv.gz"), low_memory=False); t["q"] = t.lanzamientos.fillna("")
    t["pit"] = t.q.str.len(); t["sw"] = t.q.str.count("[SW]"); t["bb"] = t.trayectoria.notna().astype(int); t["gb"] = (t.trayectoria == "ground_ball").astype(int)
    lado = t.drop_duplicates(["game_id", "batter_id"], keep="first").set_index(["game_id", "batter_id"]).lado_b.to_dict(); switch = t.groupby("batter_id").lado_b.nunique(); switch = set(switch[switch > 1].index)
    blado = t.groupby("batter_id").lado_b.agg(lambda s: s.mode().iat[0] if s.notna().any() else "R").to_dict(); mano = t.groupby("pitcher_id").mano_p.first().to_dict()
    tp = {k: d for k, d in t.groupby(["game_id", "pitcher_id"])[["pit", "sw", "bb", "gb"]].sum().reset_index().groupby("game_id")}
    te = t.groupby(["game_id", "alta"])[["pit", "sw"]].sum().to_dict("index")
    H = defaultdict(lambda: np.zeros(4)); hs = {}; lig = np.array([30000., 2900., 6000., 2700.]); E = defaultdict(lambda: np.zeros(2)); rel = defaultdict(lambda: deque(maxlen=10)); dia = None; pend = []; temp = None
    def cerrar():
        for r in pend:
            if r.gp in tp:
                for q in tp[r.gp].itertuples():
                    v = np.array([q.pit, q.sw, q.bb, q.gb], float); H[q.pitcher_id] *= .5 ** (r.temp_ - hs.get(q.pitcher_id, r.temp_)); hs[q.pitcher_id] = r.temp_; H[q.pitcher_id] += v; lig[:] = lig * (1 - q.pit / 90000) + v
            for alta, e in ((1, r.a), (0, r.h)):
                q = te.get((r.gp, alta))
                if q: E[e] += (q["pit"], q["sw"])
            d = L.get(r.gp)
            if d is not None:
                for lc, e in ((1, r.h), (0, r.a)): rel[e].append([(p, f) for p, f, ab, il in zip(d.player_id, d.bf, d.abridor, d.is_home) if il == lc and not ab and f > 0])
        pend.clear()
    for j, r in enumerate(g.itertuples()):
        if r.fecha != dia: cerrar(); dia = r.fecha
        if r.temp_ != temp:
            temp = r.temp_; rel.clear()
            for e in list(E): E[e] *= .3
        d = L.get(r.gp); ab = {il: p for p, a_, il in zip(d.player_id, d.abridor, d.is_home) if a_ == 1} if d is not None else {}
        s0, g0 = lig[1] / lig[0], lig[3] / lig[2]
        for la, e, o in ((0, r.h, r.a), (1, r.a, r.h)):
            p = ab.get(la); n9 = nueve.get((r.gp, 1 - la), [])
            if p is not None:
                X[j, la, 0] = VP[r.temp_].get(p, 0.0) * 10
                h = H[p] * .5 ** (r.temp_ - hs.get(p, r.temp_)); X[j, la, 3] = ((h[1] + 500 * s0) / (h[0] + 500) - s0) * 30; X[j, la, 4] = ((h[3] + 80 * g0) / (h[2] + 80) - g0) * 10
            if n9:
                X[j, la, 1] = sum(VB[r.temp_].get(x, 0.0) for x in n9) / 9 * 30
                m = mano.get(p)
                if m: X[j, la, 6] = (sum(1 for x in n9 if x in switch or blado.get(x, "R") != m) - 4.5) / 3
            u = [(x, f) for k in rel[o] for x, f in k]
            if u: X[j, la, 2] = sum(VP[r.temp_].get(x, 0.0) * f for x, f in u) / sum(f for _, f in u) * 20
            X[j, la, 5] = ((E[e][1] + 2000 * s0) / (E[e][0] + 2000) - s0) * 50
        pend.append(r)
    return np.nan_to_num(X)


def _dist(a): return B.dist(*a)[1]


def main():
    a = argparse.ArgumentParser(); a.add_argument("--datos", default=os.path.join(B.REPO, "trabajo", "datos", "datos")); a.add_argument("--lmp", required=True); a = a.parse_args()
    viejos = list(B.TODOS); g, L = B.cargar(a.datos); X0 = B.rasgos(g, L); N = nuevos(g, L, a.lmp)
    B.GRUPOS.update(NUEVOS); B.RASGOS += [f for v in NUEVOS.values() for f in v]
    D = B.Datos(g, np.concatenate([X0, N], 2)); T = g.temp_.values; te = T >= 2016; tot = (g.rh + g.ra).values; q = B.cuotas(g); cc = np.arange(81)
    S_ = list(range(2016, T.max() + 1)); corte = {S: int(np.argmax(T == S)) for S in S_}; i15 = int(np.argmax(T == 2015)); B._D = D
    print("con dato (%):", dict(zip([f for v in NUEVOS.values() for f in v], (N[te] != 0).mean((0, 1)).round(2))), "sd", N[te].std((0, 1)).round(2))
    with mp.get_context("fork").Pool(4) as P: TH = dict(zip(S_, P.starmap(B._aj, [(corte[S], i15 // 2) for S in S_], chunksize=1)))
    ln = q.lin.values; yo = np.where((tot == ln) | ~np.isfinite(ln), np.nan, (tot > ln) * 1.0); J = np.where(te)[0]
    def corre(sel):
        l = np.full(len(g), np.nan); O = np.full((len(g), 5), np.nan)
        for S in S_:
            f = corte.get(S + 1, len(g)); o, v, m, V = D.correr(sel, TH[S], f); O[corte[S]:f] = o[corte[S]:]; l[corte[S]:f] = v[corte[S]:]
        with mp.get_context("fork").Pool(4) as P: Q = np.array(P.map(_dist, [(O[j], math.exp(TH[T[j]][7])) for j in J], chunksize=100))
        c = -((np.cumsum(Q, 1) - (cc >= tot[te][:, None])) ** 2).sum(1); po = np.full(len(g), np.nan)
        for i, j in enumerate(J):
            if np.isfinite(ln[j]): u, v_ = Q[i][cc > ln[j]].sum(), Q[i][cc < ln[j]].sum(); po[j] = u / (u + v_)
        return l[te], c, B.contra_mercado(g, po, q.co.values, q.cu.values, yo)[3], m, V
    def lista(mo, desde, pm=.6):
        w = n = 0; r = []
        for p, c1, c2, y, t, dh in zip(mo, q.co, q.cu, yo, T, g.dh):
            if dh or t < desde or not np.isfinite(p) or not np.isfinite(y): continue
            for p_, c, y_ in ((p, c1, y), (1 - p, c2, 1 - y)):
                if p_ >= pm and c >= 1.75: n += 1; w += y_; r.append(c - 1 if y_ else -1)
        return "%d/%d (%.1f %%, ROI %+.1f)" % (w, n, 100 * w / max(n, 1), 100 * np.mean(r) if r else 0)
    l0, c0, m0, _, _ = corre(viejos); k = np.isfinite(m0) & np.isfinite(yo)
    print("%-14s lista 60: 2017+ %s | 2023+ %s | 65: 2023+ %s" % ("vigente", lista(m0, 2017), lista(m0, 2023), lista(m0, 2023, .65)), flush=True)
    for nm, G in [(n, [n]) for n in NUEVOS] + [("todos", list(NUEVOS)), ("verano", ["ver_abridor", "ver_bateo", "ver_relevo"])]:
        l, c, m, be, V = corre(viejos + G); f = lambda d: "%+.2f z %+.2f %s" % (d["milesimas"], d["z"], d["mitades"])
        print("%-14s carreras %s | total %s | O/U con mercado %s" % (nm, f(B.par(l - l0)), f(B.par(c - c0)), f(B.par(B.ll(m0[k], yo[k]) - B.ll(m[k], yo[k])))))
        b0 = len(be) - 7; print("      lista 60: 2017+ %s | 2023+ %s | 65: 2023+ %s | betas %s" % (lista(m, 2017), lista(m, 2023), lista(m, 2023, .65), {f_: (round(float(be[b0 + i]), 3), round(float(V[b0 + i] ** .5), 3)) for i, f_ in enumerate([x for v in NUEVOS.values() for x in v]) if any(f_ in NUEVOS[z] for z in G)}), flush=True)


if __name__ == "__main__":
    main()
