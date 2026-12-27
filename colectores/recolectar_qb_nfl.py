# -*- coding: utf-8 -*-
"""
QB TITULAR de cada equipo de la NFL segun la tabla de posiciones de ESPN: el primero de la lista que no este Out, Doubtful, en
Injured Reserve ni suspendido. Salida: salida/nfl_qb.json. Un equipo que no contesta se queda fuera (no se inventa).

    python colectores/recolectar_qb_nfl.py
"""
import datetime as dt, json, os, sys

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recolectar_jugadores as R  # noqa: E402
from nucleo.fuerza_nfl import FUERA, equipo  # noqa: E402

URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/teams/%d/depthcharts"
IDS = [i for i in range(1, 31)] + [33, 34]


def titular(d):
    qbs = next((f["positions"]["qb"]["athletes"] for f in d.get("depthchart") or [] if "qb" in (f.get("positions") or {})), [])
    fuera = []
    for q in qbs:
        est = next((i.get("status") for i in q.get("injuries") or [] if i.get("status")), None)
        if est and any(k in est.lower() for k in FUERA):
            fuera.append({"qb": q.get("displayName"), "estado": est}); continue
        return {"qb": q.get("displayName"), "estado": est, "fuera": fuera}
    return None


def main():
    eq = {}
    for i in IDS:
        try:
            d = R.get_json(URL % i, reintentos=2)
            t = titular(d)
            if t:
                eq[equipo(d["team"]["abbreviation"])] = t
        except Exception as e:
            print("  equipo %d sin dato: %s" % (i, str(e)[:80]))
    if len(eq) < 16:
        print("NFL QB: solo %d equipos, no se escribe." % len(eq)); return
    with open(os.path.join(BASE, "salida", "nfl_qb.json"), "w", encoding="utf-8") as fh:
        json.dump({"generado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "fuente": "ESPN depthcharts",
                   "equipos": dict(sorted(eq.items()))}, fh, ensure_ascii=False, indent=1)
    print("NFL QB: %d equipos" % len(eq))


if __name__ == "__main__":
    main()
