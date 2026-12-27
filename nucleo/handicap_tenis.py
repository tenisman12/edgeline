# -*- coding: utf-8 -*-
"""
nucleo/handicap_tenis.py - HANDICAP de tenis: diferencia de games y de sets (27-dic-2026).

Da la distribucion completa de la diferencia de games del partido (cualquier linea sale de ahi) y la de sets.
Dos pasos: (1) una ventaja = suma pesada de 9 diferencias as-of entre los jugadores (RASGOS); (2) por cada numero de games k,
una logistica de P(diferencia > k) con la ventaja, su cuadrado y su cubo, el nivel de saque del cruce y la superficie. Se ajusta
con cada partido visto desde los dos lados, asi que cambiar el orden de los jugadores da el mismo resultado.

Coeficientes: modelos/handicap_tenis.json, un juego por circuito, formato y ano. La clave de ano Y se entreno con partidos de
antes de Y: el validador usa la de cada partido (sin ver el futuro) y plataforma usa la mas nueva.
Se regenera con `python utilidades/entrenar_handicap_tenis.py`. Medicion: trabajo/minar/2026-12-27_handicap_tenis.md.
"""
import csv, datetime as dt, io as _io, json, math, os

from nucleo.breaks_tenis import RONDA, _Olvido, _dia, _f, _sets

RASGOS = ["elo", "ranking", "saque_resto", "games", "games_sup", "reciente", "edad", "descanso", "carga30"]
HL, HL_SUP, HL_MEDIA = 250.0, 1000.0, 730.0            # vidas medias en dias
K_PUNTOS, K_MARGEN, K_MARGEN_SUP = 2000.0, 60.0, 80.0  # encogimiento (puntos de saque; games)
MIN_PARTIDOS, MIN_PUNTOS = 5, 500.0                    # historia minima por jugador
RANKING_DEF, EDAD_DEF = 300.0, 26.0
DIAS_REPETIDO = 30                                     # mismo par y mismos sets en estos dias = partido repetido (ESPN y TML)
TOPE = 4.0                                             # cada rasgo se recorta a 4 desviaciones


# ------------------------------------------------------------------ lectura
def _completo(sets, bo):
    """El marcador corresponde a un partido terminado en su formato."""
    a = sum(x > y for x, y in sets); b = len(sets) - a; n = 3 if bo == 5 else 2
    return a == n and b < n and all(max(x, y) >= 6 for x, y in sets)


def leer(ruta):
    """Partidos jugados de tenis.csv en orden de torneo y ronda, sin repetidos. `sets` es None si hubo retiro."""
    filas = []
    with _io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as fh:
        for r in csv.DictReader(fh):
            w, l, d, sc = r.get("winner_name"), r.get("loser_name"), r.get("tourney_date") or "", (r.get("score") or "").upper()
            if not w or not l or len(d) < 8 or "W/O" in sc or "WALK" in sc:
                continue
            try:
                dia = _dia(d)
            except ValueError:
                continue
            bo = 5 if str(r.get("best_of")).split(".")[0] == "5" else 3
            sets = _sets(sc)
            if sets and not _completo(sets, bo):
                sets = None
            v = [_f(r.get(k)) for k in ("w_svpt", "w_1stWon", "w_2ndWon", "l_svpt", "l_1stWon", "l_2ndWon")]
            saque = (v[0], v[1] + v[2], v[3], v[4] + v[5]) if None not in v and v[0] > 0 and v[3] > 0 else None
            filas.append({"fecha": d, "dia": dia, "ronda": RONDA.get(r.get("round"), 3), "tour": (r.get("tour") or "").upper(), "bo": bo,
                          "sup": (r.get("surface") or "Hard").strip() or "Hard", "torneo": r.get("tourney_name") or "", "w": w, "l": l,
                          "sets": sets, "saque": saque, "rank": (_f(r.get("winner_rank")), _f(r.get("loser_rank"))),
                          "edad": (_f(r.get("winner_age")), _f(r.get("loser_age")))})
    filas.sort(key=lambda r: (r["fecha"], r["ronda"]))
    ultimo, out = {}, []
    for r in filas:
        if r["sets"]:
            k = (r["w"], r["l"], tuple(r["sets"])); i = ultimo.get(k)
            if i is not None and r["dia"] - out[i]["dia"] <= DIAS_REPETIDO:
                if out[i]["saque"] or not r["saque"]:
                    continue
                out[i]["repetido"] = True            # se queda la fila que trae estadisticas de saque
            ultimo[k] = len(out)
        out.append(r)
    return [r for r in out if not r.get("repetido")]


# ------------------------------------------------------------------ estado as-of
class Estado(object):
    """Fuerzas de cada jugador al dia. rasgos() antes de jugar, actualizar() despues."""

    def __init__(self):
        self.D = {}; self.elo = {}; self.n = {}; self.puntos = {}; self.rank = {}; self.edad = {}; self.dias = {}; self.res = {}

    def _get(self, clave, t, k, hl):
        a = self.D.get(clave)
        return a.media(t, k, hl) if a else 0.0

    def _sumar(self, clave, t, a, n, hl):
        (self.D.get(clave) or self.D.setdefault(clave, _Olvido())).sumar(t, a, n, hl)

    def _nivel(self, tour, sup, t):
        """% de puntos ganados al saque del circuito en la superficie, encogido al general del circuito."""
        g, s = self.D.get(("m", tour)), self.D.get(("m", tour, sup))
        base = g.media(t, 1e-9, HL_MEDIA) if g and g.n else 0.635
        if not s or not s.n:
            return base
        o = 0.5 ** ((t - s.t) / HL_MEDIA)
        return (s.a * o + base * 2000.0) / (s.n * o + 2000.0)

    def _saque(self, tipo, j, sup, t):
        """(fuerza general, residuo de la superficie) al saque ("s") o al resto ("r")."""
        return self._get((tipo, j), t, K_PUNTOS, HL), self._get((tipo, j, sup), t, 1.5 * K_PUNTOS, HL_SUP)

    def _margen(self, j, sup, t):
        return self._get(("g", j), t, K_MARGEN, HL), self._get(("g", j, sup), t, K_MARGEN_SUP, HL_SUP)

    def ficha(self, j, dia, rank=None, edad=None):
        """Guarda ranking y edad si vienen en la fila (se conocen antes de jugar)."""
        if rank and rank > 0:
            self.rank[j] = rank
        if edad and 13 < edad < 50:
            self.edad[j] = (edad, dia)

    def rasgos(self, tour, sup, j1, j2, dia):
        """(diferencias j1 - j2 en el orden de RASGOS, [saque del cruce, arcilla, pasto]) o None si falta historia."""
        for j in (j1, j2):
            if self.n.get(j, 0) < MIN_PARTIDOS or self.puntos.get(j, 0.0) < MIN_PUNTOS:
                return None
        m = self._nivel(tour.upper(), sup, dia)
        F = {(k, j): sum(self._saque(k, j, sup, dia)) for k in ("s", "r") for j in (j1, j2)}
        p1, p2 = m + F[("s", j1)] - F[("r", j2)], m + F[("s", j2)] - F[("r", j1)]
        def ficha(j):
            d = self.dias[j]; e = self.edad.get(j); u = self.res.get(j) or [0.0]; g, gs = self._margen(j, sup, dia)
            return (self.elo.get(j, 1500.0) / 400, -math.log(self.rank.get(j, RANKING_DEF)), 0.0, g, gs, sum(u) / len(u),
                    -(e[0] + (dia - e[1]) / 365.25 if e else EDAD_DEF), math.log1p(max(min(max(dia - d[-1], 0), 400) - 14, 0)),
                    sum(1 for x in d if dia - 30 <= x <= dia))
        x = [a - b for a, b in zip(ficha(j1), ficha(j2))]; x[2] = 10 * (p1 - p2)
        return x, [10 * (p1 + p2 - 1.27), 1.0 if sup == "Clay" else 0.0, 1.0 if sup == "Grass" else 0.0]

    def actualizar(self, r):
        w, l, t, sup, tour = r["w"], r["l"], r["dia"], r["sup"], r["tour"]
        for j, rk, ed in zip((w, l), r["rank"], r["edad"]):
            self.ficha(j, t, rk, ed)
        ew, el = self.elo.get(w, 1500.0), self.elo.get(l, 1500.0)
        q = (1 - 1 / (1 + 10 ** ((el - ew) / 400))) * (1.0 if r["sets"] else 0.5) * (1.1 if r["bo"] == 5 else 1.0)
        self.elo[w] = ew + 250 / (self.n.get(w, 0) + 5) ** 0.4 * q; self.elo[l] = el - 250 / (self.n.get(l, 0) + 5) ** 0.4 * q
        for j in (w, l):
            self.n[j] = self.n.get(j, 0) + 1
            self.dias.setdefault(j, []).append(t); del self.dias[j][:-40]
        if r["sets"]:
            g = sum(a + b for a, b in r["sets"]); d = sum(a - b for a, b in r["sets"]) / g
            (gw, sw), (gl, sl) = self._margen(w, sup, t), self._margen(l, sup, t)
            for j, x in ((w, d - gw + gl), (l, gw - gl - d)):
                self.res.setdefault(j, []).append(x); del self.res[j][:-10]
            self._sumar(("g", w), t, g * (d + gl), g, HL); self._sumar(("g", l), t, g * (gw - d), g, HL)
            # el residuo de superficie se mide contra la fuerza general ya con este partido
            nw, nl = self._get(("g", w), t, K_MARGEN, HL), self._get(("g", l), t, K_MARGEN, HL)
            self._sumar(("g", w, sup), t, g * (d - nw + nl + sl), g, HL_SUP); self._sumar(("g", l, sup), t, g * (nw - nl - d + sw), g, HL_SUP)
        if not r["saque"]:
            return
        m = self._nivel(tour, sup, t); a = r["saque"]
        F = {(k, j): self._saque(k, j, sup, t) for k in ("s", "r") for j in (w, l)}
        for s, x, n, won in ((w, l, a[0], a[1]), (l, w, a[2], a[3])):
            fs, fr = F[("s", s)], F[("r", x)]
            self._sumar(("s", s), t, won - n * (m - sum(fr)), n, HL)
            self._sumar(("r", x), t, n * (m + sum(fs)) - won, n, HL)
            self._sumar(("s", s, sup), t, won - n * (m + fs[0] - sum(fr)), n, HL_SUP)
            self._sumar(("r", x, sup), t, n * (m + sum(fs) - fr[0]) - won, n, HL_SUP)
            self._sumar(("m", tour, sup), t, won, n, HL_MEDIA); self._sumar(("m", tour), t, won, n, HL_MEDIA)
        self.puntos[w] = self.puntos.get(w, 0.0) + a[0]; self.puntos[l] = self.puntos.get(l, 0.0) + a[2]


def recorrer(filas, desde="0", estado=None):
    """Genera (partido, rasgos del ganador contra el perdedor) as-of: toda una ronda se predice antes de aprender de ella."""
    E = estado or Estado(); i = 0
    while i < len(filas):
        j = i
        while j < len(filas) and (filas[j]["fecha"], filas[j]["ronda"]) == (filas[i]["fecha"], filas[i]["ronda"]):
            j += 1
        for r in filas[i:j]:
            for p, rk, ed in zip((r["w"], r["l"]), r["rank"], r["edad"]):
                E.ficha(p, r["dia"], rk, ed)
        for r in filas[i:j]:
            if r["fecha"] >= desde and r["sets"]:
                x = E.rasgos(r["tour"], r["sup"], r["w"], r["l"], r["dia"])
                if x:
                    yield r, x
        for r in filas[i:j]:
            E.actualizar(r)
        i = j


# ------------------------------------------------------------------ distribucion
def base(e, s):
    """Columnas de cada logistica: ventaja e, y s = [saque del cruce, arcilla, pasto]."""
    return [1.0, e, e * e, e ** 3, s[0], s[0] * e, s[1], s[2], s[1] * e, s[2] * e]


def ventaja(m, x):
    return sum(b * min(max(v / d, -TOPE), TOPE) for b, v, d in zip(m["peso"], x, m["desv"]))


def _cola(tabla, z):
    out, tope = [], 1.0
    for b in tabla:
        v = min(max(sum(p * q for p, q in zip(b, z)), -30.0), 30.0)
        tope = min(tope, 1 / (1 + math.exp(-v))); out.append(tope)
    return out


def distribucion(m, x, cual="games"):
    """{diferencia: probabilidad} de games o de sets, vista desde el jugador 1."""
    e = ventaja(m, x[0]); U, L = _cola(m[cual], base(e, x[1])), _cola(m[cual], base(-e, x[1]))
    s = U[0] + L[0]
    if cual == "sets" or s > 1:                                  # en sets no hay empate
        U, L = [u / s for u in U], [v / s for v in L]
    out = {} if cual == "sets" else {0: max(0.0, 1 - U[0] - L[0])}
    for signo, C in ((1, U), (-1, L)):
        for k, c in enumerate(C):
            out[signo * (k + 1)] = c - (C[k + 1] if k + 1 < len(C) else 0.0)
    return out


def media(d):
    return sum(k * p for k, p in d.items())


def p_linea(d, linea):
    """(P(cubre), P(no cubre), P(push)) del jugador 1 con su linea (-3.5 = da 3.5 games)."""
    s = sum(p for k, p in d.items() if k + linea > 1e-9); n = sum(p for k, p in d.items() if k + linea < -1e-9)
    return s, n, max(0.0, 1 - s - n)


def linea_justa(d):
    """Linea .5 del jugador 1 cuya probabilidad de cubrir queda mas cerca de 50 %."""
    return min((k + 0.5 for k in range(-23, 23)), key=lambda L: abs(p_linea(d, L)[0] - 0.5))


# ------------------------------------------------------------------ coeficientes y produccion
_COEF, _PROD = None, {}


def coeficientes(tour, bo, ano=None):
    """Coeficientes entrenados antes de `ano` (sin ano, los mas nuevos); None si no hay."""
    global _COEF
    if _COEF is None:
        ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modelos", "handicap_tenis.json")
        try:
            with _io.open(ruta, encoding="utf-8") as fh:
                _COEF = json.load(fh)
        except (OSError, ValueError):
            _COEF = {}
        if _COEF and _COEF.get("rasgos") != RASGOS:
            raise ValueError("modelos/handicap_tenis.json tiene otros rasgos: correr utilidades/entrenar_handicap_tenis.py")
    g = (_COEF.get("grupos") or {}).get("%s_%d" % (tour.upper(), bo)) or {}
    v = [k for k in g if ano is None or int(k) <= int(ano)]
    return g[max(v, key=int)] if v else None


def produccion(base_dir):
    """Estado con toda la historia de datos/tenis.csv."""
    if base_dir not in _PROD:
        E = Estado()
        for r in leer(os.path.join(base_dir, "datos", "tenis.csv")):
            E.actualizar(r)
        _PROD[base_dir] = E
    return _PROD[base_dir]


def predecir(E, tour, bo, sup, j1, j2, fecha=None, linea=None):
    """Handicap de un partido por jugar, visto desde j1 (local). `linea` = la del mercado para j1; sin ella, la justa.
    None si falta historia o coeficientes."""
    m = coeficientes(tour, bo)
    d = dt.date.fromisoformat(str(fecha)[:10]) if fecha else dt.date.today()
    x = E.rasgos(tour, sup, j1, j2, d.toordinal()) if m else None
    if not x:
        return None
    G, S = distribucion(m, x), distribucion(m, x, "sets")
    justa = linea_justa(G); L = float(linea) if linea is not None else justa
    c, n, push = p_linea(G, L)
    q = lambda k: round(p_linea(S, k)[0], 3)
    sets = {"local -1.5": q(-1.5), "local +1.5": q(1.5), "visita -1.5": round(1 - q(1.5), 3), "visita +1.5": round(1 - q(-1.5), 3)}
    if bo == 5:
        sets.update({"local -2.5": q(-2.5), "local +2.5": q(2.5), "visita -2.5": round(1 - q(2.5), 3), "visita +2.5": round(1 - q(-2.5), 3)})
    return {"linea_home": L, "p_home": round(c / (c + n), 4), "p_away": round(n / (c + n), 4), "p_push": round(push, 4),
            "linea_es_mercado": linea is not None, "linea_justa": justa, "margen": round(media(G), 2),
            "lineas": {"%+g" % v: round(p_linea(G, v)[0], 3) for v in (justa - 2, justa - 1, justa, justa + 1, justa + 2)},
            "sets": sets, "p_gana_home": round(p_linea(S, 0)[0], 4), "dist": {str(k): round(p, 5) for k, p in sorted(G.items()) if p >= 1e-5}}
