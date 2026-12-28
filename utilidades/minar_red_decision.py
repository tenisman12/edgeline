# -*- coding: utf-8 -*-
"""
utilidades/minar_red_decision.py - SEGUNDA CAPA de decision: redes neuronales y otros metodos sobre la probabilidad que hoy decide
(28-dic-2026). Protocolo y resultados: trabajo/minar/2026-12-28_red_segunda_capa.md. Solo medicion, fuera de Actions: pide numpy, pandas, scikit-learn,
lightgbm, numba y torch.

    python utilidades/minar_bayes_lmp.py --salida res.json                              (escribe res.csv, la capa 1 de LMP)
    python utilidades/minar_red_decision.py lmp:Total --lmp res.csv --salida r.json
    python utilidades/minar_red_decision.py nfl:Total nfl:Spread --salida r.json        (tambien nba, ncaamb, ncaafb, nhl, mlb; Total, Spread, Ganador)

EDGELINE_BASE = carpeta que contiene datos/ (rama datos).
"""
import argparse, csv, datetime as dt, json, math, multiprocessing as mp, os, sys
from collections import defaultdict, deque

import numpy as np

CODIGO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CODIGO); sys.path.insert(0, os.path.join(CODIGO, "utilidades"))
from nucleo import io, lineas_hist as LH  # noqa: E402

LARGO = 10
REDES = ("densa", "convolucional", "recurrente", "atencion")
BASICOS = ("sencillo", "logistica", "arboles") + REDES
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
sig = lambda z: 1 / (1 + np.exp(-np.clip(z, -30, 30)))
ll = lambda p, y: -(y * np.log(np.clip(p, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1)))
f_ = LH._f


# ------------------------------------------------------------------ datos
class Historia(object):
    """ultimos LARGO juegos por clave. Los del dia entran al cerrar el dia (sin fuga)."""
    def __init__(s, canales):
        s.h = defaultdict(lambda: deque(maxlen=LARGO)); s.pend = []; s.dia = None; s.C = canales + 2

    def abrir(s, f):
        if f != s.dia:
            for k, v in s.pend: s.h[k].append((s.dia, v))
            s.pend = []; s.dia = f

    def leer(s, k):
        M = np.zeros((LARGO, s.C), np.float32)
        for i, (f, v) in enumerate(reversed(s.h[k])):
            M[LARGO - 1 - i] = list(v) + [min((s.dia - f).days, 60) / 30.0, 1.0]
        return M

    def poner(s, k, v): s.pend.append((k, [0.0 if x is None or x != x else float(x) for x in v]))


def datos_lmp(ruta):
    import pandas as pd, minar_bayes_lmp as B
    g, L = B.cargar(os.path.join(io.BASE, "datos")); X = B.rasgos(g, L)
    r = pd.read_csv(ruta).set_index("gp"); r = r[~r.index.duplicated()]
    ab = {gp: len(set(d[d.abridor == 1].is_home)) for gp, d in L.items()}
    H = Historia(6); F, S, base, y, T, c1, c2, fe = [], [], [], [], [], [], [], []
    ligaou = deque(maxlen=100); hoy = []; dia = None
    for j, q in enumerate(g.itertuples()):
        d = q.fecha.date(); H.abrir(d)
        if d != dia: ligaou.extend(hoy); hoy = []; dia = d
        z = r.loc[q.gp]; tot = q.rh + q.ra
        if np.isfinite(z.lin) and np.isfinite(z.todo_mo) and not q.dh and tot != z.lin and tot == tot:
            pm = (1 / z.co) / (1 / z.co + 1 / z.cu); x = X[j]
            F.append([lg(z.todo_mo), lg(pm), lg(z.todo_po), z.todo_et - z.lin, z.lin, np.mean(ligaou) if ligaou else 0.0, ab.get(q.gp, 0)]
                     + list(x.sum(0)) + list(np.abs(x[0] - x[1])))
            S.append([H.leer(q.h), H.leer(q.a), H.leer("p_" + q.park)])
            base.append(z.todo_mo); y.append(float(tot > z.lin)); T.append(q.temp_); c1.append(z.co); c2.append(z.cu); fe.append(str(d))
        if tot != tot: continue
        o = (tot - z.lin) / 4 if np.isfinite(z.lin) else None; e = (tot - z.todo_et) / 4 if np.isfinite(z.todo_et) else None
        H.poner(q.h, [(q.rh - 4.5) / 3, (q.ra - 4.5) / 3, o, e, 1, 0]); H.poner(q.a, [(q.ra - 4.5) / 3, (q.rh - 4.5) / 3, o, e, 0, 0])
        H.poner("p_" + q.park, [(q.rh - 4.5) / 3, (q.ra - 4.5) / 3, o, e, 0, 1])
        if o is not None: hoy.append(o)
    return dict(F=np.array(F, float), S=np.array(S, np.float32), p1=np.array(base), y=np.array(y), T=np.array(T), c1=np.array(c1), c2=np.array(c2), fecha=fe,
                sencillo=[0, 1, 3, 4])


DEP = {"nba": ("nba", "points"), "ncaamb": ("nba", "points"), "nfl": ("americano", "points"), "ncaafb": ("americano", "points"),
       "nhl": ("hockey", "goals"), "mlb": ("beisbol", "runs")}
ESC = {"nba": (113, 12), "ncaamb": (72, 11), "nfl": (23, 10), "ncaafb": (27, 13), "nhl": (3, 1.7), "mlb": (4.5, 3)}


def datos_liga(liga, mercado):
    dep, col = DEP[liga]; med, sd = ESC[liga]; casa = LH.cargar(liga); nfl = {}; prec = {}
    if liga == "nfl":
        nfl = {r["game_id"]: r for r in LH._filas("mercado", "nfl_lineas.csv")}
        dec = lambda a: None if a is None else 1 + (a / 100 if a > 0 else -100 / a)
        for k, r in nfl.items():
            prec[k] = [dec(f_(r[c])) for c in {"Total": ("over_odds", "under_odds"), "Spread": ("home_spread_odds", "away_spread_odds"),
                                               "Ganador": ("home_moneyline", "away_moneyline")}[mercado]]
    J = [r for r in io.cargar_juegos(dep, liga) if str(r.get("is_home")) in ("1", "1.0")]
    epa = lambda r, s: (f_(r.get("epa_pass" + s)) or 0) + (f_(r.get("epa_rush" + s)) or 0)
    J = sorted((r["game_date"][:10], str(r["gamePk"]), r["team"], r.get("opp") or r.get("opponent"), f_(r.get(col)), f_(r.get(col + "_opp")), epa(r, ""), epa(r, "_opp")) for r in J
               if f_(r.get(col)) is not None and f_(r.get(col + "_opp")) is not None)
    H = Historia(7); ligaou = deque(maxlen=200); hoy = []; dia = None; qb = {}
    sal = [[] for _ in range(8)]; vistos = set()
    for f, gp, h, a, gh, ga, eh, ea in J:
        if gp in vistos: continue
        vistos.add(gp); d = dt.date.fromisoformat(f); H.abrir(d)
        if d != dia: ligaou.extend(hoy); hoy = []; dia = d
        k = casa.get(gp, f, h, a) or {}; sp, tl, qh = k.get("spread_home"), k.get("total"), k.get("q_home")
        q, real = {"Total": (k.get("q_over") if tl else None, gh + ga - (tl or 0)), "Spread": (k.get("q_cubre_home") if sp is not None else None, gh - ga + (sp or 0)),
                   "Ganador": (qh, gh - ga)}[mercado]
        r = nfl.get(gp)
        if q is not None and real != 0:
            A, B = H.leer(h), H.leer(a); m = lambda M, c, n: M[-n:, c].sum() / (M[-n:, -1].sum() + 2)
            x = [lg(q), sp or 0.0, tl or 0.0, lg(qh) if qh else 0.0, abs(sp) if sp is not None else 0.0, np.mean(ligaou) if ligaou else 0.0, math.sin(d.month * math.pi / 6), math.cos(d.month * math.pi / 6), d.weekday() >= 5]
            for c in range(6):
                for n in (3, 10): x += [m(A, c, n) - m(B, c, n), m(A, c, n) + m(B, c, n)]
            x += [A[-1, -2] - B[-1, -2], A[-1, -2] + B[-1, -2]]
            if liga == "nfl":
                w = f_(r["wind"]); t = f_(r["temp"]); ext = r["roof"] in ("outdoors", "open"); hr = int((r["gametime"] or "13").split(":")[0])
                x += [(w or 7) if ext else 0, (t if t is not None else 60) if ext else 70, ext, f_(r["div_game"]) or 0, hr >= 19, r["weekday"] == "Monday", f_(r["week"]),
                      (f_(r["home_rest"]) or 7) - (f_(r["away_rest"]) or 7), qb.get(h, r["home_qb_id"]) != r["home_qb_id"], qb.get(a, r["away_qb_id"]) != r["away_qb_id"]]
            temp = d.year - (d.month < 7) if liga != "mlb" else d.year
            pr = prec.get(gp) or [None, None]; pr = pr if None not in pr else [1 / (q * 1.045), 1 / ((1 - q) * 1.045)]
            for l, v in zip(sal, (x, [A, B], q, float(real > 0), temp, pr[0], pr[1], f)): l.append(v)
        ats = (gh - ga + sp) / sd if sp is not None else None; ou = (gh + ga - tl) / sd if tl else None
        ml = (gh > ga) - qh if qh else None
        H.poner(h, [(gh - med) / sd, (ga - med) / sd, ats if ats is not None else ml, ou, eh / 10 if eh else 0, ea / 10 if ea else 0, 1])
        H.poner(a, [(ga - med) / sd, (gh - med) / sd, -ats if ats is not None else -ml if ml is not None else None, ou, ea / 10 if ea else 0, eh / 10 if eh else 0, 0])
        if ou is not None: hoy.append(ou)
        if r: qb[h], qb[a] = r["home_qb_id"], r["away_qb_id"]
    F, S, p1, y, T, c1, c2, fe = sal
    return dict(F=np.array(F, float), S=np.array(S, np.float32), p1=np.array(p1), y=np.array(y), T=np.array(T), c1=np.array(c1), c2=np.array(c2), fecha=fe, sencillo=[0, 1, 2, 5])


# ------------------------------------------------------------------ metodos: todos devuelven la correccion al logit de la capa 1
def ridge(X, o, y, lam):
    b = np.zeros(X.shape[1])
    for _ in range(15):
        p = sig(o + X @ b); s = np.linalg.solve(X.T @ (X * (p * (1 - p))[:, None]) + lam * np.eye(len(b)), X.T @ (y - p) - lam * b); b += s
        if np.abs(s).max() < 1e-7: break
    return b


def m_ridge(X, o, y, c, Xt):
    X, Xt = np.c_[X, np.ones(len(X))], np.c_[Xt, np.ones(len(Xt))]; L = (10, 30, 100, 300, 1000, 3000, 1e4, 1e6)
    e = [ll(sig(o[c:] + X[c:] @ ridge(X[:c], o[:c], y[:c], l)), y[c:]).mean() for l in L]
    return Xt @ ridge(X, o, y, L[int(np.argmin(e))])


def m_arboles(X, o, y, c, Xt, semillas):
    import lightgbm as lb
    z = 0
    for s in range(semillas):
        P = dict(objective="binary", learning_rate=.02, num_leaves=7, min_data_in_leaf=60, lambda_l2=30, feature_fraction=.5, bagging_fraction=.7, bagging_freq=1,
                 verbose=-1, num_threads=1, seed=s, boost_from_average=False)
        mejor = [np.log(2) * 9, 0]; e0 = ll(sig(o[c:]), y[c:]).mean()
        b = lb.train(P, lb.Dataset(X[:c], y[:c], init_score=o[:c]), 200)
        for k in range(0, 201, 10):
            e = ll(sig(o[c:] + (b.predict(X[c:], num_iteration=k, raw_score=True) if k else 0)), y[c:]).mean() if k else e0
            if e < mejor[0]: mejor = [e, k]
        if mejor[1]: z = z + lb.train(P, lb.Dataset(X, y, init_score=o), mejor[1]).predict(Xt, raw_score=True)
    return z / semillas + np.zeros(len(Xt))


def red(tipo, nf, ns, nc):
    import torch, torch.nn as nn

    class Red(nn.Module):
        def __init__(s):
            super().__init__(); d = 16
            if tipo == "convolucional": s.enc = nn.Sequential(nn.Conv1d(nc, d, 3, padding=1), nn.ReLU(), nn.Conv1d(d, d, 3, padding=1), nn.ReLU())
            if tipo == "recurrente": s.enc = nn.GRU(nc, d, batch_first=True)
            if tipo == "atencion":
                s.pro = nn.Linear(nc, d); s.pos = nn.Parameter(torch.zeros(1, LARGO, d))
                s.enc = nn.TransformerEncoderLayer(d, 2, 32, dropout=.2, batch_first=True)
            extra = 0 if tipo == "densa" else (2 + ns) * d
            s.cab = nn.Sequential(nn.Linear(nf + extra, 24), nn.ReLU(), nn.Dropout(.3), nn.Linear(24, 1))
            nn.init.zeros_(s.cab[-1].weight); nn.init.zeros_(s.cab[-1].bias)

        def forward(s, x, q):
            if tipo != "densa":
                n = len(x); q = q.reshape(n * ns, LARGO, nc)
                if tipo == "convolucional": z = s.enc(q.transpose(1, 2)).mean(2)
                elif tipo == "recurrente": z = s.enc(q)[1][0]
                else: z = s.enc(s.pro(q) + s.pos).mean(1)
                z = z.reshape(n, ns, -1); x = torch.cat([x, z[:, 0] + z[:, 1], z[:, 0] - z[:, 1], z.flatten(1)], 1)
            return s.cab(x).squeeze(1)
    return Red()


def m_red(tipo, X, S, o, y, c, Xt, St, semillas, s0=0):
    import torch
    torch.set_num_threads(1); t = lambda a: torch.tensor(np.asarray(a), dtype=torch.float32); perd = torch.nn.functional.binary_cross_entropy_with_logits
    X, S, O, Y, Xt, St = t(X), t(S), t(o), t(y), t(Xt), t(St); z = np.zeros(len(Xt)); lote = 64 if c < 4000 else 256
    for s in range(s0, s0 + semillas):
        torch.manual_seed(s); rng = np.random.default_rng(s); m = red(tipo, X.shape[1], S.shape[1], S.shape[3])
        opt = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=.05)
        def val():
            m.eval()
            with torch.no_grad(): return float(perd(O[c:] + m(X[c:], S[c:]), Y[c:]))
        mejor, est, pac = val(), {k: v.clone() for k, v in m.state_dict().items()}, 0
        for _ in range(40):
            m.train(); i = rng.permutation(c)
            for k in range(0, c, lote):
                b = i[k:k + lote]; opt.zero_grad(); perd(O[b] + m(X[b], S[b]), Y[b]).backward(); opt.step()
            v = val()
            if v < mejor - 1e-6: mejor, est, pac = v, {k: w.clone() for k, w in m.state_dict().items()}, 0
            else:
                pac += 1
                if pac >= 5: break
        m.load_state_dict(est); m.eval()
        with torch.no_grad(): z += m(Xt, St).numpy()
    return z / semillas


_D = None


def tarea(a):
    met, t, semillas, s0 = a; D = _D; o = lg(D["p1"]); tr, te = np.where(D["T"] < t)[0], np.where(D["T"] == t)[0]; c = int(len(tr) * .8)
    F = D["F"]; mu, sd = F[tr].mean(0), F[tr].std(0) + 1e-9; Z = np.clip((F - mu) / sd, -4, 4)
    S = np.clip(np.nan_to_num(D["S"]), -5, 5); y = D["y"]
    if met == "sencillo": Z = Z[:, D["sencillo"]]
    if met in ("sencillo", "logistica"): v = m_ridge(Z[tr], o[tr], y[tr], c, Z[te])
    elif met == "arboles": v = m_arboles(Z[tr], o[tr], y[tr], c, Z[te], semillas)
    else: v = m_red(met, Z[tr], S[tr], o[tr], y[tr], c, Z[te], S[te], semillas, s0)
    return met, t, v


def correr(D, desde, semillas, s0=0):
    global _D
    _D = D; o = lg(D["p1"]); T = D["T"]; P = {m: np.full(len(o), np.nan) for m in BASICOS}
    with mp.get_context("fork").Pool(4) as pool:
        for m, t, v in pool.imap_unordered(tarea, [(m, t, semillas, s0) for m in REDES[::-1] + BASICOS[:3] for t in sorted(set(T)) if t >= desde]):
            P[m][T == t] = sig(o[T == t] + v)
    # capas: pesos >= 0 aprendidos solo con temporadas ya predichas (castigo hacia repartir parejo la mitad de la correccion)
    P["capas"] = np.full(len(o), np.nan); C = np.c_[tuple(lg(P[m]) - o for m in BASICOS)]
    for t in sorted(set(T[T >= desde])):
        a, b = (T >= desde) & (T < t), T == t; w0 = np.full(len(BASICOS), .5 / len(BASICOS)); w = w0.copy()
        for _ in range(500 if a.any() else 0):
            w = np.clip(w + .5 * (C[a].T @ (D["y"][a] - sig(o[a] + C[a] @ w)) - 5 * (w - w0)) / (5 + .25 * (C[a] ** 2).sum()), 0, 2)
        P["capas"][b] = sig(o[b] + C[b] @ w)
    return P


# ------------------------------------------------------------------ medicion
def lista(p, y, c1, c2, pmin, cmin=1.75):
    ov = p >= .5; q = np.where(ov, p, 1 - p); c = np.where(ov, c1, c2); g = np.where(ov, y == 1, y == 0); k = c >= cmin
    return q, c, g, k & (q >= pmin)


def res(g, c):
    return dict(n=int(len(g)), aciertos=int(g.sum()), acierto=round(100 * float(g.mean()), 1), roi=round(100 * float(np.where(g, c - 1, -1).mean()), 1)) if len(g) else dict(n=0)


def evaluar(D, P, pmin=.60, nucleo=None):
    p1, y, T, c1, c2 = (D[k] for k in ("p1", "y", "T", "c1", "c2")); k = np.isfinite(P["densa"]); R = {"n": int(k.sum()), "temporadas": [int(T[k].min()), int(T[k].max())]}
    dz = k if nucleo is None else k & (T >= nucleo)
    q0, c0, g0, s0 = lista(p1, y, c1, c2, pmin); R["capa1"] = {"logloss": round(float(ll(p1[k], y[k]).mean()), 5), "acierto_lado": round(100 * float(g0[k].mean()), 1), "lista": res(g0[dz & s0], c0[dz & s0])}
    for m, p in P.items():
        d = 1000 * (ll(p1[k], y[k]) - ll(p[k], y[k])); h = len(d) // 2; q, c, g, s = lista(p, y, c1, c2, pmin); r = dict(
            milesimas=round(float(d.mean()), 2), z=round(float(d.mean() / (d.std(ddof=1) / len(d) ** .5 + 1e-12)), 2), mitades=[round(float(d[:h].mean()), 2), round(float(d[h:].mean()), 2)],
            acierto_lado=round(100 * float(g[k].mean()), 1), lista=res(g[dz & s], c[dz & s]))
        n0 = int((dz & s0).sum())                                     # mismo numero de picks que hoy, temporada por temporada
        i = np.concatenate([np.where(dz & (T == t) & (c >= 1.75))[0][np.argsort(-q[dz & (T == t) & (c >= 1.75)])[:int((dz & s0 & (T == t)).sum())]] for t in sorted(set(T[dz]))] or [[]]).astype(int)
        if n0: r["mismo_volumen"] = res(g[i], c[i])
        q_m = np.where(p1 >= .5, p, 1 - p); u = dz & s0                # filtro sobre los picks de hoy: p de la red en el lado del pick
        if n0: r["filtro_deja"], r["filtro_quita"] = res(g0[u & (q_m >= pmin)], c0[u & (q_m >= pmin)]), res(g0[u & (q_m < pmin)], c0[u & (q_m < pmin)])
        i = np.where(dz & (c >= 1.75))[0]; i = i[np.argsort(-q[i])[:max(1, len(i) // 10)]]; r["10%_mas_seguro"] = res(g[i], c[i])
        R[m] = r
    return R


def main():
    a = argparse.ArgumentParser(); a.add_argument("que", nargs="+"); a.add_argument("--lmp", default=""); a.add_argument("--salida", default=""); a.add_argument("--semillas", type=int, default=10)
    a.add_argument("--s0", type=int, default=0); a = a.parse_args(); out = {}
    for q in a.que:
        liga, mer = q.split(":"); D = datos_lmp(a.lmp) if liga == "lmp" else datos_liga(liga, mer); T = D["T"]
        cu = {int(t): int((T == t).sum()) for t in sorted(set(T))}; desde = next((t for t in cu if sum(v for u, v in cu.items() if u < t) >= 400), None)
        print("\n###", q, "juegos por temporada", cu, "prueba desde", desde, "datos", D["F"].shape[1], flush=True)
        if desde is None: continue
        P = correr(D, desde, a.semillas, a.s0); R = evaluar(D, P, nucleo=2023 if liga == "lmp" else None); out[q] = R
        print("capa 1", R["capa1"])
        for m in BASICOS + ("capas",): print("%-14s" % m, json.dumps(R[m]), flush=True)
    if a.salida: json.dump(out, open(a.salida, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
