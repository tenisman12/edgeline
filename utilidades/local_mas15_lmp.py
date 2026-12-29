# -*- coding: utf-8 -*-
"""
utilidades/local_mas15_lmp.py - SEGUIMIENTO SIN DINERO: local de LMP con +1.5 cuando paga 1.75 o mas (29-dic-2026, Alejandro: "Si hazlo").

Prueba historica (trabajo/minar/2026-12-29_super_learner.md, momio de BetExplorer): 127 de 198 (64.1 %), equilibrio 53.8 %; desde 2024, 59.7 %
(n 72). Esa prueba termina el 10-nov-2026 y las fotos de Pinnacle empiezan despues: lo en vivo no se empalma. Salio de buscar entre muchas opciones, por eso se mide en vivo. No es pick: no entra a la lectura ni cambia ninguna probabilidad.

Cada juego usa la ULTIMA foto de Pinnacle antes del inicio (salida/pinnacle_beisbol_<ano>.csv, con su hora). Se guardan todos los juegos donde el
local trae +1.5; "cuenta" = 1 si pago 1.75 o mas y es a 9 entradas. Gana si el local gana o pierde por una carrera.
Revision: con 30 juegos, si acierta menos que el equilibrio, se dice; con 100 se le lleva a Alejandro para decidir.
Salidas: salida/historial_local_mas15_lmp.csv y salida/local_mas15_lmp.json.

    python utilidades/local_mas15_lmp.py [--ver] [--datos datos]
Necesita numpy, pandas, scipy y numba (los de bayes_lmp_sombra.py).
"""
import argparse, collections, csv, datetime as dt, glob, json, math, os, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from utilidades import minar_bayes_lmp as M

S = lambda *x: os.path.join(REPO, *x)
CUOTA_MIN, N_AVISO, N_DECIDE = 1.75, 30, 100
HIST = S("salida", "historial_local_mas15_lmp.csv")
COLS = ["fecha", "hora", "local", "visita", "foto_utc", "horas_antes", "momio", "entradas", "cuenta", "carreras_local", "carreras_visita", "gano"]
HISTORICO = {"n": 198, "ganados": 127, "acierto": 0.641, "equilibrio": 0.538, "roi": 0.195, "desde_2024": {"n": 72, "acierto": 0.597}}
_t = lambda s: dt.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
_dec = lambda a: 1 + (a / 100 if a > 0 else 100 / -a)


def fotos():
    """{(fecha CDMX, local, visita): ultima foto del handicap antes del inicio}. La hora de inicio que vale es la de la foto mas nueva."""
    G = collections.defaultdict(list)
    for f in sorted(glob.glob(S("salida", "pinnacle_beisbol_*.csv"))):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r["liga"] == "lmp" and r["mercado"] == "spread" and r["ts_utc"] < r["inicio_utc"]:
                    ini = _t(r["inicio_utc"]) - dt.timedelta(hours=6)
                    G[(ini.date().isoformat(), M.ap(r["local"]), M.ap(r["visita"]))].append((r["ts_utc"], ini, r))
    out = {}
    for k, v in G.items():
        ts = max(x[0] for x in v); u = [x for x in v if x[0] == ts]
        m = [_dec(float(r["momio"])) for _, _, r in u if r["lado"] == "home" and float(r["linea"]) == 1.5]
        if m:
            _, ini, r = u[0]
            out[k] = dict(fecha=k[0], hora=ini.strftime("%H:%M"), local=r["local"], visita=r["visita"], foto_utc=ts,
                          horas_antes=round((_t(r["inicio_utc"]) - _t(ts)).total_seconds() / 3600, 1), momio=round(max(m), 3))
    return out


def resultados(datos):
    """{(fecha, local, visita): (carreras local, visita)} y los pares (fecha, equipos) con mas de un juego, que van a 7 entradas."""
    g, _ = M.cargar(datos); g = g[g.fecha >= "2026-11-01"]; R, n = {}, collections.Counter()
    for f, h, a, x, y in zip(g.fecha, g.h, g.a, g.rh, g.ra):
        f = str(f.date()); R[(f, h, a)] = (int(x), int(y)); n[(f, frozenset((h, a)))] += 1
    siete = {k for k, c in n.items() if c > 1}
    f = S("salida", "historial_bayes_lmp.csv")
    if os.path.exists(f):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            siete |= {(r["fecha"], frozenset((M.ap(r["local"]), M.ap(r["visita"])))) for r in csv.DictReader(fh) if r["entradas"] == "7"}
    return R, siete


def marca(F):
    n = len(F)
    if not n:
        return {"n": 0}
    w = sum(r["gano"] for r in F); p = w / n; q = sum(1 / r["momio"] for r in F) / n
    return {"n": n, "ganados": w, "acierto": round(p, 4), "error": round(1.96 * math.sqrt(p * (1 - p) / n), 4), "equilibrio": round(q, 4),
            "momio_medio": round(sum(r["momio"] for r in F) / n, 3), "roi": round(sum(r["gano"] * r["momio"] - 1 for r in F) / n, 4)}


def main():
    a = argparse.ArgumentParser(); a.add_argument("--ver", action="store_true"); a.add_argument("--datos", default=""); a = a.parse_args()
    datos = a.datos or next((d for d in (S("datos"), S("trabajo", "datos", "datos")) if os.path.exists(os.path.join(d, "beisbol.csv"))), S("datos"))
    R, siete = resultados(datos); H = []
    for (f, h, v), r in sorted(fotos().items(), key=lambda t: (t[1]["fecha"], t[1]["hora"])):
        r["entradas"] = 7 if (f, frozenset((h, v))) in siete else 9
        r["cuenta"] = int(r["momio"] >= CUOTA_MIN and r["entradas"] == 9)
        x = R.get((f, h, v)) if r["entradas"] == 9 else None
        r.update(carreras_local=x[0] if x else "", carreras_visita=x[1] if x else "", gano=int(x[0] - x[1] > -1.5) if x else ""); H.append(r)
    with open(HIST, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader(); w.writerows(H)
    C = [r for r in H if r["cuenta"]]; viva = marca([r for r in C if r["gano"] != ""])
    estado = "midiendo" if viva["n"] < N_AVISO else "va perdiendo" if viva["acierto"] < viva["equilibrio"] else "lista para decidir" if viva["n"] >= N_DECIDE else "va ganando"
    hoy = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M")
    D = {"generado_cdmx": hoy, "regla": "local de LMP +1.5 a 9 entradas pagando 1.75 o mas en la ultima foto de Pinnacle", "dinero": "no: solo seguimiento", "estado": estado,
         "en_vivo": viva, "historico": HISTORICO, "por_jugar": [r for r in C if r["gano"] == "" and "%sT%s" % (r["fecha"], r["hora"]) > hoy]}
    json.dump(D, open(S("salida", "local_mas15_lmp.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.ver:
        for r in H: print(r)
    print("Local +1.5 LMP (sin dinero): %s | %s" % (estado, viva))


if __name__ == "__main__":
    main()
