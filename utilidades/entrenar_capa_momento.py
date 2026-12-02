# -*- coding: utf-8 -*-
"""
utilidades/entrenar_capa_momento.py - capa de momento: los ángulos predicen hacia dónde se mueve la línea entre la
apertura y el cierre (claude/angulos-momento-linea-2026-12-01.md).

Objetivo: d = logit(p cierre sin vig) − logit(p apertura sin vig) del local, mediana de las casas de ESPN con apertura y
cierre a 2 vías (datos/mercado/espn_cuotas.csv). Rasgos: nucleo/rasgos_equipo.py (la misma definición que usa producción)
+ logit de la apertura. Ridge (numpy, forma cerrada), walk-forward por temporada; el ajuste final va a
modelos/capa_momento.json y lo lee utilidades/decision_mixta.py (stdlib).

Regla de uso (sombra): para el lado que se va a apostar, si el movimiento predicho va hacia ese lado (su precio va a
empeorar) -> "apostar ya"; si va en contra (su precio va a mejorar) -> "esperar al cierre".

Corre fuera de Actions (numpy y pandas):  python utilidades/entrenar_capa_momento.py nhl mlb
"""
import io, json, math, os, sys, datetime as dt
import numpy as np, pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(AQUI)
sys.path.insert(0, REPO)
from nucleo import rasgos_equipo as RE  # noqa: E402

SALIDA = os.path.join(REPO, "modelos", "capa_momento.json")
ALPHAS = (10, 100, 1000, 5000, 20000)
LIGA_RE = {"nhl": "NHL", "mlb": "MLB"}
UMBRAL = 0.04
OFFSETS = {"nhl": (-1, 0), "mlb": (0,)}          # |movimiento predicho| en logit para dar una recomendacion


def _imp(a):
    a = np.asarray(a, float); return np.where(a < 0, -a / (-a + 100.0), 100.0 / (a + 100.0))


def mercado(liga):
    c = pd.read_csv(os.path.join(REPO, "datos", "mercado", "espn_cuotas.csv"), low_memory=False)
    c = c[(c.liga == liga) & (c.estado == "ok")]
    c = c[~c.casa.astype(str).str.lower().str.contains("live|accuscore|teamrankings|numberfire")]
    c = c.dropna(subset=["ml_home_open", "ml_away_open", "ml_home_close", "ml_away_close"])
    for k in ["ml_home_open", "ml_away_open", "ml_home_close", "ml_away_close"]:
        c = c[c[k].abs() >= 100]
    io_, ao, ic, ac = _imp(c.ml_home_open), _imp(c.ml_away_open), _imp(c.ml_home_close), _imp(c.ml_away_close)
    ok = (io_ + ao > 1.0) & (ic + ac > 1.0) & (io_ + ao < 1.15) & (ic + ac < 1.15)
    c = c[ok].copy(); c["po"] = (io_ / (io_ + ao))[ok]; c["pc"] = (ic / (ic + ac))[ok]
    g = c.groupby("game_id").agg(p_open=("po", "median"), p_close=("pc", "median")).reset_index()
    e = pd.read_csv(os.path.join(REPO, "datos", "equipos", "espn_%s_juegos.csv" % liga))
    return g.merge(e[["game_id", "game_date", "local", "visita"]], on="game_id")


def armar(liga):
    H = RE.Historial(LIGA_RE[liga]); F = H.juegos()
    X = pd.DataFrame([dict(fecha=r["fecha"], temp=r["temp"], local=r["local"], visita=r["visita"], **r["x"]) for r in F])
    X["f"] = pd.to_datetime(X.fecha)
    g = mercado(liga); g["f"] = pd.to_datetime(g.game_date)
    # nombres: abreviaturas (NHL) contra nombres completos de ESPN, por coincidencia de fechas
    from collections import Counter
    cnt = Counter()
    for dd in OFFSETS[liga]:
        t = g.copy(); t["f"] = t.f + pd.Timedelta(days=dd)
        m = X.merge(t, on="f", suffixes=("", "_e"))
        cnt.update(zip(m.local, m.local_e)); cnt.update(zip(m.visita, m.visita_e))
    M = {}
    for (a, b), _ in cnt.most_common():
        if a not in M and b not in M.values():
            M[a] = b
    X["le"] = X["local"].map(M); X["ve"] = X["visita"].map(M)
    # Fecha de ESPN: NHL viene en UTC (un dia despues en juegos nocturnos), MLB en fecha local. Si un juego de ESPN
    # empata con dos juegos (serie o ida y vuelta), se descarta: tomar el de al lado mete su resultado en los rasgos.
    partes = []
    for dd in OFFSETS[liga]:
        t = g[["f", "local", "visita", "p_open", "p_close", "game_id"]].rename(columns={"local": "le", "visita": "ve"}).copy()
        t["f"] = t.f + pd.Timedelta(days=dd)
        partes.append(X.merge(t, on=["f", "le", "ve"]))
    J = pd.concat(partes)
    dup = J.game_id.value_counts(); J = J[J.game_id.map(dup) == 1]
    J = J.drop_duplicates(["fecha", "local", "visita"], keep=False)
    J = J.sort_values("fecha").reset_index(drop=True)
    print("  %s: %d juegos con apertura y cierre (de %d en ESPN)" % (liga, len(J), len(g)))
    return J


def ridge(Xs, y, a):
    k = Xs.shape[1]
    A = Xs.T @ Xs + a * np.eye(k); b = Xs.T @ (y - y.mean())
    beta = np.linalg.solve(A, b)
    return y.mean() - 0.0, beta


def entrenar(liga):
    J = armar(liga)
    cols = [c for c in J.columns if c.startswith(("d_", "h_", "a_"))] + ["gira_visita", "regreso_local", "temprano"]
    Xm = J[cols].astype(float).fillna(0.0)
    Xm["lg_apertura"] = np.log(J.p_open / (1 - J.p_open)); cols = cols + ["lg_apertura"]
    d = (np.log(J.p_close / (1 - J.p_close)) - np.log(J.p_open / (1 - J.p_open))).values
    temps = J.temp.astype(str).str[:4].astype(int).values
    pred = np.full(len(J), np.nan)
    for t in sorted(set(temps))[1:]:
        tr = temps < t; te = temps == t
        if tr.sum() < 800:
            continue
        mu = Xm[tr].mean().values; sd = Xm[tr].std().replace(0, 1).values; Z = (Xm.values - mu) / sd
        tv = temps[tr].max(); fi = tr & (temps < tv); va = tr & (temps == tv)
        if fi.sum() < 500:
            fi = tr.copy(); va = np.zeros_like(tr)
            idx = np.where(tr)[0]; fi[idx[int(len(idx) * .75):]] = False; va[idx[int(len(idx) * .75):]] = True
        best = min(ALPHAS, key=lambda a: np.mean(((Z[va] @ ridge(Z[fi], d[fi], a)[1] + d[fi].mean()) - d[va]) ** 2))
        b0, b = ridge(Z[tr], d[tr], best)
        pred[te] = b0 + Z[te] @ b
    ok = ~np.isnan(pred)
    c = float(np.corrcoef(pred[ok], d[ok])[0, 1]); n = int(ok.sum())
    s = ok & (np.abs(np.nan_to_num(pred)) > UMBRAL)
    gan = np.sign(pred[s]) * d[s]
    h = np.array_split(gan, 2)
    wf = dict(n=n, corr=c, z=float(c * math.sqrt(n - 2) / math.sqrt(1 - c * c)), n_senal=int(s.sum()),
              acierta_direccion=float((np.sign(pred[s]) == np.sign(d[s])).mean()), mov_a_favor=float(gan.mean()),
              mitades=[float(h[0].mean()), float(h[1].mean())])
    print("  walk-forward: %s" % {k: (round(v, 3) if isinstance(v, float) else v) for k, v in wf.items()})
    mu = Xm.mean().values; sd = Xm.std().replace(0, 1).values; Z = (Xm.values - mu) / sd
    best = 1000
    b0, b = ridge(Z, d, best)
    return dict(rasgos=cols, media=mu.tolist(), sd=sd.tolist(), intercepto=float(b0), beta=b.tolist(), alpha=best,
                umbral=UMBRAL, walk_forward=wf, nombres_espn=None)


def main():
    ligas = [a for a in sys.argv[1:] if not a.startswith("-")] or ["nhl", "mlb"]
    out = {}
    if os.path.exists(SALIDA):
        out = json.load(io.open(SALIDA, encoding="utf-8"))
    out["generado"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    out["nota"] = "Sombra: recomienda apostar ya / esperar; no cambia picks hasta medirlo en vivo."
    for lg in ligas:
        print(lg)
        out[lg] = entrenar(lg)
    with io.open(SALIDA, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("escrito", SALIDA)


if __name__ == "__main__":
    main()
