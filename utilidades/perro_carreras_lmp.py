# -*- coding: utf-8 -*-
"""
utilidades/perro_carreras_lmp.py - SEGUIMIENTO SIN DINERO: perro de LMP con +1.5 (30-dic-2026, Alejandro eligio "Seguirlos sin dinero").

Dos angulos (trabajo/minar/2026-12-30_angulos_beisbol.md), 2014 a 29-dic-2026, empates con la linea fuera:
  cero_dos    el perro va 0-2 en la serie y es el juego 3                243 de 359 (67.7 %), ROI +14.9 %
  local_9     el local es perro y el total es de 9 o mas                 176 de 257 (68.5 %), ROI +18.6 %
  cualquiera  uno de los dos                                             405 de 595 (68.1 %), ROI +16.5 %
Se definieron viendo temporadas pasadas, por eso se miden en vivo. No es pick: no entra a la lectura ni cambia ninguna probabilidad.

Perro = el de menor probabilidad en el ganador de Pinnacle. Cada juego usa la ULTIMA foto antes del inicio (pinnacle_beisbol_<ano>.csv y
lmp_lineas_<ano>.csv). Cuentan los juegos a 9 entradas, con cualquier momio; aparte se da el grupo de 1.80 o mas. Playoffs = enero y febrero.
Salidas: salida/historial_perro_carreras_lmp.csv y salida/perro_carreras_lmp.json. Con 100 juegos se le lleva a Alejandro.

    python utilidades/perro_carreras_lmp.py [--ver] [--datos datos]
Necesita lo mismo que local_mas15_lmp.py (numpy, pandas, scipy, numba).
"""
import argparse, collections, csv, datetime as dt, glob, json, os, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from utilidades import local_mas15_lmp as L, minar_bayes_lmp as M

S, N_AVISO, N_DECIDE, CUOTA, TOTAL, INICIO = L.S, 30, 100, 1.80, 9.0, "2026-12-30"
COLS = ["fecha", "hora", "local", "visita", "foto_utc", "horas_antes", "perro", "linea", "momio", "p_casa", "total", "entradas", "serie_perro",
        "serie_rival", "cero_dos", "local_9", "playoffs", "carreras_local", "carreras_visita", "gano"]
HISTORICO = {"cero_dos": {"n": 359, "ganados": 243, "roi": 0.149}, "local_9": {"n": 257, "ganados": 176, "roi": 0.186},
             "cualquiera": {"n": 595, "ganados": 405, "roi": 0.165}, "cualquiera_180": {"n": 171, "ganados": 112, "roi": 0.241}}


def ap(x):
    return M.ap(str(x).replace("Algodonerose", "Algodoneros de"))      # asi lo escribe Pinnacle


def fotos():
    """{(fecha CDMX, local, visita): ultima foto antes del inicio} con perro, su linea y momio, y el total."""
    G = collections.defaultdict(list)
    for f in sorted(glob.glob(S("salida", "pinnacle_beisbol_*.csv")) + glob.glob(S("salida", "lmp_lineas_*.csv"))):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("liga", "lmp") == "lmp" and r["ts_utc"] < r["inicio_utc"] and r["momio"]:
                    ini = L._t(r["inicio_utc"]) - dt.timedelta(hours=6)
                    G[(ini.date().isoformat(), ap(r["local"]), ap(r["visita"]))].append(r)
    out = {}
    for k, v in G.items():
        if any("7 inn" in (r["local"] + r["visita"]).lower() for r in v):
            continue                                                    # doble cartelera: a 7 entradas no cuenta
        def ultima(mercado):
            x = [r for r in v if r["mercado"] == mercado]; ts = max((r["ts_utc"] for r in x), default="")
            return [r for r in x if r["ts_utc"] == ts]
        q = {r["lado"]: 1 / L._dec(float(r["momio"])) for r in ultima("moneyline")}
        if len(q) != 2 or q["home"] == q["away"]:
            continue
        lado = min(q, key=q.get); otro = "away" if lado == "home" else "home"; C = []
        sp = {(r["lado"], float(r["linea"])): (L._dec(float(r["momio"])), r) for r in ultima("spread")}
        for (l, ln), (m, r) in sp.items():
            if l == lado and ln >= 1 and (otro, -ln) in sp:
                p = (1 / m) / (1 / m + 1 / sp[(otro, -ln)][0]); C.append((abs(p - .5), ln, m, p, r))
        if not C:
            continue
        _, ln, m, p, r = min(C, key=lambda c: c[0]); tot = sorted(float(x["linea"]) for x in ultima("total"))
        out[k] = dict(fecha=k[0], hora=(L._t(r["inicio_utc"]) - dt.timedelta(hours=6)).strftime("%H:%M"), local=r["local"], visita=r["visita"],
                      foto_utc=r["ts_utc"], horas_antes=round((L._t(r["inicio_utc"]) - L._t(r["ts_utc"])).total_seconds() / 3600, 1),
                      perro="local" if lado == "home" else "visita", linea=ln, momio=round(m, 3), p_casa=round(p, 4), total=tot[len(tot) // 2] if tot else "")
    return out


def serie(J, f, h, v):
    """(ganados del local, ganados de la visita) en los juegos de esta serie antes del dia f. J = {frozenset(equipos): [(fecha, local, ganador)]}.
    La serie corta con mas de 2 dias sin jugar o con cambio de sede (la reposicion con local cambiado va en dia de doble cartelera)."""
    W = collections.Counter(); tope = dt.date.fromisoformat(f)
    previos = [x for x in J.get(frozenset((h, v)), []) if x[0] < f]; por_dia = collections.Counter(x[0] for x in previos)
    for d, sede, gana in sorted(previos, reverse=True):
        dia = dt.date.fromisoformat(d)
        if (tope - dia).days > 2 or (sede != h and por_dia[d] < 2):
            break
        if sede != h:                                   # reposicion con local cambiado, el mismo dia: es de otra serie
            continue
        W[gana] += 1; tope = dia
    return W[h], W[v]


def main():
    a = argparse.ArgumentParser(); a.add_argument("--ver", action="store_true"); a.add_argument("--datos", default=""); a = a.parse_args()
    datos = a.datos or next((d for d in (S("datos"), S("trabajo", "datos", "datos")) if os.path.exists(os.path.join(d, "beisbol.csv"))), S("datos"))
    R, siete = L.resultados(datos); J = collections.defaultdict(list); H = []
    g, _ = M.cargar(datos)
    for f, h, v, x, y in zip(g.fecha, g.h, g.a, g.rh, g.ra):
        J[frozenset((h, v))].append((str(f.date()), h, h if x > y else v))
    for (f, h, v), r in sorted(fotos().items(), key=lambda t: (t[1]["fecha"], t[1]["hora"])):
        r["entradas"] = 7 if (f, frozenset((h, v))) in siete else 9
        gl, gv = serie(J, f, h, v); casa = r["perro"] == "local"
        r["serie_perro"], r["serie_rival"] = (gl, gv) if casa else (gv, gl)
        r["cero_dos"] = int((r["serie_perro"], r["serie_rival"]) == (0, 2) and r["entradas"] == 9)
        r["local_9"] = int(casa and r["total"] != "" and r["total"] >= TOTAL and r["entradas"] == 9); r["playoffs"] = int(f[5:7] in ("01", "02"))
        x = R.get((f, h, v)) if r["entradas"] == 9 else None; dif = None if x is None else (x[0] - x[1]) * (1 if casa else -1) + r["linea"]
        r.update(carreras_local=x[0] if x else "", carreras_visita=x[1] if x else "", gano="" if dif is None else "empate" if dif == 0 else int(dif > 0))
        H.append(r)
    with open(S("salida", "historial_perro_carreras_lmp.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader(); w.writerows(H)
    C = [r for r in H if r["cero_dos"] or r["local_9"]]; F = [r for r in C if r["gano"] in (0, 1)]
    m = {"cualquiera": L.marca(F), "cero_dos": L.marca([r for r in F if r["cero_dos"]]), "local_9": L.marca([r for r in F if r["local_9"]]),
         "cualquiera_180": L.marca([r for r in F if r["momio"] >= CUOTA]), "playoffs": L.marca([r for r in F if r["playoffs"]]),
         "desde_30_dic_2026": L.marca([r for r in F if r["fecha"] >= INICIO])}
    t = m["cualquiera"]
    estado = "midiendo" if t["n"] < N_AVISO else "va perdiendo" if t["acierto"] < t["equilibrio"] else "lista para decidir" if t["n"] >= N_DECIDE else "va ganando"
    hoy = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M")
    D = {"generado_cdmx": hoy, "regla": "perro de LMP con carreras a 9 entradas: va 0-2 en la serie, o es local con total de 9 o mas (ultima foto de Pinnacle)",
         "dinero": "no: solo seguimiento", "estado": estado, "en_vivo": m, "historico": HISTORICO,
         "por_jugar": [r for r in C if r["gano"] == "" and "%sT%s" % (r["fecha"], r["hora"]) > hoy]}
    json.dump(D, open(S("salida", "perro_carreras_lmp.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.ver:
        for r in C: print({k: r[k] for k in COLS if k not in ("foto_utc", "hora")})
    print("Perro con carreras LMP (sin dinero): %s | %s" % (estado, m))


if __name__ == "__main__":
    main()
