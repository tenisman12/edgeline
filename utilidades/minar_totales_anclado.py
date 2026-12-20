"""Totales anclados al mercado (20-dic-2026, Alejandro: "necesito un modelo preciso para totales o que no haya tanto error").

Problema: el total propio del modelo de NFL promete 59 % y acierta 47 % en vivo (160 juegos), y en LMP el total base contra la
linea de BetExplorer da 49.1 % (ROI -8.2 %). Hipotesis (escrita antes de correr): partir de la probabilidad SIN VIG del mercado
y moverla poco con rasgos de partido as-of da una p calibrada (promete lo que acierta) y quiza ROI > 0.

Modelo: logit p_over = logit p_mercado + sum(beta_i * x_i), logistica con castigo L2 (lambda), rasgos estandarizados.
Medicion: walk-forward por temporada (entrena con temporadas previas, prueba la siguiente). La configuracion (conjunto de
rasgos y lambda) se ELIGE en cada temporada solo con el resultado fuera de muestra de las temporadas anteriores (anidado),
para no mirar toda la muestra. Se reporta k (configuraciones probadas), log loss contra el mercado, z, mitades, calibracion
y ROI al precio de cierre por umbral de EV.

NFL: datos/mercado/nfl_lineas.csv (cierre over/under 2018-2026) + prueba en vivo 2026 con los 160 totales calificados de
salida/historial_predicciones_calificado.csv (p_mercado y cuota guardados antes del juego).
LMP: mercado/betexplorer/lmp_*_principal.csv (cierre promedio BetExplorer, vig ~7 %).

    cd C:\\Edgeline_repo
    $env:EDGELINE_BASE = "C:\\Edgeline_repo"
    python utilidades/minar_totales_anclado.py            # mide y escribe trabajo/minar/2026-12-20_totales_anclado.json
    python utilidades/minar_totales_anclado.py --guardar  # ademas escribe modelos/total_anclado.json (NFL)

Fuera de Actions (numpy, pandas).
"""
import os, sys, glob, json, argparse
from collections import defaultdict, deque
import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from nucleo import io  # noqa: E402

LAMS = (3, 30, 300, 3000)
UMBRALES = (0.0, 0.02, 0.04, 0.06)
NFL_RASGOS = ["line", "spr_le3", "wind", "cold", "dome", "prime", "late"]   # los que existen en vivo (nucleo/total_anclado.py)


def lg(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def sg(z):
    return 1 / (1 + np.exp(-z))


def ajustar(X, y, off, lam):
    b = np.zeros(X.shape[1])
    for _ in range(30):
        p = sg(off + X @ b)
        H = X.T @ (X * (p * (1 - p))[:, None]) + lam * np.eye(len(b))
        b += np.linalg.solve(H, X.T @ (y - p) - lam * b)
    return b


def ll(y, p):
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def wf(d, F, cols, lam, desde, hasta):
    """Walk-forward por temporada. Devuelve DataFrame con p (modelo), pm (mercado), y, cuotas y temporada."""
    ok = d.y.notna()
    out = []
    for S in range(desde, hasta + 1):
        tr, te = ok & (d.season < S), ok & (d.season == S)
        if te.sum() == 0 or tr.sum() < 300:
            continue
        X = F[cols].values.astype(float)
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
        Xs = (X - mu) / sd
        b = ajustar(Xs[tr], d.y[tr].values, lg(d.pm[tr].values), lam)
        out.append(pd.DataFrame({"p": sg(lg(d.pm[te].values) + Xs[te] @ b), "pm": d.pm[te].values, "y": d.y[te].values,
                                 "do": d.do[te].values, "du": d.du[te].values, "s": S}))
    return pd.concat(out, ignore_index=True)


def resumen(o):
    dif = ll(o.y, o.pm) - ll(o.y, o.p)
    h = len(o) // 2
    lado_p = np.maximum(o.p, 1 - o.p)
    acierto = np.where(o.p >= 0.5, o.y, 1 - o.y)
    r = {"n": int(len(o)), "logloss_vs_mercado_mil": round(dif.mean() * 1000, 2),
         "z": round(float(dif.mean() / dif.std() * np.sqrt(len(o))), 2),
         "mitades_mil": [round(dif[:h].mean() * 1000, 2), round(dif[h:].mean() * 1000, 2)],
         "promete_lado": round(float(lado_p.mean()), 3), "acierta_lado": round(float(acierto.mean()), 3), "roi": {}}
    for th in UMBRALES:
        evo, evu = o.p * o.do - 1, (1 - o.p) * o.du - 1
        bo = evo > th
        bu = (evu > th) & ~bo
        u = pd.concat([(o.y * o.do - 1)[bo], ((1 - o.y) * o.du - 1)[bu]])
        s = pd.concat([o.s[bo], o.s[bu]])
        if len(u) == 0:
            continue
        r["roi"]["EV>%d%%" % round(th * 100)] = {
            "n": int(len(u)), "over": int(bo.sum()), "under": int(bu.sum()), "roi_pct": round(u.mean() * 100, 1),
            "z": round(float(u.mean() / u.std() * np.sqrt(len(u))), 2) if len(u) > 1 else None,
            "por_temporada": {int(k): round(v * 100, 1) for k, v in u.groupby(s).mean().items()}}
    return r


def anidado(cfg, desde):
    """Para cada temporada S >= desde, elige la configuracion con mejor log loss fuera de muestra en temporadas < S."""
    sel, elegidas = [], {}
    temporadas = sorted(set().union(*[set(o.s) for o in cfg.values()]))
    for S in [t for t in temporadas if t >= desde]:
        def score(k):
            o = cfg[k][cfg[k].s < S]
            return (ll(o.y, o.pm) - ll(o.y, o.p)).mean() if len(o) else -9
        best = max(cfg, key=score)
        elegidas[int(S)] = "%s lam %s" % best
        sel.append(cfg[best][cfg[best].s == S])
    return pd.concat(sel, ignore_index=True), elegidas


def dec_am(a):
    a = np.asarray(a, dtype=float)
    return np.where(a > 0, 1 + a / 100, 1 + 100 / np.abs(a))


# ------------------------------------------------------------------ NFL
def nfl_datos():
    d = pd.read_csv(io.ruta("datos", "mercado", "nfl_lineas.csv"), encoding="utf-8-sig")
    d = d.dropna(subset=["total", "total_line", "over_odds", "under_odds"]).copy()
    d["game_date"] = pd.to_datetime(d.game_date)
    d = d.sort_values(["game_date", "gametime", "game_id"]).reset_index(drop=True)
    d["do"], d["du"] = dec_am(d.over_odds), dec_am(d.under_odds)
    d["pm"] = (1 / d.do) / (1 / d.do + 1 / d.du)
    d["res"] = d.total - d.total_line
    d["y"] = np.where(d.res > 0, 1.0, np.where(d.res < 0, 0.0, np.nan))
    hr = pd.to_numeric(d.gametime.str[:2], errors="coerce")
    dome = d.roof.isin(["dome", "closed"])
    wind = np.where(dome, 0, d.wind.fillna(d.wind.median()))
    temp = np.where(dome, 70, d.temp.fillna(60))
    F = pd.DataFrame(index=d.index)
    F["line"] = (d.total_line - 45) / 5
    F["spr_le3"] = (d.spread_line.abs() <= 3).astype(float)
    F["wind"] = np.clip(wind - 8, 0, None) / 5
    F["cold"] = (temp < 35).astype(float)
    F["dome"] = dome.astype(float)
    F["prime"] = ((hr >= 19) | (d.weekday != "Sunday")).astype(float)
    F["late"] = (d.week >= 13).astype(float)
    F["div"] = d.div_game.astype(float)
    F["post"] = (d.game_type != "REG").astype(float)
    # tendencias as-of (lo que el mercado ya deberia saber): residuo de la liga, del equipo, del arbitro, de la temporada,
    # ataque/defensa contra el total implicito y cambio de QB
    lgq, tm, ref, sz = deque(maxlen=80), defaultdict(lambda: deque(maxlen=8)), defaultdict(list), defaultdict(list)
    off, dfn, qb = defaultdict(lambda: deque(maxlen=6)), defaultdict(lambda: deque(maxlen=6)), {}
    cols = defaultdict(dict)
    for _, g in d.groupby("game_date", sort=True):
        for i, r in g.iterrows():
            cols["lgdrift"][i] = np.mean(lgq) / 3 if len(lgq) >= 20 else 0
            th, ta = tm[r.home_team], tm[r.away_team]
            cols["team"][i] = (sum(th) / (len(th) + 4) + sum(ta) / (len(ta) + 4)) / 3
            rr = ref[r.referee] if isinstance(r.referee, str) else []
            cols["ref"][i] = sum(rr) / (len(rr) + 30) / 3
            cols["seas"][i] = sum(sz[r.season]) / (len(sz[r.season]) + 40) / 3
            cols["offf"][i] = sum(off[r.home_team]) / (len(off[r.home_team]) + 3) + sum(off[r.away_team]) / (len(off[r.away_team]) + 3)
            cols["deff"][i] = sum(dfn[r.home_team]) / (len(dfn[r.home_team]) + 3) + sum(dfn[r.away_team]) / (len(dfn[r.away_team]) + 3)
            cols["qbchg"][i] = sum(1 for s_ in ("home", "away") if r[s_ + "_team"] in qb and isinstance(r[s_ + "_qb_id"], str)
                                   and qb[r[s_ + "_team"]] != r[s_ + "_qb_id"])
        for i, r in g.iterrows():
            lgq.append(r.res); tm[r.home_team].append(r.res); tm[r.away_team].append(r.res); sz[r.season].append(r.res)
            if isinstance(r.referee, str):
                ref[r.referee].append(r.res)
            for s_ in ("home", "away"):
                if isinstance(r[s_ + "_qb_id"], str):
                    qb[r[s_ + "_team"]] = r[s_ + "_qb_id"]
            ih, ia = r.total_line / 2 + r.spread_line / 2, r.total_line / 2 - r.spread_line / 2
            off[r.home_team].append(r.home_score - ih); dfn[r.home_team].append(r.away_score - ia)
            off[r.away_team].append(r.away_score - ia); dfn[r.away_team].append(r.home_score - ih)
    for k, v in cols.items():
        F[k] = pd.Series(v)
    return d, F


NFL_SETS = {"vivo7": NFL_RASGOS, "clima+partido": NFL_RASGOS + ["div"],
            "tendencias": ["lgdrift", "team", "ref", "seas", "offf", "deff", "qbchg"],
            "todo": NFL_RASGOS + ["div", "post", "lgdrift", "team", "ref", "seas", "offf", "deff", "qbchg"]}

ABBR = {'Arizona Cardinals': 'ARI', 'Atlanta Falcons': 'ATL', 'Baltimore Ravens': 'BAL', 'Buffalo Bills': 'BUF',
        'Carolina Panthers': 'CAR', 'Chicago Bears': 'CHI', 'Cincinnati Bengals': 'CIN', 'Cleveland Browns': 'CLE',
        'Dallas Cowboys': 'DAL', 'Denver Broncos': 'DEN', 'Detroit Lions': 'DET', 'Green Bay Packers': 'GB',
        'Houston Texans': 'HOU', 'Indianapolis Colts': 'IND', 'Jacksonville Jaguars': 'JAX', 'Kansas City Chiefs': 'KC',
        'Las Vegas Raiders': 'LV', 'Los Angeles Chargers': 'LAC', 'Los Angeles Rams': 'LA', 'Miami Dolphins': 'MIA',
        'Minnesota Vikings': 'MIN', 'New England Patriots': 'NE', 'New Orleans Saints': 'NO', 'New York Giants': 'NYG',
        'New York Jets': 'NYJ', 'Philadelphia Eagles': 'PHI', 'Pittsburgh Steelers': 'PIT', 'San Francisco 49ers': 'SF',
        'Seattle Seahawks': 'SEA', 'Tampa Bay Buccaneers': 'TB', 'Tennessee Titans': 'TEN', 'Washington Commanders': 'WAS'}


def nfl_vivo_2026():
    """Los totales NFL 2026 calificados en vivo (lo que el modelo del repo prometio 59 % y acerto 47 %)."""
    h = pd.read_csv(os.path.join(REPO, "salida", "historial_predicciones_calificado.csv"), low_memory=False)
    t = h[(h.liga == "nfl") & (h.mercado.astype(str).str.startswith("Total")) & (h.estado == "calificado")].copy()
    gw = h[(h.liga == "nfl") & (h.mercado == "Ganador")].drop_duplicates("id").set_index("id").p_mercado
    sched = pd.read_csv(io.ruta("datos", "mercado", "nfl_lineas.csv"), encoding="utf-8-sig")
    sched = sched[sched.season == 2026][["home_team", "away_team", "roof"]]
    clima = pd.read_csv(io.ruta("datos", "equipos", "nfl_clima.csv"), encoding="utf-8-sig")
    t["H"], t["A"] = t.home.map(ABBR), t.away.map(ABBR)
    m = t.merge(sched, left_on=["H", "A"], right_on=["home_team", "away_team"], how="left")
    m = m.merge(clima.rename(columns={"estadio": "H"}), on=["fecha", "H"], how="left")
    m["real"] = pd.to_numeric(m.real, errors="coerce")
    m["linea"] = pd.to_numeric(m.linea, errors="coerce")
    m["p_mercado"] = pd.to_numeric(m.p_mercado, errors="coerce")
    m["p_modelo"] = pd.to_numeric(m.p_modelo, errors="coerce")
    m["pm"] = np.where(m.lado == "over", m.p_mercado, 1 - m.p_mercado)
    ds = dec_am(pd.to_numeric(m.cuota, errors="coerce"))
    vig = 1 / ds - m.p_mercado
    dot = 1 / ((1 - m.p_mercado) + vig)
    m["do"], m["du"] = np.where(m.lado == "over", ds, dot), np.where(m.lado == "over", dot, ds)
    m["y"] = np.where(m.real > m.linea, 1.0, np.where(m.real < m.linea, 0.0, np.nan))
    fecha = pd.to_datetime(m.fecha)
    dome = m.roof.isin(["dome", "closed"])
    ph = pd.to_numeric(m.id.map(gw), errors="coerce")
    G = pd.DataFrame({"line": (m.linea - 45) / 5, "spr_le3": ((ph - 0.5).abs() <= 0.09).astype(float),
                      "wind": np.clip(np.where(dome, 0, m.viento_mph.fillna(8)) - 8, 0, None) / 5,
                      "cold": ((~dome) & (m.temp_f < 35)).astype(float), "dome": dome.astype(float),
                      # sin hora en el historial: jueves, lunes y sabado = horario estelar
                      "prime": (fecha.dt.dayofweek != 6).astype(float), "late": (fecha >= "2026-12-03").astype(float)})
    return m, G


def nfl(res, guardar):
    d, F = nfl_datos()
    cfg = {(k, lam): wf(d, F, c, lam, 2019, 2026) for k, c in NFL_SETS.items() for lam in LAMS}
    res["nfl"] = {"k_configuraciones": len(cfg), "fijo": {}, "anidado": None}
    for k, o in cfg.items():
        res["nfl"]["fijo"]["%s lam %s" % k] = resumen(o[o.s >= 2020])
    o, el = anidado(cfg, 2021)
    res["nfl"]["anidado"] = dict(resumen(o), elegidas=el)
    # modelo final (rasgos que existen en vivo, lambda 300) entrenado con todo lo jugado
    ok = d.y.notna()
    X = F[NFL_RASGOS].values.astype(float)
    mu, sd = X[ok].mean(0), X[ok].std(0) + 1e-9
    b = ajustar((X[ok] - mu) / sd, d.y[ok].values, lg(d.pm[ok].values), 300)
    m, G = nfl_vivo_2026()
    p = sg(lg(m.pm.values) + ((G[NFL_RASGOS].values - mu) / sd) @ b)
    ov = m.assign(p=p, s=2026).dropna(subset=["y", "pm", "do", "du"])
    rep_modelo = ov.assign(p=np.where(ov.lado == "over", ov.p_modelo, 1 - ov.p_modelo))
    res["nfl"]["vivo_2026"] = {"anclado": resumen(ov[["p", "pm", "y", "do", "du", "s"]]),
                               "modelo_repo": resumen(rep_modelo[["p", "pm", "y", "do", "du", "s"]])}
    modelo = {"creado": pd.Timestamp.now().strftime("%Y-%m-%d"), "fuente": "utilidades/minar_totales_anclado.py",
              "nfl": {"rasgos": NFL_RASGOS, "media": [round(float(x), 5) for x in mu], "desv": [round(float(x), 5) for x in sd],
                      "beta": [round(float(x), 5) for x in b], "lambda": 300, "n": int(ok.sum()),
                      "desde": str(d.game_date.min().date()), "hasta": str(d.game_date[ok].max().date()),
                      "medicion": {"anidado_2021_2025": {k: res["nfl"]["anidado"][k] for k in ("n", "logloss_vs_mercado_mil", "z", "promete_lado", "acierta_lado")},
                                   "vivo_2026": {k: res["nfl"]["vivo_2026"]["anclado"][k] for k in ("n", "logloss_vs_mercado_mil", "z", "promete_lado", "acierta_lado")}}}}
    res["nfl"]["modelo_final"] = modelo["nfl"]
    if guardar:
        with open(os.path.join(REPO, "modelos", "total_anclado.json"), "w", encoding="utf-8") as fh:
            json.dump(modelo, fh, ensure_ascii=False, indent=1)


# ------------------------------------------------------------------ LMP
def lmp_datos():
    fs = sorted(glob.glob(os.path.join(REPO, "mercado", "betexplorer", "lmp_*_principal.csv")))
    d = pd.concat([pd.read_csv(f, encoding="utf-8-sig").assign(season=int(os.path.basename(f)[4:8])) for f in fs])
    d = d[d.etapa.fillna("Main").isin(["Main", ""])]
    for c in ("carreras_local", "carreras_visita", "total", "over", "under"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=["carreras_local", "carreras_visita", "total", "over", "under"])
    d = d[d.total.between(5, 15)].copy()
    d["fecha"] = pd.to_datetime(d.fecha.astype(str).str[:10])
    d = d.sort_values("fecha").reset_index(drop=True)
    d["T"] = d.carreras_local + d.carreras_visita
    d["res"] = d["T"] - d.total
    d["y"] = np.where(d.res > 0, 1.0, np.where(d.res < 0, 0.0, np.nan))
    d["do"], d["du"] = d.over, d.under
    d["pm"] = (1 / d.do) / (1 / d.do + 1 / d.du)
    F = pd.DataFrame(index=d.index)
    F["line"] = d.total - 8.2
    F["month"] = d.fecha.dt.month.map({10: 0, 11: 1, 12: 2, 1: 3}).fillna(1)
    F["wkend"] = d.fecha.dt.dayofweek.isin([5, 6]).astype(float)
    park, parkT, seas, lgT = defaultdict(list), defaultdict(list), defaultdict(list), deque(maxlen=300)
    off, dfn, prev, gnum = defaultdict(lambda: deque(maxlen=10)), defaultdict(lambda: deque(maxlen=10)), {}, {}
    cols = defaultdict(dict)
    for _, g in d.groupby("fecha", sort=True):
        locales = g.local.value_counts()
        for i, r in g.iterrows():
            p = park[r.local][-150:]
            cols["park"][i] = sum(p) / (len(p) + 40)
            s = seas[r.season]
            cols["seas"][i] = sum(s) / (len(s) + 40)
            cols["seas_n"][i] = min(len(s), 100) / 100
            pt = parkT[r.local][-150:]
            cols["line_gap"][i] = (np.mean(pt) if len(pt) >= 20 else (np.mean(lgT) if lgT else r.total)) - r.total
            cols["offf"][i] = sum(off[r.local]) / (len(off[r.local]) + 5) + sum(off[r.visita]) / (len(off[r.visita]) + 5)
            cols["deff"][i] = sum(dfn[r.local]) / (len(dfn[r.local]) + 5) + sum(dfn[r.visita]) / (len(dfn[r.visita]) + 5)
            key = tuple(sorted([r.local, r.visita]))
            pv = prev.get(key)
            gnum[i] = gnum.get(pv[1], 1) + 1 if pv and (r.fecha - pv[0]).days <= 2 else 1
            cols["g1"][i] = float(gnum[i] == 1)
            cols["dh"][i] = float(locales[r.local] > 1)
        for i, r in g.iterrows():
            park[r.local].append(r.res); parkT[r.local].append(r["T"]); seas[r.season].append(r.res); lgT.append(r["T"])
            hl = r.total / 2
            off[r.local].append(r.carreras_local - hl); off[r.visita].append(r.carreras_visita - hl)
            dfn[r.local].append(r.carreras_visita - hl); dfn[r.visita].append(r.carreras_local - hl)
            prev[tuple(sorted([r.local, r.visita]))] = (r.fecha, i)
    for k, v in cols.items():
        F[k] = pd.Series(v)
    F = F.fillna(0)
    return d, F


LMP_SETS = {"temporada+parque": ["seas", "seas_n", "park", "line_gap"], "equipos": ["offf", "deff"],
            "calendario": ["month", "wkend", "g1", "dh", "line"],
            "todo": ["line", "month", "wkend", "park", "seas", "seas_n", "line_gap", "offf", "deff", "g1", "dh"]}


def lmp(res):
    d, F = lmp_datos()
    cfg = {(k, lam): wf(d, F, c, lam, 2016, 2026) for k, c in LMP_SETS.items() for lam in LAMS}
    res["lmp"] = {"k_configuraciones": len(cfg), "fijo": {}, "vig_media": round(float((1 / d.do + 1 / d.du - 1).mean()), 3),
                  "over_real": round(float(d.y.mean()), 3), "pm_media": round(float(d.pm.mean()), 3)}
    for k, o in cfg.items():
        res["lmp"]["fijo"]["%s lam %s" % k] = resumen(o)
    o, el = anidado(cfg, 2018)
    res["lmp"]["anidado"] = dict(resumen(o), elegidas=el)
    res["lmp"]["anidado_2024+"] = resumen(o[o.s >= 2024])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guardar", action="store_true", help="escribe modelos/total_anclado.json")
    a = ap.parse_args()
    res = {"fecha": pd.Timestamp.now().strftime("%Y-%m-%d"), "hipotesis": __doc__.split("Medicion:")[0].strip()}
    nfl(res, a.guardar)
    lmp(res)
    os.makedirs(os.path.join(REPO, "trabajo", "minar"), exist_ok=True)
    with open(os.path.join(REPO, "trabajo", "minar", "2026-12-20_totales_anclado.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    for lig in ("nfl", "lmp"):
        r = res[lig]["anidado"]
        print("%s anidado: n %d, log loss vs mercado %+.2f mil (z %.2f, mitades %s), promete %.3f acierta %.3f, elegidas %s"
              % (lig.upper(), r["n"], r["logloss_vs_mercado_mil"], r["z"], r["mitades_mil"], r["promete_lado"], r["acierta_lado"], r["elegidas"]))
        for th, v in r["roi"].items():
            print("   %s: n %d (O %d / U %d) ROI %+.1f %% z %s  %s" % (th, v["n"], v["over"], v["under"], v["roi_pct"], v["z"], v["por_temporada"]))
    for k in ("anclado", "modelo_repo"):
        r = res["nfl"]["vivo_2026"][k]
        print("NFL vivo 2026 %s: n %d, log loss vs mercado %+.2f mil (z %.2f), promete %.3f acierta %.3f, %s"
              % (k, r["n"], r["logloss_vs_mercado_mil"], r["z"], r["promete_lado"], r["acierta_lado"],
                 {t: (v["n"], v["roi_pct"]) for t, v in r["roi"].items()}))
    r = res["lmp"]["anidado_2024+"]
    print("LMP anidado 2024+: n %d, log loss %+.2f mil (z %.2f), %s" % (r["n"], r["logloss_vs_mercado_mil"], r["z"],
                                                                     {t: (v["n"], v["roi_pct"]) for t, v in r["roi"].items()}))


if __name__ == "__main__":
    main()
