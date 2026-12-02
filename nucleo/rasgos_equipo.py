# -*- coding: utf-8 -*-
"""
nucleo/rasgos_equipo.py - rasgos as-of por equipo (ángulos continuos) con UNA sola definición para entrenar y para
predecir. Solo stdlib.

Recorre datos/<deporte>.csv en orden de fecha y lleva el estado de cada equipo en su temporada. Los rasgos de un juego
salen del estado ANTES del juego (sin fuga). El mismo estado sirve para un juego que todavía no se juega
(rasgos_proximo), así el modelo en producción ve exactamente lo que vio al entrenar.

Rasgos por equipo: descanso, b2b, j3/j5/j7 (juegos en los 3/5/7 días previos), racha (con signo), ult_marg, ult_ot,
ult_paliza_perdida, ult_paliza_ganada, wpct, suerte (win % − Pitágoras, desde 8 juegos), cerrados (win % en juegos de
1 − 0.5, desde 4), dif_L5, dif_L10, rf_L10, ra_L10, dif_temp, tendencia (dif_L10 − dif_temp), gira (visitas seguidas
contando la de hoy), regreso (visitas seguidas antes de volver a casa), revancha (perdió el último cruce), njs.
Rasgos del juego (local − visita salvo los marcados): ver rasgos_juego().

Uso:
    from nucleo import rasgos_equipo as RE
    H = RE.Historial("LMP")            # lee datos/beisbol.csv
    filas = H.juegos()                 # [(gamePk, fecha, local, visita, y_local, total, rasgos)]
    x = H.rasgos_proximo("Mayos de Navojoa", "Algodoneros de Guasave", "2026-12-01")
"""
import csv, datetime as dt, io, os, sys
from collections import defaultdict

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FUENTE = {
    "LMP": ("beisbol.csv", "runs", "runs_opp", 1, 7), "MLB": ("beisbol.csv", "runs", "runs_opp", 1, 7),
    "LIDOM": ("beisbol.csv", "runs", "runs_opp", 1, 7), "LVBP": ("beisbol.csv", "runs", "runs_opp", 1, 7),
    "KBO": ("beisbol.csv", "runs", "runs_opp", 1, 7), "NPB": ("beisbol.csv", "runs", "runs_opp", 1, 7),
    "NHL": ("hockey.csv", "goals", "goals_opp", 1, 4),
}
RASGOS_EQ = ["descanso", "b2b", "j3", "j5", "j7", "racha", "ult_marg", "ult_ot", "ult_paliza_perdida",
             "ult_paliza_ganada", "wpct", "suerte", "cerrados", "dif_L5", "dif_L10", "rf_L10", "ra_L10", "dif_temp",
             "tendencia", "revancha"]


def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def _d(s):
    return dt.date.fromisoformat(str(s)[:10])


class Estado:
    """Estado de un equipo en su temporada actual."""

    def __init__(self):
        self.temp = None
        self.j = []            # (fecha, pf, pa, local, ot)
        self.visitas = 0       # visitas seguidas hasta el último juego
        self.racha = 0

    def reiniciar(self, temp):
        self.temp = temp; self.j = []; self.visitas = 0; self.racha = 0

    def rasgos(self, fecha, local, uno, paliza, revancha=0.0):
        j = self.j; n = len(j)
        x = dict.fromkeys(RASGOS_EQ, 0.0)
        x["njs"] = float(n)
        if n:
            ult = j[-1]
            x["descanso"] = float(min(10, (fecha - ult[0]).days))
            m = ult[1] - ult[2]
            x["ult_marg"] = m; x["ult_ot"] = 1.0 if ult[4] else 0.0
            x["ult_paliza_perdida"] = 1.0 if m <= -paliza else 0.0
            x["ult_paliza_ganada"] = 1.0 if m >= paliza else 0.0
        else:
            x["descanso"] = 10.0
        x["b2b"] = 1.0 if x["descanso"] == 1 else 0.0
        for w in (3, 5, 7):
            x["j%d" % w] = float(sum(1 for g in j if 0 < (fecha - g[0]).days <= w))
        x["racha"] = float(self.racha)
        if n:
            pf = sum(g[1] for g in j); pa = sum(g[2] for g in j); w = sum(1 for g in j if g[1] > g[2])
            x["wpct"] = w / n
            if n >= 8 and pf + pa > 0:
                py = pf ** 1.83 / (pf ** 1.83 + pa ** 1.83)
                x["suerte"] = w / n - py
            c = [g for g in j if abs(g[1] - g[2]) <= uno]
            if len(c) >= 4:
                x["cerrados"] = sum(1 for g in c if g[1] > g[2]) / len(c) - 0.5
            x["dif_temp"] = (pf - pa) / n
        for w in (5, 10):
            u = j[-w:]
            if len(u) >= 3:
                x["dif_L%d" % w] = sum(g[1] - g[2] for g in u) / len(u)
        u = j[-10:]
        if len(u) >= 3:
            x["rf_L10"] = sum(g[1] for g in u) / len(u); x["ra_L10"] = sum(g[2] for g in u) / len(u)
        x["tendencia"] = x["dif_L10"] - x["dif_temp"] if n >= 10 else 0.0
        x["gira"] = float(self.visitas + 1) if not local else 0.0
        x["regreso"] = float(self.visitas) if local else 0.0
        x["revancha"] = revancha
        return x

    def agregar(self, fecha, pf, pa, local, ot):
        self.j.append((fecha, pf, pa, local, ot))
        self.visitas = 0 if local else self.visitas + 1
        if pf > pa:
            self.racha = self.racha + 1 if self.racha > 0 else 1
        elif pf < pa:
            self.racha = self.racha - 1 if self.racha < 0 else -1


def rasgos_juego(h, a):
    """rasgos del juego a partir de los del local (h) y la visita (a)."""
    x = {}
    for k in RASGOS_EQ:
        x["d_" + k] = h[k] - a[k]
    x["h_b2b"] = h["b2b"]; x["a_b2b"] = a["b2b"]
    x["h_racha"] = h["racha"]; x["a_racha"] = a["racha"]
    x["gira_visita"] = min(a["gira"], 12.0); x["regreso_local"] = min(h["regreso"], 12.0)
    x["temprano"] = 1.0 if min(h["njs"], a["njs"]) < 10 else 0.0
    return x


class Historial:
    def __init__(self, liga, ruta=None):
        self.liga = liga.upper()
        arch, self.cpf, self.cpa, self.uno, self.paliza = FUENTE[self.liga]
        self.ruta = ruta or os.path.join(BASE, "datos", arch)
        self.est = defaultdict(Estado)
        self.ultimo_cruce = {}      # (equipo, rival) -> margen del ultimo cruce
        self._filas = None
        self._leer()

    def _leer(self):
        par = defaultdict(dict)
        with io.open(self.ruta, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if (r.get("league") or "").upper() != self.liga:
                    continue
                pf, pa = _f(r.get(self.cpf)), _f(r.get(self.cpa))
                if pf is None or pa is None or not r.get("game_date"):
                    continue
                loc = str(r.get("is_home")) in ("1", "1.0", "True", "true")
                par[r["gamePk"]]["L" if loc else "V"] = r
        juegos = []
        for gp, d in par.items():
            if "L" in d and "V" in d:
                h, a = d["L"], d["V"]
                juegos.append((_d(h["game_date"]), gp, h, a))
        juegos.sort(key=lambda t: (t[0], t[1]))
        self._crudos = juegos

    def _temp_de(self, r, fecha):
        s = r.get("season")
        return str(s) if s else str(fecha.year if fecha.month >= 7 else fecha.year - 1)

    def juegos(self):
        """recorre todo el historial; devuelve filas con rasgos as-of y deja el estado listo para rasgos_proximo."""
        if self._filas is not None:
            return self._filas
        out = []
        for fecha, gp, h, a in self._crudos:
            th, ta = h.get("team"), a.get("team")
            pf, pa = _f(h.get(self.cpf)), _f(h.get(self.cpa))
            temp = self._temp_de(h, fecha)
            eh, ea = self.est[th], self.est[ta]
            for e in (eh, ea):
                if e.temp != temp:
                    e.reiniciar(temp)
            rv_h = 1.0 if (self.ultimo_cruce.get((th, ta), 0) < 0) else 0.0
            rv_a = 1.0 if (self.ultimo_cruce.get((ta, th), 0) < 0) else 0.0
            xh = eh.rasgos(fecha, True, self.uno, self.paliza, rv_h)
            xa = ea.rasgos(fecha, False, self.uno, self.paliza, rv_a)
            x = rasgos_juego(xh, xa)
            ot = (h.get("ended_in") or "").strip() in ("OT", "SO") or ((_f(h.get("innings")) or 9) > 9)
            out.append(dict(gamePk=str(gp), fecha=fecha.isoformat(), temp=temp, local=th, visita=ta,
                            y=1.0 if pf > pa else 0.0, total=pf + pa, x=x))
            eh.agregar(fecha, pf, pa, True, ot); ea.agregar(fecha, pa, pf, False, ot)
            self.ultimo_cruce[(th, ta)] = pf - pa; self.ultimo_cruce[(ta, th)] = pa - pf
        self._filas = out
        return out

    def rasgos_proximo(self, local, visita, fecha):
        """rasgos para un juego que todavía no se juega (con el estado al final del historial)."""
        self.juegos()
        f = _d(fecha)
        eh, ea = self.est.get(local), self.est.get(visita)
        if eh is None or ea is None:
            return None
        # si el estado es de otra temporada (juego de una temporada nueva), se reinicia en una copia
        for e in (eh, ea):
            if e.j and (f - e.j[-1][0]).days > 120:
                return None
        rv_h = 1.0 if self.ultimo_cruce.get((local, visita), 0) < 0 else 0.0
        rv_a = 1.0 if self.ultimo_cruce.get((visita, local), 0) < 0 else 0.0
        return rasgos_juego(eh.rasgos(f, True, self.uno, self.paliza, rv_h), ea.rasgos(f, False, self.uno, self.paliza, rv_a))

    def equipos(self):
        self.juegos()
        return sorted(self.est.keys())


if __name__ == "__main__":
    liga = sys.argv[1] if len(sys.argv) > 1 else "LMP"
    H = Historial(liga)
    F = H.juegos()
    print(liga, len(F), "juegos;", F[-1]["fecha"], F[-1]["local"], "vs", F[-1]["visita"])
    if len(sys.argv) > 4:
        print(H.rasgos_proximo(sys.argv[2], sys.argv[3], sys.argv[4]))
