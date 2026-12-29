# -*- coding: utf-8 -*-
"""
utilidades/totales_fuerza.py - calcula las fuerzas de equipo para el TOTAL (nucleo/totales_fuerza.py). Necesita numpy y pandas.

    python utilidades/totales_fuerza.py                 estado de hoy -> salida/totales_fuerza.json (reentrena si los pesos tienen 7 dias)
    python utilidades/totales_fuerza.py --entrenar      fuerza el reentrenamiento -> modelos/totales_fuerza.json
    python utilidades/totales_fuerza.py --medir nba --base base_nba.json      walk-forward contra la capa (ver abajo)
--base: [{gp, capa, real}] as-of, volcado de validar_mercados. EDGELINE_BASE = raiz con datos/.

Modelo. Para cada estadistica y memoria (vida media en dias), regresion ridge con olvido exponencial:
    y(local) = m + casa/2 + ataque(local) + defensa(visita);   y(visita) = m - casa/2 + ataque(visita) + defensa(local)
La suma de los dos lados es m' + F(local) + F(visita). Una segunda ridge (castigo elegido en el ultimo 20 % del entrenamiento) junta todas las
estadisticas y el nivel de la liga (3 memorias) en un solo total. Todo con juegos de dias anteriores; se reentrena cada 30 dias en la medicion.
"""
import argparse, datetime as dt, json, os, sys
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore", category=RuntimeWarning)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get("EDGELINE_BASE") or REPO
# clave de la capa: archivo, liga, marcador, vidas medias (dias), castigo (juegos), lo que se conserva entre temporadas
CFG = {"nba": ("nba", "NBA", "points", (15, 45, 150), 9, .4), "ncaamb": ("nba", "NCAAMB", "points", (20, 60, 200), 4, .4),
       "nfl": ("americano", "NFL", "points", (50, 150, 400), 7, .5), "ncaafb": ("americano", "NCAAFB", "points", (50, 150, 400), 5, .4)}
APLICAR = ("ncaamb", "nba", "ncaafb", "nfl")
NIVEL = (100, 400, 1500); DIAS_PESOS = 7; N_RES = 1500; K_PESO = 400.


def cargar(clave):
    arch, lg, m = CFG[clave][:3]
    d = pd.read_csv(os.path.join(BASE, "datos", arch + ".csv"), low_memory=False, encoding="utf-8-sig")
    d = d[(d.league == lg) & (pd.to_numeric(d.is_home, errors="coerce") == 1)].copy()
    n = lambda c: pd.to_numeric(d[c], errors="coerce") if c in d else pd.Series(np.nan, index=d.index)
    o = pd.DataFrame(dict(gp=d.gamePk.astype(str), f=pd.to_datetime(d.game_date.str[:10]), season=d.season.astype(str), h=d.team, a=d.opp))
    sh, sa = n(m), n(m + "_opp"); S = {"s": (sh, sa)}
    if arch == "nba":
        ps = lambda x: n("nba_fga" + x) + .44 * n("nba_fta" + x) + n("nba_tov" + x) - n("nba_oreb" + x)
        P = (ps("") + ps("_opp")) / 2; P = P.where(P > 40); mn = n("nba_min")
        if lg == "NBA": P = P * (240 / mn.where(mn > 200)).fillna(1)                    # prorroga: posesiones a 48 minutos
        S["pos"] = (P, P); S["ef"] = (100 * sh / P, 100 * sa / P)
        for k, c in (("t3a", "nba_fg3a"), ("fta", "nba_fta")): S[k] = (100 * n(c) / P, 100 * n(c + "_opp") / P)
        t3 = n("nba_fg3m").sum() / max(n("nba_fg3a").sum(), 1)                          # puntos con los triples a la tasa de la liga
        S["xs"] = tuple(p - 3 * (n("nba_fg3m" + x) - t3 * n("nba_fg3a" + x)) for p, x in ((sh, ""), (sa, "_opp")))
    else:
        for c in ("yards_total", "first_downs", "rush_att", "pass_att"): S[c] = (n(c), n(c + "_opp"))
        S["jug"] = tuple(n("rush_att" + x) + n("pass_att" + x) + n("sacks_taken" + x).fillna(0) for x in ("", "_opp"))
        if lg == "NFL": S["epa"] = tuple(n("epa_pass" + x) + n("epa_rush" + x) for x in ("", "_opp"))
    for k, (x, y) in S.items(): o["H_" + k], o["A_" + k] = np.asarray(x, float), np.asarray(y, float)
    o["t"] = o.H_s + o.A_s
    o = o[o.t.notna()].drop_duplicates("gp").sort_values(["f", "gp"]).reset_index(drop=True)
    if clave == "ncaamb":                                                                # rivales de otra division: un solo equipo
        v = pd.concat([o.h, o.a]).value_counts(); raro = set(v[v < 8].index)
        for c in "ha": o[c] = o[c].where(~o[c].isin(raro), "OTRO")
    return o, [k for k in S if o["H_" + k].notna().mean() > .3]


def fuerzas(o, ks, clave, historia=True):
    """-> (X as-of por juego, nombres, estado al dia siguiente del ultimo juego {rasgo: (m, F por equipo)}, equipos)."""
    _, _, _, HL, pen, brk = CFG[clave]
    eq = sorted(set(o.h) | set(o.a)); T = {t: i for i, t in enumerate(eq)}; n = len(T); q = 2 * n + 2
    hi, ai = o.h.map(T).values, o.a.map(T).values; dd = (o.f - o.f.min()).dt.days.values; ss = o.season.values
    grupos = {}
    for k in ks: grupos.setdefault((o["H_" + k].notna() & o["A_" + k].notna()).values.tobytes(), []).append(k)
    X, est = {}, {}; R = np.diag(np.r_[np.full(2 * n, float(pen)), 1e-3, 3.]); u, ini = np.unique(dd, return_index=True); fin = np.r_[ini[1:], len(o)]
    for hl in HL:
        for mb, gk in grupos.items():
            m = np.frombuffer(mb, bool); Y = np.stack([np.c_[o["H_" + k], o["A_" + k]] for k in gk], 2)
            A = np.zeros((q, q)); b = np.zeros((q, len(gk))); P = np.full((len(o), len(gk)), np.nan); ant = None; ns = 0
            for d0, i, j in zip(u, ini, fin):
                if ant is not None:
                    g = .5 ** ((d0 - ant[0]) / hl) if ss[i] == ant[1] else brk * .5 ** (min(d0 - ant[0], 30) / hl)
                    A *= g; b *= g
                ant = (d0, ss[i])
                if historia and ns >= 60:
                    be = np.linalg.solve(A + R, b); r = np.arange(i, j)
                    P[r] = 2 * be[-2] + be[hi[r]] + be[n + ai[r]] + be[ai[r]] + be[n + hi[r]]
                for r in range(i, j):
                    if not m[r]: continue
                    ns += 1
                    for lado, (x1, x2, s) in enumerate(((hi[r], n + ai[r], .5), (ai[r], n + hi[r], -.5))):
                        ix = np.array([x1, x2, q - 2, q - 1]); v = np.array([1, 1, 1, s]); A[np.ix_(ix, ix)] += np.outer(v, v); b[ix] += v[:, None] * Y[r, lado]
            be = np.linalg.solve(A * .5 ** (1 / hl) + R, b * .5 ** (1 / hl))
            for c, k in enumerate(gk):
                X["%s_%d" % (k, hl)] = P[:, c]; est["%s_%d" % (k, hl)] = (2 * be[-2, c], be[:n, c] + be[n:2 * n, c])
    dia = o.groupby("f").t.agg(["sum", "size"])                                          # nivel de la liga, solo dias anteriores
    for hl in NIVEL:
        s = c = 0.; v = {}; lam = .5 ** (1 / hl)
        for f, (x, y) in zip(dia.index, dia.values): v[f] = s / c if c > 30 else np.nan; s = s * lam ** y + x; c = c * lam ** y + y
        X["liga_%d" % hl] = o.f.map(v).values; est["liga_%d" % hl] = (s / c, np.zeros(n))
    X = pd.DataFrame(X)
    return X.values.astype(float), list(X.columns), est, eq


def ridge(X, y, al): return np.linalg.solve(X.T @ X + al * np.eye(X.shape[1]), X.T @ y)


def ajustar(X, t):
    """segunda ridge: todas las fuerzas -> total. -> (media, coeficientes por rasgo en unidades del total)"""
    mu, sd = np.nanmean(X, 0), np.nanstd(X, 0); sd = np.where(sd > 1e-9, sd, 1); Z = np.nan_to_num((X - mu) / sd); m = t.mean()
    c = int(len(t) * .8); m1 = t[:c].mean()
    al = min((30, 100, 300, 1000, 3000, 10000), key=lambda al: np.mean((t[c:] - m1 - Z[c:] @ ridge(Z[:c], t[:c] - m1, al)) ** 2))
    return m, ridge(Z, t - m, al) / sd, mu


def adelante(X, t, f, bloque=30, ini=500):
    d = (f - f.min()).dt.days.values; R = np.full(len(t), np.nan)
    for d0 in range(d[min(ini, len(t) // 3)], d.max() + 1, bloque):
        te = np.where((d >= d0) & (d < d0 + bloque))[0]; tr = np.where(d < d0)[0][-12000:]
        if len(te) and len(tr) >= 250: m, b, mu = ajustar(X[tr], t[tr]); R[te] = m + np.nan_to_num(X[te] - mu) @ b
    return R


def mezclar(R, capa, t, f):
    """w de R sobre la capa, aprendido dia a dia con lo anterior (previa 0.5 con el peso de 400 juegos)."""
    x, y = R - capa, t - capa; s2 = np.mean(x[:200] ** 2); num = den = 0.; out = np.empty(len(t)); i = 0; f = np.asarray(f)
    while i < len(t):
        j = i
        while j < len(t) and f[j] == f[i]: j += 1
        w = float(np.clip((num + .5 * K_PESO * s2) / (den + K_PESO * s2), 0, 1)); out[i:j] = capa[i:j] + w * x[i:j]
        num += (x[i:j] * y[i:j]).sum(); den += (x[i:j] ** 2).sum(); i = j
    return out, float(np.clip((num + .5 * K_PESO * s2) / (den + K_PESO * s2), 0, 1))


def con_base(clave, ruta):
    """walk-forward unido a la capa as-of -> tabla con t, capa, R y N (nuevo), y w final."""
    o, ks = cargar(clave); X, *_ = fuerzas(o, ks, clave); o["R"] = np.nan; ok = np.isfinite(X[:, 0]); s = o[ok].reset_index(drop=True)
    s["R"] = adelante(X[ok], s.t.values, s.f)
    b = pd.DataFrame(json.load(open(ruta))); b["gp"] = b.gp.astype(str); s = s.merge(b.drop_duplicates("gp")[["gp", "capa"]], on="gp")
    s = s[s.capa.notna() & s.R.notna()].reset_index(drop=True); s["N"], w = mezclar(s.R.values, s.capa.values.astype(float), s.t.values, s.f.values)
    return s, w


def z(d): d = np.asarray(d, float); return d.mean() / d.std(ddof=1) * len(d) ** .5


def medir(clave, ruta, guardar):
    s, w = con_base(clave, ruta); e = (abs(s.t - s.capa) - abs(s.t - s.N)).values; h = len(e) // 2; r = (s.t - s.N).values
    # over/under en 3 lineas cercanas a la media, con residuos empiricos anteriores (bloques de 30 dias)
    bl = (s.f - s.f.min()).dt.days.values // 30; B = np.full((len(s), 2, 3), np.nan); Q = B.copy(); t = s.t.values
    for k in np.unique(bl):
        tr = np.where(bl < k)[0][-1500:]; te = np.where(bl == k)[0]
        if len(tr) < 300: continue
        md = np.floor(t[tr].mean()) + .5
        for i, c in enumerate(("capa", "N")):
            q = np.sort(t[tr] - s[c].values[tr])
            for j, L in enumerate((md - 1, md, md + 1)):
                p = 1 - np.searchsorted(q, L - s[c].values[te], side="right") / len(q); y = t[te] > L; B[te, i, j] = (p - y) ** 2; Q[te, i, j] = (p > .5) == y
    m = np.isfinite(B[:, 0, 0]); u = (B[m, 0] - B[m, 1]).mean(1); g = len(u) // 2
    print("%s n %d | error medio capa %.3f nuevo %.3f | z %+.2f [%+.2f %+.2f] | sesgo %+.3f desv | w %.3f | O/U n %d acierto %.1f -> %.1f %% z %+.2f [%+.2f %+.2f]" % (
        clave, len(e), abs(s.t - s.capa).mean(), abs(r).mean(), z(e), z(e[:h]), z(e[h:]), -r.mean() / s.t.std(), w, m.sum(), 100 * Q[m, 0].mean(), 100 * Q[m, 1].mean(), z(u), z(u[:g]), z(u[g:])))
    if guardar:
        M = leer("modelos"); x = r[-N_RES:]
        M.setdefault("mezcla", {})[clave] = {"w": round(w, 4), "hasta": str(s.f.max())[:10], "n": len(s), "z": round(z(e), 2), "z_ou": round(z(u), 2),
                                             "residuos": [round(float(v - x.mean()), 1) for v in x]}
        escribir("modelos", M)


def leer(d):
    try: return json.load(open(os.path.join(REPO, d, "totales_fuerza.json"), encoding="utf-8"))
    except (OSError, ValueError): return {}


def escribir(d, x):
    ruta = os.path.join(REPO, d, "totales_fuerza.json")
    with open(ruta + ".tmp", "w", encoding="utf-8") as f: json.dump(x, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(ruta + ".tmp", ruta)


def main():
    a = argparse.ArgumentParser(); a.add_argument("--entrenar", action="store_true"); a.add_argument("--medir"); a.add_argument("--base"); a.add_argument("--guardar", action="store_true")
    a = a.parse_args()
    if a.medir: return medir(a.medir, a.base, a.guardar)
    M = leer("modelos"); hoy = dt.date.today(); W = M.setdefault("pesos", {}); sal = {"generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ligas": {}}
    previo = leer("salida").get("ligas") or {}; nuevo = False
    for clave in APLICAR:
        try:
            mz = M["mezcla"][clave]; o, ks = cargar(clave); p = W.get(clave)
            viejo = a.entrenar or not p or (hoy - dt.date.fromisoformat(p["entrenado"])).days >= DIAS_PESOS
            X, nom, est, eq = fuerzas(o, ks, clave, historia=viejo)
            if viejo:
                ok = np.isfinite(X[:, 0]); m, b, mu = ajustar(X[ok][-12000:], o.t.values[ok][-12000:]); nuevo = True
                p = W[clave] = {"entrenado": str(hoy), "n": int(ok.sum()), "m": round(float(m), 5), "b": {k: round(float(v), 7) for k, v in zip(nom, b)}, "mu": {k: round(float(v), 5) for k, v in zip(nom, mu)}}
            F = sum(p["b"][k] * est[k][1] for k in p["b"]); c = p["m"] + sum(p["b"][k] * (est[k][0] - p["mu"][k]) for k in p["b"])
            sal["ligas"][clave] = {"aplicar": True, "estado": str(o.f.max())[:10], "c": round(float(c), 3), "w": mz["w"], "equipos": {e: round(float(v), 3) for e, v in zip(eq, F)}, "residuos": mz["residuos"]}
            print("%s: %d juegos hasta %s, total medio %.1f, mas suben %s" % (clave, len(o), str(o.f.max())[:10], c, sorted(zip(np.round(F, 1).tolist(), eq))[-3:]))
        except Exception as e:                                                          # una liga con falla conserva su estado anterior
            print("%s: ERROR %s: %s" % (clave, type(e).__name__, str(e)[:160]))
            if clave in previo: sal["ligas"][clave] = previo[clave]
    if nuevo: escribir("modelos", M)
    escribir("salida", sal)


if __name__ == "__main__":
    main()
