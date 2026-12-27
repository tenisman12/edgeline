# -*- coding: utf-8 -*-
"""
utilidades/lineas_alternas.py - cuantos puntos hay que mover la linea de la casa para acertar 70 u 80 % (27-dic-2026).

Con todos los juegos que tienen linea historica (nucleo/lineas_hist.py): el corrimiento se elige con el 60 % mas viejo y el
acierto se mide en el 40 % mas nuevo. Descriptivo: la casa cobra ese corrimiento en la cuota.
    python utilidades/lineas_alternas.py
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nucleo import io, lineas_hist as LH

DEP = {"nba": ("nba", "points"), "ncaamb": ("nba", "points"), "nfl": ("americano", "points"), "ncaafb": ("americano", "points"),
       "nhl": ("hockey", "goals"), "mlb": ("beisbol", "runs")}


def main():
    for liga, (dep, col) in DEP.items():
        L = LH.cargar(liga); T, S = [], []
        for r in io.cargar_juegos(dep, liga):
            h, a = LH._f(r.get(col)), LH._f(r.get(col + "_opp"))
            k = L.get(r["gamePk"], r["game_date"][:10], r["team"], r["opp"]) if str(r.get("is_home")) in ("1", "1.0") else None
            if not k or h is None or a is None: continue
            if k.get("total"): T.append((r["game_date"], h + a - k["total"]))
            if k.get("spread_home"): S.append((r["game_date"], (h - a + k["spread_home"]) * (-1 if k["spread_home"] < 0 else 1)))
        # Over y Under por separado; en el spread, el underdog con puntos de mas (S > 0 = el underdog cubre)
        for nom, D in (("Over", T), ("Under", [(f, -x) for f, x in T]), ("Underdog", S), ("Favorito", [(f, -x) for f, x in S])):
            D.sort(); c = int(len(D) * .6); tr, te = [x for _, x in D[:c]], [x for _, x in D[c:]]
            if len(te) < 200: continue
            o = []
            for meta in (.70, .80):
                m = next(m / 2.0 for m in range(0, 80) if (m % 2 or liga not in ("nhl", "mlb")) and sum(x + m / 2.0 > 0 for x in tr) / len(tr) >= meta)
                g = [x for x in te if x + m]; o.append("%+.1f -> %.1f %%" % (m, 100 * sum(x + m > 0 for x in g) / len(g)))
            print("%-7s %-9s n %5d | %s" % (liga, nom, len(te), " | ".join(o)))


if __name__ == "__main__":
    main()
