# -*- coding: utf-8 -*-
"""
utilidades/lectura_unica.py - escribe LA LECTURA UNICA de cada partido (nucleo/lectura_unica.py) y la FIJA.

    python utilidades/lectura_unica.py            escribe salida/lectura.json, salida/lectura/<liga>.md e indice.md
    python utilidades/lectura_unica.py --ver nhl  imprime la lectura guardada, sin recalcular nada

Cuando se fija: el dia del partido desde las 9:00 CDMX (o 3 h antes, si es mas temprano) y con momio. LMP espera al modelo bayesiano
(SELECTO, o 3 h antes con linea). Lo que haya al empezar el juego queda fijo. Una lectura fija NUNCA cambia: ni pick, ni probabilidad, ni texto (salvo quitar un angulo que no aplicaba, 30-dic-2026).
Los mejores del dia solo crecen (tope 4, un SELECTO siempre entra). El mismo pick se copia a picks_del_dia.json y salida/resumen/, para que
ningun archivo diga otra cosa. Cada pick fijo se anota en salida/historial_lecturas.csv y calificar_picks.py lo califica.
"""
import os, sys, io, csv, json, glob, argparse, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nucleo import lectura_unica as LU
from utilidades import diagnostico_lectura as DG

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(os.environ.get("EDGELINE_BASE") or REPO, "salida")
HORA_FIJA = 9
COLS = ["registrado", "liga", "id", "fecha", "hora", "home", "away", "n", "mercado", "lado", "pick", "p", "cuota", "decimal", "ev", "confianza", "stake"]


def _json(nombre, defecto=None):
    r = os.path.join(SALIDA, nombre)
    if not os.path.exists(r):
        return defecto
    with io.open(r, encoding="utf-8") as f:
        return json.load(f)


def guardadas():
    """Lecturas ya escritas. Una por renglon: si un choque de git rompe el JSON se rescatan los renglones sanos."""
    r = os.path.join(SALIDA, "lectura.json")
    if not os.path.exists(r):
        return [], {}
    crudo = io.open(r, encoding="utf-8").read()
    try:
        d = json.loads(crudo)
        return d["partidos"], d.get("mejores") or {}
    except ValueError:
        out, mej = [], {}
        for ln in crudo.splitlines():
            ln = ln.strip().rstrip(",")
            try:
                if ln.startswith('{"liga"'): out.append(json.loads(ln))
                elif ln.startswith('"mejores":'): mej = json.loads(ln[len('"mejores":'):])
            except ValueError:
                pass
        print("::warning::salida/lectura.json venia roto: %d lecturas rescatadas" % len(out))
        return out, mej


def _inicio(x):
    try:
        return dt.datetime.fromisoformat("%s %s" % (x["fecha"], (x.get("hora") or "23:59")[:5]))
    except ValueError:
        return dt.datetime.fromisoformat(x["fecha"] + " 23:59")


def toca_fijar(L, ahora):
    falta = (_inicio(L) - ahora).total_seconds() / 3600.0
    if falta <= 0:
        return True
    if L.get("en_revision"):          # diagnostico_lectura.py encontro un dato que falta: se espera a que llegue
        return False
    if not L["picks"] or L["fecha"] != ahora.date().isoformat() and falta > 3:
        return False
    if L["liga"] == "lmp":
        return L["selecto_estado"] == "SELECTO" or (falta <= 3 and L["selecto_estado"] == "FUERA")
    return L["picks"][0]["decimal"] is not None and (ahora.hour >= HORA_FIJA or falta <= 3)


def _resumen(L, k):
    return dict({c: L[c] for c in ("liga", "id", "fecha", "hora", "home", "away")}, **k)


def mejores_del_dia(lecturas, previos, ahora):
    out = {}
    for fecha in sorted({L["fecha"] for L in lecturas}):
        Ls = {(L["liga"], L["id"]): L for L in lecturas if L["fecha"] == fecha}
        fijos = [x for x in previos.get(fecha) or [] if x.get("fija") and (x["liga"], x["id"]) in Ls]
        ya = {(x["liga"], x["id"]) for x in fijos}
        cand = [(L, k) for key, L in Ls.items() if key not in ya and _inicio(L) > ahora for k in L["picks"] if not k.get("en_revision")]
        paga = lambda k: (k["decimal"] or 1 / k["p"]) >= LU.CUOTA_META
        orden = lambda c: (c[1]["nivel"] != "selecto", not c[1].get("fuerte"), c[1]["nivel"] != "oficial", c[1]["decimal"] is None, not paga(c[1]), -c[1]["p"], c[0]["liga"], c[0]["id"])
        nuevos = []
        for L, k in sorted(cand, key=orden):
            if (L["liga"], L["id"]) in ya:
                continue
            bueno = k["nivel"] in ("selecto", "oficial") or (paga(k) and k["decimal"] and k["p"] >= LU.P_SEGUNDO)
            lleno = len(fijos) + len(nuevos) >= LU.MAX_DIA
            if (bueno and not lleno) or k["nivel"] == "selecto" or not (fijos or nuevos):
                ya.add((L["liga"], L["id"]))
                nuevos.append(dict(_resumen(L, k), fija=L["estado"] == "fija"))
        out[fecha] = sorted(fijos + nuevos, key=lambda k: (k["nivel"] != "selecto", not k.get("fuerte")))      # estable: solo sube al SELECTO, y el fuerte primero
    return out


def revisar(L, diag):
    """Marca EN REVISION los picks que el diagnostico frena. No cambia pick ni probabilidad: dice que falta y pide no jugarlo todavia."""
    fallas = (diag or {}).get((L["liga"], L["id"]), [])
    notas = [f["motivo"] for f in fallas]
    if L["picks"] and L["picks"][0]["fuente"] == "tasa":
        notas.append("la probabilidad es el promedio de la liga, igual para todos sus partidos; no distingue a estos dos equipos")
    for k in L["picks"]:
        m = DG.frena(fallas + (diag or {}).get(L["liga"], []), k)
        if m:
            k["en_revision"] = m
            viejo, k["stake"] = k["stake"], "0 MXN hasta que se corrija el dato"
            L["texto"] = "\n".join(x.replace("Monto: " + viejo, "Monto: " + k["stake"]) if x.startswith("- Pick %d" % k["n"]) else x
                                   for x in L["texto"].split("\n"))
            L["en_revision"] = True
            notas += [x for x in m if x not in notas]
    if notas:
        frenados = [k["pick"] for k in L["picks"] if k.get("en_revision")]
        aviso = ("**EN REVISIÓN: no jugar todavía %s.** " % " ni ".join(frenados) if frenados else "Aviso de datos (no frena el pick): ")
        lineas = L["texto"].split("\n")
        L["texto"] = "\n".join(lineas[:2] + ["", aviso + "; ".join(n[0].upper() + n[1:] if frenados and i == 0 else n for i, n in enumerate(notas)) + "."] + lineas[2:])


def construir(ahora=None):
    ahora = ahora or (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).replace(tzinfo=None)
    prox, pdd = _json("proximos.json"), _json("picks_del_dia.json")
    if not prox or not pdd:
        print("Falta proximos.json o picks_del_dia.json"); return None
    # picks_selectos usa el id de la MLB Stats API y proximos el suyo: se casan por fecha y equipos (doble cartelera: tambien la hora)
    sel = {}
    for x in (_json("picks_selectos.json") or {}).get("partidos") or []:
        sel.setdefault((x["fecha"], x["partido"]), []).append(x)
    recs = {(p["liga"], str(p["id"])): p for p in prox["partidos"]}
    ofi = {}
    for c in pdd.get("picks") or []:
        ofi.setdefault((c["liga"], str(c["id"])), []).append(c)
    diag = DG.cargar(ahora)
    if diag is None:
        print("::warning::La lectura se escribe SIN el diagnostico de esta corrida (utilidades/diagnostico_lectura.py)")
    previas, mej = guardadas()
    corte = (ahora.date() - dt.timedelta(days=1)).isoformat()
    lect = {(L["liga"], L["id"]): L for L in previas if L["fecha"] >= corte}
    sello = ahora.isoformat(timespec="minutes")
    fijadas = []
    for d in pdd.get("partidos") or []:
        k = (d["liga"], str(d["id"])); rec = recs.get(k); vieja = lect.get(k)
        if rec is not None and vieja and vieja["estado"] == "fija" and vieja.get("angulos_v") != LU.ANGULOS_V and _inicio(rec) > ahora:
            LU.corregir_angulos(vieja, rec, d, sello)
        if rec is None or d.get("pretemporada") or (vieja and vieja["estado"] == "fija"):
            continue
        s = None
        if k[0] == "lmp":
            xs = sel.get((rec["fecha"], "%s @ %s" % (rec["away"]["nombre"], rec["home"]["nombre"]))) or []
            s = next((x for x in xs if len(xs) == 1 or x["hora"] == (rec.get("hora") or "")[:5]), None)
        if vieja is None or _inicio(rec) > ahora:          # ya empezado: se queda la ultima que se publico
            if _inicio(rec) <= ahora:
                continue
            L = LU.leer(rec, d, s, ofi.get(k, ()))
            L.update(estado="preliminar", escrita=sello)
            revisar(L, diag)
            lect[k] = L
    for L in lect.values():
        if L["estado"] != "fija" and toca_fijar(L, ahora):
            L["estado"] = "fija"; fijadas.append(L)
    out = sorted(lect.values(), key=lambda L: (L["fecha"], L["liga"], L["hora"], L["id"]))
    mej = mejores_del_dia(out, mej, ahora)
    escribir(out, mej, sello, diag)
    registrar(fijadas)
    copiar(out, mej, pdd)
    print("Lectura unica: %d partidos, %d fijas (%d nuevas)" % (len(out), sum(L["estado"] == "fija" for L in out), len(fijadas)))
    return out


def _acierto():
    try:
        g = ((_json("track_record.json") or {}).get("lecturas") or {}).get("por_liga") or {}
    except ValueError:
        g = {}
    return {k: v for k, v in g.items() if v and v.get("n")}


def escribir(out, mej, sello, diag=None):
    una = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    with io.open(os.path.join(SALIDA, "lectura.json"), "w", encoding="utf-8") as f:
        f.write('{"generado":%s,\n"como_leer":"Una lectura por partido. Se entrega tal cual: no se recalcula ni se elige otro pick.",\n"mejores":%s,\n"partidos":[\n%s\n]}\n' % (
            una(sello), una(mej), ",\n".join(una(L) for L in out)))
    dest = os.path.join(SALIDA, "lectura")
    os.makedirs(dest, exist_ok=True)
    ac, ligas = _acierto(), {}
    for L in out:
        ligas.setdefault(L["liga"], []).append(L)
    for v in glob.glob(os.path.join(dest, "*.md")):      # se reescribe en vez de borrar: la subida a main no lleva borrados
        lg = os.path.basename(v)[:-3]
        if lg not in ("indice", "diagnostico") and lg not in ligas:
            with io.open(v, "w", encoding="utf-8") as f:
                f.write("# Lectura única: %s\n\nSin partidos hoy ni mañana (%s).\n" % (lg.upper(), sello[:10]))
    est = lambda L: "Lectura fija desde %s: ya no cambia." % L["escrita"].replace("T", " ") if L["estado"] == "fija" else \
        "Lectura preliminar: se fija el día del partido."
    for lg, Ls in ligas.items():
        cab = "# Lectura única: %s\n\nHoras de Ciudad de México. Se entrega tal cual; no se recalcula ni se cambia el pick.\n" % lg.upper()
        if lg in ac:
            cab += "\nAcierto de estas lecturas en %s: %d de %d (%.0f %%).\n" % (lg.upper(), ac[lg]["gano"], ac[lg]["n"], ac[lg]["acierto_pct"])
        with io.open(os.path.join(dest, lg + ".md"), "w", encoding="utf-8") as f:
            f.write(cab + "\n" + "\n\n---\n\n".join(L["texto"] + "\n\n_" + est(L) + "_" for L in Ls) + "\n")
    with io.open(os.path.join(dest, "indice.md"), "w", encoding="utf-8") as f:
        f.write("# Lectura única de Edgeline\n\nActualizado %s CDMX. El análisis completo de cada partido está en `<liga>.md`.\n" % sello.replace("T", " "))
        rev = [L for L in out if L.get("en_revision") and L["estado"] != "fija"]
        f.write("\n**Diagnóstico de datos** (detalle en `diagnostico.md`): %s\n" % (
            "no corrió en esta actualización; tomar los picks con reserva." if diag is None else
            "%d partidos en revisión, no jugarlos todavía." % len(rev) if rev else "ningún pick frenado."))
        for fecha, ks in mej.items():
            f.write("\n## %s\n\n**Los mejores del día** (1,000 MXN cada uno, tope 3,000 al día: si hay más de 3, van los primeros 3)%s\n" % (
                fecha, " ★ = 60 % o más pagando 1.80 o más; ★★ = 65 % o más." if any(k["nivel"] == "selecto" for k in ks) else ""))
            for i, k in enumerate(ks, 1):
                f.write("%d. %s%s, %s h, %s @ %s. %s%s\n" % (i, LU.estrella(k), k["liga"].upper(), k["hora"], k["away"], k["home"], LU.texto_pick(k), "" if k["fija"] else " _(preliminar)_"))
            f.write("\n**Todos los partidos, con todos sus mercados**\n")
            for L in out:
                if L["fecha"] == fecha:
                    f.write("- %s %s, %s @ %s: %s (%s)\n" % (L["liga"].upper(), L["hora"], L["away"], L["home"],
                            " + ".join("%s%s %s" % (LU.estrella(k), k["pick"], LU.pct(k["p"])) for k in L["picks"]) or "pendiente", "EN REVISIÓN" if L.get("en_revision") else L["estado"]))
                    if L["predicciones"]:
                        f.write("  - Mercados: %s\n" % LU.linea_mercados(L))


def registrar(fijadas):
    r = os.path.join(SALIDA, "historial_lecturas.csv")
    vistos = set()
    if os.path.exists(r):
        with io.open(r, encoding="utf-8-sig", newline="") as f:
            vistos = {(x["liga"], x["id"], x["n"]) for x in csv.DictReader(f)}
    with io.open(r, "a", encoding="utf-8-sig" if not vistos and not os.path.exists(r) else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        if f.tell() == 0:
            w.writeheader()
        for L in fijadas:
            for k in L["picks"]:
                if (L["liga"], L["id"], str(k["n"])) not in vistos:
                    w.writerow(dict(_resumen(L, k), registrado=L["escrita"], confianza="selecto fuerte" if k.get("fuerte") else k["nivel"], stake=0 if k.get("en_revision") else 0.1))


def copiar(out, mej, pdd):
    """El mismo pick en picks_del_dia.json y en salida/resumen: ningun archivo publica otro."""
    idx = {(L["liga"], L["id"]): L for L in out}
    def poner(x, con_texto=False):
        L = idx.get((x.get("liga"), str(x.get("id"))))
        if L and L["picks"]:
            x["pick_partido"], x["pick_2"] = L["picks"][0], (L["picks"][1] if len(L["picks"]) > 1 else None)
            x["lectura_estado"] = L["estado"]
            if con_texto: x["lectura"] = L["texto"]
    for x in pdd.get("partidos") or []:
        poner(x)
    pdd["picks_modelo"] = mej
    with io.open(os.path.join(SALIDA, "picks_del_dia.json"), "w", encoding="utf-8") as f:
        json.dump(pdd, f, ensure_ascii=False, indent=1)
    for r in glob.glob(os.path.join(SALIDA, "resumen", "*.json")):
        with io.open(r, encoding="utf-8") as f:
            d = json.load(f)
        if os.path.basename(r) == "indice.json":
            d["picks_modelo"] = mej
            d["lectura"] = "https://raw.githubusercontent.com/tenisman12/edgeline/main/salida/lectura/indice.md"
        elif not d.get("partidos_lista"):
            continue
        else:
            for x in d["partidos_lista"]:
                poner(x, True)
        with io.open(r, "w", encoding="utf-8") as f:
            if os.path.basename(r) == "indice.json": json.dump(d, f, ensure_ascii=False, indent=1)
            else: json.dump(d, f, ensure_ascii=False, separators=(",", ":"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ver", nargs="?", const="indice")
    ap.add_argument("--ahora", help="AAAA-MM-DDTHH:MM en hora CDMX, para pruebas")
    a = ap.parse_args()
    if a.ver:
        r = os.path.join(SALIDA, "lectura", a.ver.lower() + ".md")
        print(io.open(r, encoding="utf-8").read() if os.path.exists(r) else "Esa liga no tiene partidos en la lectura de hoy ni de mañana.")
        return 0
    return 0 if construir(dt.datetime.fromisoformat(a.ahora) if a.ahora else None) is not None else 1


if __name__ == "__main__":
    sys.exit(main())
