# -*- coding: utf-8 -*-
"""
utilidades/lmp_sistemas_sombra.py - 17-dic-2026 (Alejandro: "ármalo, pero necesito un sistema de toma de decisiones que jalen").

Registro en paralelo del ganador de LMP con tres sistemas, stake plano 1 u, para medirlos el resto de la temporada:
  vigente         lo que decide utilidades/decidir_v2.py (la regla oficial del repo; picks con unidades > 0).
  modelo_angulos  p = modelo + capa de angulos de LMP (sin Pinnacle: "perro" se define con la p del modelo);
                  apuesta el lado con EV >= 4 % a la cuota disponible. La cuota solo filtra.
  candidata       p = modelo solo; EV >= 4 %, cuota 1.80 a 2.50 y el modelo a no mas de 10 pp de Pinnacle (si hay Pinnacle).
                  Es la regla fija mas estable del walk-forward 2018-2026 (positiva en las 9 temporadas, n 435, ROI +12.3 %,
                  z 2.35), pero se eligio mirando toda la muestra: la seleccion walk-forward honesta dio ROI -0.7 % (n 296).
                  Por eso va en sombra.

Uso:
    python utilidades/lmp_sistemas_sombra.py            # registra / actualiza los juegos que no han empezado
    python utilidades/lmp_sistemas_sombra.py --calificar # califica con salida/historial_predicciones_calificado.csv
Escribe salida/historial_lmp_sistemas.csv y salida/lmp_sistemas_resumen.json. Solo stdlib. No cambia picks.
"""
import argparse, csv, datetime as dt, io, json, math, os, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "utilidades"))
SAL = os.path.join(REPO, "salida")
HIST = os.path.join(SAL, "historial_lmp_sistemas.csv")
RESUMEN = os.path.join(SAL, "lmp_sistemas_resumen.json")
CAMPOS = ["registrado", "actualizado", "fecha", "hora", "id", "home", "away", "sistema", "lado", "equipo", "p", "p_modelo",
          "p_pinnacle", "cuota_decimal", "fuente", "ev", "angulos", "resultado", "u"]
EV_MIN = 0.04
CANDIDATA = {"ev_min": 0.04, "cuota_min": 1.80, "cuota_max": 2.50, "brecha_max": 0.10}
SISTEMAS = ("vigente", "modelo_angulos", "candidata")


def _lg(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _sig(z):
    return 1.0 / (1.0 + math.exp(-z))


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _partidos():
    with io.open(os.path.join(SAL, "proximos.json"), encoding="utf-8") as fh:
        d = json.load(fh)
    L = d["partidos"] if isinstance(d, dict) and "partidos" in d else d
    return [r for r in L if r.get("liga") == "lmp"]


def _ganador(rec):
    """{lado: (p_modelo, p_pinnacle, decimal, fuente)} del mercado Ganador."""
    out = {}
    for k in rec.get("picks") or []:
        if str(k.get("mercado", "")).split()[:1] == ["Ganador"] and k.get("lado") in ("home", "away"):
            out[k["lado"]] = (_f(k.get("p_modelo")), _f(k.get("p_sharp")), _f(k.get("decimal")), k.get("fuente") or "")
    return out


def _angulos_modelo(rec, p_home):
    """delta logit a favor del local con la capa de angulos de LMP, definiendo 'perro' con la p del modelo."""
    try:
        from nucleo import capa_angulos as CA
        g = (CA._coef().get("grupos") or {}).get("lmp_ganador") or {}
        if not g.get("activo"):
            return 0.0, []
        fo = rec.get("forma") or {}
        x = CA.lmp_x(p_home, CA._racha_num((fo.get("home") or {}).get("racha")), CA._racha_num((fo.get("away") or {}).get("racha")))
        tot, act = 0.0, []
        for a, xi in zip(g.get("angulos") or [], x):
            if xi:
                tot += a["beta"] * xi
                act.append("%s %+.3f" % (a["codigo"], a["beta"] * xi))
        tope = CA._coef().get("tope_logit", CA.TOPE_LOGIT)
        return max(-tope, min(tope, tot)), act
    except Exception:
        return 0.0, []


def _mejor(lados, p_home, filtro):
    best = None
    for lado in ("home", "away"):
        pm, psh, dec, fuente = lados.get(lado, (None, None, None, ""))
        if not dec or dec <= 1:
            continue
        p = p_home if lado == "home" else 1 - p_home
        ev = p * dec - 1
        if not filtro(lado, p, psh, dec, ev):
            continue
        if best is None or ev > best["ev"]:
            best = {"lado": lado, "p": p, "p_pinnacle": psh, "decimal": dec, "fuente": fuente, "ev": ev}
    return best


def decisiones(rec):
    """{sistema: pick o None} para un partido."""
    lados = _ganador(rec)
    m = rec.get("modelo") or {}
    p_home = _f(m.get("p_home"))
    if p_home is None and "home" in lados:
        p_home = lados["home"][0]
    out = {s: None for s in SISTEMAS}
    if p_home is None or not lados:
        return out, p_home
    # vigente
    try:
        import decidir_v2 as V2
        g = V2.decidir_mercado(rec, "Ganador")
        if g and (g.get("unidades") or 0) > 0 and g.get("decimal"):
            out["vigente"] = {"lado": g["lado"], "p": g["p_final"], "p_pinnacle": g.get("p_sharp"), "decimal": g["decimal"],
                              "fuente": g.get("fuente") or "", "ev": g["ev"], "angulos": ""}
    except Exception as e:
        print("  vigente: %s" % e)
    # modelo + angulos
    d, act = _angulos_modelo(rec, p_home)
    pa = _sig(_lg(p_home) + d)
    b = _mejor(lados, pa, lambda lado, p, psh, dec, ev: ev >= EV_MIN)
    if b:
        b["angulos"] = "; ".join(act)
        out["modelo_angulos"] = b
    # candidata
    C = CANDIDATA
    b = _mejor(lados, p_home, lambda lado, p, psh, dec, ev: ev >= C["ev_min"] and C["cuota_min"] <= dec <= C["cuota_max"]
               and (psh is None or p - psh <= C["brecha_max"]))
    if b:
        b["angulos"] = ""
        out["candidata"] = b
    return out, p_home


def _leer():
    if not os.path.exists(HIST):
        return []
    with io.open(HIST, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _escribir(filas):
    with io.open(HIST, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS)
        w.writeheader()
        for r in filas:
            w.writerow({k: r.get(k, "") for k in CAMPOS})


def registrar():
    ahora = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    filas = _leer()
    idx = {(r["id"], r["sistema"]): i for i, r in enumerate(filas)}
    n = 0
    for rec in _partidos():
        if str(rec.get("estado") or "") not in ("Scheduled", "Pre-Game", "Warmup", ""):
            continue                      # ya empezo: lo registrado queda congelado
        dec, p_home = decisiones(rec)
        for s, b in dec.items():
            k = (str(rec["id"]), s)
            if b is None:
                if k in idx and not filas[idx[k]].get("resultado"):
                    filas[idx[k]]["_borrar"] = True     # el pick desaparecio antes del juego
                continue
            lado = b["lado"]
            fila = {"registrado": filas[idx[k]]["registrado"] if k in idx else ahora, "actualizado": ahora,
                    "fecha": rec.get("fecha"), "hora": rec.get("hora"), "id": rec["id"],
                    "home": rec["home"]["nombre"], "away": rec["away"]["nombre"], "sistema": s, "lado": lado,
                    "equipo": rec[lado]["nombre"], "p": round(b["p"], 4),
                    "p_modelo": round(p_home if lado == "home" else 1 - p_home, 4),
                    "p_pinnacle": "" if b.get("p_pinnacle") is None else round(b["p_pinnacle"], 4),
                    "cuota_decimal": round(b["decimal"], 3), "fuente": b.get("fuente", ""), "ev": round(b["ev"], 4),
                    "angulos": b.get("angulos", ""), "resultado": "", "u": ""}
            if k in idx:
                filas[idx[k]] = fila
            else:
                idx[k] = len(filas); filas.append(fila)
            n += 1
    filas = [r for r in filas if not r.get("_borrar")]
    _escribir(filas)
    print("LMP sistemas en sombra: %d picks registrados o actualizados -> %s" % (n, HIST))


def calificar():
    real = {}
    with io.open(os.path.join(SAL, "historial_predicciones_calificado.csv"), encoding="utf-8-sig", newline="") as fh:
        for x in csv.DictReader(fh):
            if x.get("liga") == "lmp" and x.get("mercado") == "Ganador" and x.get("estado") in ("calificado", "anulado"):
                real[str(x["id"])] = "anulado" if x["estado"] == "anulado" else x.get("real")
    filas = _leer()
    for r in filas:
        if r.get("resultado"):
            continue
        y = real.get(str(r["id"]))
        if y in ("home", "away"):
            gano = (y == r["lado"])
            r["resultado"] = "gano" if gano else "perdio"
            r["u"] = round(float(r["cuota_decimal"]) - 1, 3) if gano else -1.0
        elif y == "anulado":
            r["resultado"] = "anulado"; r["u"] = 0.0
    _escribir(filas)
    res = {"generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "stake": "1 u plano", "sistemas": {}}
    for s in SISTEMAS:
        v = [r for r in filas if r["sistema"] == s and r.get("resultado") in ("gano", "perdio")]
        u = [float(r["u"]) for r in v]
        n = len(u)
        res["sistemas"][s] = {"n": n, "ganadas": sum(1 for r in v if r["resultado"] == "gano"),
                              "unidades": round(sum(u), 2), "roi_pct": round(100 * sum(u) / n, 1) if n else None,
                              "cuota_media": round(sum(float(r["cuota_decimal"]) for r in v) / n, 2) if n else None,
                              "pendientes": sum(1 for r in filas if r["sistema"] == s and not r.get("resultado"))}
    with io.open(RESUMEN, "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    for s, d in res["sistemas"].items():
        print("  %-15s n %3d  ganadas %3d  u %+7.2f  ROI %s" % (s, d["n"], d["ganadas"], d["unidades"],
                                                               "-" if d["roi_pct"] is None else "%+.1f %%" % d["roi_pct"]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--calificar", action="store_true")
    a = ap.parse_args()
    calificar() if a.calificar else registrar()
