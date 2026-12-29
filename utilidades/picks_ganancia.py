# -*- coding: utf-8 -*-
"""
utilidades/picks_ganancia.py - PICKS DE GANANCIA (29-dic-2026, Alejandro: "que el sistema arroje analisis y picks ganadores en ganancia",
"que diga que apuesta es mejor", "con capas de decision, que piense como humano").

No elige otro pick ni recalcula nada: toma la lectura unica (salida/lectura.json) y separa lo que tiene ganancia medida de lo que es lectura.
Un pick es DE GANANCIA solo si pasa todas las capas, en orden:
  1. sistema: su mercado gano dinero fuera de muestra, tambien en el periodo reciente (modelos/sistemas_ganancia.json, "paga").
  2. datos: sin fallas del diagnostico, con linea y momio de ese juego y los dos abridores confirmados.
  3. fuerza: probabilidad >= 60 %.   4. precio: momio >= 1.75.   5. en vivo: el sistema no esta en alto (30+ picks debajo del equilibrio).
Las capas 2 a 5 de LMP ya las aplica picks_selectos.py; aqui se muestran una por una y se dice cual frena.
Los demas partidos conservan su mejor apuesta de la lectura unica, con lo que esa regla ha dejado en su liga.

    python utilidades/picks_ganancia.py        # despues de lectura_unica.py -> salida/ganancia.json y salida/lectura/ganancia.md
Solo stdlib.
"""
import csv, datetime as dt, io, json, os, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from nucleo import lectura_unica as LU
from utilidades import picks_selectos as PS

SALIDA = os.path.join(os.environ.get("EDGELINE_BASE") or REPO, "salida")
MODELOS = os.path.join(REPO, "modelos", "sistemas_ganancia.json")


def _json(r):
    if not os.path.exists(r):
        return {}
    with io.open(r, encoding="utf-8") as f:
        return json.load(f)


def capas(x, alto, revision, paga=True):
    """[(capa, estado, detalle)] de un total de LMP (fila de picks_selectos.json). estado: si / no / falta."""
    ab = x.get("abridores") or ["", ""]; con = "pick" in x
    malos = ["falta el abridor de la %s" % e if not a else "%s no tiene historia en LMP" % a.replace(" (sin cruce en LMP)", "") for e, a in zip(("visita", "casa"), ab) if not a or "sin cruce" in a]
    return [("El sistema gana dinero en su prueba", "si" if paga else "no", "totales de LMP de 60 % o más"),
            ("Línea y momio de este juego", "si" if con else "falta", "%s a %.2f" % (x["pick"], x["cuota"]) if con else "todavía no sale"),
            ("Abridores confirmados", "falta" if malos else "si", "; ".join(malos) if malos else "%s y %s" % tuple(ab)),
            ("Datos sanos", "no" if revision else "si", "; ".join(revision) if revision else "el diagnóstico no encontró fallas"),
            ("Juego a 9 entradas", "si" if x.get("entradas") == 9 else "no", "%s entradas" % x.get("entradas")),
            ("Probabilidad de 60 % o más", "falta" if not con else "si" if x["p"] >= PS.P_MIN else "falta" if malos else "no", LU.pct(x["p"]) if con else "se calcula con la línea"),
            ("Momio de 1.75 o más", "falta" if not con else "si" if x["cuota"] >= PS.CUOTA_MIN else "no", "%.2f" % x["cuota"] if con else "sin momio"),
            ("El sistema va bien en vivo", "no" if alto else "si", "en alto" if alto else "sin señal de alto")]


def estado(C):
    e = [c[1] for c in C]
    return "FUERA" if "no" in e else "EN ESPERA" if "falta" in e else "GANANCIA"


def historial():
    """picks de ganancia ya jugados: los registra bayes_lmp_sombra.py antes de cada juego y se califican solos."""
    f = os.path.join(SALIDA, "historial_bayes_lmp.csv")
    if not os.path.exists(f):
        return []
    with io.open(f, encoding="utf-8-sig", newline="") as fh:
        R = [r for r in csv.DictReader(fh) if r["abridor_local"] and r["abridor_visita"] and "sin cruce" not in r["abridor_local"] + r["abridor_visita"] and PS._f(r["entradas"]) == 9]
    return [dict(fecha=r["fecha"], partido="%s @ %s" % (r["visita"], r["local"]), pick="%s %g" % (l, float(r["linea"])), p=round(p, 4), cuota=c, gano=g, carreras=int(float(r["real_local"]) + float(r["real_visita"])))
            for r, l, p, c, g in PS.calificados(R, "linea", "over", "under", "p_over_mezcla", "real_local", "real_visita") if PS.pasa(p, c)]


def construir():
    lec, sel, sis = _json(os.path.join(SALIDA, "lectura.json")), _json(os.path.join(SALIDA, "picks_selectos.json")), _json(MODELOS)
    if not lec or not sis:
        print("Falta lectura.json o modelos/sistemas_ganancia.json"); return None
    hoy = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).replace(tzinfo=None); paga = sis["lmp_totales"]["60 % o mas"]["paga"]
    L_ = {(L["fecha"], L["hora"], "%s @ %s" % (L["away"], L["home"])): L for L in lec["partidos"] if L["liga"] == "lmp"}; F = []
    for x in sel.get("partidos") or []:
        if "%s %s" % (x["fecha"], x["hora"]) <= hoy.strftime("%Y-%m-%d %H:%M"):
            continue
        L = L_.get((x["fecha"], x["hora"], x["partido"])) or {}
        rev = sorted({m for k in L.get("picks") or [] for m in k.get("en_revision") or [] if k["mercado"].startswith("Total")})
        C = capas(x, bool(sel.get("en_alto")), rev, paga); F.append(dict({k: x.get(k) for k in ("id", "fecha", "hora", "partido", "pick", "p", "cuota", "entraria", "total_esperado")}, estado=estado(C), capas=C))
    otros = [dict({c: L[c] for c in ("liga", "id", "fecha", "hora", "home", "away")}, pick=L["picks"][0]["pick"], p=L["picks"][0]["p"], cuota=L["picks"][0]["decimal"], cuota_min=L["picks"][0]["cuota_min"], en_revision=bool(L.get("en_revision")))
             for L in lec["partidos"] if L["picks"] and "%s %s" % (L["fecha"], L["hora"]) > hoy.strftime("%Y-%m-%d %H:%M")]
    H = historial()
    out = {"generado": hoy.isoformat(timespec="minutes"), "sistema": sis["lmp_totales"]["60 % o mas"], "ligas": sis["ligas"], "partidos": F, "en_vivo": PS.marca([(h["p"], h["cuota"], h["gano"]) for h in H]), "historial": H, "lectura": otros}
    with io.open(os.path.join(SALIDA, "ganancia.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(SALIDA, "lectura"), exist_ok=True)
    with io.open(os.path.join(SALIDA, "lectura", "ganancia.md"), "w", encoding="utf-8") as f:
        f.write(texto(out))
    n = [x["estado"] for x in F]; print("Picks de ganancia: %d | en espera: %d | fuera: %d" % tuple(n.count(k) for k in ("GANANCIA", "EN ESPERA", "FUERA")))
    return out


def texto(o):
    s, r = o["sistema"]["todo"], o["sistema"]["reciente"]; v = o["en_vivo"]
    T = ["# Picks de ganancia de Edgeline", "", "Actualizado %s CDMX. Aquí solo entra lo que ganó dinero en su prueba al momio real. Ninguna lista garantiza ganar." % o["generado"].replace("T", " ")]
    G, E, X = [[x for x in o["partidos"] if x["estado"] == k] for k in ("GANANCIA", "EN ESPERA", "FUERA")]
    T += ["", "## Para jugar"]
    for x in G[:LU.MAX_DIA]:
        T.append("- LMP, %s %s h, %s. **%s**: %s de probabilidad, momio %.2f. Se juega solo si paga 1.75 o más. Monto: 1,000 MXN." % (x["fecha"], x["hora"], x["partido"], x["pick"], LU.pct(x["p"]), x["cuota"]))
        T += ["  - %s: sí (%s)." % (c, d) for c, _, d in x["capas"]]
    if not G:
        T.append("Todavía ningún juego pasa todas las capas. Los más cercanos están abajo, y la mejor apuesta de cada partido, al final.")
    if E:
        T += ["", "## En espera"]
        for x in E:
            falta = "; ".join(d for c, e, d in x["capas"] if e == "falta" and c.startswith("Abridores"))
            falta = "; ".join(t for t in ("" if x["pick"] else "falta la línea del juego", falta) if t)
            T.append("- LMP, %s %s h, %s. %s%s. Entraría: %s." % (x["fecha"], x["hora"], x["partido"], "%s, %s. " % (x["pick"], LU.pct(x["p"])) if x["pick"] else "", falta[:1].upper() + falta[1:], x["entraria"]))
    if X:
        T += ["", "## No pasan"] + ["- LMP, %s %s h, %s. %s: no cumple %s." % (x["fecha"], x["hora"], x["partido"], x["pick"] or "sin línea", ", ".join("%s (%s)" % (c[0].lower() + c[1:], d) for c, e, d in x["capas"] if e == "no")) for x in X]
    T += ["", "## Historial", "- Prueba con temporadas pasadas (%s a %s): %d de %d (%s), ganancia de %+.1f %% por peso apostado." % (o["sistema"]["desde"][:4], o["sistema"]["hasta"][:4], s["ganadas"], s["n"], LU.pct(s["acierto"]), 100 * s["roi"]),
          "- Solo desde 2023: %d de %d (%s), %+.1f %%. Lo real puede andar entre %+.1f y %+.1f %%." % (r["ganadas"], r["n"], LU.pct(r["acierto"]), 100 * r["roi"], 100 * r["roi_bajo"], 100 * r["roi_alto"]),
          "- En vivo: %s." % ("%d de %d, %+.2f unidades" % (v["ganados"], v["n"], v["roi"] * v["n"]) if v["n"] else "todavía ninguno calificado")]
    T += ["  - %s, %s: %s a %.2f, %s (%d carreras)." % (h["fecha"], h["partido"], h["pick"], h["cuota"], "ganó" if h["gano"] else "perdió", h["carreras"]) for h in o["historial"][-15:]]
    T += ["", "## Mejor apuesta de cada partido (lectura, sin ganancia medida)", "El número de cada liga es lo que dejó esta misma regla en partidos pasados, a la cuota de cierre."]
    for lg in sorted({x["liga"] for x in o["lectura"]}):
        m = o["ligas"].get(lg); T += ["", "**%s**: %s" % (lg.upper(), "%+.1f %% por peso apostado en %s partidos" % (100 * m["todo"]["roi"], "{:,}".format(m["todo"]["n"])) if m else
                                                   "ver arriba, solo los totales de 60 % o más ganan" if lg == "lmp" else "sin historial de momios para medirla")]
        for x in o["lectura"]:
            if x["liga"] == lg:
                T.append("- %s %s h, %s @ %s: %s, %s, %s; conviene desde %.2f%s" % (x["fecha"][5:], x["hora"], x["away"], x["home"], x["pick"], LU.pct(x["p"]), "momio %.2f" % x["cuota"] if x["cuota"] else "sin momio", x["cuota_min"], " (EN REVISIÓN)" if x["en_revision"] else ""))
    return "\n".join(T) + "\n"


if __name__ == "__main__":
    sys.exit(0 if construir() is not None else 1)
