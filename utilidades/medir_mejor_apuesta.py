# -*- coding: utf-8 -*-
"""
utilidades/medir_mejor_apuesta.py - cuanto deja "la mejor apuesta de cada partido" en cada deporte (29-dic-2026, Alejandro: "que todos
los deportes tengan ganancias... que diga que apuesta es mejor").

Repite la regla de la lectura unica sobre los partidos ya jugados: en cada partido se toma la opcion mas probable entre ganador (55 % o mas),
handicap y total que pague 1.50 o mas, a la cuota mediana de las casas (cierre), 1 u. Probabilidad = la casa sin comision, que es la que
publica la lectura en estas ligas. LMP: totales del modelo bayesiano (fuera de muestra) por rango de probabilidad.
Escribe modelos/sistemas_ganancia.json, que lee utilidades/picks_ganancia.py. Un sistema "paga" solo si cumple todo:
  200 apuestas o mas en el periodo reciente, ROI positivo en los dos periodos y ROI reciente positivo aun restando su margen de error (95 %).

    python utilidades/medir_mejor_apuesta.py --lmp res.csv [--datos trabajo/datos/datos]     # res.csv sale de minar_bayes_lmp.py --salida res.json
Necesita numpy y pandas (solo medicion, fuera de Actions).
"""
import argparse, json, os, sys
import numpy as np, pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from nucleo import lineas_hist as LH

PISO, P_CLARO = 1.50, 0.55
FUERA = "live odds|teamrankings|accuscore|numberfire"


def dec(a):
    a = pd.to_numeric(a, errors="coerce"); a = a.where(a.abs() >= 100)
    return pd.Series(np.where(a > 0, 1 + a / 100, 1 - 100 / a), index=a.index)


def resultados(D):
    """game_id de ESPN -> (local, visita)."""
    R = {}
    for lg in ("nba", "ncaamb", "ncaafb"):
        e = pd.read_csv(os.path.join(D, "equipos", "espn_%s_equipos.csv" % lg), encoding="utf-8-sig", low_memory=False, usecols=["game_id", "is_home", "marcador"]).dropna()
        e["game_id"] = e.game_id.astype("int64")
        h, a = [e[e.is_home == k].drop_duplicates("game_id").set_index("game_id").marcador for k in (1, 0)]
        for g in h.index.intersection(a.index):
            R[g] = (float(h[g]), float(a[g]))
    for csv, lg, col in (("beisbol.csv", "mlb", "runs"), ("hockey.csv", "nhl", "goals")):
        b = pd.read_csv(os.path.join(D, csv), encoding="utf-8-sig", low_memory=False); b = b[(b.league == lg.upper()) & (b.is_home == 1)]; ix = {}
        for f, t, o, x, y in zip(b.game_date.astype(str).str[:10], b.team, b.opp, b[col], b[col + "_opp"]):
            ix.setdefault((LH._equipo(lg, t), LH._equipo(lg, o)), {}).setdefault(f, []).append((x, y))
        for r in pd.read_csv(os.path.join(D, "equipos", "espn_%s_juegos.csv" % lg), encoding="utf-8-sig").itertuples():
            v = ix.get((LH._equipo(lg, r.local), LH._equipo(lg, r.visita)), {}); f = str(r.game_date)[:10]; c = v.get(f)
            if c is None and lg == "nhl":            # ESPN fecha en UTC; en beisbol no, por las series
                q = [v[k] for k in ((pd.Timestamp(f) + pd.Timedelta(days=i)).strftime("%Y-%m-%d") for i in (-1, 1)) if k in v]; c = q[0] if len(q) == 1 else None
            if c and len(c) == 1:
                R[int(r.game_id)] = c[0]
    return R


def opciones(D):
    """una fila por apuesta posible: liga, id, f, tipo, c (cuota), p (casa sin comision), u (ganancia de 1 u)."""
    d = pd.read_csv(os.path.join(D, "mercado", "espn_cuotas.csv"), low_memory=False)
    d["game_id"] = pd.to_numeric(d.game_id, errors="coerce"); d = d[d.game_id.notna() & (d.liga != "nfl") & ~d.casa.str.lower().str.contains(FUERA, na=True)].copy()
    d["game_id"] = d.game_id.astype("int64")
    for k in ("ml_home", "ml_away", "over", "under"): d["c_" + k] = dec(d[k])
    G = d.groupby("game_id"); moda = lambda v: v.mode().iloc[0] if v.notna().any() else np.nan
    m = G[["c_ml_home", "c_ml_away"]].median(); m["liga"], m["f"], m["total"], m["spread_home"] = G.liga.first(), G.game_date.first(), G.total.agg(moda), G.spread_home.agg(moda)
    t = d.merge(m.total.rename("tm"), left_on="game_id", right_index=True); m = m.join(t[t.total == t.tm].groupby("game_id")[["c_over", "c_under"]].median())
    R = resultados(D); m["rh"], m["ra"] = [m.index.map(lambda g: R.get(g, (np.nan,) * 2)[i]) for i in (0, 1)]; m = m.reset_index()
    n = pd.read_csv(os.path.join(D, "mercado", "nfl_lineas.csv"), encoding="utf-8-sig"); n = n[n.home_score.notna()]
    m = pd.concat([m, pd.DataFrame(dict(game_id=n.game_id, liga="nfl", f=n.game_date, c_ml_home=dec(n.home_moneyline), c_ml_away=dec(n.away_moneyline), spread_home=-n.spread_line,
                                        total=n.total_line, c_over=dec(n.over_odds), c_under=dec(n.under_odds), rh=n.home_score, ra=n.away_score,
                                        h1=dec(n.home_spread_odds), h2=dec(n.away_spread_odds)))], ignore_index=True)
    m = m[m.rh.notna() & m.ra.notna() & (m.rh + m.ra > 0)]; B = []

    def dos(x, tipo, c1, c2, dif):
        s = 1 / c1 + 1 / c2; ok = s.between(1, 1.12)
        for c, g in ((c1, dif > 0), (c2, dif < 0)):
            B.append(pd.DataFrame(dict(liga=x.liga, id=x.game_id.astype(str), f=x.f.astype(str), tipo=tipo, c=c, p=1 / c / s, u=np.where(dif == 0, 0, np.where(g, c - 1, -1))))[ok])
    dos(m, "Ganador", m.c_ml_home, m.c_ml_away, m.rh - m.ra)
    dos(m, "Total", m.c_over, m.c_under, m.rh + m.ra - m.total)
    x = m[m.spread_home.notna() & (m.spread_home != 0) & ~m.liga.isin(["mlb", "nhl"])]      # la fuente no trae el precio del handicap: -110 (NFL si lo trae)
    dos(x, "Handicap", x.h1.fillna(1.909), x.h2.fillna(1.909), x.rh - x.ra + x.spread_home)
    f = pd.read_csv(os.path.join(D, "mercado", "futbol_cuotas.csv"), encoding="utf-8-sig", low_memory=False); N = lambda c: pd.to_numeric(f["fd_" + c], errors="coerce")
    hg, ag = N("FTHG").fillna(N("HG")), N("FTAG").fillna(N("AG"))
    for cols, ys, tipo in ((("AvgCH", "AvgCD", "AvgCA"), (hg > ag, hg == ag, hg < ag), "Ganador"), (("AvgC_mas2.5", "AvgC_menos2.5"), (hg + ag > 2.5, hg + ag < 2.5), "Total")):
        s = sum(1 / N(c) for c in cols); ok = s.between(1, 1.15) & hg.notna() & ag.notna()
        for c, y in zip(cols, ys):
            B.append(pd.DataFrame(dict(liga=f.league.str.lower(), id=f.gamePk.astype(str), f=f.game_date.astype(str), tipo=tipo, c=N(c), p=1 / N(c) / s, u=np.where(y, N(c) - 1, -1)))[ok])
    return pd.concat(B, ignore_index=True)


def marca(u, c):
    u, c = np.asarray(u, float), np.asarray(c, float); n = len(u)
    if n < 2:
        return {"n": n}
    ee = u.std(ddof=1) / n ** .5; k = u != 0
    return {"n": n, "ganadas": int((u > 0).sum()), "acierto": round(float((u[k] > 0).mean()), 5), "equilibrio": round(float((1 / c).mean()), 4), "cuota_media": round(float(c.mean()), 3),
            "roi": round(float(u.mean()), 4), "roi_bajo": round(float(u.mean() - 1.96 * ee), 4), "roi_alto": round(float(u.mean() + 1.96 * ee), 4)}


def paga(antes, reciente):
    return bool(reciente.get("n", 0) >= 200 and antes.get("roi", -1) > 0 and reciente["roi_bajo"] > 0)


def sistema(x, corte):
    """x ordenado por fecha con u, c, f; corte = primera fecha del periodo reciente."""
    a, b = x[x.f < corte], x[x.f >= corte]; s = {"desde": x.f.min()[:10], "hasta": x.f.max()[:10], "corte": corte, "todo": marca(x.u, x.c), "antes": marca(a.u, a.c), "reciente": marca(b.u, b.c)}
    s["paga"] = paga(s["antes"], s["reciente"]); return s


def lmp(ruta):
    d = pd.read_csv(ruta); d = d[~d.duplicated(["fecha", "h", "a"], keep=False) & d.todo_mo.notna() & d.lin.notna() & d.co.notna()].copy(); T = d.rh + d.ra; d = d[T != d.lin]; T = d.rh + d.ra
    o = d.todo_mo >= .5; d["p"] = np.where(o, d.todo_mo, 1 - d.todo_mo); d["c"] = np.where(o, d.co, d.cu); d["u"] = np.where((T > d.lin) == o, d.c - 1, -1); d["f"] = d.fecha.astype(str)
    d = d[d.c >= 1.75].sort_values("f"); S = {}
    for nm, lo, hi in (("60 % o mas", .60, 1.01), ("55 a 60 %", .55, .60), ("50 a 55 %", .50, .55)):
        S[nm] = dict(sistema(d[(d.p >= lo) & (d.p < hi)], "2023-07-01"), p_min=lo, p_max=hi)
    return S


def main():
    a = argparse.ArgumentParser(); a.add_argument("--datos", default=os.path.join(REPO, "trabajo", "datos", "datos")); a.add_argument("--lmp", required=True); a = a.parse_args()
    B = opciones(a.datos); E = B[(B.c >= PISO) & ~((B.tipo == "Ganador") & (B.p < P_CLARO))].sort_values(["p", "tipo"], ascending=[False, True]).drop_duplicates(["liga", "id"]).sort_values("f", kind="stable")
    ligas = {}
    for lg, x in E.groupby("liga"):
        ligas[lg] = dict(sistema(x, x.f.iloc[len(x) // 2]), por_tipo={t: marca(y.u, y.c) for t, y in x.groupby("tipo")})
    out = {"medido": pd.Timestamp.now().strftime("%Y-%m-%d"), "regla": "opcion mas probable del partido con cuota %.2f o mas, a la cuota mediana de cierre" % PISO,
           "criterio": "200+ apuestas recientes, ROI positivo en los dos periodos y ROI reciente positivo restando su margen de error (95 %)",
           "todas": marca(E.u, E.c), "ligas": ligas, "lmp_totales": lmp(a.lmp)}
    with open(os.path.join(REPO, "modelos", "sistemas_ganancia.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    ver = lambda k, s: print("%-14s n %6d acierto %.1f %% ROI %+.1f %% | antes %+.1f | reciente %+.1f (%+.1f a %+.1f) %s" % (
        k, s["todo"]["n"], 100 * s["todo"]["acierto"], 100 * s["todo"]["roi"], 100 * s["antes"]["roi"], 100 * s["reciente"]["roi"], 100 * s["reciente"]["roi_bajo"], 100 * s["reciente"]["roi_alto"], "PAGA" if s["paga"] else ""))
    for k, s in ligas.items(): ver(k, s)
    for k, s in out["lmp_totales"].items(): ver("lmp " + k, s)
    print("todas", out["todas"])


if __name__ == "__main__":
    main()
