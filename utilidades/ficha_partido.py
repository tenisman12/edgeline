# -*- coding: utf-8 -*-
"""Ficha visual de un partido (imagen PNG), con la lectura unica tal cual.

    python utilidades/ficha_partido.py "capitals"             # el siguiente partido de ese equipo
    python utilidades/ficha_partido.py "capitals" --corta     # version de una pantalla
    python utilidades/ficha_partido.py "ravens" --salida C:\\fichas
    python utilidades/ficha_partido.py --liga lmp             # todos los de la liga en su fecha mas cercana
    python utilidades/ficha_partido.py --liga nhl --fecha 2026-12-30

No calcula ni elige nada: picks, probabilidades, marcador, angulos y razones salen de salida/lectura.json. Las graficas usan
salida/proximos.json (ultimos 10 juegos, osciladores, linea) y salida/picks_del_dia.json (boletos y dinero).
Solo libreria estandar; la imagen la toma Chrome, Chromium o Edge (variable EDGELINE_CHROME si no lo encuentra).
"""
import argparse, base64, datetime as dt, html, json, os, re, shutil, subprocess, sys, tempfile, unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FUENTES = Path(__file__).resolve().parent / "ficha_fuentes"
LIGAS = {"ncaamb": "NCAA basquetbol", "ncaafb": "NCAA futbol americano", "premier": "Premier League", "laliga": "LaLiga", "seriea": "Serie A",
         "bundesliga": "Bundesliga", "ligue1": "Ligue 1", "ligamx": "Liga MX", "champions": "Champions League", "liiga": "Liiga"}
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
FUENTE = {"casa": "línea de la casa sin comisión", "casa y angulos": "línea de la casa más ángulos", "modelo": "nuestro modelo",
          "recalibrado": "nuestro modelo recalibrado", "tasa": "promedio histórico de la liga", "modelo LMP": "modelo bayesiano de LMP"}
# nombres de angulos que en el archivo vienen abreviados. Neutros a proposito: el lado lo dice la barra.
ANGULOS = {
    "revancha (perdio el ultimo cruce)": "Revancha: perdió el último cruce",
    "conversion neta (PDO, BABIP, triples, perdidas)": "Suerte reciente al anotar y al recibir",
    "Pitagoras (record arriba de su diferencial)": "Récord contra su diferencia de anotación",
    "racha en dosis (el mas caliente)": "Racha: quién llega más caliente",
    "supera al modelo en sus ultimos 10": "Últimos 10 contra lo que esperaba el modelo",
    "dominio de tiros o yardas": "Dominio de tiros o yardas",
    "frio contra caliente (hacia el frio)": "Equipo frío contra equipo caliente",
    "persecucion: el modelo lo eligio, perdio y hoy lo vuelve a elegir": "El modelo lo eligió, perdió y hoy lo repite",
    "ventaja de ponches (pitcheo - bateo)": "Ventaja de ponches, pitcheo menos bateo",
    "ausencias (minutos de los que faltan)": "Ausencias: minutos de los que faltan",
    "BARRIDA: el que va 2-0 en la serie, en el juego 3": "Barrida: juego 3 de la serie, uno va 2-0",
    "ANTI-BARRIDA: el que va 0-2 en la serie, en el juego 3": "Antibarrida: va 0-2 en la serie, juego 3",
    "ultimo juego de serie (getaway)": "Último juego de la serie",
    "contra el abridor caliente (su equipo +3 o mas en sus aperturas)": "Contra el abridor caliente",
    "a favor del abridor caliente (su equipo +3 o mas en sus aperturas)": "A favor del abridor caliente",
    "contra el abridor suertudo (su FIP 1.5+ peor que su ERA)": "Contra el abridor con suerte (FIP peor que ERA)",
    "RESACA: contra el equipo que viene de ganar por 7+": "Resaca: el rival viene de ganar por 7+",
    "sandwich": "Juego sándwich, entre dos rivales fuertes",
    "mirando adelante": "Mirando adelante, al siguiente rival",
}
ACENTOS = {"dia": "día", "dias": "días", "ultimo": "último", "ultimos": "últimos", "perdio": "perdió", "mas": "más", "prorroga": "prórroga",
           "anotacion": "anotación", "conversion": "conversión", "fisico": "físico", "bajon": "bajón", "debil": "débil", "sequia": "sequía",
           "record": "récord", "frios": "fríos", "frio": "frío", "FAV": "favorito", "CORTO": "corto", "INFLADO": "inflado", "REBOTE": "Rebote", "PAREJO": "Parejo"}
BAJAS = {"Day-To-Day": "día a día", "Injured Reserve": "lista de lesionados", "Out": "fuera", "Questionable": "en duda", "Doubtful": "muy en duda",
         "Probable": "probable", "Suspension": "suspendido"}
OSC = [("forma", "Resultados", "gana más"), ("ataque", "Ataque", "anota más"), ("defensa", "Defensa", "recibe menos")]


def e(x):
    return html.escape(str(x))


def plano(s):
    return "".join(c for c in unicodedata.normalize("NFD", str(s).lower()) if unicodedata.category(c) != "Mn")


def pct(p, d=1):
    return "%.*f %%" % (d, 100 * p)


def leer(nombre):
    p = RAIZ / "salida" / nombre
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def angulo(n):
    if n in ANGULOS:
        return ANGULOS[n]
    n = re.sub(r" \((cuenta|suma|suma/10|local)\)$", "", n)
    n = re.sub(r"[A-Za-z]+", lambda m: ACENTOS.get(m[0], m[0]), n)
    return n[0].upper() + n[1:]


def fecha_txt(f):
    d = dt.date.fromisoformat(f)
    return "%s %d de %s" % (DIAS[d.weekday()], d.day, MESES[d.month - 1])


# ------------------------------------------------------------------ lo que ya trae el texto de la lectura
def partes(L):
    """Angulos, razones y renglones del analisis, tal como quedaron escritos (una lectura fija no cambia aunque la linea se mueva)."""
    r = {"ang": [], "tot": [], "capa": None, "razones": {}, "lineas": {}, "aviso": None}
    k = None
    for l in L["texto"].split("\n"):
        m = re.match(r"\*\*Por qué (.+)\*\*$", l)
        if m:
            k = r["razones"].setdefault(m[1], {})
        elif l.startswith("- A favor: ") and k is not None:
            k["si"] = l[11:].rstrip(".")
        elif l.startswith("- En contra: ") and k is not None:
            k["no"] = l[13:].rstrip(".")
        elif l.startswith(("Aviso de datos", "**EN REVISIÓN")):
            r["aviso"] = l.replace("**", "")
        elif l.startswith("- Ángulos. "):
            c = l[11:]
            for lado in ("home", "away"):
                ini = "A favor de %s: " % L[lado]
                if c.startswith(ini):
                    for x in c[len(ini):].rstrip(".").split("; "):
                        m = re.match(r"(.*) \(([\d.]+) pp\)$", x)
                        if m:
                            r["ang"].append((lado, m[1], float(m[2])))
            if c.startswith("Del total: "):
                for x in c[11:].rstrip(".").split("; "):
                    m = re.match(r"(.*) \(([-+][\d.]+) ?([^()]*)\)$", x)
                    if m:
                        r["tot"].append((m[1], float(m[2]), m[3]))
            elif c.startswith("Del total, ya"):
                r["capa"] = c.rstrip(".")
        else:
            m = re.match(r"- (Porteros|Abridores|Quarterbacks|Entre ellos|Clima|Mercado|Bajas)[:.] (.*)$", l)
            if m:
                r["lineas"][m[1]] = re.sub(r"\(([^()]+)\)", lambda x: "(%s)" % BAJAS.get(x[1], x[1]), m[2]) if m[1] == "Bajas" else re.sub(r"-0 °C", "0 °C", m[2])
    return r


# ------------------------------------------------------------------ piezas
def seccion(titulo, cuerpo, nota=""):
    return "<section><h2>%s</h2>%s%s</section>" % (e(titulo), '<p class="nota">%s</p>' % nota if nota else "", cuerpo) if cuerpo else ""


def barra(nombre, a, h, d=0.0):
    """Reparto visita / (empate) / local en un renglon."""
    t = a + h + d
    s = ['<i class="%s" style="flex:%.4f"></i>' % (c, v / t) for c, v in (("a", a), ("d", d), ("h", h)) if v > 0]
    return ('<div class="rep"><span>%s</span><b>%.0f</b><div class="br">%s</div><b>%.0f</b></div>' % (e(nombre), 100 * a / t, "".join(s), 100 * h / t))


def quien_cree(L, rec, dec):
    out, m = [], rec.get("modelo") or {}
    if m.get("p_home") is not None and m.get("p_away") is not None:
        out.append(barra("Nuestro modelo", m["p_away"], m["p_home"], m.get("p_draw") or 0))
    q = {x["lado"]: x["p_mercado"] for x in rec.get("mercados") or [] if x["mercado"] == "Ganador" and x.get("p_mercado")}
    if "home" in q and "away" in q:
        out.append(barra("Las casas, hoy", q["away"], q["home"], q.get("draw") or 0))
    ml = (((dec.get("publico") or {}).get("splits")) or {}).get("ml") or {}
    for k, n in (("tickets_home", "Boletos del público"), ("money_home", "Dinero apostado")):
        if ml.get(k) not in (None, 0, 100):
            out.append(barra(n, 100 - ml[k], ml[k]))
    return "".join(out) if len(out) >= 2 else ""


def forma(L, rec):
    F, out, tope = rec.get("forma") or {}, [], 1
    J = {}
    for l in ("away", "home"):
        J[l] = [x for x in reversed(((F.get(l) or {}).get("ultimos10")) or []) if x.get("gf") is not None and x.get("ga") is not None]
        tope = max([tope] + [abs(x["gf"] - x["ga"]) for x in J[l]])
    for l in ("away", "home"):
        if not J[l]:
            continue
        v = ((F[l].get("ventanas") or {}).get("L10")) or {}
        W, paso, med = 236, 236 / 10.0, 42
        s = ['<line x1="0" x2="%d" y1="%d" y2="%d" class="eje"/>' % (W, med, med)]
        for i, x in enumerate(J[l]):
            d = x["gf"] - x["ga"]
            al = max(3, 38 * abs(d) / tope)
            s.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="2" class="%s%s"/>' % (
                i * paso + 3, med - al if d > 0 else med if d < 0 else med - 1.5, paso - 6, al, l[0], "" if d > 0 else " baja"))
        rec_ = "%d-%d" % (v.get("w", 0), v.get("l", 0)) if not v.get("d") else "Ganó %d, empató %d, perdió %d" % (v["w"], v["d"], v["l"])
        out.append('<div class="fm"><h3><i class="p %s"></i>%s</h3><svg viewBox="0 0 %d 84">%s</svg><p><b>%s</b> · anota %.1f, recibe %.1f</p></div>' % (
            l[0], e(L[l]), W, "".join(s), rec_, v.get("gf") or 0, v.get("ga") or 0))
    return '<div class="dos">%s</div>' % "".join(out) if out else ""


def osciladores(L, rec):
    F, filas = rec.get("forma") or {}, []
    O = {l: ((F.get(l) or {}).get("osciladores")) or {} for l in ("away", "home")}
    if not any(O[l].get(k) for l in O for k, _, _ in OSC):
        return ""
    tope = max([0.6] + [abs(O[l].get(k) or 0) for l in O for k, _, _ in OSC])
    for k, n, bien in OSC:
        s = []
        for l in ("away", "home"):
            v = O[l].get(k)
            if v is None:
                continue
            x = -v if k == "defensa" else v      # a la derecha siempre es mejor
            s.append('<i class="pt %s" style="left:%.1f%%;top:%s"></i>' % (l[0], 50 + 48 * x / tope, "30%" if l == "away" else "70%"))
        filas.append('<div class="osc"><span>%s</span><div class="pista">%s</div><span>%s</span></div>' % (n, "".join(s), bien))
    pie = []
    for l in ("away", "home"):
        t = ((F.get(l) or {}).get("osciladores_tecnicos")) or {}
        z = [(O[l].get("tendencia") or "Estable").lower()]
        if t.get("rsi10") is not None:
            z.append("RSI de 10 juegos en %.0f" % t["rsi10"])
        pie.append('<p class="ley"><i class="p %s"></i>%s: %s</p>' % (l[0], e(L[l]), ", ".join(z)))
    return "".join(filas) + '<div class="pies">%s</div>' % "".join(pie)


def angulos(L, P):
    if not P["ang"]:
        return ""
    xs = sorted(P["ang"], key=lambda x: -x[2])
    tope = max(max(x[2] for x in xs), 1)
    f = []
    for lado, n, v in xs:
        b = '<i class="%s" style="width:%.1f%%"></i>' % (lado[0], max(2, 74 * v / tope))
        num = "<small>%.1f</small>" % v
        f.append('<div class="ang"><div class="iz">%s</div><div class="de">%s</div><span>%s</span></div>' % (
            num + b if lado == "away" else "", b + num if lado == "home" else "", e(angulo(n))))
    return ('<p class="ley2"><span><i class="p a"></i>%s</span><span><i class="p h"></i>%s</span></p>' % (e(L["away"]), e(L["home"]))) + "".join(f)


def bloque_pick(L, P, k, con_n):
    r = P["razones"].get(k["pick"]) or {}
    est = "" if k.get("nivel") != "selecto" else "★★ " if k.get("fuerte") else "★ "
    mom = "Pendiente" if k.get("decimal") is None else "%.2f (%+d)" % (k["decimal"], k["cuota"])
    ev = "sin dato" if k.get("ev") is None else "%+.1f %%" % (100 * k["ev"])
    rev = '<p class="rev">En revisión, no jugar todavía: %s.</p>' % e("; ".join(k["en_revision"])) if k.get("en_revision") else ""
    raz = "".join('<li class="%s"><b>%s</b> %s.</li>' % (c, t, e(x[0].upper() + x[1:])) for c, t in (("si", "A favor."), ("no", "En contra.")) for x in [r.get(c)] if x)
    return ('<div class="pick"><small>%s</small><h2>%s%s</h2>%s<div class="cif"><div><b>%s</b>probabilidad</div><div><b>%s</b>%s</div><div><b>%.2f</b>jugar desde</div>'
            '<div><b>%s</b>valor esperado</div></div><ul>%s</ul><p class="mon">Monto: %s</p></div>') % (
        ("Pick %d" % k["n"] if con_n else "El pick") + ("" if L.get("estado") == "fija" else ", lectura preliminar"), est, e(k["pick"]), rev, pct(k["p"]), mom.replace(" (", "<em> (") + ("</em>" if "(" in mom else ""),
        "momio" + (" en " + e(k["casa"]) if k.get("casa") else ""), k["cuota_min"], ev, raz, e(k["stake"]))


def mercados(L):
    NOM = {"Spread": "Hándicap", "Goles": "Goles por equipo", "Carreras": "Carreras por equipo"}
    f = []
    for o in L["predicciones"]:
        t = o["mercado"].split()[0]
        f.append("<tr><td>%s</td><td><b>%s</b><small>%s</small></td><td class=n>%s</td><td class=n>%s</td></tr>" % (
            NOM.get(t, t), e(o["texto"]), e(FUENTE.get(o["fuente"], o["fuente"])), pct(o["p"]), "%.2f" % o["decimal"] if o.get("decimal") else "sin momio"))
    return "<table><tr><th>Mercado<th>Lectura<th class=n>Prob.<th class=n>Momio</tr>%s</table>" % "".join(f)


def tipografia():
    return "".join("@font-face{font-family:%s;font-weight:%s;src:url(data:font/woff2;base64,%s)}" % (n, w, base64.b64encode((FUENTES / a).read_bytes()).decode())
                   for n, w, a in (("T", "800", "titulos.woff2"), ("Tx", "800", "titulos-ext.woff2"), ("I", "400 700", "texto.woff2"), ("Ix", "400 700", "texto-ext.woff2")))


def pagina(L, rec, dec, corta=False):
    P, m = partes(L), rec.get("modelo") or {}
    marc, gan = L.get("marcador"), next((o for o in L["predicciones"] if o["mercado"] == "Ganador"), None)
    eq = []
    for l, sede in (("away", "Visita"), ("home", "Local")):
        f = (rec.get("forma") or {}).get(l) or {}
        sub = [sede] + [x for x in ((f.get("record") or {}).get("temp"), f.get("racha") and "racha " + f["racha"]) if x]
        eq.append('<div class="eq %s"><h1%s>%s</h1><small>%s</small>%s</div>' % (l[0], ' class="lg"' if max(map(len, L[l].split())) > 11 else "", e(L[l]), " · ".join(sub),
                                                       '<b class="mk">%.1f</b>' % marc[l] if marc else ""))
    prob = ""
    if gan and gan["lado"] in ("home", "away"):
        g, o = gan["lado"], "away" if gan["lado"] == "home" else "home"
        emp = m.get("p_draw") is not None and rec.get("deporte") == "futbol"
        p = {g: gan["p"], o: 1 - gan["p"]}
        seg = "".join('<i class="%s" style="flex:%.4f"></i>' % ("d" if emp and l == o else l[0], p[l]) for l in ("away", "home"))
        et = {l: "%s gana" % L[l] if l == g else ("Empate o " if emp else "") + L[l] for l in p}
        prob = '<div class="prob"><div class="br gr">%s</div><div class="et"><span><b>%s</b> %s</span><span>%s <b>%s</b></span></div></div>' % (
            seg, pct(p["away"]), e(et["away"]), e(et["home"]), pct(p["home"]))
    lin = P["lineas"]
    tot = "".join("<li>%s <b>%+.2f</b></li>" % (e(angulo(n)), v) for n, v, _ in P["tot"])
    uni = next((u for _, _, u in P["tot"] if u), "puntos")
    datos = "".join("<dt>%s</dt><dd>%s</dd>" % (k, e(lin[k][0].upper() + lin[k][1:])) for k in ("Quarterbacks", "Porteros", "Abridores", "Bajas", "Entre ellos", "Clima", "Mercado") if k in lin)
    estado = "Lectura fija desde las %s" % L["escrita"][11:16] if L.get("estado") == "fija" and L.get("escrita") else "Lectura fija" if L.get("estado") == "fija" else "Lectura preliminar: se fija el día del partido, cuando haya momio"
    cuerpo = [
        '<header><b class="marca">Edgeline</b><span>%s</span><span>%s, %s h CDMX</span></header>' % (
            e(LIGAS.get(L["liga"], L["liga"].upper())), fecha_txt(L["fecha"]).capitalize(), e(L.get("hora") or "sin hora")),
        '<div class="cab">%s%s%s</div>' % ("".join(eq), '<p class="cap">Marcador esperado, total %.1f</p>' % marc["total"] if marc else "", prob),
        '<p class="aviso">%s</p>' % e(P["aviso"]) if P["aviso"] and not L.get("en_revision") else "",
        "".join(bloque_pick(L, P, k, len(L["picks"]) > 1) for k in L["picks"]),
        '<p class="cons"><b>Solo como consideración:</b> %s.</p>' % e(L["consideracion"]) if L.get("consideracion") else "",
        seccion("Todos los mercados", mercados(L)),
        seccion("Quién cree en quién", quien_cree(L, rec, dec), "Reparto de cada fuente en el ganador, en %." + (" En gris, el empate." if rec.get("deporte") == "futbol" else "")),
        seccion("Últimos 10 juegos", forma(L, rec), "Cada barra es un juego, del más viejo al más nuevo. Arriba ganó, abajo perdió%s; el alto es la diferencia." % (", en la línea empató" if any(((((rec.get("forma") or {}).get(l) or {}).get("ventanas") or {}).get("L10") or {}).get("d") for l in ("home", "away")) else "")),
        seccion("Cómo vienen contra su nivel normal", osciladores(L, rec), "Últimos 10 juegos contra los anteriores. El centro es su nivel; a la derecha está mejor, a la izquierda peor."),
        seccion("Ángulos del ganador", angulos(L, P), "Puntos porcentuales que empuja cada uno y hacia qué equipo. Dan contexto; el pick sale de la lectura."),
        seccion("Ángulos del total", ("<p class=capa>%s.</p>" % e(P["capa"]) if P["capa"] else "") + ('<ul class="tot">%s</ul>' % tot if tot else ""), "Cuánto subiría o bajaría el total, en %s." % e(uni) if tot else ""),
        seccion("Lo que hay que saber", "<dl>%s</dl>" % datos if datos else ""),
        "<footer><b>%s.</b> Datos del %s. Análisis de Edgeline: son probabilidades, no garantizan el resultado.</footer>" % (estado, e((rec.get("_generado") or "").replace("T", " ")[:16] + " CDMX")),
    ]
    if corta:       # encabezado, picks, quien cree en quien, ultimos 10 y pie
        cuerpo = cuerpo[:5] + cuerpo[6:8] + cuerpo[-1:]
    return "<!DOCTYPE html><html lang=es-MX><meta charset=utf-8><title>%s</title><style>%s%s</style><body><main>%s</main></body></html>" % (
        e("%s @ %s" % (L["away"], L["home"])), tipografia(), CSS, "".join(cuerpo))


CSS = """
:root{--ink:#14110f;--red:#e63c0c;--soft:#5d5652;--line:#ddd6d2;--gris:#b5aca7;--v:var(--ink);--l:var(--red)}
*{box-sizing:border-box;margin:0;padding:0}body{background:#fff;color:var(--ink);font:14px/1.45 I,Ix,Inter,sans-serif;width:540px;font-variant-numeric:tabular-nums}
h1,h2,.marca,.mk,.cif b{font-family:T,Tx,"Arial Narrow",sans-serif;font-weight:800;line-height:1.02}
small{font-size:12.5px;color:var(--soft)}
header{display:flex;gap:14px;align-items:baseline;padding:14px 28px;border-bottom:3px solid var(--ink);font-size:13px}.marca{font-size:25px;color:#d5360a;margin-right:auto}
.cab{display:grid;grid-template-columns:1fr 1fr;padding:20px 28px 22px;column-gap:24px}.eq{display:grid;grid-template-rows:1fr auto auto}.eq.h{text-align:right}
h1{font-size:35px;text-wrap:balance}h1.lg{font-size:29px}.eq small{margin-top:6px}.mk{font-size:76px;margin-top:10px}.cap{grid-column:1/-1;text-align:center;color:var(--soft);font-size:12.5px;margin-top:-4px}
i{display:block}.br{display:flex;gap:2px;height:14px}.br i{border-radius:3px}.gr{height:22px}i.a,.p.a{background:var(--v)}i.h,.p.h{background:var(--l)}i.d{background:var(--gris)}
.prob{grid-column:1/-1;margin-top:16px}.et{display:flex;justify-content:space-between;gap:16px;margin-top:7px}.et span:last-child{text-align:right}
.pick{background:var(--ink);color:#fff;padding:20px 28px 18px}.pick+.pick{border-top:1px solid #57504b}.pick small{color:#cfc6c1}.pick h2{font-size:38px;margin:2px 0 14px;text-wrap:balance}
.cif{display:grid;grid-template-columns:1fr 1.25fr 1fr 1fr;gap:14px;font-size:12.5px;color:#cfc6c1;line-height:1.3}.cif b{display:block;font-size:25px;color:#fff;margin-bottom:3px}.cif em{font-style:normal;font-size:17px}
.pick ul{list-style:none;margin:16px 0 12px}.pick li{margin-top:5px}.mon{font-weight:600}.rev{background:#fff;color:#a52400;font-weight:600;padding:8px 10px;margin-bottom:14px}
.aviso,.cons{padding:12px 28px;font-size:13px}.aviso{border-top:1px solid var(--line)}.cons{border-bottom:1px solid var(--line)}
section{padding:22px 28px 0}section h2{font-size:25px;margin-bottom:6px}.nota{color:var(--soft);font-size:12.5px;margin-bottom:12px}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:7px 10px 7px 0;border-top:1px solid var(--line);vertical-align:top}th{border:0;font-size:12.5px;color:var(--soft);font-weight:400;padding-top:0}td small{display:block}.n{text-align:right;padding-right:0;white-space:nowrap;padding-left:10px}td:first-child{color:var(--soft);width:92px}
.rep{display:grid;grid-template-columns:136px 26px 1fr 26px;gap:8px;align-items:center;padding:4px 0}.rep b:last-child{text-align:right}
.dos{display:grid;grid-template-columns:1fr 1fr;gap:12px}h3{font-size:14px;font-weight:600;margin-bottom:6px}.p{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:7px}svg{display:block;width:100%;margin-bottom:6px}.eje{stroke:var(--gris)}rect.a{fill:var(--v)}rect.h{fill:var(--l)}rect.baja{opacity:.42}
.osc{display:grid;grid-template-columns:84px 1fr 92px;gap:10px;align-items:center;height:34px}.osc span:last-child{color:var(--soft);font-size:12.5px}.pista{position:relative;height:28px;background:linear-gradient(var(--gris),var(--gris)) 50% 0/1.5px 100% no-repeat,linear-gradient(var(--line),var(--line)) 0 50%/100% 1px no-repeat}.pt{position:absolute;width:13px;height:13px;border-radius:50%;transform:translate(-50%,-50%);border:1.5px solid #fff}
.pies{margin-top:8px}
.ley2{display:flex;gap:20px;margin-bottom:8px}.ang{display:grid;grid-template-columns:104px 104px 1fr;align-items:center;min-height:23px;font-size:13px}.iz,.de{display:flex;align-items:center;gap:5px;height:23px}.iz{justify-content:flex-end;border-right:1px solid var(--gris)}.ang i{height:11px}.iz i{border-radius:3px 0 0 3px}.de i{border-radius:0 3px 3px 0}.ang span{padding-left:10px;line-height:1.25}
.capa{margin-bottom:10px}.tot{list-style:none}.tot li{display:flex;justify-content:space-between;border-top:1px solid var(--line);padding:5px 0}
dl{display:grid;grid-template-columns:96px 1fr;font-size:13.5px}dt,dd{border-top:1px solid var(--line);padding:7px 0}dt{color:var(--soft)}
footer{margin:22px 28px 0;padding:12px 0 20px;border-top:3px solid var(--ink);font-size:12.5px;color:var(--soft)}footer b{color:var(--ink)}
"""


# ------------------------------------------------------------------ imagen
def navegador():
    c = [os.environ.get("EDGELINE_CHROME")] + [shutil.which(x) for x in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge")]
    for b in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
        c += [str(Path(b) / x) for x in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")] if b else []
    return next((x for x in c if x and Path(x).exists()), None)


def imagen(texto, destino, ancho=540):
    nav = navegador()
    if not nav:
        raise SystemExit("No encontré Chrome ni Edge. Usa --html o define EDGELINE_CHROME.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        f = Path(t) / "ficha.html"
        f.write_text(texto.replace("</body>", "<script>document.fonts.ready.then(()=>document.body.dataset.alto=Math.ceil(document.querySelector('main').getBoundingClientRect().height))</script></body>"), encoding="utf-8")
        base = [nav, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--user-data-dir=" + str(Path(t) / "perfil"), "--virtual-time-budget=3000"]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            base.append("--no-sandbox")
        r = subprocess.run(base + ["--window-size=%d,1000" % ancho, "--dump-dom", f.as_uri()], capture_output=True, encoding="utf-8", timeout=90)
        m = re.search(r'data-alto="(\d+)"', r.stdout or "")
        if not m:
            raise SystemExit("El navegador no pudo abrir la ficha: " + (r.stderr or "")[-300:])
        destino.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(base + ["--force-device-scale-factor=2", "--window-size=%d,%s" % (ancho, m[1]), "--screenshot=" + str(destino.resolve()), f.as_uri()], capture_output=True, timeout=90, check=True)
    return destino


def buscar(lec, equipo, liga, fecha):
    """Partidos de la lectura que casan; sin fecha, los de la fecha mas cercana."""
    hoy = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).date().isoformat()
    xs = [x for x in lec.get("partidos") or [] if (not liga or x["liga"] == liga.lower()) and (x["fecha"] == fecha if fecha else x["fecha"] >= hoy)
          and (not equipo or plano(equipo) in plano(x["home"] + " | " + x["away"]))]
    if xs and not fecha:
        f = min(x["fecha"] for x in xs)
        xs = [x for x in xs if x["fecha"] == f]
    if not xs:
        raise SystemExit("Ese partido no está en la lectura (salida/lectura.json trae ayer, hoy y mañana).")
    return xs


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("equipo", nargs="?", help="parte del nombre de un equipo")
    a.add_argument("--liga"); a.add_argument("--fecha", help="AAAA-MM-DD")
    a.add_argument("--salida", default=str(RAIZ / "trabajo" / "fichas")); a.add_argument("--html", action="store_true", help="guarda la pagina en vez de la imagen")
    a.add_argument("--corta", action="store_true", help="solo marcador, picks, quién cree en quién y últimos 10")
    o = a.parse_args()
    if not (o.equipo or o.liga):
        a.error("di un equipo o una --liga")
    lec, prox = leer("lectura.json"), leer("proximos.json")
    xs = buscar(lec, o.equipo, o.liga, o.fecha)
    P = {str(x["id"]): x for x in prox.get("partidos") or []}
    D = {str(x["id"]): x for x in leer("picks_del_dia.json").get("partidos") or []}
    for L in xs:
        rec = dict(P.get(L["id"]) or {}, _generado=lec.get("generado"))
        t = pagina(L, rec, D.get(L["id"]) or {}, o.corta)
        n = re.sub(r"[^a-z0-9]+", "-", plano("%s %s %s en %s" % (L["fecha"], L["liga"], L["away"], L["home"]))).strip("-")
        d = Path(o.salida) / (n + ("-corta" if o.corta else "") + (".html" if o.html else ".png"))
        if o.html:
            d.parent.mkdir(parents=True, exist_ok=True); d.write_text(t, encoding="utf-8")
        else:
            imagen(t, d)
        print(d)


if __name__ == "__main__":
    main()
