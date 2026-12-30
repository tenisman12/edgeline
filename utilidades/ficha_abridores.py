# -*- coding: utf-8 -*-
"""Numeros avanzados de un abridor para la ficha: solo salen de los archivos de lanzadores (rama datos), nada se estima a mano.

    A = Abridores(carpeta_datos); A.perfil("Luis Cessa")

Fuente, en orden: su temporada actual en la liga del juego; si no llega a 30 bateadores, su temporada actual en otra liga de invierno; si no, su ultima
temporada en la liga del juego. perfil["liga"], ["temporada"] y ["bf"] dicen siempre de donde salio.
Radar: percentil 0-100 contra los abridores (3 o mas aperturas) de ESA liga y temporada. Antes de comparar, cada tasa se acerca al promedio de la liga
con 130 bateadores de peso, para que una muestra corta no parezca extraordinaria. Sin aperturas, "Duración" queda sin dato.
"""
import csv, io, unicodedata
from collections import defaultdict
from pathlib import Path

PESO, PESO_AP, MIN_BF = 130.0, 5.0, 30
EJES = ["Ponches", "Control", "Strikes", "Evita jonrón", "Eficiencia", "Duración"]


def norm(s):
    return " ".join(unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower().replace(".", " ").split())


def _f(x):
    try:
        v = float(x)
        return v if v == v else 0.0
    except (TypeError, ValueError):
        return 0.0


class Abridores:
    def __init__(self, datos, liga="LMP"):
        self.liga, self.J = liga.upper(), {}
        for ruta in ("jugadores_recientes/mlb_lanzadores.csv", "abridores/lmp_lanzadores.csv"):       # el segundo pisa al primero: trae roletazos
            p = Path(datos) / ruta
            if not p.exists():
                continue
            with io.open(p, encoding="utf-8-sig", newline="") as fh:
                for r in csv.DictReader(fh):
                    if r.get("liga") in ("LMP", "LIDOM", "LVBP", "ABL"):
                        self.J[(r["game_id"], r["player_id"])] = r
        self.por, self.temp = defaultdict(list), defaultdict(list)
        for r in self.J.values():
            self.por[norm(r["jugador"])].append(r)
            self.temp[(r["liga"], int(_f(r["season"])))].append(r)
        self.actual = max((t for _, t in self.temp), default=None)
        self._ref = {}

    @staticmethod
    def suma(R):
        s = defaultdict(float)
        for r in R:
            for k in ("outs", "bf", "k", "bb", "hbp", "hr", "er", "h", "pitches", "strikes"):
                s[k] += _f(r.get(k))
            if r.get("pit_groundOuts") not in (None, ""):
                s["go"] += _f(r["pit_groundOuts"]); s["ao"] += _f(r.get("pit_airOuts"))
            if _f(r.get("abridor")) == 1:
                s["gs"] += 1; s["outs_gs"] += _f(r.get("outs"))
        return s

    def ref(self, clave):
        """(sumas de la liga, constante de FIP, tasas ya encogidas de sus abridores)."""
        if clave not in self._ref:
            R = self.temp[clave]
            T = self.suma(R)
            ip = T["outs"] / 3 or 1
            c = 9 * T["er"] / ip - (13 * T["hr"] + 3 * (T["bb"] + T["hbp"]) - 2 * T["k"]) / ip
            P = defaultdict(list)
            for r in R:
                P[r["player_id"]].append(r)
            S = [s for s in map(self.suma, P.values()) if s["gs"] >= 3]
            self._ref[clave] = (T, c, [self.ejes(s, T) for s in S])
        return self._ref[clave]

    @staticmethod
    def ejes(s, T):
        """Tasas encogidas, todas con mas = mejor."""
        t = lambda k, b, signo: signo * (s[k] + PESO * T[k] / T["bf"]) / (s["bf"] + PESO) if b == "bf" else signo * (s[k] + PESO * 3.7 * T[k] / T["pitches"]) / (s["pitches"] + PESO * 3.7)
        return [t("k", "bf", 1), t("bb", "bf", -1), t("strikes", "p", 1), t("hr", "bf", -1), t("pitches", "bf", -1),
                (s["outs_gs"] + PESO_AP * T["outs_gs"] / max(1, T["gs"])) / (s["gs"] + PESO_AP) if s["gs"] else None]

    def perfil(self, nombre):
        R = self.por.get(norm(nombre)) or []
        por = defaultdict(list)
        for r in R:
            por[(r["liga"], int(_f(r["season"])))].append(r)
        bf = lambda k: sum(_f(r["bf"]) for r in por[k])
        act = [k for k in por if k[1] == self.actual and bf(k) >= MIN_BF]
        k = next((k for k in act if k[0] == self.liga), None) or (max(act, key=bf) if act else None) or \
            max((k for k in por if k[0] == self.liga and bf(k) >= MIN_BF), key=lambda k: k[1], default=None)
        if k is None:
            return None
        s, (T, c, pares) = self.suma(por[k]), self.ref(k)
        ip = s["outs"] / 3 or 1
        mio = self.ejes(s, T)
        pct = []
        for i, v in enumerate(mio):
            xs = [p[i] for p in pares if p[i] is not None]
            pct.append(None if v is None or len(xs) < 20 else 100.0 * (sum(x < v for x in xs) + .5 * sum(x == v for x in xs)) / len(xs))
        bip = s["go"] + s["ao"]
        ult = sorted(por[k], key=lambda r: r["game_date"])
        return dict(liga=k[0], temporada=k[1], actual=k[1] == self.actual, bf=int(s["bf"]), gs=int(s["gs"]), g=len(por[k]), n_ref=len(pares), radar=pct,
                    k=s["k"] / s["bf"], bb=s["bb"] / s["bf"], kbb=(s["k"] - s["bb"]) / s["bf"],
                    fip=(13 * s["hr"] + 3 * (s["bb"] + s["hbp"]) - 2 * s["k"]) / ip + c, hr9=9 * s["hr"] / ip,
                    strikes=s["strikes"] / s["pitches"] if s["pitches"] else None, gb=s["go"] / bip if bip else None,
                    ppb=s["pitches"] / s["bf"] if s["pitches"] else None, ipa=s["outs_gs"] / 3 / s["gs"] if s["gs"] else None,
                    ultimas=[dict(fecha=r["game_date"], rival=r["opp"], ip=r["ip"], k=int(_f(r["k"])), bb=int(_f(r["bb"])), pit=int(_f(r["pitches"]))) for r in ult[-3:]][::-1])
