# -*- coding: utf-8 -*-
"""
nucleo/lineas_hist.py - lineas HISTORICAS de la casa, una por partido, para medir al modelo donde se publica y se apuesta.

Fuentes (rama datos, datos/mercado/): espn_cuotas.csv (NBA, NCAAMB, NCAAFB, NHL, MLB; mediana de las casas, sin las filas
"Live Odds"), nfl_lineas.csv (cierre NFL) y futbol_cuotas.csv (promedio de cierre: 1X2, over 2.5 y handicap asiatico).
LMP: mercado/betexplorer/lmp_*_principal.csv no entra aqui (BetExplorer fecha un dia despues; ver utilidades/minar_bayes_lmp).

    L = cargar("nba")
    L.get(gamePk, fecha, local, visita) -> {"q_home", "spread_home", "q_cubre_home", "total", "q_over"} (lo que haya) o None

q_* = probabilidad de la casa sin su comision. spread_home es el handicap del local (-6.5 = favorito por 6.5).
Solo stdlib.
"""
import csv, datetime as dt, os, statistics as st

from nucleo import io

NHL = {"ANA": "Anaheim Ducks", "ARI": "Arizona Coyotes", "BOS": "Boston Bruins", "BUF": "Buffalo Sabres", "CAR": "Carolina Hurricanes",
       "CBJ": "Columbus Blue Jackets", "CGY": "Calgary Flames", "CHI": "Chicago Blackhawks", "COL": "Colorado Avalanche",
       "DAL": "Dallas Stars", "DET": "Detroit Red Wings", "EDM": "Edmonton Oilers", "FLA": "Florida Panthers", "LAK": "Los Angeles Kings",
       "MIN": "Minnesota Wild", "MTL": "Montreal Canadiens", "NJD": "New Jersey Devils", "NSH": "Nashville Predators",
       "NYI": "New York Islanders", "NYR": "New York Rangers", "OTT": "Ottawa Senators", "PHI": "Philadelphia Flyers",
       "PIT": "Pittsburgh Penguins", "SEA": "Seattle Kraken", "SJS": "San Jose Sharks", "STL": "St. Louis Blues",
       "TBL": "Tampa Bay Lightning", "TOR": "Toronto Maple Leafs", "UTA": "Utah", "VAN": "Vancouver Canucks",
       "VGK": "Vegas Golden Knights", "WPG": "Winnipeg Jets", "WSH": "Washington Capitals"}
NBA = {"ATL": "Atlanta Hawks", "BKN": "Brooklyn Nets", "BOS": "Boston Celtics", "CHA": "Charlotte Hornets", "CHI": "Chicago Bulls",
       "CLE": "Cleveland Cavaliers", "DAL": "Dallas Mavericks", "DEN": "Denver Nuggets", "DET": "Detroit Pistons",
       "GSW": "Golden State Warriors", "HOU": "Houston Rockets", "IND": "Indiana Pacers", "LAC": "LA Clippers", "LAL": "Los Angeles Lakers",
       "MEM": "Memphis Grizzlies", "MIA": "Miami Heat", "MIL": "Milwaukee Bucks", "MIN": "Minnesota Timberwolves",
       "NOP": "New Orleans Pelicans", "NYK": "New York Knicks", "OKC": "Oklahoma City Thunder", "ORL": "Orlando Magic",
       "PHI": "Philadelphia 76ers", "PHX": "Phoenix Suns", "POR": "Portland Trail Blazers", "SAC": "Sacramento Kings",
       "SAS": "San Antonio Spurs", "TOR": "Toronto Raptors", "UTA": "Utah Jazz", "WAS": "Washington Wizards"}
CASAS_FUERA = ("live odds", "teamrankings", "accuscore", "numberfire")


def _f(x):
    try:
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


def _imp(a):
    """americano -> probabilidad implicita (con comision)."""
    a = _f(a)
    if a is None or abs(a) < 100:
        return None
    return 100.0 / (a + 100.0) if a > 0 else -a / (-a + 100.0)


def sin_vig(a, b):
    """probabilidad del lado a sin comision, desde dos cuotas americanas."""
    x, y = _imp(a), _imp(b)
    return None if x is None or y is None or not 0.98 <= x + y <= 1.20 else x / (x + y)


def _equipo(liga, t):
    t = {"nhl": NHL, "nba": NBA}.get(liga, {}).get(t, t)
    t = io.norm(t)
    return {"utah mammoth": "utah", "utah hockey club": "utah", "los angeles clippers": "la clippers",
            "oakland athletics": "athletics"}.get(t, t)


class Lineas(object):
    def __init__(self, liga):
        self.liga = liga; self.por_id = {}; self.por_eq = {}

    def poner(self, gid, fecha, local, visita, d):
        if gid:
            self.por_id[str(gid)] = d
        if fecha and local and visita:
            self.por_eq.setdefault((_equipo(self.liga, local), _equipo(self.liga, visita)), {})[fecha[:10]] = d

    def get(self, gid, fecha=None, local=None, visita=None):
        d = self.por_id.get(str(gid).replace("espn_", ""))
        if d or not local:
            return d
        # misma fecha; si no, el dia de al lado, solo cuando es el unico juego de esa pareja en tres dias (series de beisbol)
        x = self.por_eq.get((_equipo(self.liga, local), _equipo(self.liga, visita))) or {}
        if fecha in x:
            return x[fecha]
        f = dt.date.fromisoformat(fecha)
        c = [x[k] for k in ((f + dt.timedelta(days=i)).isoformat() for i in (-1, 1)) if k in x]
        return c[0] if len(c) == 1 and self.liga != "mlb" else None


def _filas(*p):
    ruta = os.path.join(io.BASE, "datos", *p)
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding="utf-8-sig", errors="replace", newline="") as fh:
        for r in csv.DictReader(fh):
            yield r


def _espn(liga):
    L = Lineas(liga); juegos = {}
    for r in _filas("mercado", "espn_cuotas.csv"):
        if r.get("liga") == liga and not any(c in (r.get("casa") or "").lower() for c in CASAS_FUERA):
            juegos.setdefault(r["game_id"].split(".")[0], []).append(r)
    nombres = {}
    if liga in ("nhl", "mlb"):
        for r in _filas("equipos", "espn_%s_juegos.csv" % liga):
            nombres[r["game_id"].split(".")[0]] = (r["game_date"][:10], r["local"], r["visita"])
    elif liga == "nba":
        for r in _filas("equipos", "espn_nba_equipos.csv"):
            if r["liga"] == "nba" and r["is_home"] in ("1", "1.0"):
                nombres[r["game_id"].split(".")[0]] = (r["game_date"][:10], r["team"], r["opp"])
    for gid, R in juegos.items():
        d = {}
        q = [v for v in (sin_vig(r["ml_home"], r["ml_away"]) for r in R) if v is not None]
        if q:
            d["q_home"] = st.median(q)
        sp = [v for v in (_f(r["spread_home"]) for r in R) if v is not None]
        if sp and liga not in ("nhl", "mlb"):          # en NHL y MLB el handicap es fijo (1.5) y la fuente no trae su cuota
            # la moda y no la mediana: la mediana de -6.5 y -7 seria una linea que nadie ofrecio
            d["spread_home"] = max(set(sp), key=lambda v: (sp.count(v), -abs(v))); d["q_cubre_home"] = 0.5
        tt = [(v, r) for v, r in ((_f(r["total"]), r) for r in R) if v]
        if tt:
            vs = [v for v, _ in tt]; m = max(set(vs), key=lambda v: (vs.count(v), -v)); d["total"] = m
            q = [x for x in (sin_vig(r["over"], r["under"]) for v, r in tt if v == m) if x is not None]
            d["q_over"] = st.median(q) if q else 0.5
        f, h, a = nombres.get(gid, (None, None, None))
        if d:
            L.poner(gid, f, h, a, d)
    return L


def _nfl():
    L = Lineas("nfl")
    for r in _filas("mercado", "nfl_lineas.csv"):
        d = {}; q = sin_vig(r["home_moneyline"], r["away_moneyline"])
        if q is not None:
            d["q_home"] = q
        s, t = _f(r["spread_line"]), _f(r["total_line"])       # nflverse: spread_line > 0 = local favorito
        if s is not None:
            d["spread_home"] = -s; d["q_cubre_home"] = sin_vig(r["home_spread_odds"], r["away_spread_odds"]) or 0.5
        if t is not None:
            d["total"] = t; d["q_over"] = sin_vig(r["over_odds"], r["under_odds"]) or 0.5
        if d:
            L.poner(r["game_id"], None, None, None, d)
    return L


def _dec(*cs):
    v = [_f(c) for c in cs]
    if any(x is None or x <= 1 for x in v):
        return None
    s = sum(1 / x for x in v)
    return [1 / x / s for x in v] if s >= 0.98 else None


def _futbol(liga):
    L = Lineas(liga)
    for r in _filas("mercado", "futbol_cuotas.csv"):
        if io.norm(r["league"]) != liga:
            continue
        d = {}
        q = _dec(r.get("fd_AvgCH"), r.get("fd_AvgCD"), r.get("fd_AvgCA"))
        if q:
            d["q_1x2"] = q; d["q_home"] = q[0]
        q = _dec(r.get("fd_AvgC_mas2.5"), r.get("fd_AvgC_menos2.5"))
        if q:
            d["total"] = 2.5; d["q_over"] = q[0]
        q, s = _dec(r.get("fd_AvgCAHH"), r.get("fd_AvgCAHA")), _f(r.get("fd_AHCh"))
        if q and s is not None:
            d["spread_home"] = s; d["q_cubre_home"] = q[0]
        if d:
            L.por_id[r["gamePk"]] = d
    return L


_CACHE = {}


def cargar(liga):
    liga = io.norm(liga)
    if liga not in _CACHE:
        _CACHE[liga] = _nfl() if liga == "nfl" else (_futbol(liga) if io.deporte_de(liga) == "futbol" else _espn(liga))
    return _CACHE[liga]
