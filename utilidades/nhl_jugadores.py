# -*- coding: utf-8 -*-
"""
utilidades/nhl_jugadores.py - valor de cada jugador, portero y equipo de NHL a la fecha -> salida/nhl_jugadores.json (30-dic-2026).

Lo lee nucleo/nhl_jugadores.py para dar el ganador con la alineacion de esa noche. Usa las tres ultimas temporadas de NHL_DB (Hugging Face,
RentoSaijo: jugada por jugada con quien esta en el hielo, turnos y alineaciones; se actualiza a diario). Los datos crudos no se suben al repo.
Patinadores: ridge de goles esperados a 5 contra 5 por tramos de turnos, con olvido de 400 dias. Pesos congelados: modelos/nhl_jugadores.json y
modelos/nhl_xg.txt. Medicion: trabajo/minar/2026-12-30_nhl_jugadores.md. Requiere numpy, pandas, pyarrow, scipy y lightgbm.

    python utilidades/nhl_jugadores.py                       (baja lo que falte, calcula y escribe)
    python utilidades/nhl_jugadores.py --hasta 2026-12-01    (como si fuera ese dia; para comprobar)
    python utilidades/nhl_jugadores.py --seguimiento         (anota y califica casa + modelo, sin dinero -> salida/historial_nhl_jugadores.csv)
"""
import argparse, csv, datetime as dt, json, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__)); CODIGO = os.path.dirname(AQUI); sys.path.insert(0, CODIGO)
from nucleo import io  # noqa: E402

BASE = io.BASE
CACHE = os.environ.get("EDGELINE_NHL_CACHE", os.path.join(BASE, "trabajo", "nhl_db"))
URL = "https://huggingface.co/datasets/RentoSaijo/NHL_DB/resolve/main/data/game/%s/NHL_%s_%s.parquet"
TIPOS = (("pbps/gc", "PBPS_GC"), ("rosters", "ROSTERS"), ("scs", "SCS"))
ID = {1: "NJD", 2: "NYI", 3: "NYR", 4: "PHI", 5: "PIT", 6: "BOS", 7: "BUF", 8: "MTL", 9: "OTT", 10: "TOR", 12: "CAR", 13: "FLA", 14: "TBL", 15: "WSH",
      16: "CHI", 17: "DET", 18: "NSH", 19: "STL", 20: "CGY", 21: "COL", 22: "EDM", 23: "VAN", 24: "ANA", 25: "DAL", 26: "LAK", 28: "SJS", 29: "CBJ",
      30: "MIN", 52: "WPG", 53: "ARI", 54: "VGK", 55: "SEA", 59: "UTA", 68: "UTA"}
HL, LAM = 400.0, 200000.0
XF = ["distance", "angle", "st", "ru", "rb", "md"]
MODELO = os.path.join(CODIGO, "modelos", "nhl_jugadores.json")
SALIDA = os.path.join(BASE, "salida", "nhl_jugadores.json")
HIST = os.path.join(BASE, "salida", "historial_nhl_jugadores.csv")


def temporadas(hoy):
    y = hoy.year if hoy.month >= 9 else hoy.year - 1
    return ["%d%d" % (a, a + 1) for a in (y - 2, y - 1, y)]


def bajar(temps):
    os.makedirs(CACHE, exist_ok=True)

    def uno(x):
        (carpeta, tipo), t, viva = x; dest = os.path.join(CACHE, "NHL_%s_%s.parquet" % (tipo, t))
        if os.path.exists(dest) and not viva:
            return
        for i in range(3):
            try:
                req = urllib.request.Request(URL % (carpeta, tipo, t), headers={"User-Agent": "Mozilla/5.0 Edgeline"})
                with urllib.request.urlopen(req, timeout=120) as r, open(dest + ".tmp", "wb") as f:
                    f.write(r.read())
                os.replace(dest + ".tmp", dest); return
            except OSError as e:
                err = e
        if not os.path.exists(dest):
            raise SystemExit("no se pudo bajar %s: %s" % (dest, err))
        print("aviso: %s no se actualizo (%s); se usa la copia guardada" % (os.path.basename(dest), err))
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(uno, [(k, t, t == temps[-1]) for t in temps for k in TIPOS]))


def leer(tipo, t, cols):
    import pandas as pd
    return pd.read_parquet(os.path.join(CACHE, "NHL_%s_%s.parquet" % (tipo, t)), columns=cols)


def tiros(t, modelo, tipos_tiro):
    """tiros sin bloquear con goles esperados; y equipo local/visita de cada juego."""
    import numpy as np
    c = ["gameId", "gameTypeId", "sortOrder", "periodType", "secondsElapsedInGame", "isHome", "eventOwnerTeamId", "eventTypeDescKey", "isEmptyNetAgainst",
         "homeSkaterCount", "awaySkaterCount", "goaliePlayerIdAgainst", "distance", "angle", "shotType", "isRush", "isRebound", "shootingPlayerId", "scoringPlayerId"]
    d = leer("PBPS_GC", t, c); d = d[d.gameTypeId.isin([2, 3])]
    e = d[d.eventOwnerTeamId.notna() & d.isHome.notna()]; loc = e.isHome.astype(bool)
    eq = {k: e[m].groupby("gameId").eventOwnerTeamId.agg(lambda s: int(s.mode()[0])) for k, m in (("h", loc), ("a", ~loc))}
    d = d[(d.periodType != "SO") & d.eventTypeDescKey.isin(["goal", "shot-on-goal", "missed-shot"])].sort_values(["gameId", "sortOrder"]).copy()
    d["g"] = (d.eventTypeDescKey == "goal") * 1; d["h"] = d.isHome.astype(bool); d["en"] = d.isEmptyNetAgainst.fillna(False).astype(bool)
    d["tir"] = d.scoringPlayerId.fillna(d.shootingPlayerId); d["st"] = d.shotType.map(tipos_tiro).fillna(-1).astype(int)
    d["ru"] = d.isRush.fillna(False).astype(int); d["rb"] = d.isRebound.fillna(False).astype(int)
    d["md"] = (np.where(d.h, 1, -1) * (d.homeSkaterCount - d.awaySkaterCount)).clip(-2, 2)
    d["xg"] = np.nan
    if modelo is not None:
        k = ~d.en; d.loc[k, "xg"] = modelo.predict(d.loc[k, XF].astype("float32"))
    return d, eq


def tramos(t, T, eq):
    """tramos a 5 contra 5 [juego, 5 local, 5 visita, segundos, xg local, xg visita, marcador] y minutos por jugador."""
    import numpy as np, pandas as pd
    R = leer("ROSTERS", t, ["gameId", "teamId", "playerId", "positionCode", "playerFirstName", "playerLastName"]).drop_duplicates(["gameId", "playerId"])
    pos = R.set_index(["gameId", "playerId"]).positionCode
    s = leer("SCS", t, ["gameId", "teamId", "playerId", "startSecondsElapsedInGame", "endSecondsElapsedInGame"]); s.columns = ["g", "t", "p", "a", "b"]
    s = s[(s.g // 10000 % 100).isin([2, 3]) & (s.b > s.a) & (s.b <= 9000)].copy()
    s["pos"] = pos.reindex(pd.MultiIndex.from_frame(s[["g", "p"]])).values
    TT = dict(list(T.groupby("gameId"))); out, tj = [], []
    for g, d in s.groupby("g"):
        d = d[d.pos.notna()]
        if g not in TT or g not in eq["h"].index or g not in eq["a"].index or d.p.nunique() < 30:
            continue
        pl = d.drop_duplicates("p"); ids = pl.p.values; ix = {p: i for i, p in enumerate(ids)}; N = int(d.b.max()); D = np.zeros((len(ids), N + 2), np.int16)
        i = d.p.map(ix).values; np.add.at(D, (i, d.a.values.astype(int)), 1); np.add.at(D, (i, d.b.values.astype(int)), -1); O = D.cumsum(1)[:, :N] > 0
        h = pl.t.values == eq["h"][g]; G = pl.pos.values == "G"; O1, O2, i1, i2 = O[h & ~G], O[~h & ~G], ids[h & ~G], ids[~h & ~G]
        n1, n2, g1, g2 = O1.sum(0), O2.sum(0), O[h & G].sum(0), O[~h & G].sum(0); ok = (n1 == 5) & (n2 == 5) & (g1 >= 1) & (g2 >= 1)
        q = TT[g]; k = q[q.xg.notna()]; sec = np.clip(k.secondsElapsedInGame.values - 1, 0, N - 1)
        x1 = np.bincount(sec, k.xg.values * k.h.values, N); x2 = np.bincount(sec, k.xg.values * ~k.h.values, N)
        dg = np.zeros(N + 1); q = q[q.g == 1]; np.add.at(dg, np.clip(q.secondsElapsedInGame.values, 0, N), np.where(q.h, 1, -1)); dg = dg.cumsum()[:N]
        pp = np.where(h, (O & (n1 > n2) & (n1 <= 6) & (g1 >= 1)).sum(1), (O & (n2 > n1) & (g2 >= 1)).sum(1))
        tj.append(pd.DataFrame({"g": g, "p": ids, "h": h, "G": G, "pos": pl.pos.values, "ev": O[:, ok].sum(1), "tot": O.sum(1), "pp": pp}))
        A = np.r_[O1, O2]; ch = np.r_[True, (A[:, 1:] != A[:, :-1]).any(0) | (ok[1:] != ok[:-1])]; st = np.flatnonzero(ch); en = np.r_[st[1:], N]
        k = ok[st]; st, en = st[k], en[k]
        if len(st):
            c1, c2 = np.r_[0, x1.cumsum()], np.r_[0, x2.cumsum()]
            out.append(np.c_[np.full(len(st), g), [i1[O1[:, a]] for a in st], [i2[O2[:, a]] for a in st], en - st, c1[en] - c1[st], c2[en] - c2[st], dg[st]])
    nom = R.assign(n=R.playerFirstName.fillna("") + " " + R.playerLastName.fillna("")).drop_duplicates("playerId", keep="last").set_index("playerId").n
    return np.vstack(out), pd.concat(tj), nom.to_dict()


def rapm(ST, edad):
    """ataque y defensa por jugador (goles esperados por 60 a 5 contra 5): ridge con companeros, rivales, localia y marcador."""
    import numpy as np, scipy.linalg as sl, scipy.sparse as sp
    J = ST[:, 1:11].astype(int); w0 = 0.5 ** (edad / HL); ids, ix = np.unique(J, return_inverse=True); ix = ix.reshape(J.shape)
    v = np.bincount(ix.ravel(), np.repeat(ST[:, 11] * w0, 10)); act = v > 3600; nu = np.where(act, np.cumsum(act) - 1, -1); P = int(act.sum()); nc = 7
    n = len(ST); H, A = nu[ix[:, :5]], nu[ix[:, 5:]]
    m = np.array([2, 3, 6, 4, 5]); dg = np.clip(ST[:, 14], -2, 2).astype(int)
    f = lambda a, d, loc, s: (np.c_[a, np.where(d >= 0, P + d, -1), np.full(n, 2 * P), np.full(n, 2 * P + 1 if loc else -1), 2 * P + m[s + 2]])
    C = np.vstack([f(H, A, True, dg), f(A, H, False, -dg)]); r = np.repeat(np.arange(2 * n), C.shape[1]); c = C.ravel(); k = c >= 0
    X = sp.csr_matrix((np.ones(k.sum()), (r[k], c[k])), (2 * n, 2 * P + nc)); w = np.r_[ST[:, 11] * w0, ST[:, 11] * w0]
    M = (X.T @ X.multiply(w[:, None]).tocsr()).toarray(); M[np.diag_indices_from(M)] += np.r_[np.full(2 * P, LAM), np.full(nc, 10.0)]
    b = X.T @ (np.r_[ST[:, 12] * w0, ST[:, 13] * w0] * 3600); s = sl.cho_solve(sl.cho_factor(M, overwrite_a=True), b)
    return {int(p): (float(s[i]), float(s[P + i])) for i, p in enumerate(ids[act])}


def media(x, hl, K, previa):
    u = v = 0.0; d = 0.5 ** (1 / hl)
    for q in x:
        u = u * d + q; v = v * d + 1
    return (u + K * previa) / (v + K)


def razon(e, x, hl, K, u=0.0, v=0.0):
    d = 0.5 ** (1 / hl)
    for a, b in zip(e, x):
        u = u * d + a; v = v * d + b
    return u / (v + K)


def construir(hoy, hasta=None):
    import lightgbm as lgb, numpy as np, pandas as pd
    M = json.load(open(MODELO, encoding="utf-8")); X = lgb.Booster(model_file=os.path.join(CODIGO, "modelos", "nhl_xg.txt"))
    fechas = {}
    for r in io.cargar_juegos("hockey", "NHL"):
        fechas[int(float(r["gamePk"]))] = r["game_date"][:10]
    TS, SS, JJ, nom, eqs = [], [], [], {}, {"h": {}, "a": {}}
    for t in temporadas(hoy):
        T, eq = tiros(t, X, M["tipos_tiro"]); ST, tj, n = tramos(t, T, eq); TS.append(T); SS.append(ST); JJ.append(tj); nom.update(n)
        for k in eqs:
            eqs[k].update(eq[k].to_dict())
    T, ST, TJ = pd.concat(TS), np.vstack(SS), pd.concat(JJ)
    corte = (hasta or hoy).isoformat(); usar = {g for g, f in fechas.items() if f < corte}
    sin = [g for g in TJ.g.unique() if g not in fechas]
    if sin:
        print("aviso: %d juegos sin fecha en datos/hockey.csv, no se usan" % len(sin))
    T, TJ = T[T.gameId.isin(usar)], TJ[TJ.g.isin(usar)]; gi = ST[:, 0].astype(int); k = np.isin(gi, list(usar)); ST, gi = ST[k], gi[k]
    dia = {g: dt.date.fromisoformat(fechas[g]).toordinal() for g in usar}; hoyo = dt.date.fromisoformat(corte).toordinal()
    RP = rapm(ST, hoyo - np.array([dia[g] for g in gi])); orden = lambda d, c: d.assign(o=d[c].map(dia)).sort_values(["o", c])
    # patinadores
    k = T.xg.notna() & T.tir.notna(); tp = T[k].groupby(["gameId", "tir"]).agg(xg=("xg", "sum"), gl=("g", "sum")).reset_index().rename(columns={"gameId": "g", "tir": "p"})
    tp["p"] = tp.p.astype("int64"); sk = orden(TJ[~TJ.G & (TJ.tot > 0)].merge(tp, on=["g", "p"], how="left").fillna({"xg": 0, "gl": 0}), "g")
    sk["team"] = [ID.get(eqs["h" if h else "a"][g]) for g, h in zip(sk.g, sk.h)]
    J = {}
    for p, d in sk.groupby("p", sort=False):
        u, v = M["punteria_base"].get(str(p), (0.0, 0.0)); o, de = RP.get(int(p), (-.03, .02)); u_ = d.iloc[-1]
        J[p] = {"n": nom.get(p, str(p)), "d": bool(u_.pos == "D"), "f": fechas[u_.g], "g": int(u_.g), "team": u_.team, "ev": round(media(d.ev, 15, 3, 600.), 1), "pp": round(media(d.pp, 15, 3, 60.), 1),
                "tot": round(media(d.tot, 15, 3, 800.), 1), "xg": round(media(d.xg, 25, 8, .12), 4), "fin": round(razon(d.gl - d.xg, d.xg, 250, 20., u, v), 4), "O": round(o, 4), "D": round(de, 4)}
    # equipos y porteros
    n = T[T.xg.notna()]; G = n.groupby(["gameId", "h"]).agg(xg=("xg", "sum"), gl=("g", "sum"), gol=("goaliePlayerIdAgainst", "first"))
    G = G.join(n[n.md == 0].groupby(["gameId", "h"]).agg(xg5=("xg", "sum"), f5=("g", "size"))).join(n[n.md > 0].groupby(["gameId", "h"]).agg(xpp=("xg", "sum"))).fillna({"xpp": 0, "xg5": 0, "f5": 0}).reset_index()
    G = orden(G.merge(G.assign(h=~G.h), on=["gameId", "h"], suffixes=("", "_r")), "gameId"); G["team"] = [ID.get(eqs["h" if h else "a"][g]) for g, h in zip(G.gameId, G.h)]
    POR = {}
    for p, d in G[G.gol_r.notna()].groupby("gol_r"):
        e = (d.xg_r - d.gl_r).values; x = d.xg_r.values; b = M["porteros_base"].get(str(int(p)), [0, 0, 0, 0]); u_ = d.iloc[-1]
        POR[int(p)] = {"n": nom.get(int(p), str(int(p))), "team": u_.team, "port": round(razon(e, x, 60, 100., b[0], b[1]), 4), "port_c": round(razon(e, x, 8, 60., b[2], b[3]), 4)}
    temp = int(str(G.gameId.max())[:4]); E = {}
    for t, d in G.groupby("team"):
        ult = d.iloc[-1]
        if int(str(ult.gameId)[:4]) != temp:
            continue
        w = d[["xg5", "f5", "xpp", "xg5_r", "f5_r", "xpp_r"]].ewm(halflife=25, min_periods=3).mean().iloc[-1]; c = d.gol_r.tail(15).dropna().astype(int).value_counts()
        rec = set(d.gameId.tail(20)); jug = [dict({k: v for k, v in j.items() if k not in ("team", "g")}, ult=bool(j["g"] == ult.gameId)) for j in J.values() if j["team"] == t and j["g"] in rec]
        por = [dict({k: v for k, v in POR[p].items() if k != "team"}, ini=int(m)) for p, m in c.items() if POR[p]["team"] == t]
        E[t] = {"ultimo": fechas[int(ult.gameId)], "equipo": {"e_" + k: round(float(v), 4) for k, v in w.items()}, "porteros": por, "jug": sorted(jug, key=lambda j: (-j["ult"], -j["tot"]))}
    return {"generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "datos_hasta": max(e["ultimo"] for e in E.values()), "fuente": "NHL_DB (Hugging Face)", "equipos": E}


CAMPOS = ["registrado", "id", "fecha", "home", "away", "p_modelo", "p_casa", "p_con_casa", "ml_home", "ml_away", "gana_home"]


def seguimiento():
    """casa + modelo, sin dinero: anota cada juego antes de empezar (se queda la ultima foto) y califica con datos/hockey.csv."""
    filas = {}
    if os.path.exists(HIST):
        with open(HIST, encoding="utf-8", newline="") as f:
            filas = {r["id"]: r for r in csv.DictReader(f)}
    ahora = dt.datetime.now(dt.timezone.utc); cdmx = (ahora - dt.timedelta(hours=6)).strftime("%Y-%m-%d %H:%M")
    P = json.load(open(os.path.join(BASE, "salida", "proximos.json"), encoding="utf-8"))["partidos"]
    for r in P:
        m = r.get("modelo") or {}; j = m.get("jugadores_nhl") or {}
        if r.get("liga") != "nhl" or not j.get("aplicado") or "%s %s" % (r["fecha"], r.get("hora") or "") <= cdmx:
            continue
        q = r.get("cuotas") or {}
        filas[r["id"]] = {"registrado": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"), "id": r["id"], "fecha": r["fecha"], "home": r["emparejado"]["home"], "away": r["emparejado"]["away"],
                          "p_modelo": j["p_home"], "p_casa": j.get("p_casa"), "p_con_casa": j.get("p_con_casa"), "ml_home": q.get("ml_home"), "ml_away": q.get("ml_away"), "gana_home": ""}
    R = {(r["game_date"][:10], r["team"], r["opp"]): float(r["goals"]) > float(r["goals_opp"]) for r in io.cargar_juegos("hockey", "NHL")
         if str(r.get("is_home")) in ("1", "1.0") and r.get("goals") and r.get("goals_opp")}
    for r in filas.values():
        k = (r["fecha"], r["home"], r["away"])
        if k in R:
            r["gana_home"] = int(R[k])
    with open(HIST, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, CAMPOS); w.writeheader(); w.writerows(sorted(filas.values(), key=lambda r: (r["fecha"], r["id"])))
    print("seguimiento NHL casa + modelo: %d juegos, %d calificados" % (len(filas), sum(1 for r in filas.values() if str(r["gana_home"]) != "")))


if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--hasta"); a.add_argument("--seguimiento", action="store_true"); a.add_argument("--salida", default=SALIDA); a = a.parse_args()
    if a.seguimiento:
        seguimiento()
    else:
        hoy = dt.date.fromisoformat(a.hasta) if a.hasta else (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).date()
        bajar(temporadas(hoy)); d = construir(hoy)
        with open(a.salida, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
        print("NHL por jugador: %d equipos, datos hasta %s" % (len(d["equipos"]), d["datos_hasta"]))
