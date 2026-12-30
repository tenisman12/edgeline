# -*- coding: utf-8 -*-
"""Ficha de una vista: hacia donde apunta el modelo, sin pick, momio, valor esperado ni monto.

    python utilidades/ficha_modelo.py --liga lmp                       # una por juego y la vista del dia
    python utilidades/ficha_modelo.py "tomateros"
    python utilidades/ficha_modelo.py --liga lmp --novedades nov.json  # abridores de prensa

Todo sale de la lectura unica (salida/lectura.json) y de la curva de carreras del modelo LMP (modelo.total_bayes en proximos.json). No calcula
probabilidades. nov.json: {"<id>": {"visita": "abridor", "local": "abridor", "nota": "...", "omitir": ["angulo tal como viene en la lectura"]}}.
"""
import argparse, json, math, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ficha_partido as F
from ficha_partido import e, pct

BEISBOL = {"mlb", "lmp", "kbo", "npb", "lvbp", "lidom", "abl"}
NOMBRES = {"Caneros": "Cañeros", "Culiacan": "Culiacán", "Aguilas": "Águilas", "Obregon": "Obregón", "Mazatlan": "Mazatlán"}
# el mismo hecho contado con varios nombres: se ensena una vez
MISMO = [{"BARRIDA: el que va 2-0 en la serie, en el juego 3", "ANTI-BARRIDA: el que va 0-2 en la serie, en el juego 3", "evitar la barrida"},
         {"contra el abridor caliente (su equipo +3 o mas en sus aperturas)", "a favor del abridor caliente (su equipo +3 o mas en sus aperturas)"},
         {"revancha (perdio el ultimo cruce)", "perdio su ultimo juego"},
         {"underdog con mejor abridor por FIP", "favorito con peor abridor por FIP", "abridor con peor ERA pero mejor FIP que el rival"}]
TITULO = {0: "Evitar la barrida: va 0-2 en la serie", 1: "Abridor caliente"}


def corto(n):
    return n.split(" de ")[0]


def fuerza(p):
    return "Casi parejo" if p < .55 else "Ligera inclinación" if p < .60 else "Inclinación clara" if p < .65 else "Inclinación fuerte"


def ganador(L):
    return next(o for o in L["predicciones"] if o["mercado"] == "Ganador")


def estadio(L, g, ancho=484, chico=False):
    """100 asientos alrededor del campo: cada uno es una de 100 noches iguales; el color dice quien gana. Visita a la izquierda, local a la derecha."""
    n = {g["lado"]: round(100 * g["p"])}
    n["home" if g["lado"] == "away" else "away"] = 100 - n[g["lado"]]
    X, Y, radios = 242.0, 352.0, [244, 266, 288, 310, 332]            # home en (X, Y); se dibuja a 484 de ancho y se escala
    tot, puestos = float(sum(radios)), []
    cupos = [round(100 * r / tot) for r in radios]
    cupos[-1] += 100 - sum(cupos)
    for r, k in zip(radios, cupos):
        for q in range(k):
            t = math.radians(135 - 90 * (q + .5) / k)
            puestos.append((t, r))
    puestos.sort(key=lambda z: (-z[0], z[1]))
    pt = lambda r, gr: "%.1f %.1f" % (X + r * math.cos(math.radians(gr)), Y - r * math.sin(math.radians(gr)))
    sec = lambda r, c: '<path d="M%s %s L%s A%d %d 0 0 1 %s Z" fill="%s"/>' % (X, Y, pt(r, 135), r, r, pt(r, 45), c)
    o = []
    if L["liga"] in BEISBOL:
        o.append(sec(224, "#1f6b46"))
        o += ['<path d="M%s A%d %d 0 0 1 %s L%s A%d %d 0 0 0 %s Z" fill="#247a50"/>' % (pt(r, 135), r, r, pt(r, 45), pt(r - 21, 45), r - 21, r - 21, pt(r - 21, 135)) for r in (203, 161, 119)]
        o.append(sec(98, "#c26a3a"))
        d, b = 62, 62 * math.sqrt(2)
        o.append('<path d="M%s %s L%s L%s %s L%s Z" fill="#247a50"/>' % (X, Y - 8, pt(d, 45), X, Y - b + 8, pt(d, 135)))
        o += ['<path d="M%s %s L%s" stroke="#fff" stroke-width="2"/>' % (X, Y, pt(224, a)) for a in (45, 135)]
        o += ['<rect x="-5" y="-5" width="10" height="10" fill="#fff" transform="translate(%s) rotate(45)"/>' % c for c in (pt(d, 45).replace(" ", ","), pt(d, 135).replace(" ", ","), "%s,%s" % (X, Y - b))]
        o.append('<circle cx="%s" cy="%s" r="8" fill="#c26a3a"/><path d="M%s %s l7 -7 v-6 h-14 v6 Z" fill="#fff"/>' % (X, Y - b / 2, X, Y + 1))
    for q, (t, r) in enumerate(puestos):
        o.append('<circle cx="%.1f" cy="%.1f" r="8.4" class="%s"/>' % (X + r * math.cos(t), Y - r * math.sin(t), "sa" if q < n["away"] else "sh"))
    if not chico:
        for l, x, anc in (("away", 0, "start"), ("home", 484, "end")):
            o.append('<text x="%d" y="296" text-anchor="%s" class="gn%s">%d</text><text x="%d" y="322" text-anchor="%s" class="gt">%s</text>' % (
                x, anc, "" if l == g["lado"] else " pierde", n[l], x, anc, e(corto(L[l]))))
    return '<svg class="est" viewBox="0 0 484 %d">%s</svg>' % (358, "".join(o))


def curva(rec):
    b = ((rec.get("modelo") or {}).get("total_bayes")) or {}
    return sorted((float(k), v) for k, v in (b.get("p_over_por_linea") or {}).items()) if b.get("aplicado") else []


def giro(c):
    """(ultima linea en que apunta al Over, primera en que apunta al Under)."""
    ov, un = [k for k, v in c if v >= .5], [k for k, v in c if v < .5]
    return (max(ov) if ov else None), (min(un) if un else None)


def frase_giro(c):
    o, u = giro(c)
    return " y ".join(x for x in ("Over hasta %g" % o if o else "", "Under desde %g" % u if u else "") if x)


def pelotas(L, m):
    """Carreras esperadas como pelotas: 5.6 son cinco y un pedazo."""
    f = []
    for l in ("away", "home"):
        v, o = m[l], []
        for i in range(max(1, math.ceil(v))):
            parte = min(1.0, v - i)
            o.append('<svg viewBox="0 0 32 32" class="pel"><circle cx="16" cy="16" r="14.5" fill="none" stroke="#ddd6d2"/><g style="clip-path:inset(0 %.0f%% 0 0)">'
                     '<circle cx="16" cy="16" r="14.5" fill="#fff" stroke="#14110f" stroke-width="1.6"/>'
                     '<path d="M8 4.2 C13 10 13 22 8 27.8 M24 4.2 C19 10 19 22 24 27.8" fill="none" stroke="#e63c0c" stroke-width="1.7" stroke-dasharray="2.6 1.5"/></g></svg>' % (100 * (1 - parte)))
        f.append('<div class="fila"><span><i class="p %s"></i>%s</span><div class="pels">%s</div><b>%.1f</b></div>' % (l[0], e(corto(L[l])), "".join(o), v))
    return "".join(f)


def carreras(c):
    """Una columna por linea de la casa: abajo lo que da el Over, arriba lo que da el Under. Se lee el color que manda."""
    f = []
    for k, v in c:
        ov = v >= .5
        f.append('<div class="ln"><div class="tubo"><i class="un" style="height:%.1f%%">%s</i><i class="ov" style="height:%.1f%%">%s</i></div><b>%g</b></div>' % (
            100 * (1 - v), "" if ov else "%.0f" % (100 * (1 - v)), 100 * v, "%.0f" % (100 * v) if ov else "", k))
    return ('<p class="ley2"><span><i class="q ov"></i>Over</span><span><i class="q un"></i>Under</span><span class="mitad">Mitad y mitad</span></p><div class="tubos">%s</div>'
            '<p class="pieg">Línea de carreras de la casa</p>') % "".join(f)


def racha(L, rec):
    """Un circulo por juego: lleno gano, hueco perdio; el tamano es la diferencia de carreras."""
    out, J = [], {}
    for l in ("away", "home"):
        J[l] = [x["gf"] - x["ga"] for x in reversed((((rec.get("forma") or {}).get(l) or {}).get("ultimos10")) or []) if x.get("gf") is not None and x.get("ga") is not None]
    tope = max([1] + [abs(d) for l in J for d in J[l]])
    for l in ("away", "home"):
        if not J[l]:
            continue
        s = []
        for i, d in enumerate(J[l]):
            r, x = 5 + 17 * math.sqrt(abs(d) / tope), 24 + i * 48.4
            s.append('<circle cx="%.1f" cy="26" r="%.1f" class="%s%s"/><text x="%.1f" y="66" text-anchor="middle">%s</text>' % (
                x, r if d > 0 else r - 1.2, l[0], "" if d > 0 else " hueco", x, "%+d" % d if d else "0"))
        v = (((rec["forma"][l].get("ventanas") or {}).get("L10")) or {})
        out.append('<div class="rac"><p><i class="p %s"></i><b>%s</b> ganó %d de %d</p><svg viewBox="0 0 484 72">%s</svg></div>' % (l[0], e(corto(L[l])), v.get("w", 0), v.get("n", len(J[l])), "".join(s)))
    return "".join(out)


def empujes(L, P, omitir):
    """Jalon de cuerda: cada tramo es un angulo y su largo son sus puntos; abajo, los tres mas fuertes de cada lado."""
    X = {}
    for l in ("away", "home"):
        xs, vistos = [], set()
        for lado, n, v in sorted(P["ang"], key=lambda x: -x[2]):
            if lado != l or n in omitir:
                continue
            i = next((i for i, s in enumerate(MISMO) if n in s), None)
            if i is not None and i in vistos:
                continue
            vistos.add(i)
            xs.append((TITULO.get(i) or F.angulo(n), v))
        X[l] = xs
    tope = max([1] + [sum(v for _, v in X[l]) for l in X])
    tramo = lambda l: "".join('<i class="%s" style="width:%.2f%%"></i>' % (l[0], 100 * v / tope) for _, v in X[l] if v > 0)
    cu = '<div class="cuerda"><div class="iz">%s</div><div class="nudo"></div><div class="de">%s</div></div>' % (tramo("away"), tramo("home"))
    col = []
    for l in ("away", "home"):
        li = "".join("<li><span>%s</span><b>%.1f</b></li>" % (e(n), v) for n, v in X[l][:3])
        mas = len(X[l]) - 3
        col.append('<div><h3><i class="p %s"></i>%s</h3><ul>%s</ul>%s</div>' % (l[0], e(corto(L[l])), li or "<li><span>Ninguno activo</span></li>", "<small>y %d más, menores</small>" % mas if mas > 0 else ""))
    return cu + '<div class="dos emp">%s</div>' % "".join(col)


def documento(titulo, cuerpo):
    h = "<!DOCTYPE html><html lang=es-MX><meta charset=utf-8><title>%s</title><style>%s%s%s</style><body><main>%s</main></body></html>" % (
        e(titulo), F.tipografia(), F.CSS, CSS, cuerpo)
    for a, b in NOMBRES.items():
        h = re.sub(r"\b%s\b" % a, b, h)
    return h


def cabeza(L, texto):
    return '<header><b class="marca">Edgeline</b><span>%s</span><span>%s</span></header>' % (e(F.LIGAS.get(L["liga"], L["liga"].upper())), texto)


def pie(L, gen):
    est = "Lectura fija." if L.get("estado") == "fija" else "Lectura preliminar: puede moverse cuando entren abridores y momios."
    return "<footer><b>%s</b> Datos del %s CDMX. Son probabilidades, no garantizan el resultado.</footer>" % (est, e(gen.replace("T", " ")[:16]))


def pagina(L, rec, nov, gen):
    P, g, c, m = F.partes(L), ganador(L), curva(rec), L.get("marcador")
    p, eq = g["p"], L[g["lado"]] if g["lado"] in ("home", "away") else "Empate"
    omitir = set(nov.get("omitir") or [])
    if "sin anunciar" in P["lineas"].get("Abridores", ""):        # esos angulos salen de un abridor proyectado, no del anunciado
        omitir |= {n for _, n, _ in P["ang"] if "abridor" in n}
    s = [cabeza(L, "%s, %s h CDMX" % (F.fecha_txt(L["fecha"]).capitalize(), e(L["hora"]))),
         '<div class="hero"><small>%s en %s</small><h1>El modelo apunta a <em>%s</em></h1><p>%s: ganaría %.0f de 100 noches como esta. Cada asiento es una noche.</p>%s</div>' % (
             e(L["away"]), e(L["home"]), e(corto(eq)), fuerza(p), 100 * p, estadio(L, g))]
    if m:
        s.append(F.seccion("Carreras que espera de cada uno", pelotas(L, m)) if L["liga"] in BEISBOL and max(m["home"], m["away"]) <= 11 else
                 F.seccion("Marcador esperado", "<p class=gr2>%s <b>%.1f</b> · %s <b>%.1f</b></p>" % (e(corto(L["away"])), m["away"], e(corto(L["home"])), m["home"])))
    if c:
        s.append(F.seccion(frase_giro(c).replace(" y ", ", "), carreras(c), "Busca la línea de tu casa: el color que pasa de la mitad es el lado al que apunta, con su %%. El modelo espera %.1f carreras." % (m or {}).get("total", 0)))
    s.append(F.seccion("Cómo llegan", racha(L, rec), "Últimos 10 juegos, el más nuevo a la derecha. Lleno ganó, hueco perdió; más grande, más diferencia."))
    s.append(F.seccion("Ángulos a favor de cada uno", empujes(L, P, omitir), "Cada tramo es un ángulo, en puntos porcentuales. " + (
        "El de equipo frío contra caliente ya está dentro del %; los demás solo dan contexto." if any(n.startswith("frio contra caliente") for _, n, _ in P["ang"]) else "Dan contexto, no mueven el %.")))
    ab = [(l, nov.get(k)) for l, k in (("away", "visita"), ("home", "local"))]
    if any(x for _, x in ab):
        s.append(F.seccion("Duelo de abridores", '<div class="duelo">%s</div>' % '<em>contra</em>'.join(
            '<div><b>%s</b><small><i class="p %s"></i>%s</small></div>' % (e(x or "Sin anunciar"), l[0], e(corto(L[l]))) for l, x in ab),
            "Anunciados en prensa; el modelo todavía no los toma en cuenta." + (" " + e(nov["nota"]) if nov.get("nota") else "")))
    return documento("%s en %s" % (L["away"], L["home"]), "".join(s) + pie(L, gen))


def dia(xs, P, gen):
    xs = sorted(xs, key=lambda L: -ganador(L)["p"])
    f = []
    for L in xs:
        g, c, m = ganador(L), curva(P.get(L["id"]) or {}), L.get("marcador")
        f.append('<article><h2>%s <b>%.0f</b></h2>%s<p>%s<br>%s</p></article>' % (
            e(corto(L[g["lado"]])), 100 * g["p"], estadio(L, g, chico=True),
            '<i class="p sa2"></i>%s %s<br><i class="p h"></i>%s %s' % (e(corto(L["away"])), "%.1f" % m["away"] if m else "", e(corto(L["home"])), "%.1f" % m["home"] if m else ""),
            "%s h<br>%s" % (e(L["hora"]), frase_giro(c).replace(" y ", "<br>"))))
    f.append('<article class="guia"><h2>Cómo se lee</h2><p>Cada estadio son 100 noches iguales. El color con más asientos es a quien apunta el modelo.</p><p><i class="p sa2"></i>Visita, <i class="p h"></i>local, con sus carreras esperadas.</p>'
             '<p>Over y Under: hasta qué línea de carreras apunta a cada lado.</p></article>')
    s = cabeza(xs[0], F.fecha_txt(xs[0]["fecha"]).capitalize()) + '<div class="noche"><h1>¿De quién es la noche?</h1><div class="malla">%s</div></div>' % "".join(f)
    return documento("Vista del día", s + pie(xs[0], gen))


CSS = """
:root{--sa:#ffe9c9;--ov:#f5ad14;--un:#154a72}
.hero,.noche{background:#0f1a17;color:#fff;padding:22px 28px 24px}.hero small{color:#b9c6c0;font-size:14px}.hero h1{font-size:46px;margin:6px 0 10px;text-wrap:balance}.hero h1 em{font-style:normal;color:#ff6a3d}.hero>p{text-wrap:balance;font-size:15px;color:#dfe7e3;margin-bottom:18px}
.est{margin:0;overflow:visible}.sa{fill:var(--sa)}.sh{fill:#ff5a2b}.gn,.gt{fill:#fff}.gn{font:800 78px T,Tx,sans-serif}.gn.pierde{font-size:46px;fill:#b9c6c0}.gt{font:600 16px I,Ix,sans-serif}
.fila{display:grid;grid-template-columns:116px 1fr auto;align-items:center;gap:8px;padding:7px 0;font-size:15px}.pels{display:flex;gap:5px}.pel{width:36px;height:36px;margin:0;flex:none}.fila>b,.gr2 b{font:800 42px/1 T,Tx,sans-serif}
.ley2{margin-bottom:10px}.q{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:7px}.ov{background:var(--ov);color:var(--ink)}.un{background:var(--un);color:#fff}.mitad{margin-left:auto;color:var(--soft)}.mitad::before{content:"";display:inline-block;width:20px;border-top:2px dashed var(--ink);vertical-align:middle;margin-right:7px}
.tubos{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:4px;position:relative}.tubos::after{content:"";position:absolute;left:-6px;right:-6px;top:100px;border-top:2px dashed var(--ink)}.tubo{height:200px;display:flex;flex-direction:column;gap:2px;border-radius:8px;overflow:hidden}.tubo i{display:flex;justify-content:center;font:800 25px/1 T,Tx,sans-serif;padding:9px 0}.tubo .ov{align-items:flex-end}.ln b{display:block;text-align:center;margin-top:7px;font-size:15px}.pieg{text-align:center;color:var(--soft);font-size:12.5px;margin-top:2px}
.rac{margin-top:4px}.rac p{font-size:15px}.rac svg{margin:2px 0 8px;overflow:visible}.rac circle.a{fill:var(--ink);stroke:var(--ink)}.rac circle.h{fill:var(--red);stroke:var(--red)}.rac circle.hueco{fill:#fff;stroke-width:2.4}.rac text{font-size:13px;fill:var(--soft)}
.cuerda{display:grid;grid-template-columns:1fr 14px 1fr;align-items:center;margin:4px 0 16px}.cuerda>div{display:flex;gap:2px}.cuerda i{height:26px;border-radius:4px;min-width:2px}.cuerda .iz{flex-direction:row-reverse}.nudo{width:4px;height:44px;background:var(--gris);border-radius:2px;justify-self:center}
.emp ul{list-style:none}.emp li{display:flex;justify-content:space-between;gap:8px;border-top:1px solid var(--line);padding:6px 0;font-size:13px;line-height:1.3}.emp{gap:24px}.emp small{display:block;border-top:1px solid var(--line);padding-top:6px}
.duelo{display:grid;grid-template-columns:1fr auto 1fr;gap:14px;align-items:center}.duelo b{display:block;font:800 29px/1.05 T,Tx,sans-serif}.duelo em{font-style:normal;color:var(--soft);font-size:13px}.duelo small{display:block;margin-top:5px}.duelo div:last-child{text-align:right}
.noche h1{font-size:50px;margin-bottom:20px}.malla{display:grid;grid-template-columns:1fr 1fr;gap:28px 28px}article h2{display:flex;justify-content:space-between;align-items:baseline;font-size:29px;margin-bottom:8px}article h2 b{font-size:44px}article p{font-size:13.5px;margin-top:8px;color:#dfe7e3}.p.sa2{background:var(--sa)}.noche .p.h{background:#ff5a2b}.guia h2{display:block}.guia p{margin-top:10px}
"""


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("equipo", nargs="?"); a.add_argument("--liga"); a.add_argument("--fecha"); a.add_argument("--novedades")
    a.add_argument("--salida", default=str(F.RAIZ / "trabajo" / "fichas"))
    o = a.parse_args()
    if not (o.equipo or o.liga):
        a.error("di un equipo o una --liga")
    lec = F.leer("lectura.json")
    xs = F.buscar(lec, o.equipo, o.liga, o.fecha)
    P = {str(x["id"]): x for x in F.leer("proximos.json").get("partidos") or []}
    nov = json.loads(Path(o.novedades).read_text(encoding="utf-8")) if o.novedades else {}
    pre = "%s-%s-modelo" % (xs[0]["fecha"], xs[0]["liga"])
    if o.liga and len(xs) > 1:
        print(F.imagen(dia(xs, P, lec["generado"]), Path(o.salida) / (pre + "-00-vista-del-dia.png")))
    for L in xs:
        n = re.sub(r"[^a-z0-9]+", "-", F.plano("%s en %s" % (corto(L["away"]), corto(L["home"])))).strip("-")
        print(F.imagen(pagina(L, P.get(L["id"]) or {}, nov.get(L["id"]) or {}, lec["generado"]), Path(o.salida) / ("%s-%s.png" % (pre, n))))


if __name__ == "__main__":
    main()
