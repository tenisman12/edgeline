# -*- coding: utf-8 -*-
"""
utilidades/apertura_cierre_lmp.py - un renglon por juego de LMP: cuota de Pinnacle al abrir y al cerrar, y a que hora se supo la alineacion.
Junta salida/pinnacle_beisbol_*.csv (fotos sueltas desde el 12-nov-2026) y salida/lmp_lineas_*.csv (vigia cada 10 min desde el 28-dic-2026)
y escribe salida/lmp_apertura_cierre.csv. Momios americanos; p_local = probabilidad del local sin comision.
"apertura" es la primera foto guardada: `horas_antes_apertura` dice que tan temprano fue. Solo stdlib.

    python utilidades/apertura_cierre_lmp.py [--ver]
"""
import argparse, csv, datetime as dt, glob, os, re

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COLS = ["fecha_cdmx", "inicio_utc", "matchup_id", "local", "visita", "fotos", "horas_antes_apertura", "min_antes_cierre",
        "ml_local_ap", "ml_visita_ap", "p_local_ap", "ml_local_ci", "ml_visita_ci", "p_local_ci", "mov_p_local",
        "total_ap", "over_ap", "under_ap", "total_ci", "over_ci", "under_ci", "mov_total", "p_over_ap", "p_over_ci", "alineacion_local_utc", "alineacion_visita_utc"]
D = lambda s: dt.datetime.fromisoformat(s.replace("Z", ""))


def filas(patron):
    for f in sorted(glob.glob(os.path.join(BASE, "salida", patron))):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            yield from csv.DictReader(fh)


def p(a, b):
    i = lambda m: -m / (100 - m) if m < 0 else 100 / (100 + m)
    return round(i(a) / (i(a) + i(b)), 4)


def nombre(s):
    s = re.sub(r"^G\d\s+|\s*\(.*?\)", "", s.strip(), flags=re.I)      # doble cartelera: "G1 Venados de Mazatlan (7 innings)"
    return "".join(c for c in s.lower().replace("ñ", "n").replace("á", "a").replace("Á", "a") if c.isalpha())[:6]      # el apodo: Pinnacle escribe "Algodonerose Guasave"


def armar():
    G = {}
    for r in filas("pinnacle_beisbol_*.csv"):
        if r["liga"] == "lmp": G.setdefault(r["matchup_id"], []).append(r)
    for r in filas("lmp_lineas_*.csv"): G.setdefault(r["matchup_id"], []).append(r)
    A = {}
    for r in filas("lmp_alineaciones_*.csv"):
        if r["orden"] == "1" and r["version"] == "1" and r["previa"] == "1": A[(nombre(r["equipo"]), r["inicio_utc"][:13])] = r["visto_utc"]
    out = []
    for k, R in G.items():
        R.sort(key=lambda r: r["ts_utc"]); z = R[-1]; ini = D(z["inicio_utc"]); R = [r for r in R if D(r["ts_utc"]) <= ini]
        if not R: continue
        # estado de la linea foto a foto: el archivo del vigia solo trae cambios
        est, serie = {}, []
        for ts in sorted({r["ts_utc"] for r in R}):
            for r in R:
                if r["ts_utc"] == ts and r["mercado"] in ("moneyline", "total"): est[(r["mercado"], r["lado"])] = (r["linea"], float(r["momio"]))
            serie.append((ts, dict(est)))
        x = {"fecha_cdmx": (ini - dt.timedelta(hours=6)).date().isoformat(), "inicio_utc": z["inicio_utc"], "matchup_id": k, "local": z["local"], "visita": z["visita"],
             "fotos": len(serie), "horas_antes_apertura": round((ini - D(serie[0][0])).total_seconds() / 3600, 1), "min_antes_cierre": round((ini - D(serie[-1][0])).total_seconds() / 60)}
        for c, S in (("ap", serie), ("ci", serie[::-1])):
            m = next((e for _, e in S if ("moneyline", "home") in e and ("moneyline", "away") in e), None)
            if m:
                h, a = m[("moneyline", "home")][1], m[("moneyline", "away")][1]; x["ml_local_" + c], x["ml_visita_" + c], x["p_local_" + c] = int(h), int(a), p(h, a)
            m = next((e for _, e in S if ("total", "over") in e and ("total", "under") in e), None)
            if m:
                o, u = m[("total", "over")], m[("total", "under")]; x["total_" + c], x["over_" + c], x["under_" + c], x["p_over_" + c] = float(o[0]), int(o[1]), int(u[1]), p(o[1], u[1])
        if "p_local_ap" in x: x["mov_p_local"] = round(x["p_local_ci"] - x["p_local_ap"], 4)
        if "total_ap" in x: x["mov_total"] = x["total_ci"] - x["total_ap"]
        for l in ("local", "visita"): x["alineacion_%s_utc" % l] = A.get((nombre(x[l]), z["inicio_utc"][:13]), "")
        out.append(x)
    return sorted(out, key=lambda x: (x["inicio_utc"], x["local"]))


def main():
    a = argparse.ArgumentParser(); a.add_argument("--ver", action="store_true"); a = a.parse_args(); R = armar()
    with open(os.path.join(BASE, "salida", "lmp_apertura_cierre.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(R)
    print("lmp_apertura_cierre.csv: %d juegos" % len(R))
    if a.ver:
        for x in R[-12:]: print({c: x.get(c) for c in COLS if c not in ("matchup_id", "inicio_utc")})


if __name__ == "__main__":
    main()
