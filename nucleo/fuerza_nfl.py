# -*- coding: utf-8 -*-
"""
nucleo/fuerza_nfl.py - FUERZA de cada equipo de la NFL con su QUARTERBACK (27-dic-2026).

Tres calificaciones as-of, cada una con la misma regresion (ridge con olvido) sobre los partidos ANTERIORES:

    y = ventaja de local + (equipo + QB titular) del local - (equipo + QB titular) de la visita

  lin : y = linea de cierre de los partidos pasados (que tan fuerte veia la casa a cada equipo con cada QB)
  mar : y = margen real, topado en 24 puntos
  epa : y = EPA de pase y carrera del local menos el de la visita

El margen esperado es una suma con pesos fijos (modelos/fuerza_nfl.json, ajustados con 2015-2025). La linea del partido que se
predice NUNCA entra. Medicion contra americano.py, el motor de puntos, la casa y los expertos:
trabajo/minar/2026-12-27_fuerza_nfl.md (utilidades/medir_fuerza_nfl.py). Solo stdlib.
"""
import csv, datetime as dt, json, math, os, re

from nucleo import io

CAL = (("lin", 3, 0.05, 0.2, 0.5, -2.0),      # nombre, vida media (semanas), castigo equipo, castigo QB, peso de la temporada
       ("mar", 14, 2.0, 3.0, 0.4, -3.0),      # anterior, valor de un QB sin partidos en la ventana
       ("epa", 14, 2.0, 3.0, 0.4, -3.0))
VENTANA = 34                                  # semanas de NFL hacia atras
HFA0, TOPE = 1.8, 24.0
MUDANZAS = {"OAK": "LV", "SD": "LAC", "STL": "LA", "LAR": "LA", "WSH": "WAS", "JAC": "JAX"}
FUERA = ("out", "doubtful", "injured", "suspen", "physically")
_CACHE = {}


def _f(x):
    try:
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


def equipo(x):
    return MUDANZAS.get(x, x)


def llave(nombre):
    s = re.sub(r"[^a-z ]", "", (nombre or "").lower()).strip()
    return re.sub(r"\s+(jr|sr|ii|iii|iv)$", "", s)


def semana(season, week):
    season, week = int(season), int(week)
    return (season - 2012) * 22 + week + (1 if season < 2021 and week > 17 else 0)


def armar(filas_lineas, epa):
    """filas de nfl_lineas / games.csv + {(game_id, equipo original): epa} -> partidos ordenados."""
    G = []
    for x in filas_lineas:
        if not x.get("season") or not x.get("week"):
            continue
        ph, pa = _f(x.get("home_score")), _f(x.get("away_score"))
        eh, ea = epa.get((x["game_id"], equipo(x["home_team"]))), epa.get((x["game_id"], equipo(x["away_team"])))
        m = ph - pa if ph is not None and pa is not None else None
        G.append({"id": x["game_id"], "season": int(x["season"]), "week": int(x["week"]), "t": semana(x["season"], x["week"]),
                  "f": (x.get("gameday") or x.get("game_date") or "")[:10], "h": equipo(x["home_team"]), "a": equipo(x["away_team"]),
                  "qh": llave(x.get("home_qb_name")) or None, "qa": llave(x.get("away_qb_name")) or None,
                  "neutral": x.get("location") == "Neutral", "real": m,
                  "lin": _f(x.get("spread_line")) if m is not None else None,
                  "mar": None if m is None else max(-TOPE, min(TOPE, m)),
                  "epa": eh - ea if m is not None and eh is not None and ea is not None else None})
    G.sort(key=lambda g: (g["t"], g["f"], g["id"]))
    return G


def resolver(A, b):
    """A simetrica positiva definida: Cholesky."""
    n = len(b); L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Li = L[i]
        for j in range(i + 1):
            Lj = L[j]
            s = A[i][j] - sum(p * q for p, q in zip(Li[:j], Lj[:j]))
            Li[j] = math.sqrt(s) if i == j else s / Lj[j]
    y = [0.0] * n
    for i in range(n):
        y[i] = (b[i] - sum(p * q for p, q in zip(L[i][:i], y[:i]))) / L[i][i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - sum(L[k][i] * x[k] for k in range(i + 1, n))) / L[i][i]
    return x


def calificar(G, t, season, cal):
    """calificacion antes de la semana t -> {'hfa', 'eq': {equipo: v}, 'qb': {qb: v}, 'rep'} o None."""
    nombre, vida, le, lq, ant, rep = cal
    D = [g for g in G if t - VENTANA <= g["t"] < t and g[nombre] is not None and g["qh"] and g["qa"]]
    if len(D) < 60:
        return None
    idx = {"hfa": 0}
    for g in D:
        for k in (("e", g["h"]), ("e", g["a"]), ("q", g["qh"]), ("q", g["qa"])):
            idx.setdefault(k, len(idx))
    n = len(idx); A = [[0.0] * n for _ in range(n)]; b = [0.0] * n
    for k, i in idx.items():
        A[i][i] = 0.1 if k == "hfa" else (le if k[0] == "e" else lq)
    for g in D:
        w = 0.5 ** ((t - g["t"]) / float(vida)) * (ant if g["season"] < season else 1.0)
        x = [(idx[("e", g["h"])], 1.0), (idx[("q", g["qh"])], 1.0), (idx[("e", g["a"])], -1.0), (idx[("q", g["qa"])], -1.0)]
        y = g[nombre]
        if not g["neutral"]:
            x.append((0, 1.0)); y -= HFA0
        for i, u in x:
            b[i] += w * u * y
            for j, v in x:
                A[i][j] += w * u * v
    s = resolver(A, b)
    return {"hfa": s[0] + HFA0, "eq": {k[1]: s[i] for k, i in idx.items() if k != "hfa" and k[0] == "e"},
            "qb": {k[1]: s[i] for k, i in idx.items() if k != "hfa" and k[0] == "q"}, "rep": rep}


def margen(c, h, a, qh, qa, neutral=False):
    q = lambda k: c["qb"].get(k, c["rep"]) if k else 0.0
    return (0.0 if neutral else c["hfa"]) + c["eq"].get(h, 0.0) + q(qh) - c["eq"].get(a, 0.0) - q(qa)


def cdf(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


# ------------------------------------------------------------------ produccion
def _cfg():
    with open(io.ruta("modelos", "fuerza_nfl.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _datos():
    if "G" not in _CACHE:
        with open(io.ruta("datos", "mercado", "nfl_lineas.csv"), encoding="utf-8-sig", newline="") as fh:
            L = list(csv.DictReader(fh))
        epa = {}
        with open(io.ruta("datos", "equipos", "nfl_equipos.csv"), encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                p, c = _f(r.get("passing_epa")), _f(r.get("rushing_epa"))
                if p is not None or c is not None:
                    epa[(r["game_id"], equipo(r["team"]))] = (p or 0.0) + (c or 0.0)
        _CACHE["G"] = armar(L, epa)
    return _CACHE["G"]


def titulares():
    """{equipo: {'qb', 'estado', 'fuera': [...]}} de la tabla de posiciones de ESPN (colectores/recolectar_qb_nfl.py)."""
    if "QB" not in _CACHE:
        try:
            with open(io.ruta("salida", "nfl_qb.json"), encoding="utf-8") as fh:
                d = json.load(fh)
            edad = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(d["generado"])).total_seconds() / 3600
            _CACHE["QB"] = d["equipos"] if edad <= 72 else {}
        except Exception:
            _CACHE["QB"] = {}
    return _CACHE["QB"]


def predecir(home, away, fecha, spread=None, qb_home=None, qb_away=None):
    """spread = puntos que da el local (positivo = local favorito), como nfl_lineas.spread_line. None si falta historia."""
    home, away = equipo(home), equipo(away)
    G = _datos(); fd = dt.date.fromisoformat(str(fecha)[:10])
    x = next((g for g in reversed(G) if g["h"] == home and g["a"] == away and abs((dt.date.fromisoformat(g["f"]) - fd).days) <= 2), None)
    if x is None:
        return None
    jugados = [g for g in G if g["real"] is not None and g["f"] < str(fecha)[:10]]
    if not jugados or (fd - dt.date.fromisoformat(jugados[-1]["f"])).days > 21 and x["week"] > 1:
        return None                                          # archivo de lineas atrasado: mejor sin dato que con datos viejos
    T = titulares(); quien = {}
    for lado, eq, dado, cal_ in (("home", home, qb_home, x["qh"]), ("away", away, qb_away, x["qa"])):
        t = (T.get(eq) or {}).get("qb")
        ult = next((g["qh"] if g["h"] == eq else g["qa"] for g in reversed(jugados) if eq in (g["h"], g["a"])), None)
        quien[lado] = (dado, "dado") if dado else (t, "ESPN") if t else (cal_, "nflverse") if cal_ else (ult, "ultimo partido")
    qh, qa = llave(quien["home"][0]), llave(quien["away"][0])
    c = _cfg(); m = 0.0; det = {}
    for cal in CAL:
        k = (cal[0], x["t"])
        if k not in _CACHE:
            _CACHE[k] = calificar(jugados, x["t"], x["season"], cal)
        r = _CACHE[k]
        if r is None:
            return None
        v = margen(r, home, away, qh, qa, x["neutral"]); det[cal[0]] = round(v, 1); m += c["pesos"][cal[0]] * v
    out = {"margen": round(m, 1), "p_home": round(cdf(m / c["sd"]), 4), "partes": det,
           "qb_home": quien["home"][0], "qb_away": quien["away"][0], "fuente_qb": {k: v[1] for k, v in quien.items()},
           "datos_hasta": jugados[-1]["f"]}
    if spread is not None:
        out["p_cubre_home"] = round(cdf((m - spread) / c["sd"]), 4); out["dif_linea"] = round(m - spread, 1)
    return out
