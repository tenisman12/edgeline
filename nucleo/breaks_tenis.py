# -*- coding: utf-8 -*-
"""
nucleo/breaks_tenis.py - modelo de BREAKS totales en tenis (24-dic-2026).

Da la distribucion completa de breaks del partido, no solo la media: mezcla por numero de sets (logistica) y, en cada
numero de sets, un conteo COM-Poisson (media por regresion de Poisson con castigo, dispersion propia).
Rasgos as-of por jugador: fuerza al saque y al resto en puntos y en games, ajustada por rival, con olvido (vida media 365
dias) y encogida; residuo por superficie y por torneo; ELO general; ranking; estatura; Grand Slam; superficie; y los breaks
y games de modelos/tenis.py.

Coeficientes: modelos/breaks_tenis.json, un juego por circuito, formato y ano. La clave de ano Y se entreno con partidos de
antes de Y: el validador usa la de cada partido (sin ver el futuro) y plataforma usa la mas nueva.
Se regenera con `python utilidades/entrenar_breaks_tenis.py`. Medicion: trabajo/minar/2026-12-24_modelo_breaks.md.
"""
import csv, datetime as dt, io as _io, json, math, os

from modelos import tenis as T
from nucleo.velocidad_tenis import _n

RASGOS = ["lraw", "lg0", "dg", "de2", "lpt", "lbr", "dom", "tp", "tb", "ht", "slr", "slam", "clay", "grass"]
K_PUNTOS, K_GAMES = 2000.0, 280.0      # encogimiento de las fuerzas por jugador
HL, HL_SUP, HL_TORNEO, HL_MEDIA = 365.0, 1000.0, 900.0, 730.0       # vidas medias en dias
MIN_PUNTOS = 500                       # puntos de saque minimos por jugador (como estado.tenis_predecir)
ESTATURA = {"ATP": 185.0, "WTA": 173.0}     # cuando no hay dato
RANGO_ESTATURA = (150.0, 215.0)        # fuera de aqui el dato es basura (en tenis.csv hay fechas y numeros de 1 digito)
RANKING_DEF = 300.0
SLAMS = {"australian open", "roland garros", "french open", "wimbledon", "us open"}
RONDA = {"ER": 0, "Round 1": 0, "R128": 1, "Round 2": 1.5, "R64": 2, "Round 3": 2.5, "R32": 3, "Round 4": 3.5, "RR": 3.6,
         "Group Stage": 3.6, "R16": 4, "QF": 5, "SF": 6, "BR": 7, "F": 7}
KMAX = 40
_LF = [math.lgamma(k + 1) for k in range(KMAX + 1)]


def _f(x):
    try:
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


def _dia(d):
    return dt.date(int(d[:4]), int(d[4:6]), int(d[6:8])).toordinal()


def _sets(score):
    """[(games ganador, games perdedor), ...] o None si el partido no termino o el marcador no se lee."""
    s = (score or "").strip()
    if not s or any(c.isalpha() for c in s):
        return None
    try:
        return [tuple(int(v) for v in t.split("(")[0].split("-", 1)) for t in s.split()]
    except ValueError:
        return None


# ------------------------------------------------------------------ lectura
def leer(ruta):
    """Partidos de tenis.csv en orden de torneo y ronda. Los breaks que no cuadran con el marcador salen como None."""
    out = []
    with _io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as fh:
        for r in csv.DictReader(fh):
            w, l, d = r.get("winner_name"), r.get("loser_name"), r.get("tourney_date") or ""
            if not w or not l or len(d) < 8:
                continue
            v = [_f(r.get(k)) for k in ("w_svpt", "w_1stWon", "w_2ndWon", "l_svpt", "l_1stWon", "l_2ndWon")]
            saque = None not in v and v[0] > 0 and v[3] > 0
            c = [_f(r.get(k)) for k in ("w_bpFaced", "w_bpSaved", "l_bpFaced", "l_bpSaved")]
            bw, bl = (c[0] - c[1], c[2] - c[3]) if None not in c else (None, None)
            sets = _sets(r.get("score"))
            games = sum(a + b for a, b in sets) if sets else None
            sgw, sgl = _f(r.get("w_SvGms")), _f(r.get("l_SvGms"))
            if not sgw or not sgl:
                sgw = sgl = games / 2 if games else None
            if sets and bw is not None:
                # diferencia de games = 2 x diferencia de breaks, con +-1 por set (quien saca primero) y sin tiebreaks
                neto = sum(0 if {a, b} == {6, 7} else a - b for a, b in sets)
                if abs(neto - 2 * (bl - bw)) > len(sets) or bw < 0 or bl < 0 or bw + bl > games:
                    bw = bl = None
                if sgw and abs(sgw + sgl - games) > len(sets):
                    sgw = sgl = games / 2
            if not saque:
                if bw is None:
                    continue
                v = [0.0] * 6
            try:
                dia = _dia(d)
            except ValueError:
                continue
            out.append({"fecha": d, "dia": dia, "ronda": RONDA.get(r.get("round"), 3), "tour": (r.get("tour") or "").upper(),
                        "sup": (r.get("surface") or "Hard").strip() or "Hard", "bo": 5 if str(r.get("best_of")).split(".")[0] == "5" else 3,
                        "torneo": r.get("tourney_name") or "", "w": w, "l": l, "saque": saque,
                        "wsv": v[0], "wsw": v[1] + v[2], "lsv": v[3], "lsw": v[4] + v[5], "bw": bw, "bl": bl, "sgw": sgw, "sgl": sgl,
                        "sets": len(sets) if sets else None, "games": games,
                        "breaks": int(bw + bl) if bw is not None and sets else None,
                        "rank": {w: _f(r.get("winner_rank")), l: _f(r.get("loser_rank"))},
                        "ht": {w: _f(r.get("winner_ht")), l: _f(r.get("loser_ht"))}})
    out.sort(key=lambda r: (r["fecha"], r["ronda"]))
    return out


# ------------------------------------------------------------------ estado as-of
class _Olvido(object):
    """Suma y peso con olvido exponencial."""
    __slots__ = ("a", "n", "t")

    def __init__(self):
        self.a = self.n = 0.0; self.t = 0

    def media(self, t, k, hl):
        if not self.n:
            return 0.0
        o = 0.5 ** ((t - self.t) / hl)
        return self.a * o / (self.n * o + k)

    def sumar(self, t, a, n, hl):
        o = 0.5 ** ((t - self.t) / hl) if self.n else 0.0
        self.a = self.a * o + a; self.n = self.n * o + n; self.t = t


class Estado(object):
    """Fuerzas de cada jugador al dia. rasgos() antes de jugar, actualizar() despues."""

    def __init__(self):
        self.D = {}; self.car = {}; self.elo = {}; self.puntos = {}; self.rank = {}; self.ht = {}

    def _get(self, clave, t, k, hl):
        a = self.D.get(clave)
        return a.media(t, k, hl) if a else 0.0

    def _sumar(self, clave, t, a, n, hl):
        (self.D.get(clave) or self.D.setdefault(clave, _Olvido())).sumar(t, a, n, hl)

    def _media(self, tipo, tour, sup, t):
        """Nivel del circuito en la superficie, encogido al nivel general del circuito."""
        g = self.D.get(("m", tipo, tour))
        base = g.media(t, 1e-9, HL_MEDIA) if g and g.n else (0.635 if tipo == "p" else (0.22 if tour == "ATP" else 0.36))
        s = self.D.get(("m", tipo, tour, sup))
        if not s or not s.n:
            return base
        o = 0.5 ** ((t - s.t) / HL_MEDIA); k = 2000.0 if tipo == "p" else 300.0
        return (s.a * o + base * k) / (s.n * o + k)

    def _fuerza(self, tipo, j, sup, t):
        """(general, residuo de la superficie)."""
        k = K_PUNTOS if tipo[0] == "p" else K_GAMES
        return self._get((tipo, j), t, k, HL), self._get((tipo, j, sup), t, 1.5 * k, HL_SUP)

    def _ficha(self, j, tour, rank=None, ht=None):
        rk = rank if rank and rank > 0 else self.rank.get(j, RANKING_DEF)
        if not (ht and RANGO_ESTATURA[0] <= ht <= RANGO_ESTATURA[1]):
            ht = self.ht.get(j, ESTATURA.get(tour, 180.0))
        return rk, ht

    def rasgos(self, tour, bo, sup, torneo, j1, j2, dia, rank=None, ht=None):
        """Vector RASGOS del partido, o None si a un jugador le falta historia de saque. No depende del orden j1/j2."""
        tour = tour.upper(); rank = rank or {}; ht = ht or {}
        a, b = sorted((j1, j2)); ca, cb = self.car.get(a), self.car.get(b)
        if not ca or not cb or ca["sp"] < MIN_PUNTOS or cb["sp"] < MIN_PUNTOS:
            return None
        tt = self.puntos.get(tour)
        pr = T.predecir({"spw": ca["spw"] / ca["sp"], "rpw": ca["rpw"] / max(ca["rp"], 1)},
                        {"spw": cb["spw"] / cb["sp"], "rpw": cb["rpw"] / max(cb["rp"], 1)}, sup, bo, tt[1] / tt[0] if tt else 0.635, 22.5,
                        ca["elo"].get(sup, 1500.0), cb["elo"].get(sup, 1500.0))
        F = {(k, j): sum(self._fuerza(k, j, sup, dia)) for k in ("ps", "pr", "bs", "br") for j in (a, b)}
        mp, mb = self._media("p", tour, sup, dia), self._media("b", tour, sup, dia)
        pa, pb = (min(max(mp + F[("ps", x)] - F[("pr", y)], 0.45), 0.85) for x, y in ((a, b), (b, a)))
        ba, bb = (min(max(mb + F[("bs", x)] + F[("br", y)], 0.03), 0.80) for x, y in ((a, b), (b, a)))
        dg = abs(self.elo.get(a, 1500.0) - self.elo.get(b, 1500.0)) / 400
        (ra, ha), (rb, hb) = self._ficha(a, tour, rank.get(a), ht.get(a)), self._ficha(b, tour, rank.get(b), ht.get(b))
        tn = _n(torneo)
        return [math.log(max(pr["breaks_esperados"], 0.1)), math.log(pr["games_sin_ajuste"]), dg, dg * dg,
                math.log(2 - T.p_game(pa) - T.p_game(pb)), math.log(ba + bb), abs(pa - pb),
                self._get(("tp", tour, tn), dia, 300.0, HL_TORNEO), self._get(("tb", tour, tn), dia, 100.0, HL_TORNEO),
                (ha + hb - 370) / 10, math.log(ra) + math.log(rb), 1.0 if tn in SLAMS else 0.0,
                1.0 if sup == "Clay" else 0.0, 1.0 if sup == "Grass" else 0.0]

    def actualizar(self, r):
        w, l, t, tour, sup, tn = r["w"], r["l"], r["dia"], r["tour"], r["sup"], _n(r["torneo"])
        mp, mb = self._media("p", tour, sup, t), self._media("b", tour, sup, t)
        G = {(k, j): self._fuerza(k, j, sup, t) for k in ("ps", "pr", "bs", "br") for j in (w, l)}
        S = {k: v[0] + v[1] for k, v in G.items()}
        for s, x, n, won, bk, sg in ((w, l, r["wsv"], r["wsw"], r["bw"], r["sgw"]), (l, w, r["lsv"], r["lsw"], r["bl"], r["sgl"])):
            ps, rs, bs, br = S[("ps", s)], S[("pr", x)], S[("bs", s)], S[("br", x)]
            if n:
                self._sumar(("ps", s), t, won - n * (mp - rs), n, HL)
                self._sumar(("pr", x), t, n * (mp + ps) - won, n, HL)
                self._sumar(("ps", s, sup), t, won - n * (mp + G[("ps", s)][0] - rs), n, HL_SUP)
                self._sumar(("pr", x, sup), t, n * (mp + ps - G[("pr", x)][0]) - won, n, HL_SUP)
                self._sumar(("tp", tour, tn), t, won - n * (mp + ps - rs), n, HL_TORNEO)
                self._sumar(("m", "p", tour, sup), t, won, n, HL_MEDIA); self._sumar(("m", "p", tour), t, won, n, HL_MEDIA)
            if bk is not None and sg:
                self._sumar(("bs", s), t, bk - sg * (mb + br), sg, HL)
                self._sumar(("br", x), t, bk - sg * (mb + bs), sg, HL)
                self._sumar(("bs", s, sup), t, bk - sg * (mb + G[("bs", s)][0] + br), sg, HL_SUP)
                self._sumar(("br", x, sup), t, bk - sg * (mb + bs + G[("br", x)][0]), sg, HL_SUP)
                self._sumar(("tb", tour, tn), t, bk - sg * (mb + bs + br), sg, HL_TORNEO)
                self._sumar(("m", "b", tour, sup), t, bk, sg, HL_MEDIA); self._sumar(("m", "b", tour), t, bk, sg, HL_MEDIA)
        for j in (w, l):
            self.rank[j], self.ht[j] = self._ficha(j, tour, r["rank"][j], r["ht"][j])
        if not r["saque"]:
            return
        cw, cl = (self.car.setdefault(j, {"sp": 0.0, "spw": 0.0, "rp": 0.0, "rpw": 0.0, "elo": {}}) for j in (w, l))
        for c, sv, sw, rv, rw in ((cw, r["wsv"], r["wsw"], r["lsv"], r["lsw"]), (cl, r["lsv"], r["lsw"], r["wsv"], r["wsw"])):
            c["sp"] += sv; c["spw"] += sw; c["rp"] += rv; c["rpw"] += rv - rw
        ew, el = cw["elo"].get(sup, 1500.0), cl["elo"].get(sup, 1500.0)
        k = 24 * (1 - 1 / (1 + 10 ** (-(ew - el) / 400))); cw["elo"][sup] = ew + k; cl["elo"][sup] = el - k
        ew, el = self.elo.get(w, 1500.0), self.elo.get(l, 1500.0)
        k = 24 * (1 - 1 / (1 + 10 ** (-(ew - el) / 400))); self.elo[w] = ew + k; self.elo[l] = el - k
        q = self.puntos.setdefault(tour, [0.0, 0.0]); q[0] += r["wsv"] + r["lsv"]; q[1] += r["wsw"] + r["lsw"]


def recorrer(filas, desde="0", estado=None):
    """Genera (partido, rasgos) as-of: toda una ronda se predice antes de aprender de ella."""
    E = estado or Estado(); i = 0
    while i < len(filas):
        j = i
        while j < len(filas) and (filas[j]["fecha"], filas[j]["ronda"]) == (filas[i]["fecha"], filas[i]["ronda"]):
            j += 1
        for r in filas[i:j]:
            if r["fecha"] >= desde and r["saque"]:
                x = E.rasgos(r["tour"], r["bo"], r["sup"], r["torneo"], r["w"], r["l"], r["dia"], r["rank"], r["ht"])
                if x:
                    yield r, x
        for r in filas[i:j]:
            E.actualizar(r)
        i = j


# ------------------------------------------------------------------ distribucion
def conteo(mu, nu):
    """COM-Poisson de media mu y dispersion nu (nu = 1 es Poisson; mas de 1, menos varianza), de 0 a KMAX."""
    mu = min(max(mu, 0.05), 30.0)
    ll = nu * math.log(max(mu + (nu - 1) / (2 * nu), 0.05)); p = []
    for _ in range(12):
        lp = [k * ll - nu * _LF[k] for k in range(KMAX + 1)]
        m = max(lp); p = [math.exp(v - m) for v in lp]; s = sum(p); p = [v / s for v in p]
        e = sum(k * v for k, v in enumerate(p)); var = sum(k * k * v for k, v in enumerate(p)) - e * e
        d = min(max((mu - e) / max(var, 1e-6), -1.0), 1.0)
        if abs(d) < 1e-6:
            break
        ll += d
    return p


def _lineal(b, z):
    return b[0] + sum(u * v for u, v in zip(b[1:], z))


def distribucion(m, x):
    """[P(0 breaks), P(1), ...] con los coeficientes m de un circuito, formato y ano."""
    z = [(min(max(v, lo), hi) - me) / sd for v, me, sd, lo, hi in zip(x, m["media"], m["desv"], m["min"], m["max"])]
    logi = [1 / (1 + math.exp(-_lineal(b, z))) for b in m["sets"]]      # bo3: P(3 sets); bo5: P(4 o 5), P(5 | 4 o 5)
    pesos = [1 - logi[0], logi[0]] if len(logi) == 1 else [1 - logi[0], logi[0] * (1 - logi[1]), logi[0] * logi[1]]
    out = [0.0] * (KMAX + 1)
    for w, c in zip(pesos, m["conteo"]):
        for k, v in enumerate(conteo(math.exp(min(_lineal(c["b"], z), 3.4)), c["nu"])):
            out[k] += w * v
    return out


def media(pmf):
    return sum(k * p for k, p in enumerate(pmf))


def p_linea(pmf, linea):
    """(P(Over), P(Under), P(push)); el push solo existe en lineas enteras."""
    o = sum(p for k, p in enumerate(pmf) if k > linea); u = sum(p for k, p in enumerate(pmf) if k < linea)
    return o, u, max(0.0, 1 - o - u)


def linea_justa(pmf):
    """Linea .5 cuyo Over queda mas cerca de 50 %."""
    return min((k + 0.5 for k in range(KMAX)), key=lambda L: abs(p_linea(pmf, L)[0] - 0.5))


# ------------------------------------------------------------------ coeficientes y produccion
_COEF, _PROD = None, {}


def coeficientes(tour, bo, ano=None):
    """Coeficientes entrenados antes de `ano` (sin ano, los mas nuevos); None si no hay."""
    global _COEF
    if _COEF is None:
        ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modelos", "breaks_tenis.json")
        try:
            with _io.open(ruta, encoding="utf-8") as fh:
                _COEF = json.load(fh)
        except (OSError, ValueError):
            _COEF = {}
        if _COEF and _COEF.get("rasgos") != RASGOS:
            raise ValueError("modelos/breaks_tenis.json tiene otros rasgos: correr utilidades/entrenar_breaks_tenis.py")
    g = (_COEF.get("grupos") or {}).get("%s_%d" % (tour.upper(), bo)) or {}
    v = [k for k in g if ano is None or int(k) <= int(ano)]
    return g[max(v, key=int)] if v else None


def produccion(base):
    """Estado con toda la historia de datos/tenis.csv."""
    if base not in _PROD:
        E = Estado()
        for r in leer(os.path.join(base, "datos", "tenis.csv")):
            E.actualizar(r)
        _PROD[base] = E
    return _PROD[base]


def predecir(E, tour, bo, sup, torneo, j1, j2, fecha=None):
    """Prediccion de un partido por jugar: media, linea justa y distribucion. None si falta historia o coeficientes."""
    m = coeficientes(tour, bo)
    d = dt.date.fromisoformat(str(fecha)[:10]) if fecha else dt.date.today()
    x = E.rasgos(tour, bo, sup, torneo, j1, j2, d.toordinal()) if m else None
    if not x:
        return None
    pmf = distribucion(m, x); L = linea_justa(pmf)
    return {"media": round(media(pmf), 2), "linea_justa": L,
            "over": {"%g" % v: round(p_linea(pmf, v)[0], 3) for v in (L - 1, L, L + 1) if v > 0},
            "dist": [round(p, 5) for p in pmf[:31]]}
