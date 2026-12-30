# -*- coding: utf-8 -*-
"""
nucleo/lectura_unica.py - LA LECTURA UNICA: un partido, una probabilidad por mercado, 1 o 2 picks (28-dic-2026, Alejandro:
"como hacer para que solo des una sola lectura, un solo resultado"; "todo el analisis completo y 1 o 2 picks por partido").

El problema que resuelve: el 27-dic el pick de Bruins @ Devils salio Bruins +1.5 en la madrugada y Devils a ganar desde las 9:41,
el del Rangers @ Blues paso de Under 6.5 a Blues, y cada asistente volvia a mezclar modelo y casa con pesos distintos (el prompt
para otras IA pedia 0.5 en NHL, la skill 0.35 y el repo 0). Dos personas que preguntaban el mismo dia recibian picks distintos.

Reglas:
  1. Una sola probabilidad por mercado: la `publicada` de proximos.json; si hay precio de la casa en hockey +-1.5, la de la casa.
     En LMP el total sale del modelo bayesiano de picks_selectos.json. Si la capa de angulos activa mueve el mercado (total de
     NFL: noche, lunes, viento), vale la p de decidir_v2 con esa capa. Aqui no se recalcula ninguna probabilidad.
  2. Siempre dos picks por partido, moneyline y total, y se dice cual es el mejor y por que (30-dic-2026, Alejandro: "Recomienda siempre los 2
     por partido y de ambos cual es el mejor y por que"). El handicap queda en las predicciones.
  3. Pick 1 = el mejor de los dos: el SELECTO; luego un oficial con p >= 50 %; luego el mas probable que pague 1.50 o mas. Pick 2 = el otro.
     Un perro con EV va como consideracion, nunca como pick. En LMP, sin linea de hoy, el total usa la ultima de la serie y lo dice.
  4. La lectura se FIJA una vez el dia del partido y ya no cambia (utilidades/lectura_unica.py). Antes dice "preliminar".
Solo stdlib.
"""
import math

CUOTA_PISO = 1.50        # mas barato que esto no es pick si hay otra opcion
CUOTA_META = 1.80        # piso de los mejores del dia (29-dic-2026, Alejandro; antes 1.75)
P_SIN_MOMIO = 0.75       # sin momio todavia: por arriba de esto la casa va a pagar muy poco
P_SEGUNDO = 0.52         # piso de probabilidad de los mejores del dia
MONTO_MXN = 1000         # fijo por pick (28-dic-2026, Alejandro eligio "1,000 MXN fijos")
MAX_DIA = 3              # tope de 3,000 MXN al dia
PUNTOS = ("nfl", "ncaafb", "nba", "ncaamb")


def dec_de(am):
    try:
        am = float(am)
    except (TypeError, ValueError):
        return None
    return None if abs(am) < 100 else 1 + (am / 100.0 if am > 0 else 100.0 / -am)


def am_de(dec):
    return int(round(100 * (dec - 1))) if dec >= 2 else int(round(-100 / (dec - 1)))


def pct(p):
    return "%.1f %%" % (100 * p)


def _nom(rec, lado):
    return rec[lado]["nombre"]


def nombre_lado(rec, mercado, lado):
    """Como se le dice al lector cada lado."""
    if lado == "draw":
        return "Empate"
    ult = mercado.split()[-1]
    if lado in ("over", "under"):
        l = float(ult)
        l = "%g" % l
        if mercado.startswith("Total"):
            return "%s %s" % (lado.capitalize(), l)
        eq = _nom(rec, "home" if " local" in mercado else "away")
        return "%s: %s %s" % (eq, lado.capitalize(), l)
    if mercado.startswith("Spread"):
        return "%s %s" % (_nom(rec, lado), ult)
    return _nom(rec, lado)


# ------------------------------------------------------------------ predicciones: una probabilidad por mercado
def con_capa(dec, mercado):
    """El lado que queda arriba de 50 % con la capa de angulos activa (nucleo/capa_angulos.py), o None si no mueve ese mercado."""
    v = ((dec or {}).get("decision_v2") or {}).get("total" if mercado.startswith("Total") else "ganador") or {}
    return next((l for l in v.get("lados") or [] if l.get("mercado") == mercado and l.get("angulos_pp") and (l.get("p_final") or 0) >= 0.5), None)


def predicciones(rec, selecto=None, dec=None):
    out = []
    pub = rec.get("publicada")
    for x in pub if isinstance(pub, list) else []:
        p, f = x["p"], x["fuente"]
        lado, mk = x["lado"], x["mercado"]
        if mk.startswith("Spread") and x.get("p_casa") is not None and f != "casa":
            p, f = x["p_casa"], "casa"
            if p < 0.5:
                p = 1 - p; lado = "away" if lado == "home" else "home"
                mk = "Spread %+g" % -float(mk.split()[-1])
        if mk.startswith("Total") and selecto and selecto.get("pick"):
            continue
        cap = con_capa(dec, mk)
        if cap:
            p, f, lado = cap["p_final"], "casa y angulos", cap["lado"]
        pm = x.get("p_modelo")
        if pm is not None and lado != x["lado"]:
            pm = 1 - pm
        m = rec.get("modelo") or {}          # linea_real = la cotiza una casa; una linea de relleno no se puede apostar
        real = (m if mk.startswith("Total") else (m.get("spread") or {}) if mk.startswith("Spread") else {}).get("linea_es_mercado") is not False
        out.append({"mercado": mk, "lado": lado, "texto": nombre_lado(rec, mk, lado), "p": round(p, 4), "fuente": f,
                    "p_modelo": pm, "linea_real": real})
    ref = None if not selecto or selecto.get("pick") or any(o["mercado"].startswith("Total") for o in out) else selecto.get("referencia")
    if ref:
        lado, linea = ref["pick"].split()
        out.insert(1, {"mercado": "Total %s" % linea, "lado": lado.lower(), "texto": ref["pick"], "p": ref["p"], "fuente": "modelo LMP",
                       "p_modelo": ref["p"], "linea_real": True, "linea_de": ref["de"]})
        for o in out:              # lo que pago ese lado en el ultimo juego de la serie: dice si el moneyline va a pagar muy poco
            if o["mercado"] == "Ganador" and ref.get("ml_" + o["lado"]):
                o["ref_ml"] = {"decimal": ref["ml_" + o["lado"]], "de": ref["de"]}
    if selecto and selecto.get("pick"):
        lado, linea = selecto["pick"].split()
        out.insert(1, {"mercado": "Total %s" % linea, "lado": lado.lower(), "texto": selecto["pick"], "p": selecto["p"], "fuente": "modelo LMP",
                       "p_modelo": selecto["p"], "linea_real": True})
    precios = {}
    for k in rec.get("picks") or []:
        d = dec_de(k.get("cuota"))
        if d:
            precios[(k.get("mercado"), k.get("lado"))] = (d, k.get("casa"))
    for o in out:
        d = precios.get((o["mercado"], o["lado"]))
        if selecto and o["fuente"] == "modelo LMP" and selecto.get("cuota"):
            d = (float(selecto["cuota"]), selecto.get("casa"))
        o["decimal"] = round(d[0], 3) if d else None
        o["casa"] = d[1] if d else None
    return out


# ------------------------------------------------------------------ eleccion
def _grupo(o):
    return "total" if o["lado"] in ("over", "under") else "margen"


def _vale(o):
    """0 = pick con cuota; 1 = pick sin cuota todavia; 2 = solo si no queda otra cosa."""
    d = o["decimal"] or (o.get("ref_ml") or {}).get("decimal")
    barato = d < CUOTA_PISO if d else o["p"] > P_SIN_MOMIO
    if barato or not o["linea_real"]:
        return 2
    return 0 if o["decimal"] else 1


def _pick(o, nivel, n):
    minima = max(1.01, math.ceil(100 / o["p"] - 1e-9) / 100.0)
    d = o["decimal"]
    ev = round(o["p"] * d - 1, 4) if d else None
    return {"n": n, "nivel": nivel, "mercado": o["mercado"], "lado": o["lado"], "pick": o["texto"] + (" gana" if o["mercado"] == "Ganador" else ""),
            "p": o["p"], "fuente": o["fuente"], "decimal": d, "cuota": am_de(d) if d else None, "casa": o["casa"], "ev": ev, "cuota_min": minima,
            **({"ref_ml": o["ref_ml"]} if o.get("ref_ml") and not d else {}), **({"linea_de": o["linea_de"]} if o.get("linea_de") else {}), **({} if o["linea_real"] else {"linea_modelo": True}),
            "cuota_min_americana": am_de(minima),
            "monto_mxn": MONTO_MXN, "stake": "{:,} MXN".format(MONTO_MXN) + ("" if ev is not None and ev >= 0 else " solo a %.2f (%+d) o mejor" % (minima, am_de(minima)))}


def elegir(rec, preds, selecto=None, oficiales=()):
    """-> (picks, consideracion). Moneyline y total, el mejor primero. Falta uno solo cuando ese mercado no tiene linea ni probabilidad."""
    ops = [o for o in preds if o["mercado"] == "Ganador" or o["mercado"].startswith("Total")]
    nivel = {}
    if selecto and selecto.get("estado") == "SELECTO":
        for o in ops:
            if o["fuente"] == "modelo LMP":
                nivel[id(o)] = "selecto"
    considera = None
    for c in oficiales:
        o = next((o for o in ops if (o["mercado"], o["lado"]) == (c.get("mercado"), c.get("lado"))), None)
        if o is not None and o["p"] >= 0.5:
            nivel.setdefault(id(o), "oficial")
        elif considera is None and c.get("p") is not None:
            considera = "%s a %+d: %s de probabilidad, EV %+.1f %%" % (c.get("pick"), float(c.get("cuota") or 0), pct(float(c["p"])), 100 * (c.get("ev") or 0))
    if not ops:
        return [], considera
    rango = {"selecto": 0, "oficial": 1}
    def orden(o):
        return (rango.get(nivel.get(id(o)), 2), _vale(o) == 2, not o["linea_real"], 1 if o["fuente"] == "tasa" else 0,
                -round(o["p"], 2), 0 if (o["p_modelo"] or 0) >= 0.5 else 1, -o["p"])       # a igual p, donde el modelo tambien esta de ese lado
    uno = min(ops, key=orden)
    picks = [_pick(uno, nivel.get(id(uno), "modelo"), 1)]
    if picks[0]["nivel"] == "selecto" and selecto.get("fuerte"):
        picks[0]["fuerte"] = True          # total de LMP con p >= 0.65: solo una marca, el pick es el mismo
    otros = [o for o in ops if _grupo(o) != _grupo(uno)]
    if otros:
        dos = min(otros, key=orden)
        picks.append(_pick(dos, nivel.get(id(dos), "modelo"), 2))
    return picks, considera


# ------------------------------------------------------------------ marcador que sale de esas mismas probabilidades
def _skellam(lh, la, n=26):
    def pois(l):
        v = [math.exp(-l)]
        for i in range(1, n):
            v.append(v[-1] * l / i)
        return v
    h, a = pois(lh), pois(la)
    g = sum(h[i] * a[j] for i in range(n) for j in range(i))
    p = sum(h[i] * a[j] for j in range(n) for i in range(j))
    return g / (g + p)


def marcador(rec, preds, selecto=None):
    """Marcador esperado que no contradice al ganador ni al total de la lectura. None si no hay con que."""
    m = rec.get("modelo") or {}
    if m.get("x_home") is None or m.get("x_away") is None or rec.get("tipo") == "tenis":
        return None
    gan = next((o for o in preds if o["mercado"] == "Ganador"), None)
    tot = next((o for o in preds if o["mercado"].startswith("Total")), None)
    T = m.get("total") or m["x_home"] + m["x_away"]
    if selecto and selecto.get("total_esperado"):
        T = selecto["total_esperado"]
    elif tot and tot["fuente"] == "casa":
        T = float(tot["mercado"].split()[-1])
        if m.get("unidad") == "goles":       # media de Poisson que da exactamente esa p de Over/Under en esa linea
            pu, lin, lo, hi = tot["p"] if tot["lado"] == "under" else 1 - tot["p"], T, 0.5, 12.0
            for _ in range(30):
                t = (lo + hi) / 2
                c = [math.exp(-t)]
                for i in range(1, 20):
                    c.append(c[-1] * t / i)
                u, e = sum(c[:math.ceil(lin)]), (c[int(lin)] if lin == int(lin) else 0)
                if u / (1 - e) > pu: lo = t
                else: hi = t
            T = lo
    sp = next((o for o in preds if o["mercado"].startswith("Spread") and o["fuente"] == "casa"), None)
    if rec["liga"] in PUNTOS:
        if sp:
            linea = float(sp["mercado"].split()[-1])
            mar = -linea if sp["lado"] == "home" else linea
        else:
            mar = m["x_home"] - m["x_away"]
        return {"home": round((T + mar) / 2, 1), "away": round((T - mar) / 2, 1), "total": round(T, 1)}
    if not gan or gan["lado"] == "draw":
        return {"home": round(m["x_home"], 1), "away": round(m["x_away"], 1), "total": round(m["x_home"] + m["x_away"], 1)}
    otro = "away" if gan["lado"] == "home" else "home"
    q = None
    if gan["fuente"] == "casa":
        q = next((x["p_mercado"] for x in rec.get("mercados") or [] if x["mercado"] == "Ganador" and x["lado"] == otro), None)
    if q is None:
        q = m["p_" + otro] if m.get("p_draw") is not None else 1 - gan["p"]
    meta = gan["p"] / (gan["p"] + q)
    if gan["lado"] == "away":
        meta = 1 - meta
    lo, hi = 0.02, 0.98
    for _ in range(30):
        s = (lo + hi) / 2
        if _skellam(T * s, T * (1 - s)) < meta: lo = s
        else: hi = s
    return {"home": round(T * lo, 1), "away": round(T * (1 - lo), 1), "total": round(T, 1)}


# ------------------------------------------------------------------ texto
FUENTE = {"casa": "línea de la casa sin comisión", "casa y angulos": "línea de la casa sin comisión más los ángulos medidos", "modelo": "nuestro modelo", "recalibrado": "nuestro modelo recalibrado",
          "tasa": "promedio histórico de la liga", "modelo LMP": "modelo bayesiano de LMP"}


NOMBRE_CAPA = {"NOCHE": "juego de noche", "LUNES": "lunes", "VIENTO_10_20": "viento de 10 a 20 mph", "SPREAD_LE3": "línea de 3 o menos",
               "DESCANSO10": "descanso de 10 días o más"}


def _forma(rec, lado):
    f = (rec.get("forma") or {}).get(lado) or {}
    if not f:
        return "%s: sin dato de forma." % _nom(rec, lado)
    L = (f.get("ventanas") or {}).get("L10") or {}
    o, t = f.get("osciladores") or {}, f.get("osciladores_tecnicos") or {}
    out = "%s: récord %s, racha %s" % (_nom(rec, lado), (f.get("record") or {}).get("temp") or "sin dato", f.get("racha") or "sin dato")
    if L.get("n"):
        emp = "" if not L.get("d") else ", %d empate%s" % (L["d"], "" if L["d"] == 1 else "s")
        out += ", últimos %d: %d-%d%s" % (L["n"], L["w"], L["l"], emp)
        if L.get("gf") is not None and L.get("ga") is not None:
            out += " (anota %.1f, recibe %.1f)" % (L["gf"], L["ga"])
    if any(o.get(k) for k in ("forma", "ataque", "defensa", "dif5")):
        out += ". Osciladores: forma %+.2f, ataque %+.2f, defensa %+.2f, diferencia últimos 5 %+.1f, %s" % (
            o.get("forma") or 0, o.get("ataque") or 0, o.get("defensa") or 0, o.get("dif5") or 0, (o.get("tendencia") or "estable").lower())
        if t.get("rsi10") is not None:
            out += ", RSI10 %.0f" % t["rsi10"]
    else:
        out += ". Osciladores: sin señal"
    return out + "."


def _quien_abre(rec, selecto):
    m = rec.get("modelo") or {}
    if (selecto or {}).get("abridores") and any(selecto["abridores"]):       # picks_selectos: [visita, local]
        a, h = selecto["abridores"]
        return "Abridores: %s (%s) y %s (%s)." % (a or "sin anunciar", _nom(rec, "away"), h or "sin anunciar", _nom(rec, "home"))
    if m.get("fuerza_nfl"):
        q = m["fuerza_nfl"]
        return "Quarterbacks: %s (%s) y %s (%s)." % (q.get("qb_away") or "sin dato", _nom(rec, "away"), q.get("qb_home") or "sin dato", _nom(rec, "home"))
    po = m.get("porteros") or {}
    if isinstance(po.get("home"), dict) or isinstance(po.get("away"), dict):
        r = []
        for l in ("away", "home"):
            x = po.get(l) or {}
            est = {"Confirmed": "confirmado", "Expected": "esperado", "Likely": "probable"}.get(x.get("estado"), "sin confirmar")
            g = "" if x.get("gsax_por_juego") is None else ", %+.2f goles evitados por juego" % x["gsax_por_juego"]
            r.append("%s (%s, %s%s)" % (x["portero"], _nom(rec, l), est, g) if x.get("portero") else "%s sin dato" % _nom(rec, l))
        return "Porteros: %s." % " y ".join(r)
    if rec.get("deporte") == "beisbol" or m.get("unidad") == "carreras":
        return "Abridores: %s (%s) y %s (%s)." % (rec["away"].get("probable") or "sin anunciar", _nom(rec, "away"),
                                                  rec["home"].get("probable") or "sin anunciar", _nom(rec, "home"))
    return None


def _bajas(rec):
    L, r = ((rec.get("contexto") or {}).get("lesiones") or {}), []
    for l in ("away", "home"):
        fuera = [x for x in L.get(l) or [] if str(x.get("estado")).lower() not in ("active", "")]
        if fuera:
            r.append("%s: %s" % (_nom(rec, l), ", ".join("%s (%s)" % (x.get("jugador"), x.get("estado")) for x in fuera[:6])
                                 + (" y %d más" % (len(fuera) - 6) if len(fuera) > 6 else "")))
    return r


def _angulos(rec, dec):
    por, ab = {}, {}
    for l in ("home", "away"):
        ab[rec[l].get("abrev")] = ab[_nom(rec, l)] = _nom(rec, l)
    for x in dec.get("angulos") or []:
        if not x.get("repite"):                         # el mismo hecho con otro nombre va una sola vez
            por.setdefault(ab.get(x.get("favorece"), x.get("favorece")), []).append((abs(x.get("mueve_pp") or 0), x.get("detalle") or x["nombre"]))
    out = []
    for eq, xs in sorted(por.items(), key=lambda kv: str(kv[0])):
        if eq:
            out.append("A favor de %s: %s." % (eq, "; ".join("%s (%.1f pp)" % (n, v) for v, n in sorted(xs, reverse=True))))
    v = ((dec.get("decision_v2") or {}).get("total") or {})
    cap = con_capa(dec, v.get("mercado") or "")
    if cap:
        out.append("Del total, ya sumados a su probabilidad: %s; juntos dan %+.1f puntos al %s." % (
            ", ".join(NOMBRE_CAPA.get(a["codigo"], a["descripcion"]) for a in cap["angulos_capa"] if a["codigo"] != "BASE") or "nivel de la liga",
            cap["angulos_pp"], cap["lado"].capitalize()))
    ts = [x for x in dec.get("angulos_total") or [] if abs(x.get("moveria") or 0) >= 0.005]
    if ts:
        out.append("Del total: %s." % "; ".join("%s (%+.2f %s)" % (x["nombre"], x["moveria"], x.get("unidad") or "") for x in ts))
    return out


def _mercado(rec, dec):
    r = []
    ml = (rec.get("movimiento") or {}).get("ml") or {}
    if ml.get("p_home_abre") is not None and ml.get("p_home_actual") is not None:
        d = 100 * (ml["p_home_actual"] - ml["p_home_abre"])
        r.append("%s pasó de %s a %s desde la apertura" % (_nom(rec, "home"), pct(ml["p_home_abre"]), pct(ml["p_home_actual"])) if abs(d) >= 0.05
                 else "la línea del ganador no se ha movido")
    t = (rec.get("movimiento") or {}).get("total") or {}
    if t.get("abre") is not None and t.get("actual") is not None:
        r.append("total de %g a %g" % (t["abre"], t["actual"]) if t["abre"] != t["actual"] else "total quieto en %g" % t["actual"])
    s = (((dec.get("publico") or {}).get("splits")) or {})
    b = (s.get("ml") or {}).get("tickets_home")
    if b not in (None, 0, 100, 0.0, 100.0):
        r.append("%.0f %% de los boletos al ganador van con %s" % (max(b, 100 - b), _nom(rec, "home" if b >= 50 else "away")))
    b = (s.get("total") or {}).get("tickets_over")
    if b not in (None, 0, 100, 0.0, 100.0):
        r.append("%.0f %% de los boletos del total van al %s" % (max(b, 100 - b), "Over" if b >= 50 else "Under"))
    return r


def _neto(rec, dec, lado):
    """suma de angulos hacia ese lado: cada familia cuenta una vez y lo que ya esta en la probabilidad, ninguna."""
    ab = {rec["home"].get("abrev"): "home", rec["away"].get("abrev"): "away", _nom(rec, "home"): "home", _nom(rec, "away"): "away"}
    fam = {}
    for a in dec.get("angulos") or []:
        ld = ab.get(a.get("favorece"))
        if ld and not a.get("repite") and not a.get("con_peso"):
            c = (ld, a.get("familia") or a["codigo"]); fam[c] = max(fam.get(c, 0), abs(a.get("mueve_pp") or 0))
    return sum(v if c[0] == lado else -v for c, v in fam.items())


def _txt_neto(neto):
    return "la suma de ángulos va %s (%+.1f pp)" % ("a favor" if neto > 0 else "en contra", neto)


def corregir_angulos(L, rec, dec, sello):
    """Una lectura fija escrita con los angulos de antes del 30-dic-2026 (algunos no aplicaban) recibe los corregidos, una sola vez y solo antes
    del inicio. El pick, la probabilidad, el momio y el monto no se tocan."""
    T, puesto, k = [], False, None
    pk = {"**Por qué %s**" % x["pick"]: x for x in L["picks"]}
    for t in L["texto"].split("\n"):
        k = pk.get(t, k)
        if t.startswith("- Ángulos. "):
            if not puesto:
                T += ["- Ángulos. " + x for x in _angulos(rec, dec)] + ["- Ángulos corregidos a las %s h; el pick y su probabilidad son los mismos." % sello[11:16]]
                puesto = True
            continue
        for ini, bien, vacio in (("- A favor: ", True, "solo la probabilidad de la lectura"), ("- En contra: ", False, "nada medido")):
            if k and t.startswith(ini) and k["lado"] in ("home", "away"):
                xs = [x for x in t[len(ini):].rstrip(".").split("; ") if not x.startswith("la suma de ángulos va") and x != vacio]
                n = _neto(rec, dec, k["lado"])
                if abs(n) >= 1 and (n > 0) == bien:
                    xs.append(_txt_neto(n))
                t = ini + ("; ".join(xs) or vacio) + "."
        T.append(t)
    L.update(texto="\n".join(T), angulos_v=ANGULOS_V)


ANGULOS_V = 2


def _razones(rec, dec, k, marc):
    """(a favor, en contra) del pick, con datos que ya estan en la lectura."""
    si, no, m = [], [], rec.get("modelo") or {}
    pone = lambda bien, t: (si if bien else no).append(t)
    pub = rec.get("publicada") if isinstance(rec.get("publicada"), list) else []
    x = next((x for x in pub if x["mercado"].split()[0] == k["mercado"].split()[0] and (x["lado"] == k["lado"] or k["lado"] in ("over", "under"))), None)
    if x and x.get("p_modelo") is not None and k["fuente"] != "modelo LMP":
        pm = x["p_modelo"] if x["lado"] == k["lado"] else 1 - x["p_modelo"]
        pone(pm >= 0.5, "nuestro modelo por su cuenta le da %s" % pct(pm))
    F = rec.get("forma") or {}
    if k["lado"] in ("home", "away"):
        o = "away" if k["lado"] == "home" else "home"
        L = [((F.get(l) or {}).get("ventanas") or {}).get("L10") or {} for l in (k["lado"], o)]
        if L[0].get("n") and L[1].get("n") and L[0]["w"] != L[1]["w"]:
            pone(L[0]["w"] > L[1]["w"], "últimos 10: %d ganados contra %d del rival" % (L[0]["w"], L[1]["w"]))
        neto = _neto(rec, dec, k["lado"])
        if abs(neto) >= 1:
            pone(neto > 0, _txt_neto(neto))
        ml = (rec.get("movimiento") or {}).get("ml") or {}
        if ml.get("desplaza_pts") and abs(ml["desplaza_pts"]) >= 0.5:
            pone(ml.get("hacia") == k["lado"], "la línea se movió %.1f puntos %s" % (abs(ml["desplaza_pts"]), "hacia este lado" if ml.get("hacia") == k["lado"] else "hacia el rival"))
    else:
        linea = float(k["mercado"].split()[-1])
        T = [((F.get(l) or {}).get("ventanas") or {}).get("L10") or {} for l in ("home", "away")]
        if all(x.get("gf") is not None and x.get("ga") is not None for x in T):
            pr = sum(x["gf"] + x["ga"] for x in T) / 2.0
            if abs(pr - linea) >= 0.05:
                pone((pr > linea) == (k["lado"] == "over"), "sus últimos 10 juegos promedian %.1f en total" % pr)
        mv = sum(x.get("moveria") or 0 for x in dec.get("angulos_total") or [])
        cap = con_capa(dec, k["mercado"])
        if cap:
            pone(cap["angulos_pp"] > 0, "los ángulos medidos le dan %+.1f puntos" % cap["angulos_pp"])
        t = (rec.get("movimiento") or {}).get("total") or {}
        if t.get("cambio"):
            pone((t["cambio"] > 0) == (k["lado"] == "over"), "la línea del total pasó de %g a %g" % (t["abre"], t["actual"]))
        if abs(mv) >= 0.1:
            pone((mv > 0) == (k["lado"] == "over"), "los ángulos del total suman %+.2f" % mv)
    if k["ev"] is not None and k["ev"] < 0:
        no.append("al momio de hoy (%.2f) el valor esperado es %+.1f %%" % (k["decimal"], 100 * k["ev"]))
    if k["p"] < 0.55:
        no.append("es casi un volado: %s" % pct(k["p"]))
    return si, no


def estrella(k):
    """Senal de los picks que llegan a 60 % pagando 1.80 o mas (nivel selecto): una estrella, dos desde 65 %. Sin titulo (29-dic-2026, Alejandro)."""
    return "" if k.get("nivel") != "selecto" else "★★ " if k.get("fuerte") else "★ "


def linea_mercados(L):
    """Todos los mercados del partido en un renglon, con su probabilidad y su momio; el pick lleva la estrella si le toca."""
    pk = {(k["mercado"], k["lado"]): k for k in L["picks"]}
    return " · ".join("%s%s %s%s" % (estrella(pk.get((o["mercado"], o["lado"]), {})), o["texto"] + (" gana" if o["mercado"] == "Ganador" else ""), pct(o["p"]),
                                      " a %.2f" % o["decimal"] if o.get("decimal") else "") for o in L["predicciones"])


def mejor_de_los_dos(rec, picks):
    """Una frase: cual de los dos y por que. Si falta uno, que falta."""
    if len(picks) < 2:
        m = rec.get("modelo") or {}
        if picks and not picks[0]["mercado"].startswith("Total"):
            t = m.get("total") or ((m.get("x_home") or 0) + (m.get("x_away") or 0))
            return "Total: todavía no hay línea%s; el pick del total sale con ella." % ("; nuestro modelo espera %.1f: si la línea sale más alta va el Under y si sale más baja, el Over" % t if t else "")
        return "Moneyline: todavía sin probabilidad para este partido." if picks else None
    a, b = picks
    por = []
    if a["nivel"] == "selecto":
        por.append("llega a 60 % y paga 1.80 o más")
    elif a["nivel"] == "oficial" and b["nivel"] != "oficial":
        por.append("es de la lista oficial")
    if abs(a["p"] - b["p"]) >= 0.0005:
        por.append("%s probable: %s contra %s" % ("es más" if a["p"] > b["p"] else "aunque es menos", pct(a["p"]), pct(b["p"])))
    if b["decimal"] and b["decimal"] < CUOTA_PISO:
        por.append("el otro paga muy poco (%.2f)" % b["decimal"])
    elif b.get("ref_ml") and b["ref_ml"]["decimal"] < CUOTA_PISO:
        por.append("el otro paga muy poco (%.2f el %s)" % (b["ref_ml"]["decimal"], b["ref_ml"]["de"]))
    elif not b["decimal"] and b["p"] > P_SIN_MOMIO:
        por.append("el otro va a pagar muy poco")
    if b.get("linea_modelo") and not a.get("linea_modelo"):
        por.append("la línea del otro todavía no la cotiza una casa")
    if b["fuente"] == "tasa" and a["fuente"] != "tasa":
        por.append("el otro solo tiene el promedio de la liga")
    if a["ev"] is not None and b["ev"] is not None and (abs(a["ev"] - b["ev"]) >= 0.001 or not por):
        por.append("valor esperado %+.1f %% contra %+.1f %%" % (100 * a["ev"], 100 * b["ev"]))
    t = "**El mejor de los dos: %s.** %s." % (a["pick"], "; ".join(por)[:1].upper() + "; ".join(por)[1:])
    if a["ev"] is not None and a["ev"] < 0:
        t += " A su momio de hoy no conviene: solo desde %.2f." % a["cuota_min"]
    elif a["p"] < P_SEGUNDO:
        t += " Es casi un volado."
    return t


def texto_pick(k):
    precio = "sin momio todavía" if k["decimal"] is None else "momio %.2f (%+d)%s, EV %+.1f %%" % (
        k["decimal"], k["cuota"], " en %s" % k["casa"] if k.get("casa") else "", 100 * k["ev"])
    return "**%s**: %s de probabilidad, %s. Conviene desde %.2f (%+d). Monto: %s." % (
        k["pick"], pct(k["p"]), precio, k["cuota_min"], k["cuota_min_americana"], k["stake"]) + (
        " Línea del %s, la última de la serie: si hoy sale otra, la probabilidad cambia." % k["linea_de"] if k.get("linea_de") else
        " En el juego del %s pagó %.2f." % (k["ref_ml"]["de"], k["ref_ml"]["decimal"]) if k.get("ref_ml") else
        " La línea es la de nuestro modelo, todavía no la cotiza una casa." if k.get("linea_modelo") else "")


def texto(rec, dec, preds, picks, marc, considera, selecto=None):
    """El analisis completo de un partido, en Markdown. Se entrega tal cual."""
    a, h, m = _nom(rec, "away"), _nom(rec, "home"), rec.get("modelo") or {}
    L = ["### %s @ %s" % (a, h), "%s, %s h CDMX%s" % (rec["fecha"], (rec.get("hora") or "sin hora")[:5], " · %s" % rec["estadio"] if rec.get("estadio") else ""), ""]
    for k in picks:
        L.append("- Pick %d, %s%s: %s%s" % (k["n"], "total" if k["mercado"].startswith("Total") else "moneyline", " (lista oficial)" if k["nivel"] == "oficial" else "", estrella(k), texto_pick(k)))
    mj = mejor_de_los_dos(rec, picks)
    if mj:
        L.append("- " + mj)
    if not picks:
        L.append("- Pick: pendiente, todavía no hay modelo ni momio.")
    if considera:
        L.append("- Solo como consideración: %s." % considera)
    L += ["", "**Predicciones**"]
    if marc:
        L.append("- Marcador esperado: %s %.1f, %s %.1f (total %.1f)" % (a, marc["away"], h, marc["home"], marc["total"]))
    for o in preds:
        L.append("- %s: %s, %s (%s)" % ({"Spread": "Hándicap", "Goles": "Goles por equipo", "Carreras": "Carreras por equipo"}.get(o["mercado"].split()[0], o["mercado"].split()[0]),
                                       o["texto"], pct(o["p"]), FUENTE.get(o["fuente"], o["fuente"])))
    if m.get("p_home") is not None:
        l = max(("home", "away", "draw"), key=lambda z: m.get("p_" + z) or 0)
        t = "- Nuestro modelo sin mirar a la casa: %s %s" % ("empate" if l == "draw" else _nom(rec, l), pct(m["p_" + l]))
        if m.get("x_home") is not None and m.get("x_away") is not None:
            t += ", marcador %.1f a %.1f (visita, local)" % (m["x_away"], m["x_home"])
        L.append(t + ". Es referencia, no otro pick.")
    L += ["", "**Análisis**"]
    q = _quien_abre(rec, selecto)
    if q: L.append("- " + q)
    L += ["- " + _forma(rec, "away"), "- " + _forma(rec, "home")]
    H = rec.get("h2h_datos") or {}
    if H.get("partidos"):
        L.append("- Entre ellos: %s ganó %s de %s." % (h, H.get("gana_a"), H["partidos"]))
    b = _bajas(rec)
    if b: L.append("- Bajas. %s." % ". ".join(b))
    c = rec.get("clima") or {}
    if c.get("temp_c") is not None and not c.get("techado"):
        L.append("- Clima: %.0f °C, viento %.0f km/h, lluvia %.0f %%." % (c["temp_c"], c.get("viento_kmh") or 0, c.get("prob_lluvia") or 0))
    mk = _mercado(rec, dec)
    if mk: L.append("- Mercado: %s." % "; ".join(mk))
    L += ["- Ángulos. " + x for x in _angulos(rec, dec)]
    for k in picks:
        si, no = _razones(rec, dec, k, marc)
        L += ["", "**Por qué %s**" % k["pick"], "- A favor: %s." % ("; ".join(si) or "solo la probabilidad de la lectura"), "- En contra: %s." % ("; ".join(no) or "nada medido")]
    return "\n".join(L)


def leer(rec, dec, selecto=None, oficiales=()):
    preds = predicciones(rec, selecto, dec)
    picks, considera = elegir(rec, preds, selecto, oficiales)
    marc = marcador(rec, preds, selecto)
    return {"liga": rec["liga"], "id": str(rec["id"]), "fecha": rec["fecha"], "hora": (rec.get("hora") or "")[:5], "home": _nom(rec, "home"),
            "away": _nom(rec, "away"), "marcador": marc, "predicciones": preds, "picks": picks, "consideracion": considera,
            "selecto_estado": (selecto or {}).get("estado"), "angulos_v": ANGULOS_V, "texto": texto(rec, dec, preds, picks, marc, considera, selecto)}
