"""Corre los modelos de LMP en sombra (nucleo/lmp_sombra.py) para una fecha con los momios guardados en
semillas/lmp_cuotas_2026.csv (Novibet primero; Pinnacle como referencia) y escribe salida/lmp_sombra.json y
salida/historial_lmp_sombra.csv. No cambia la lista oficial.

    python utilidades/lmp_sombra.py --fecha 2026-12-01 [--abridores "Venados de Mazatlan=José Urquidy;..."]
"""
import argparse, csv, datetime as dt, io, json, os, sys
AQUI = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(AQUI); sys.path.insert(0, REPO)
from nucleo import lmp_sombra as LS, abridor_asof as AB  # noqa: E402

SEM = os.path.join(REPO, "semillas", "lmp_cuotas_2026.csv")
HIST = os.path.join(REPO, "salida", "historial_lmp_sombra.csv")


def dec(m):
    m = float(m); return 1 + m / 100 if m > 0 else 1 + 100 / -m


def momios(fecha):
    """ultimo momio por (juego, mercado, lado, linea, casa)."""
    out = {}
    for r in csv.DictReader(io.open(SEM, encoding="utf-8-sig")):
        if r["fecha_cdmx"] != fecha or not r["momio"]:
            continue
        k = (r["local"], r["visita"], r["mercado_tipo"], r["lado"], r["linea"], r["casa"] or r["fuente"])
        if k not in out or (r["captura"] or "") >= (out[k]["captura"] or ""):
            out[k] = r
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--fecha", default=dt.date.today().isoformat())
    ap.add_argument("--abridores", default=""); ap.add_argument("--casa", default="Novibet")
    a = ap.parse_args()
    ab = dict(x.split("=", 1) for x in a.abridores.split(";") if "=" in x)
    M = momios(a.fecha)
    juegos = sorted({(k[0], k[1]) for k in M})
    if not juegos:
        print("sin momios de LMP para %s en %s" % (a.fecha, SEM)); return
    L = LS.Liga("LMP"); A = AB.Abridores("LMP")
    temp = int(a.fecha[:4]) if int(a.fecha[5:7]) >= 7 else int(a.fecha[:4]) - 1
    salida = []
    for loc, vis in juegos:
        g = lambda tipo, lado, linea="", casa=a.casa: M.get((loc, vis, tipo, lado, linea, casa))
        sh = A.actual(ab[loc], temp, loc) if loc in ab else None
        sa = A.actual(ab[vis], temp, vis) if vis in ab else None
        xt, serie = L.proximo(loc, vis, a.fecha, temp)
        x = L.H.rasgos_proximo(loc, vis, a.fecha)
        rec = dict(fecha=a.fecha, local=loc, visita=vis, serie=serie, abridores=[(sh or {}).get("sp"), (sa or {}).get("sp")], apuestas=[])
        ml, mv = g("ML", loc), g("ML", vis)
        if ml and mv:
            cl, cv = dec(ml["momio"]), dec(mv["momio"]); pm = (1 / cl) / (1 / cl + 1 / cv)
            p = LS.p_ganador(x, pm, sh, sa, serie)
            if p is not None:
                rec["ganador"] = dict(p_mercado=round(pm, 4), p=round(p, 4))
                rec["apuestas"] += [dict(mercado="Ganador", lado=loc, cuota=round(cl, 3), p=round(p, 4), ev=round(p * cl - 1, 4)),
                                    dict(mercado="Ganador", lado=vis, cuota=round(cv, 3), p=round(1 - p, 4), ev=round((1 - p) * cv - 1, 4))]
        pred = LS.total_esperado(xt, sh, sa); rec["total_esperado"] = None if pred is None else round(pred, 2)
        lineas = {k[4] for k in M if k[0] == loc and k[1] == vis and k[2] == "Total" and k[5] == a.casa}
        for lin in sorted(lineas):
            o, u = g("Total", "O", lin), g("Total", "U", lin)
            if not (o and u) or pred is None:
                continue
            co, cu = dec(o["momio"]), dec(u["momio"]); po = (1 / co) / (1 / co + 1 / cu)
            p = LS.p_over(pred, float(lin), po)
            rec["apuestas"] += [dict(mercado="Total %s" % lin, lado="over", cuota=round(co, 3), p=round(p, 4), ev=round(p * co - 1, 4), p_mercado=round(po, 4)),
                                dict(mercado="Total %s" % lin, lado="under", cuota=round(cu, 3), p=round(1 - p, 4), ev=round((1 - p) * cu - 1, 4), p_mercado=round(1 - po, 4))]
        salida.append(rec)
        for b in rec["apuestas"]:
            print("%-24s %-14s %-24s cuota %.2f p %.3f EV %+5.1f%%" % (loc[:24], b["mercado"], b["lado"][:24], b["cuota"], b["p"], 100 * b["ev"]))
        print("   total esperado %s | serie %s | abridores %s" % (rec["total_esperado"], serie, rec["abridores"]))
    json.dump(dict(generado=dt.datetime.utcnow().isoformat() + "Z", fecha=a.fecha, juegos=salida),
              io.open(os.path.join(REPO, "salida", "lmp_sombra.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    nuevo = not os.path.exists(HIST)
    with io.open(HIST, "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        if nuevo:
            w.writerow(["registrado", "fecha", "local", "visita", "mercado", "lado", "cuota", "p", "ev"])
        for r in salida:
            for b in r["apuestas"]:
                w.writerow([dt.datetime.utcnow().isoformat(timespec="seconds") + "Z", r["fecha"], r["local"], r["visita"], b["mercado"], b["lado"], b["cuota"], b["p"], b["ev"]])


if __name__ == "__main__":
    main()
