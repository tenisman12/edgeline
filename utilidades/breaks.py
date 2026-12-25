# -*- coding: utf-8 -*-
"""
utilidades/breaks.py - mercado de BREAKS totales en tenis: del modelo a la decision, con la linea de la casa.

Que hace:
  1. Lista los partidos de tenis proximos (salida/proximos.json) con los breaks esperados del modelo, el ajuste por
     sesgo medido de su circuito (ATP y WTA por separado) y la desviacion tipica del error, para que sepas que linea seria "justa" antes de abrir la casa.
  2. Recibe la linea y cuotas de la casa (The Odds API no trae breaks, asi que se capturan a mano), calcula la
     probabilidad de Over/Under con la distribucion del modelo (nucleo/breaks_tenis.py; si el partido no la trae, una
     Poisson de media = modelo ajustado), el EV de cada lado y decide:
        pick solo si |modelo_ajustado - linea| >= UMBRAL (1.0 break), EV > 0 y cuota >= 1.70; siempre 1 unidad.
     Registra la linea en salida/historial_breaks.csv aunque no haya pick (asi se mide tambien la linea de la casa).
  3. calificar_picks.py califica ese archivo contra los breaks reales (bp enfrentados - bp salvados, de tenis.csv):
     acierto, unidades, ROI, y si el modelo le gana a la linea (MAE modelo vs MAE linea).

El sesgo se recalcula solo del historial calificado de cada circuito (Breaks, n >= 30); si no hay, usa 0.3.
Hasta el 24-dic-2026 usaba una normal con una sola desviacion para ATP y WTA: inflaba el Over en la linea central
(los breaks son conteos con cola a la derecha) y daba el mismo margen a los dos circuitos.

Uso (en C:\\Edgeline_repo; salida/ se toma del repo, datos/ de EDGELINE_BASE):
    python utilidades\\breaks.py                                   partidos de hoy y manana con breaks del modelo
    python utilidades\\breaks.py --dias 1                          solo hoy
    python utilidades\\breaks.py linea Swiatek 6.5 -115 +105       linea 6.5, over -115, under +105 (americano o decimal)
    python utilidades\\breaks.py linea Swiatek 6.5 1.87 1.95
    python utilidades\\breaks.py linea 184337 6.5 1.87 1.95        tambien por id del partido
  El nombre puede ser apellido de cualquiera de los dos jugadores; si hay mas de un partido que coincide, lo dice.
"""
import os, sys, csv, json, math, argparse, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nucleo import breaks_tenis as BT, io

UMBRAL = 1.0          # breaks de diferencia minima entre modelo ajustado y linea
CUOTA_MIN = 1.70
UNIDADES = 1.0
SESGO_DEF = 0.3
COLS = ["registrado", "liga", "id", "fecha", "home", "away", "torneo", "breaks_modelo", "sesgo", "sd", "breaks_ajustado",
        "linea", "cuota_over", "cuota_under", "p_over", "p_under", "ev_over", "ev_under", "pick", "cuota", "unidades", "motivo"]
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _salida(nombre):
    """salida/ vive en el repo (rama main); si EDGELINE_BASE apunta a la carpeta de datos (C:\\Edgeline), usa la del repo."""
    r = os.path.join(REPO, "salida", nombre)
    return r if os.path.exists(os.path.join(REPO, "salida", "proximos.json")) else io.ruta("salida", nombre)


RUTA = _salida("historial_breaks.csv")


def _dec(x):
    """cuota americana o decimal -> decimal."""
    s = str(x).strip().replace(",", ".")
    v = float(s)
    if s.startswith(("+", "-")) or abs(v) >= 100:
        return round(1 + 100.0 / v, 4) if v > 0 else round(1 + 100.0 / abs(v), 4)
    return v


def calibracion():
    """{circuito: (sesgo = real - modelo, sd del error, n)} del historial calificado de Breaks, ATP y WTA por separado.
    Con n < 30 el sesgo es el default; sd es solo informativa (None si n < 2)."""
    err = {"atp": [], "wta": []}
    ruta = _salida("historial_predicciones_calificado.csv")
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if (r.get("mercado") or "").split()[:1] == ["Breaks"] and r.get("estado") == "calificado":
                    try:
                        err.setdefault(r["liga"], []).append(float(r["real"]) - float(r["valor_modelo"]))
                    except (TypeError, ValueError):
                        pass
    out = {}
    for liga, e in err.items():
        n = len(e); m = sum(e) / n if n else 0.0
        sd = round(math.sqrt(sum((x - m) ** 2 for x in e) / (n - 1)), 3) if n > 1 else None
        out[liga] = (round(m, 3) if n >= 30 else -SESGO_DEF, sd, n)
    return out


def probabilidades(ajustado, linea, dist=None):
    """p_over, p_under, p_push y desviacion tipica con la distribucion del modelo o, si no hay, Poisson(ajustado)."""
    pmf = dist or BT.conteo(ajustado, 1.0)
    m = BT.media(pmf)
    return BT.p_linea(pmf, linea) + (math.sqrt(sum((k - m) ** 2 * p for k, p in enumerate(pmf))),)


def partidos(dias=2):
    ruta = _salida("proximos.json")
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8") as f:
        d = json.load(f)
    hoy = dt.date.today()
    fechas = {(hoy + dt.timedelta(days=i)).isoformat() for i in range(dias)}
    out = []
    for p in d.get("partidos", []):
        if p.get("tipo") != "tenis" or not p.get("modelo") or p.get("fecha") not in fechas:
            continue
        b = None; ajustado = False
        for nom, v in p["modelo"].get("extra") or []:
            if nom == "Breaks esperados" and isinstance(v, (int, float)):
                b = float(v)
            if nom == "Ajuste breaks":
                ajustado = True             # la plataforma ya corrigio el sesgo (validacion por circuito y formato)
        if b is None:
            continue
        out.append({"liga": p["liga"], "id": str(p["id"]), "fecha": p["fecha"], "hora": p.get("hora", ""), "torneo": p.get("torneo", ""),
                    "home": p["home"]["nombre"], "away": p["away"]["nombre"], "breaks": b, "ajustado": ajustado,
                    "dist": (p["modelo"].get("breaks") or {}).get("dist"),
                    "games": p["modelo"].get("total"), "nota": p["modelo"].get("nota", "")})
    return sorted(out, key=lambda x: (x["fecha"], x["hora"]))


def buscar(ps, clave):
    k = io.norm(clave)
    ex = [p for p in ps if p["id"] == clave]
    if ex:
        return ex
    return [p for p in ps if k in io.norm(p["home"]) or k in io.norm(p["away"])]


def decidir(p, linea, c_over, c_under, sesgo):
    if p.get("ajustado"):
        sesgo = 0.0                         # no se corrige dos veces
    aj = p["breaks"] + sesgo
    po, pu, push, sd = probabilidades(aj, linea, p.get("dist"))
    sd = round(sd, 3)
    ev_o, ev_u = po * c_over + push - 1, pu * c_under + push - 1      # en linea entera el push devuelve la apuesta
    dif = aj - linea
    pick, cuota, motivo = "", "", ""
    if abs(dif) < UMBRAL:
        motivo = "diferencia %.2f < %.1f break: ruido" % (dif, UMBRAL)
    elif dif > 0:
        if c_over < CUOTA_MIN: motivo = "over: cuota %.2f < %.2f" % (c_over, CUOTA_MIN)
        elif ev_o <= 0: motivo = "over: EV %.1f%% <= 0" % (100 * ev_o)
        else: pick, cuota, motivo = "over", c_over, "modelo %.1f vs linea %g, EV %+.1f%%" % (aj, linea, 100 * ev_o)
    else:
        if c_under < CUOTA_MIN: motivo = "under: cuota %.2f < %.2f" % (c_under, CUOTA_MIN)
        elif ev_u <= 0: motivo = "under: EV %.1f%% <= 0" % (100 * ev_u)
        else: pick, cuota, motivo = "under", c_under, "modelo %.1f vs linea %g, EV %+.1f%%" % (aj, linea, 100 * ev_u)
    return {"registrado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "liga": p["liga"], "id": p["id"],
            "fecha": p["fecha"], "home": p["home"], "away": p["away"], "torneo": p["torneo"], "breaks_modelo": round(p["breaks"], 2),
            "sesgo": sesgo, "sd": sd, "breaks_ajustado": round(aj, 2), "linea": linea, "cuota_over": c_over, "cuota_under": c_under,
            "p_over": round(po, 4), "p_under": round(pu, 4), "ev_over": round(ev_o, 4), "ev_under": round(ev_u, 4),
            "pick": pick, "cuota": cuota, "unidades": UNIDADES if pick else 0, "motivo": motivo}


def registrar(fila):
    existe = os.path.exists(RUTA)
    filas = []
    if existe:
        with open(RUTA, encoding="utf-8-sig", newline="") as f:
            filas = [r for r in csv.DictReader(f) if not (r["liga"] == fila["liga"] and r["id"] == fila["id"])]
    filas.append(fila)
    os.makedirs(os.path.dirname(RUTA), exist_ok=True)
    with open(RUTA, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(filas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("accion", nargs="?", default="ver", choices=["ver", "linea"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--dias", type=int, default=2)
    a = ap.parse_args()
    cal = calibracion()
    ps = partidos(a.dias)
    for liga, (sesgo, sd, n) in sorted(cal.items()):
        print("Calibracion %s: sesgo %+.2f breaks (real - modelo), sd del error %s, n=%d%s" % (
            liga.upper(), sesgo, "%.2f" % sd if sd is not None else "-", n, "" if n >= 30 else " (sesgo por default)"))
    if a.accion == "ver":
        if not ps:
            print("Sin partidos de tenis con modelo en salida/proximos.json para %d dia(s)." % a.dias); return
        print("%-5s %-7s %-6s %-30s %-30s %6s %6s  %s" % ("liga", "id", "hora", "jugador 1", "jugador 2", "model", "ajust", "torneo"))
        for p in ps:
            print("%-5s %-7s %-6s %-30s %-30s %6.1f %6.1f  %s" % (p["liga"], p["id"], p["hora"], p["home"][:30], p["away"][:30],
                                                                 p["breaks"], p["breaks"] + (0.0 if p.get("ajustado") else cal[p["liga"]][0]), p["torneo"]))
        print("\nLinea justa ~ 'ajust'. Pick solo si la casa esta a >= %.1f break de distancia y cuota >= %.2f." % (UMBRAL, CUOTA_MIN))
        print("Cargar linea: python utilidades\\breaks.py linea <apellido|id> <linea> <cuota over> <cuota under>")
        return
    if len(a.args) != 4:
        print("Uso: breaks.py linea <apellido|id> <linea> <cuota over> <cuota under>"); return 1
    clave, linea, co, cu = a.args
    linea = float(linea.replace(",", ".")); co, cu = _dec(co), _dec(cu)
    m = buscar(ps, clave)
    if not m:
        print("No encontre un partido de tenis proximo con '%s' (mira la lista con: breaks.py)" % clave); return 1
    if len(m) > 1:
        print("Mas de un partido coincide; usa el id:")
        for p in m: print("  %s  %s vs %s  (%s %s)" % (p["id"], p["home"], p["away"], p["fecha"], p["hora"]))
        return 1
    p = m[0]
    fila = decidir(p, linea, co, cu, cal[p["liga"]][0])
    registrar(fila)
    print("%s vs %s  (%s, %s %s)" % (p["home"], p["away"], p["torneo"], p["fecha"], p["hora"]))
    print("  modelo %.1f breaks (%.1f games) -> ajustado %.1f;  linea %g  over %.2f / under %.2f" % (p["breaks"], p["games"] or 0, fila["breaks_ajustado"], linea, co, cu))
    print("  p_over %.1f%%  p_under %.1f%%   EV over %+.1f%%  EV under %+.1f%%" % (100 * fila["p_over"], 100 * fila["p_under"], 100 * fila["ev_over"], 100 * fila["ev_under"]))
    if fila["pick"]:
        print("  PICK: %s %g @ %.2f, %.0f unidad  (%s)" % (fila["pick"].upper(), linea, fila["cuota"], fila["unidades"], fila["motivo"]))
    else:
        print("  SIN PICK: %s" % fila["motivo"])
    print("  Registrado en salida/historial_breaks.csv (se califica solo con calificar_picks.py / Actions).")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
