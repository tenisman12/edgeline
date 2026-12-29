# -*- coding: utf-8 -*-
"""
utilidades/diagnostico_lectura.py - DIAGNOSTICO DE CADA CORRIDA, ANTES de escribir la lectura (28-dic-2026, Alejandro: "en cada corrida se
tiene que hacer un diagnostico del modelo para que no me de cosas erradas en el dia").

revision.py corre al final, con todo ya publicado: avisa, pero no detiene un pick malo. Este corre antes de lectura_unica.py y le dice, por
liga y por partido, que no se puede creer todavia:
  modelo : falta el ultimo resultado de un equipo, faltan juegos de su temporada, nombre mal casado, datos de la liga atrasados,
           probabilidad fuera de rango, mercado que en vivo promete 10 pp mas de lo que acierta. Frena solo los picks cuya probabilidad
           sale del modelo; si sale de la linea de la casa se avisa y el pick sigue.
  cuota  : momios que no cuadran entre si o que son de otro juego. Frena todo pick con ese momio.
  total  : doble cartelera de beisbol (puede ir a 7 entradas y el total esta a 9). Frena el pick de total.
No cambia probabilidades ni elige picks. Un pick frenado se ve igual, marcado EN REVISION, no se fija ni entra a los mejores del dia, y se
libera solo en la corrida en que el dato llega.

    python utilidades/diagnostico_lectura.py        escribe salida/diagnostico_lectura.json y salida/lectura/diagnostico.md
Solo stdlib.
"""
import contextlib, csv, datetime as dt, io, json, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nucleo import mercado
from utilidades import revision as RV

SALIDA = os.path.join(RV.BASE, "salida")
BEISBOL = {"mlb", "npb", "kbo", "lmp", "lvbp", "lidom", "abl"}
DIAS_RESULTADO = 10          # cuanto hacia atras se busca un resultado que falte
VIGENCIA_H = 3               # la lectura solo usa un diagnostico de esta misma corrida
VENTANA_VIVO = 30            # dias del acierto reciente por liga
# archivo que alimenta un modelo -> liga, columna de fecha, y dias de atraso tolerados contra el ultimo juego de esa liga
INSUMOS = [("nhl", ("equipos", "nhl_xg_partidos.csv"), "game_date", 4, "goles esperados por partido"),
           ("nfl", ("mercado", "nfl_lineas.csv"), "game_date", 6, "lineas y quarterback")]


def _csv(ruta):
    if not os.path.exists(ruta):
        return
    with io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            yield r


def _historial():
    return list(_csv(os.path.join(SALIDA, "historial_predicciones_calificado.csv")))


def resultados_faltantes(hist, ahora):
    """{(liga, equipo): 'vie 26 contra X'} cuando el ULTIMO juego ya jugado de un equipo no tiene marcador. Si despues ya hay otro juego suyo
    con marcador, el que falta es un pospuesto o una suspension: lo reporta revision.py y no frena nada."""
    hasta = (ahora.date() - dt.timedelta(days=1 if ahora.hour >= 4 else 2)).isoformat()
    desde = (ahora.date() - dt.timedelta(days=DIAS_RESULTADO)).isoformat()
    ult, falta = {}, {}
    for r in hist:
        f = r.get("fecha") or ""
        if not desde <= f <= ahora.date().isoformat():
            continue
        for a, b in (("home", "away"), ("away", "home")):
            k = (r["liga"], r.get(a))
            if r.get("estado") == "calificado":
                ult[k] = max(ult.get(k, ""), f)
            elif r.get("estado") in ("pendiente", "sin_resultado") and f <= hasta:
                falta[k] = max(falta.get(k, ("", "")), (f, r.get(b)))
    return {k: v for k, v in falta.items() if v[0] > ult.get(k, "")}


def _ultimo_juego():
    """liga -> fecha del ultimo juego con datos (la calcula revision.revisar_datos)."""
    return {lg: v.get("ultimo") or "" for lg, v in RV.ACTUAL.items()}


def insumos_viejos(ultimo):
    out = {}
    for lg, ruta, col, tope, que in INSUMOS:
        u = max((r.get(col) or "" for r in _csv(os.path.join(RV.BASE, "datos", *ruta))
                 if "home_score" not in r or r["home_score"] not in ("", None)), default="")[:10]
        if ultimo.get(lg) and (not u or (dt.date.fromisoformat(ultimo[lg]) - dt.date.fromisoformat(u)).days > tope):
            out[lg] = "%s hasta el %s y los resultados van al %s" % (que, u or "(sin archivo)", ultimo[lg])
    return out


def cuota_rara(rec):
    """Motivo por el que los momios de la ficha no pueden ser de este partido, o None."""
    c = rec.get("cuotas") or {}
    try:
        imp = lambda x: 1.0 / mercado.american_a_decimal(float(x))
        for a, b, que in (("ml_home", "ml_away", "ganador"), ("over_odds", "under_odds", "total"), ("spread_home_odds", "spread_away_odds", "handicap")):
            if c.get(a) and c.get(b):
                s = imp(c[a]) + imp(c[b]) + (imp(c["ml_draw"]) if que == "ganador" and c.get("ml_draw") else 0)
                if rec.get("deporte") == "futbol" and que == "ganador" and not c.get("ml_draw"):
                    continue
                if not 0.97 <= s <= 1.16:
                    return "los dos lados del %s suman %.0f %% (lo normal es de 100 a 112 %%)" % (que, 100 * s)
        if c.get("ml_home") and c.get("ml_away") and c.get("spread_home") and rec.get("deporte") != "futbol":
            ph, pa, sp = imp(c["ml_home"]), imp(c["ml_away"]), float(c["spread_home"])
            if (ph - pa > 0.10 and sp > 0) or (pa - ph > 0.10 and sp < 0):
                return "el favorito del ganador y el del handicap no son el mismo equipo"
    except (TypeError, ValueError, ZeroDivisionError):
        return "un momio no se puede leer"
    return None


def modelo_raro(rec):
    m = rec.get("modelo")
    if not m:
        return "el partido no tiene modelo"
    ps = [m.get(k) for k in ("p_home", "p_draw", "p_away") if m.get(k) is not None]
    if any(not isinstance(p, (int, float)) or not 0.001 <= p <= 0.999 for p in ps):
        return "probabilidad del modelo fuera de rango"
    if len(ps) >= 2 and abs(sum(ps) - 1) > 0.03:
        return "las probabilidades del modelo suman %.0f %%" % (100 * sum(ps))
    t, l = m.get("total"), m.get("linea_total")
    if t is not None and (t <= 0 or (l and m.get("linea_es_mercado") and abs(t - l) > 0.35 * l)):
        return "el total del modelo (%.1f) esta muy lejos de la linea (%s)" % (t, l)
    return None


def vivo(hist, ahora):
    """[(liga, Ganador|Total, n, promete, acierta)] de los ultimos VENTANA_VIVO dias."""
    desde = (ahora.date() - dt.timedelta(days=VENTANA_VIVO)).isoformat()
    a = defaultdict(lambda: [0, 0.0, 0])
    for r in hist:
        if r.get("estado") == "calificado" and (r.get("fecha") or "") >= desde and r.get("acierto") in ("0", "1", "0.0", "1.0"):
            t = {"Games": "Total"}.get((r.get("mercado") or "").split()[0], (r.get("mercado") or "").split()[0])
            if t in ("Ganador", "Total") and r.get("p_modelo"):
                x = a[(r["liga"], t)]; x[0] += 1; x[1] += float(r["p_modelo"]); x[2] += int(float(r["acierto"]))
    return [{"liga": lg, "mercado": t, "n": n, "promete": round(s / n, 3), "acierta": round(y / n, 3)} for (lg, t), (n, s, y) in sorted(a.items())]


def diagnosticar(ahora):
    prox = RV._cargar("proximos.json") or {}
    hist = _historial()
    with contextlib.redirect_stdout(io.StringIO()):          # los mismos chequeos de revision.py, sin repetir su texto
        RV.revisar_datos(guardar=False); RV.revisar_frescura(); RV.revisar_integridad()
    from utilidades import picks_del_dia as PD
    liga_mal = defaultdict(list)
    todas = {p["liga"] for p in prox.get("partidos") or []}
    for b, m in RV.ERR:
        lg = m.replace(" esta jugando", ":").split(":")[0].strip().lower()
        if b == "datos" and lg in todas:
            liga_mal[lg].append(m.split(": ", 1)[-1])
        elif b == "datos" or b == "salida":
            for x in todas:
                liga_mal[x].append(m)
    for lg, m in insumos_viejos(_ultimo_juego()).items():
        liga_mal[lg].append(m)
    faltan, descal = resultados_faltantes(hist, ahora), PD.descalibrados()
    hoy, manana = ahora.date().isoformat(), (ahora.date() + dt.timedelta(days=1)).isoformat()
    ps = [p for p in prox.get("partidos") or [] if hoy <= (p.get("fecha") or "") <= manana and not p.get("pretemporada")]
    dobles = defaultdict(int)
    for p in ps:
        if p["liga"] in BEISBOL:
            dobles[(p["liga"], p["fecha"], frozenset((p["home"]["nombre"], p["away"]["nombre"])))] += 1
    out = []
    for p in ps:
        k = (p["liga"], str(p["id"])); f = []
        for lado in ("home", "away"):
            n = p[lado]["nombre"]
            if (p["liga"], n) in faltan:
                fe, riv = faltan[(p["liga"], n)]
                f.append(("modelo", "falta el resultado de %s contra %s del %s" % (n, riv, fe)))
        f += [("modelo", m) for m in RV.POR_PARTIDO.get(k, [])]
        for tipo, m in (("modelo", modelo_raro(p)), ("cuota", cuota_rara(p))):
            if m:
                f.append((tipo, m))
        if dobles.get((p["liga"], p["fecha"], frozenset((p["home"]["nombre"], p["away"]["nombre"]))), 0) > 1:
            f.append(("total", "doble cartelera: puede jugarse a 7 entradas; revisar que la linea de la casa sea a las mismas entradas"))
        f += [("modelo", m) for m in liga_mal.get(p["liga"], [])]
        if f:
            out.append({"liga": k[0], "id": k[1], "partido": "%s @ %s" % (p["away"]["nombre"], p["home"]["nombre"]), "fallas": [{"tipo": a, "motivo": b} for a, b in f]})
    frenados = [{"liga": lg, "mercado": t, "motivo": "%s de %s: el modelo promete %.0f %% y acierta %.0f %% en %d casos" % (
        t.lower(), lg.upper(), 100 * d["p_media"], 100 * d["acierto"], d["n"])} for (lg, t), d in sorted(descal.items()) if t in ("Ganador", "Total") and lg in {p["liga"] for p in ps}]
    ult = _ultimo_juego()
    ligas = [{"liga": lg, "partidos": sum(p["liga"] == lg for p in ps), "ultimo_resultado": ult.get(lg) or None, "atrasada": liga_mal.get(lg) or [],
              "partidos_con_falla": sum(o["liga"] == lg for o in out)} for lg in sorted({p["liga"] for p in ps})]
    return {"generado": ahora.isoformat(timespec="minutes"), "ligas": ligas, "partidos": out, "mercados_frenados": frenados, "ultimos_30_dias": vivo(hist, ahora)}


def frena(fallas, pick):
    """Motivos que frenan ESTE pick. Los del modelo no cuentan cuando la probabilidad sale de la linea de la casa."""
    out = []
    de_casa = str(pick.get("fuente") or "").startswith("casa")
    for f in fallas:
        t = f["tipo"]
        if t == "cuota" and pick.get("decimal") or t == "total" and pick["mercado"].startswith("Total") and pick.get("fuente") != "modelo LMP":
            out.append(f["motivo"])
        elif t == "modelo" and not de_casa:
            out.append(f["motivo"])
        elif t.startswith("modelo ") and pick.get("fuente") == "modelo" and pick["mercado"].startswith(t.split()[1]):
            out.append(f["motivo"])
    return out


def cargar(ahora):
    """{(liga, id): fallas del partido, liga: mercados frenados} del diagnostico de esta corrida; None si no corrio o es de otra."""
    try:
        with io.open(os.path.join(SALIDA, "diagnostico_lectura.json"), encoding="utf-8") as f:
            d = json.load(f)
        if not 0 <= (ahora - dt.datetime.fromisoformat(d["generado"])).total_seconds() <= VIGENCIA_H * 3600:
            return None
        out = {(x["liga"], x["id"]): x["fallas"] for x in d["partidos"]}
        for x in d["mercados_frenados"]:
            out.setdefault(x["liga"], []).append({"tipo": "modelo " + x["mercado"], "motivo": x["motivo"]})
        return out
    except (OSError, ValueError, KeyError):
        return None


def escribir(d):
    with io.open(os.path.join(SALIDA, "diagnostico_lectura.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(SALIDA, "lectura"), exist_ok=True)
    with io.open(os.path.join(SALIDA, "lectura", "diagnostico.md"), "w", encoding="utf-8") as f:
        f.write("# Diagnóstico de la corrida\n\n%s CDMX. Se hace antes de escribir la lectura.\n\n**Ligas de hoy y mañana**\n" % d["generado"].replace("T", " "))
        for x in d["ligas"]:
            f.write("- %s: %d partidos, último resultado %s. %s\n" % (x["liga"].upper(), x["partidos"], x["ultimo_resultado"] or "sin dato",
                    "ATRASADA: " + "; ".join(x["atrasada"]) if x["atrasada"] else
                    "Al día" + (", con %d partidos por revisar." % x["partidos_con_falla"] if x["partidos_con_falla"] else ".")))
        f.write("\n**Partidos con algo por revisar**\n")
        for x in d["partidos"]:
            f.write("- %s, %s: %s\n" % (x["liga"].upper(), x["partido"], "; ".join(y["motivo"] for y in x["fallas"])))
        if not d["partidos"]:
            f.write("Ninguno.\n")
        if d["mercados_frenados"]:
            f.write("\n**Mercados donde no se le cree al modelo** (la probabilidad sale de la línea de la casa)\n" + "".join("- %s\n" % (x["motivo"][0].upper() + x["motivo"][1:]) for x in d["mercados_frenados"]))
        f.write("\n**El modelo en los últimos %d días** (lo que promete contra lo que acierta)\n" % VENTANA_VIVO)
        for x in d["ultimos_30_dias"]:
            f.write("- %s %s: promete %.0f %%, acierta %.0f %% (%d casos)\n" % (x["liga"].upper(), x["mercado"], 100 * x["promete"], 100 * x["acierta"], x["n"]))


def main():
    ahora = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).replace(tzinfo=None)
    d = diagnosticar(ahora)
    escribir(d)
    print("Diagnostico: %d ligas, %d atrasadas, %d partidos con algo por revisar" % (len(d["ligas"]), sum(bool(x["atrasada"]) for x in d["ligas"]), len(d["partidos"])))
    for x in d["partidos"]:
        print("  %s %s: %s" % (x["liga"].upper(), x["partido"], "; ".join("[%s] %s" % (y["tipo"], y["motivo"]) for y in x["fallas"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
