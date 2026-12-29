#!/usr/bin/env python3
"""Junta y limpia los momios de descarga_masiva.py (pandas, openpyxl, xlrd; fuera de Actions).

    python utilidades/limpiar_externos.py --origen D:/edgeline_externos
Deja en <origen>/limpio/: tenis_cuotas.csv.gz, mlb_casas_2021_2025.csv.gz y {nba,nhl,nfl}_2011_2021.csv.gz.
"""
import argparse, glob, json, os, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
NUM = ["B365W", "B365L", "PSW", "PSL", "MaxW", "MaxL", "AvgW", "AvgL", "WRank", "LRank"]


def dec(x):
    x = pd.to_numeric(x, errors="coerce").astype(float); x = x.where(x.abs() >= 100)
    return pd.Series(np.where(x > 0, 1 + x / 100, 1 - 100 / x), index=x.index).round(4)


def par_malo(a, b, tope=1.15):
    """Momios que no pueden ser del mismo mercado: comision menor a -1 % o mayor al tope."""
    m = 1 / a + 1 / b
    return a.notna() & b.notna() & ((m < 0.99) | (m > tope) | (a <= 1) | (b <= 1))


def tenis(o):
    L = []
    for t in ("atp", "wta"):
        for p in sorted(glob.glob(os.path.join(o, "tenis", "cuotas_" + t, "2*.xls*"))):
            d = pd.read_excel(p); d.columns = [str(c).strip() for c in d.columns]; d["tour"] = t.upper(); L.append(d)
    d = pd.concat(L, ignore_index=True)
    d["fecha"] = pd.to_datetime(d["Date"], errors="coerce")
    for c in NUM: d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d[d.fecha.notna()]
    d = d[~d.Comment.astype(str).str.lower().str.contains("walk|sched")]
    d["fuente"] = "tennis-data"; d["terminado"] = (d.Comment == "Completed").astype(int)
    x = pd.read_csv(os.path.join(o, "pinnacle", "tennis.csv"))               # 2025, momio justo de 20-40 casas
    x = x[x.winner.isin([1, 2]) & (x.status != "walkover")]; g1 = x.winner == 1
    y = pd.DataFrame({"tour": x.tour, "fecha": pd.to_datetime(x.date_utc), "Tournament": x.tournament, "Surface": x.surface,
                      "Winner": np.where(g1, x.player1, x.player2), "Loser": np.where(g1, x.player2, x.player1), "score": x.score,
                      "JustoAperturaW": np.where(g1, x.open_fair_odds1, x.open_fair_odds2), "JustoAperturaL": np.where(g1, x.open_fair_odds2, x.open_fair_odds1),
                      "JustoCierreW": np.where(g1, x.close_fair_odds1, x.close_fair_odds2), "JustoCierreL": np.where(g1, x.close_fair_odds2, x.close_fair_odds1),
                      "MaxW": np.where(g1, x.best_close_odds1, x.best_close_odds2), "MaxL": np.where(g1, x.best_close_odds2, x.best_close_odds1),
                      "terminado": x.status.astype(str).str.lower().str.contains("finish|complet|ended").astype(int), "fuente": "minmaxxxer"})
    r = pd.concat([d, y], ignore_index=True)
    malos = 0
    for a, b in (("B365W", "B365L"), ("PSW", "PSL")):
        v = par_malo(r[a], r[b]); malos += int(v.sum()); r.loc[v, [a, b]] = np.nan
    r = r.drop_duplicates(["tour", "fecha", "Winner", "Loser"])
    col = ["tour", "fecha", "Tournament", "Location", "Surface", "Court", "Round", "Best of", "Winner", "Loser", "WRank", "LRank", "Wsets", "Lsets"]
    col += [a + str(i) for i in range(1, 6) for a in "WL"] + ["score", "terminado"] + NUM[:8] + ["JustoAperturaW", "JustoAperturaL", "JustoCierreW", "JustoCierreL", "fuente"]
    return r[col].sort_values(["fecha", "tour"]), f"{malos} pares de momios imposibles borrados"


def mlb(o):
    R = []
    for dia, gs in json.load(open(os.path.join(o, "sbr", "mlb_2021_2025_casas.json"))).items():
        for i, g in enumerate(gs):
            v = g["gameView"]
            if not str(v.get("gameStatusText", "")).startswith("Final"): continue
            b = [dia, i, v["startDate"], v.get("gameType"), v["awayTeam"]["fullName"], v["homeTeam"]["fullName"], v["awayTeamScore"], v["homeTeamScore"]]
            for mk in ("moneyline", "pointspread", "totals"):
                for s in (g.get("odds") or {}).get(mk) or []:
                    for et, k in (("apertura", "openingLine"), ("cierre", "currentLine")):
                        l = s.get(k) or {}; t = mk == "totals"
                        R.append(b + [mk, s["sportsbook"], et, l.get("total") if t else l.get("homeSpread"), l.get("overOdds" if t else "homeOdds"), l.get("underOdds" if t else "awayOdds")])
    d = pd.DataFrame(R, columns=["fecha", "num", "inicio_utc", "tipo", "visita", "local", "carreras_visita", "carreras_local", "mercado", "casa", "foto", "linea", "momio_a", "momio_b"])
    d["momio_a"], d["momio_b"] = dec(d.momio_a), dec(d.momio_b)          # a = local / Over, b = visita / Under
    v = par_malo(d.momio_a, d.momio_b); d.loc[v, ["momio_a", "momio_b"]] = np.nan
    # DraftKings, FanDuel y BetRivers traen "cierres" tomados con el juego empezado: no usarlos para medir
    d["cierre_confiable"] = (~((d.foto == "cierre") & d.casa.isin(["draftkings", "fanduel", "bet_rivers_ny"]))).astype(int)
    return d, f"{int(v.sum())} pares imposibles borrados"


RANGO = {"nba": (150, 280), "nfl": (28, 70), "nhl": (4, 8.5)}


def sbr(o, s):
    d = pd.DataFrame(json.load(open(os.path.join(o, "sbr", s + "_2011_2021.json"))), dtype=object)
    for c in d.columns:
        d[c] = d[c].astype(str) if c in ("home_team", "away_team") else pd.to_numeric(d[c], errors="coerce").astype(float)
    d["date"] = pd.to_datetime(d.date.astype("Int64").astype(str), format="%Y%m%d", errors="coerce").dt.date
    n = 0
    for c in ("open_over_under", "close_over_under"):                       # la fuente a veces cambia el total por el spread
        v = d[c].notna() & ~d[c].between(*RANGO[s]); n += int(v.sum()); d.loc[v, c] = np.nan
    for c in [c for c in d if c.endswith("_ml")]: d[c] = dec(d[c])
    return d, f"{n} totales fuera de rango borrados"


def main():
    a = argparse.ArgumentParser(); a.add_argument("--origen", required=True); a = a.parse_args()
    out = os.path.join(a.origen, "limpio"); os.makedirs(out, exist_ok=True)
    T = {"tenis_cuotas": lambda: tenis(a.origen), "mlb_casas_2021_2025": lambda: mlb(a.origen)}
    for s in RANGO: T[s + "_2011_2021"] = lambda s=s: sbr(a.origen, s)
    for n, f in T.items():
        d, nota = f(); p = os.path.join(out, n + ".csv.gz"); d.to_csv(p, index=False)
        print(f"{n}: {len(d)} filas, {os.path.getsize(p)/1e6:.1f} MB; {nota}")


if __name__ == "__main__":
    main()
