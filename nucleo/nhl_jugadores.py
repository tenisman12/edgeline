# -*- coding: utf-8 -*-
"""
nucleo/nhl_jugadores.py - ganador de NHL armado con los jugadores de esa noche (30-dic-2026, "Necesito mejorar la NHL").

Lee salida/nhl_jugadores.json (lo escribe utilidades/nhl_jugadores.py) y modelos/nhl_jugadores.json (pesos congelados) y da P(gana local):
patinadores (ataque y defensa a 5 contra 5 ajustados por companeros y rivales, punteria, volumen, superioridad), equipo (tiros y goles esperados)
y portero titular. La alineacion es la del ultimo juego sin los que ESPN da fuera; en su lugar entra el que jugo mas reciente en la misma posicion.
Medicion: trabajo/minar/2026-12-30_nhl_jugadores.md. EDGELINE_NHL_JUGADORES=0 lo apaga. Solo stdlib.

    predecir("NYI", "WSH", "2026-12-30", portero_h="Ilya Sorokin", portero_a="Logan Thompson", fuera_h=[...], fuera_a=[...]) -> dict o None
"""
import datetime as dt, json, math, os, unicodedata

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAX_ATRASO = 6          # dias sin datos nuevos teniendo juegos: mas viejo que esto, no se usa
FUERA = ("out", "injured reserve", "suspension", "suspended", "injured reserve-lt")
_C = {}


def _json(*p):
    ruta = os.path.join(BASE, *p)
    if ruta not in _C:
        try:
            with open(ruta, encoding="utf-8") as f:
                _C[ruta] = json.load(f)
        except (OSError, ValueError):
            _C[ruta] = None
    return _C[ruta]


def _norm(n):
    n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalpha() else " " for c in n).split())


def _mismo(a, b):
    a, b = _norm(a).split(), _norm(b).split()
    return bool(a and b) and (a == b or (a[-1] == b[-1] and a[0][:1] == b[0][:1]))


def _sig(z):
    return 1 / (1 + math.exp(-max(min(z, 35), -35)))


def _lg(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def alineacion(eq, fuera=()):
    """18 patinadores: los del ultimo juego sin los que estan fuera, mas el suplente mas reciente de la misma posicion."""
    nom = [f.get("jugador") if isinstance(f, dict) else f for f in fuera or ()
           if not isinstance(f, dict) or str(f.get("estado") or "").lower() in FUERA]
    esta = lambda j: any(_mismo(j["n"], x) for x in nom)
    ult = [j for j in eq["jug"] if j["ult"]]
    hoy = [j for j in ult if not esta(j)]
    banca = sorted((j for j in eq["jug"] if not j["ult"] and not esta(j)), key=lambda j: j["f"], reverse=True)
    quitados, puestos = [j for j in ult if esta(j)], []
    for q in quitados:
        s = next((j for j in banca if j["d"] == q["d"] and j not in puestos), None)
        if s:
            puestos.append(s)
    return hoy + puestos, [j["n"] for j in quitados], [j["n"] for j in puestos]


def rasgos(eq, jug, portero, desc):
    """mismas cuentas que utilidades/nhl_jugadores.equipo()"""
    se = sum(j["ev"] for j in jug); sp = sum(j["pp"] for j in jug)
    r = {"ofe": sum(5 * j["ev"] / se * j["O"] for j in jug), "dfe": sum(5 * j["ev"] / se * j["D"] for j in jug),
         "punt": sum(j["xg"] * j["fin"] for j in jug), "vol": sum(j["xg"] for j in jug),
         "mins": sum(j["tot"] for j in jug) / len(jug), "pptal": sum(j["pp"] / sp * j["xg"] for j in jug)}
    r.update(eq["equipo"]); r.update({"desc": desc, "b2b": 1.0 if desc == 1 else 0.0})
    p = next((g for g in eq["porteros"] if portero and _mismo(g["n"], portero)), None)
    if p is None:            # sin anunciar o nuevo en el equipo: promedio de los porteros por sus ultimos 15 inicios
        otros = [(_g, e) for e in (_json("salida", "nhl_jugadores.json") or {}).get("equipos", {}).values() for _g in e["porteros"]]
        p = next((g for g, _ in otros if portero and _mismo(g["n"], portero)), None)
    if p is None:
        n = sum(g["ini"] for g in eq["porteros"]) or 1
        p = {"n": None, "port": sum(g["ini"] * g["port"] for g in eq["porteros"]) / n, "port_c": sum(g["ini"] * g["port_c"] for g in eq["porteros"]) / n}
    r.update({"port": p["port"], "port_c": p["port_c"]})
    return r, p["n"]


def predecir(h, a, fecha, portero_h=None, portero_a=None, fuera_h=(), fuera_a=(), ayer=(False, False), ultimo=(None, None)):
    E, M = _json("salida", "nhl_jugadores.json"), _json("modelos", "nhl_jugadores.json")
    if os.environ.get("EDGELINE_NHL_JUGADORES", "1") == "0" or not E or not M:
        return None
    eh, ea = E["equipos"].get(h), E["equipos"].get(a)
    if not eh or not ea:
        return None
    f = dt.date.fromisoformat(str(fecha)[:10])
    if (dt.date.today() - dt.date.fromisoformat(E["datos_hasta"])).days > MAX_ATRASO:
        return {"aplicado": False, "motivo": "datos por jugador hasta %s: atrasados" % E["datos_hasta"]}
    R = []
    for eq, por, fu, ay, ul in ((eh, portero_h, fuera_h, ayer[0], ultimo[0]), (ea, portero_a, fuera_a, ayer[1], ultimo[1])):
        d = (f - dt.date.fromisoformat(max(eq["ultimo"], str(ul or "")[:10]))).days      # datos/hockey.csv puede ir un dia adelante de NHL_DB
        d = 1 if ay else min(max(d, 1), 5)
        j, q, p = alineacion(eq, fu)
        if len(j) < 15:
            return {"aplicado": False, "motivo": "alineacion incompleta (%d patinadores)" % len(j)}
        x, g = rasgos(eq, j, por, d)
        R.append({"x": x, "portero": g, "fuera": q, "entran": p})
    z = M["c"]
    partes = {}
    for k, b in M["beta"].items():
        v = b * min(max((R[0]["x"][k] - R[1]["x"][k] - M["mu"][k]) / M["sd"][k], -4), 4)
        z += v
        g = M["grupo"][k]; partes[g] = partes.get(g, 0) + v
    p = _sig(z)
    return {"aplicado": True, "p_home": round(p, 4), "partes_pp": {k: round(25 * v, 1) for k, v in partes.items()},
            "porteros": [R[0]["portero"], R[1]["portero"]], "fuera": [R[0]["fuera"], R[1]["fuera"]],
            "entran": [R[0]["entran"], R[1]["entran"]], "datos_hasta": E["datos_hasta"]}


def con_casa(p_modelo, q_casa):
    """casa y modelo juntos (pesos de modelos/nhl_jugadores.json). Solo seguimiento sin dinero."""
    M = _json("modelos", "nhl_jugadores.json")
    if not M or p_modelo is None or q_casa is None:
        return None
    c, wq, wm = M["con_casa"]
    return round(_sig(c + wq * _lg(q_casa) + wm * _lg(p_modelo)), 4)


def mover_goles(r, p):
    """salida de modelos/hockey.predecir con el ganador nuevo: mismo total de goles, margen movido hasta que el Poisson da p. Mejora handicap y
    goles por equipo (z 3.0 a 4.9)."""
    from modelos import hockey as H
    xh, xa, lo, hi = r["xg_home"], r["xg_away"], -2.0, 2.0
    for _ in range(25):
        m = (lo + hi) / 2
        if H._prob_home(max(xh + m, .3), max(xa - m, .3)) < p:
            lo = m
        else:
            hi = m
    xh, xa = max(xh + m, .3), max(xa - m, .3); K = range(12)
    a, b = [H._pois(xh, k) for k in K], [H._pois(xa, k) for k in K]
    gl = sum(a[i] * b[j] for i in K for j in K if i - j >= 2); g60 = sum(a[i] * b[j] for i in K for j in range(i)); e60 = sum(a[i] * b[i] for i in K)
    return dict(r, p_home=round(p, 4), p_away=round(1 - p, 4), xg_home=round(xh, 2), xg_away=round(xa, 2), p_pl_home=round(gl, 4), p_pl_away=round(1 - gl, 4),
                p_60={"home": round(g60, 4), "empate": round(e60, 4), "away": round(max(0.0, 1 - g60 - e60), 4)})
