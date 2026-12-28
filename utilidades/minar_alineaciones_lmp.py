# -*- coding: utf-8 -*-
"""
utilidades/minar_alineaciones_lmp.py - la alineacion titular de LMP mejora el modelo bayesiano de totales? (28-dic-2026)

Hipotesis (escrita antes de correr): saber quienes son los nueve titulares sube la verosimilitud de las carreras y el CRPS del total sobre
base + parque, y la version "todo" con alineacion acierta mas que la regla actual con p >= 0.60. Criterio de la casa: n >= 300, z >= 2, dos mitades.
Dos rasgos as-of por equipo que batea, con lo que cada bateador hizo en LMP ANTES de ese dia (temporadas pasadas pesan la mitad, encogido con 120 PA):
  al_nivel  valor ofensivo por PA de los nueve, contra la liga (un bateador sin historia vale la liga)
  al_dif    ese valor menos el promedio de las ultimas 10 alineaciones del equipo (quien falta o quien vuelve hoy)
  al_nuevos cuantos de los nueve traen menos de 60 PA en LMP
Usa la alineacion real; la que se ve antes del juego (vigia_lmp.py) deberia ser la misma.

    python utilidades/minar_alineaciones_lmp.py --datos trabajo/datos/datos --salida res.json       (mismas opciones que minar_bayes_lmp.py)
"""
import csv, os, sys
from collections import defaultdict, deque

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import minar_bayes_lmp as B  # noqa: E402

NUEVOS = ["al_nivel", "al_dif", "al_nuevos"]
BATEADORES = os.path.join(B.REPO, "semillas", "lmp_bateadores.csv")


def rasgos_alineacion(g):
    por = defaultdict(list)
    with open(BATEADORES, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f): por[int(r["game_id"])].append(r)
    H = {}; lig = [2000.0, 640.0]; ult = defaultdict(lambda: deque(maxlen=10)); X = np.zeros((len(g), 2, 3)); dia, pend = None, []
    n = lambda r, k: float(r[k] or 0)
    def cerrar():
        for T, R, vals in pend:
            for r in R:
                pa = n(r, "pa"); v = .7 * (n(r, "bb") + n(r, "hbp")) + .9 * (n(r, "h") - n(r, "d2") - n(r, "d3") - n(r, "hr")) + 1.25 * n(r, "d2") + 1.6 * n(r, "d3") + 2 * n(r, "hr")
                q = H.setdefault(r["player_id"], [0.0, 0.0, T]); w = .5 ** (T - q[2]); H[r["player_id"]] = [q[0] * w + pa, q[1] * w + v, T]
                lig[0] = lig[0] * (1 - pa / 40000) + pa; lig[1] = lig[1] * (1 - pa / 40000) + v
            for e, v in vals: ult[(e, T)].append(v)
        pend.clear()
    for j, r in enumerate(g.itertuples()):
        if r.fecha != dia: cerrar(); dia = r.fecha
        L = lig[1] / lig[0]; R = por.get(r.gp, []); vals = []
        for lado, e in ((0, r.h), (1, r.a)):
            nueve = [x["player_id"] for x in R if x["titular"] == "1" and int(x["es_local"]) == 1 - lado]
            if len(nueve) != 9: continue
            v = 0.0; nv = 0
            for p in nueve:
                q = H.get(p, [0.0, 0.0, r.temp_]); w = .5 ** (r.temp_ - q[2]); v += ((q[1] * w + 120 * L) / (q[0] * w + 120) - L) / 9; nv += q[0] * w < 60
            u = ult[(e, r.temp_)]; X[j, lado] = v * 50, (v - np.mean(u)) * 100 if len(u) >= 3 else 0.0, (nv - 3) / 3; vals.append((e, v))
        if r.rh == r.rh: pend.append((r.temp_, R, vals))
    return X


_viejo = B.rasgos
B.GRUPOS["alineacion"] = NUEVOS; B.RASGOS += NUEVOS; B.TODOS.append("alineacion")


def rasgos(g, L, anunciados=None):
    X = _viejo(g, L, anunciados); X[:, :, -3:] = rasgos_alineacion(g)
    print("rasgos de alineacion: sd", X[:, :, -3:].std((0, 1)).round(2)); return X


B.rasgos = rasgos
if __name__ == "__main__":
    B.main()
