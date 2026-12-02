# -*- coding: utf-8 -*-
"""
nucleo/abridor_asof.py - calidad del abridor as-of (antes del juego) para la capa de decisión mixta. Solo stdlib.

Del archivo de lanzadores por juego (datos/abridores/lmp_lanzadores.csv) lleva, por lanzador y temporada, IP, K,
BB+HBP, HR y aperturas; la temporada anterior cuenta a la mitad. FIP y K−BB por bateador se encogen a la liga con
30 IP de prior. Valores relativos a la liga (FIP − ERA de liga), así un número sirve entre temporadas.
Misma definición para entrenar (recorrido histórico) y para predecir (actual()).
"""
import csv, io, os, unicodedata
from collections import defaultdict

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUTAS = {"LMP": ("datos", "abridores", "lmp_lanzadores.csv")}
P0 = 30.0


def _f(x):
    try:
        v = float(x)
        return v if v == v else 0.0
    except (TypeError, ValueError):
        return 0.0


def _ip(x):
    v = _f(x); w = int(v)
    return w + round((v - w) * 10) / 3.0


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace(".", " ").split())


class Abridores:
    def __init__(self, liga="LMP"):
        self.liga = liga.upper()
        self.ruta = os.path.join(BASE, *RUTAS[self.liga])
        self.st = defaultdict(lambda: [0.0] * 6)       # (pid, temp) -> ip, er, k, bbh, hr, gs
        self.lig = defaultdict(lambda: [0.0] * 5)      # temp -> ip, er, k, bbh, hr
        self.nombre = {}                               # nombre normalizado -> pid
        self.por_juego = {}                            # (fecha, equipo) -> rasgos del abridor antes del juego
        self._recorrer()

    def _valor(self, pid, temp):
        s = self.st[(pid, temp)]; p = self.st.get((pid, str(int(temp) - 1)) if str(temp).isdigit() else None) or [0.0] * 6
        L = self.lig[temp] if self.lig[temp][0] > 50 else self.lig.get(str(int(temp) - 1), [0.0] * 5) if str(temp).isdigit() else [0.0] * 5
        if L[0] > 50:
            era_l = 9 * L[1] / L[0]; c = era_l - (13 * L[4] + 3 * L[3] - 2 * L[2]) / L[0]
        else:
            era_l, c = 4.6, 3.3
        ip = s[0] + 0.5 * p[0]; k = s[2] + 0.5 * p[2]; bb = s[3] + 0.5 * p[3]; hr = s[4] + 0.5 * p[4]
        fip_raw = (13 * hr + 3 * bb - 2 * k) / ip + c if ip > 0 else era_l
        fip = (fip_raw * ip + era_l * P0) / (ip + P0)
        kbb = ((k - bb) / (ip * 4.3) if ip > 0 else 0.0) * ip / (ip + P0)
        return dict(sp_fip=fip - era_l, sp_kbb=kbb, sp_gs=s[5])

    def _recorrer(self):
        if not os.path.exists(self.ruta):
            return
        filas = []
        with io.open(self.ruta, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if (r.get("liga") or "").upper() != self.liga or not r.get("game_date"):
                    continue
                filas.append(r)
        filas.sort(key=lambda r: (r["game_date"][:10], str(r.get("game_id"))))
        i = 0
        while i < len(filas):
            j = i; key = (filas[i]["game_date"][:10], str(filas[i].get("game_id")))
            while j < len(filas) and (filas[j]["game_date"][:10], str(filas[j].get("game_id"))) == key:
                j += 1
            grupo = filas[i:j]
            for r in grupo:
                if str(r.get("abridor")) in ("1", "1.0", "True"):
                    t = str(r.get("season")); pid = r.get("player_id")
                    self.por_juego[(key[0], r.get("team"))] = dict(self._valor(pid, t), sp=r.get("jugador"))
            for r in grupo:
                t = str(r.get("season")); L = self.lig[t]
                ipf = _ip(r.get("ip")); bbh = _f(r.get("bb")) + _f(r.get("hbp"))
                L[0] += ipf; L[1] += _f(r.get("er")); L[2] += _f(r.get("k")); L[3] += bbh; L[4] += _f(r.get("hr"))
                self.nombre[norm(r.get("jugador"))] = r.get("player_id")
                self.nombre.setdefault(norm(r.get("jugador")).split(" ")[-1] + "|" + str(r.get("team")), r.get("player_id"))
                if str(r.get("abridor")) in ("1", "1.0", "True"):
                    s = self.st[(r.get("player_id"), t)]
                    s[0] += ipf; s[1] += _f(r.get("er")); s[2] += _f(r.get("k")); s[3] += bbh; s[4] += _f(r.get("hr")); s[5] += 1
            i = j

    def del_juego(self, fecha, equipo):
        """rasgos del abridor de ese equipo en esa fecha (histórico), o None."""
        return self.por_juego.get((str(fecha)[:10], equipo))

    def actual(self, nombre, temp, equipo=None):
        """rasgos para un abridor anunciado (por nombre) con todo lo jugado hasta hoy."""
        pid = self.nombre.get(norm(nombre))
        if pid is None and equipo:
            pid = self.nombre.get(norm(nombre).split(" ")[-1] + "|" + str(equipo))
        if pid is None:
            return None
        return dict(self._valor(pid, str(temp)), sp=nombre)
