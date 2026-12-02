"""Modelos de LMP en sombra (1-dic-2026, Alejandro: "mete los modelos a la sombra"). Solo stdlib.

1. Totales residual: total esperado (ridge con ataque/defensa L10 y de temporada, parque x media de liga, media de liga
   de los ultimos 300 juegos, FIP de abridores, temprano) y p(over) = sig(logit p_over_mercado + b0 + b1 (pred - linea)).
2. Ganador con serie: logistica con offset logit(p mercado local) y los rasgos del filtro de local perro + anti-barrida
   (0-2 en el J3) + primer juego de serie, para TODOS los juegos.

Coeficientes en modelos/lmp_totales_residual.json y modelos/lmp_ganador_serie.json (utilidades/entrenar_lmp_sombra.py,
fuera de Actions). Medicion walk-forward: claude/afinacion-lmp-2026-12-01.md. No cambia la lista oficial.
"""
import datetime as dt
import io
import json
import math
import os
from collections import defaultdict

from nucleo import rasgos_equipo as RE

BASE = os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RASGOS_GAN = ["perro_local", "perro_local_racha", "perro_local_fip", "vis_perro_35_40", "d_cerrados", "d_suerte", "sp_fip",
              "sp_kbb", "d_dif_L10", "d_dif_L5", "h_racha", "a_racha", "d_ult_marg", "d_wpct", "d_descanso", "gira_visita",
              "regreso_local", "temprano", "sin_abridor", "d_rf_L10", "d_ra_L10", "d_revancha", "d_ult_paliza_perdida",
              "anti_barrida", "primer_juego_serie"]


def lg(p):
    p = min(max(p, 1e-6), 1 - 1e-6); return math.log(p / (1 - p))


def sg(x):
    return 1.0 / (1.0 + math.exp(-x))


def _json(nombre):
    r = os.path.join(BASE, "modelos", nombre)
    if not os.path.exists(r):
        return None
    return json.load(io.open(r, encoding="utf-8"))


def _media(l, n):
    l = l[-n:]
    return sum(l) / len(l) if l else None


class Liga:
    """recorre los juegos de LMP en orden y guarda, antes de cada juego, los rasgos de totales y el estado de la serie."""

    def __init__(self, liga="LMP"):
        self.H = RE.Historial(liga)
        self.F = self.H.juegos()                       # deja el estado listo para rasgos_proximo
        self.hist = defaultdict(list)                  # equipo -> [(temp, rf, ra)]
        self.park = defaultdict(list)                  # local -> totales
        self.liga = []
        self.serie = defaultdict(list)                 # par -> [(fecha, ganador)]
        self.previos = {}                              # gamePk -> (rasgos_totales_sin_abridor, serie)
        for r in self.F:
            pk = r["gamePk"]
            self.previos[pk] = (self._tot(r["local"], r["visita"], str(r["temp"])), self._serie(r["local"], r["visita"], r["fecha"]))
            self._sumar(r)

    def _eq(self, e, temp):
        h = [g for g in self.hist[e] if g[0] == temp]
        return (_media([g[1] for g in h], 10), _media([g[2] for g in h], 10), _media([g[1] for g in h], 999),
                _media([g[2] for g in h], 999), len(h))

    def _tot(self, loc, vis, temp):
        lm = _media(self.liga, 300)
        if lm is None:
            return None
        h, a = self._eq(loc, temp), self._eq(vis, temp)
        pk = self.park[loc][-162:]
        pkf = (sum(pk) / len(pk) / lm) if len(pk) >= 40 else 1.0
        nz = lambda v: lm / 2 if v is None else v
        return [nz(h[0]) + nz(a[1]), nz(a[0]) + nz(h[1]), nz(h[2]) + nz(a[3]), nz(a[2]) + nz(h[3]), pkf * lm, lm, 0.0,
                1.0 if min(h[4], a[4]) < 10 else 0.0]

    def _serie(self, loc, vis, fecha):
        s = self.serie[frozenset((loc, vis))]
        if s and (dt.date.fromisoformat(fecha) - dt.date.fromisoformat(s[-1][0])).days > 2:
            s = []
        wl = sum(1 for g in s if g[1] == loc); wa = len(s) - wl
        return len(s), wl, wa

    def _sumar(self, r):
        tot = float(r["total"]); y = r["y"]
        temp = str(r["temp"])
        cl, cv = self._marcador(r)
        self.hist[r["local"]].append((temp, cl, cv)); self.hist[r["visita"]].append((temp, cv, cl))
        self.park[r["local"]].append(tot); self.liga.append(tot)
        k = frozenset((r["local"], r["visita"])); s = self.serie[k]
        if s and (dt.date.fromisoformat(r["fecha"]) - dt.date.fromisoformat(s[-1][0])).days > 2:
            s.clear()
        s.append((r["fecha"], r["local"] if y == 1 else r["visita"]))

    def _marcador(self, r):
        if not hasattr(self, "_mk"):
            self._mk = {}
            for fecha, gp, h, a in self.H._crudos:
                self._mk[str(gp)] = (float(h["runs"]), float(h["runs_opp"]))
        return self._mk[r["gamePk"]]

    def proximo(self, loc, vis, fecha, temp):
        """rasgos para un juego que no se ha jugado (estado al final del historial)."""
        return self._tot(loc, vis, str(temp)), self._serie(loc, vis, fecha)


def vector_ganador(x, p_mkt, sp_h, sp_a, serie):
    perro = 1.0 if p_mkt < 0.5 else 0.0
    sin = 1.0 if (sp_h is None or sp_a is None) else 0.0
    fip = 0.0 if sin else (sp_a["sp_fip"] - sp_h["sp_fip"])
    kbb = 0.0 if sin else (sp_h["sp_kbb"] - sp_a["sp_kbb"])
    n, wl, wa = serie
    v = dict(perro_local=perro, perro_local_racha=perro * max(-5.0, min(5.0, x.get("h_racha", 0.0))),
             perro_local_fip=perro * fip, vis_perro_35_40=1.0 if 0.60 < p_mkt <= 0.65 else 0.0, sp_fip=fip, sp_kbb=kbb,
             sin_abridor=sin, anti_barrida=(1.0 if (n == 2 and wl == 0) else (-1.0 if (n == 2 and wa == 0) else 0.0)),
             primer_juego_serie=1.0 if n == 0 else 0.0)
    return [v[k] if k in v else float(x.get(k, 0.0)) for k in RASGOS_GAN]


def p_ganador(x, p_mkt, sp_h, sp_a, serie):
    M = _json("lmp_ganador_serie.json")
    if not M or x is None:
        return None
    z = [(val - mu) / (sd or 1.0) for val, mu, sd in zip(vector_ganador(x, p_mkt, sp_h, sp_a, serie), M["media"], M["sd"])]
    return sg(lg(p_mkt) + M["intercepto"] + sum(b * zi for b, zi in zip(M["beta"], z)))


def total_esperado(xt, sp_h, sp_a):
    M = _json("lmp_totales_residual.json")
    if not M or xt is None:
        return None
    xt = list(xt); xt[6] = (sp_h or {}).get("sp_fip", 0.0) + (sp_a or {}).get("sp_fip", 0.0)
    return M["ybar"] + sum(w * (v - mu) / (sd or 1.0) for w, v, mu, sd in zip(M["w"], xt, M["media"], M["sd"]))


def p_over(pred, linea, p_over_mkt):
    M = _json("lmp_totales_residual.json")
    if not M or pred is None:
        return None
    return sg(lg(p_over_mkt) + M["b0"] + M["b1"] * (pred - linea))
