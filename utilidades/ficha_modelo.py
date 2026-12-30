# -*- coding: utf-8 -*-
"""Ficha de una vista: hacia donde apunta el modelo, sin pick, momio, valor esperado ni monto.

    python utilidades/ficha_modelo.py --liga lmp                       # una por juego y la vista del dia
    python utilidades/ficha_modelo.py "tomateros"
    python utilidades/ficha_modelo.py --liga lmp --novedades nov.json  # abridores de prensa

Todo sale de la lectura unica (salida/lectura.json) y de la curva de carreras del modelo LMP (modelo.total_bayes en proximos.json). No calcula
probabilidades. nov.json: {"<id>": {"visita": "abridor", "local": "abridor", "nota": "...", "omitir": ["angulo tal como viene en la lectura"]}}.
"""
import argparse, datetime as dt, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ficha_partido as F
from ficha_partido import e, pct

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


def balanza(L, g, chica=False):
    """De 50 (parejo) hacia cada equipo. La marca va del lado al que apunta."""
    x = min(1.0, (g["p"] - 0.5) / 0.3)                       # el extremo es 80 %
    izq = 50 - 50 * x if g["lado"] == "away" else 50
    c = g["lado"][0]
    return ('<div class="bal%s"><div class="via"><i class="%s" style="left:%.1f%%;width:%.1f%%"></i><u style="left:%.1f%%" class="%s"></u></div>%s</div>' % (
        " ch" if chica else "", c, izq, 50 * x, 50 - 50 * x if c == "a" else 50 + 50 * x, c,
        "" if chica else '<div class="ext"><span>%s</span><span>Parejo</span><span>%s</span></div>' % (e(corto(L["away"])), e(corto(L["home"])))))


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


def carreras(c):
    o, u = giro(c)
    i = next((n for n, (k, _) in enumerate(c) if k == u), len(c))
    ini = max(0, min(i - 3, len(c) - 6))
    f = []
    for k, v in c[ini:ini + 6]:
        over = v >= .5
        p = v if over else 1 - v
        al = max(3, 56 * (p - .5) / .3)
        f.append('<div class="col"><div class="arr">%s</div><b>%g</b><div class="aba">%s</div></div>' % (
            "<span>%.0f %%</span><i style='height:%.0fpx'></i>" % (100 * p, al) if over else "", k, "" if over else "<i style='height:%.0fpx'></i><span>%.0f %%</span>" % (al, 100 * p)))
    return '<div class="cur"><div class="ej"><span>Over</span><span>Línea</span><span>Under</span></div>%s</div>' % "".join(f)


def empujes(L, P, omitir):
    out = []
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
        li = "".join("<li><span>%s</span><b>+%.1f</b></li>" % (e(n), v) for n, v in xs[:3])
        mas = len(xs) - 3
        out.append('<div><h3><i class="p %s"></i>%s</h3><ul>%s</ul>%s</div>' % (l[0], e(corto(L[l])), li or "<li><span>Ninguno activo</span></li>",
                                                                         "<small>y %d más, menores</small>" % mas if mas > 0 else ""))
    return '<div class="dos emp">%s</div>' % "".join(out)


def otras(L):
    f = []
    for o in L["predicciones"]:
        t = o["mercado"].split()[0]
        if t in ("Ganador",) or o["fuente"] == "tasa":
            continue
        f.append("<li><span>%s</span><b>%s</b></li>" % (e(o["texto"]), pct(o["p"], 0)))
    liga = [o for o in L["predicciones"] if o["fuente"] == "tasa"]
    return "".join(f), liga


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
    filas, liga = otras(L)
    omitir = set(nov.get("omitir") or [])
    if "sin anunciar" in P["lineas"].get("Abridores", ""):        # esos angulos salen de un abridor proyectado, no del anunciado
        omitir |= {n for _, n, _ in P["ang"] if "abridor" in n}
    s = [cabeza(L, "%s, %s h CDMX" % (F.fecha_txt(L["fecha"]).capitalize(), e(L["hora"]))),
         '<p class="juego">%s en %s</p>' % (e(L["away"]), e(L["home"])),
         '<div class="hero"><div><small>El modelo apunta a</small><h1>%s</h1></div><b class="num">%.0f<em>%%</em></b><p>%s. Un juego así lo gana unas %.0f de cada 10 veces.</p>%s</div>' % (
             e(eq), 100 * p, fuerza(p), 10 * p, balanza(L, g))]
    if m:
        s.append('<section class="marc"><h2>Marcador esperado</h2><div><span><i class="p a"></i>%s</span><b>%.1f</b><b>%.1f</b><span>%s<i class="p h"></i></span></div></section>' % (
            e(corto(L["away"])), m["away"], m["home"], e(corto(L["home"]))))
    if c:
        s.append(F.seccion("Carreras: %s" % frase_giro(c), carreras(c), "Espera %.1f en total. Busca la línea de tu casa y lee hacia qué lado apunta." % (m or {}).get("total", 0)))
    if filas:
        s.append(F.seccion("Por equipo", '<ul class="tot">%s</ul>' % filas))
    s.append(F.seccion("Cómo llegan", F.forma(L, rec), "Últimos 10 juegos: arriba ganó, abajo perdió. El más nuevo está a la derecha."))
    s.append(F.seccion("Qué empuja a cada lado", empujes(L, P, omitir), "Los tres ángulos más fuertes de cada equipo, en puntos porcentuales. " + (
        "El de equipo frío contra caliente ya está dentro del %; los demás solo dan contexto." if any(n.startswith("frio contra caliente") for _, n, _ in P["ang"]) else "Dan contexto, no mueven el %.")))
    ab = [(l, nov.get(k)) for l, k in (("away", "visita"), ("home", "local"))]
    if any(x for _, x in ab):
        cu = "".join('<div><small>%s</small><b>%s</b></div>' % (e(corto(L[l])), e(x or "Sin anunciar")) for l, x in ab)
        s.append(F.seccion("Abridores anunciados en prensa", '<div class="dos abr">%s</div>' % cu, "El modelo todavía no los toma en cuenta." + (" " + e(nov["nota"]) if nov.get("nota") else "")))
    else:
        s.append(F.seccion("Abridores", "<p>Sin anunciar. %s</p>" % e(nov.get("nota") or "")))
    if liga:
        s.append('<p class="liga">%s: %s. Es el promedio de la liga, no distingue a estos equipos.</p>' % (
            "Además" , "; ".join("%s, %s" % (e(o["texto"]), pct(o["p"], 0)) for o in liga)))
    return documento("%s en %s" % (L["away"], L["home"]), "".join(s) + pie(L, gen))


def dia(xs, P, gen):
    xs = sorted(xs, key=lambda L: -ganador(L)["p"])
    f = []
    for L in xs:
        g, c, m = ganador(L), curva(P.get(L["id"]) or {}), L.get("marcador")
        cl = lambda l: ' class="fv"' if g["lado"] == l else ""
        f.append('<article><div class="lin"><div><p%s><i class="p a"></i>%s<b>%s</b></p><p%s><i class="p h"></i>%s<b>%s</b></p></div><strong>%.0f<em>%%</em></strong></div>%s'
                 '<p class="det"><span>%s h</span><span>%s</span><span>%s</span></p></article>' % (
                     cl("away"), e(L["away"]), "%.1f" % m["away"] if m else "", cl("home"), e(L["home"]), "%.1f" % m["home"] if m else "", 100 * g["p"], balanza(L, g, True),
                     e(L["hora"]), "%s: %s" % (fuerza(g["p"]), e(corto(L[g["lado"]]))), frase_giro(c)))
    s = cabeza(xs[0], F.fecha_txt(xs[0]["fecha"]).capitalize()) + ('<div class="tit"><h1>Hacia dónde apunta el modelo</h1><p class="nota">Del juego más cargado al más parejo. '
        'Junto a cada equipo, sus carreras esperadas; la barra sale del centro (parejo) hacia el favorito del modelo.</p></div>') + "".join(f)
    return documento("Vista del día", s + pie(xs[0], gen))


CSS = """
.juego{padding:14px 28px 0;font-size:15px;color:var(--soft)}
.hero{margin:12px 0 0;padding:20px 28px 20px;background:var(--ink);color:#fff;display:grid;grid-template-columns:1fr auto;column-gap:16px;align-items:end}.hero small{color:#cfc6c1;font-size:14px}.hero h1{font-size:44px;margin-top:4px}
.num,.tit h1,article strong{font-family:T,Tx,"Arial Narrow",sans-serif;font-weight:800;line-height:.86;font-variant-numeric:normal}.num{font-size:104px}.num em,article strong em{font-style:normal;font-size:.5em;margin-left:3px}.hero p{grid-column:1/-1;margin:16px 0 14px;font-size:15px}
.bal{grid-column:1/-1}.via{position:relative;height:12px;border-radius:6px;background:#4a423d}.via i{position:absolute;top:0;height:12px}.via::after{content:"";position:absolute;left:50%;top:-4px;height:20px;width:2px;margin-left:-1px;background:#fff}
.hero .via i.a{background:#fff}.via u{position:absolute;top:50%;width:20px;height:20px;border-radius:50%;transform:translate(-50%,-50%);background:var(--l);border:3px solid #fff}.hero u.a{background:var(--ink)}
.ext{display:grid;grid-template-columns:1fr auto 1fr;margin-top:10px;font-size:13px;color:#cfc6c1}.ext span:last-child{text-align:right}
.marc div{display:grid;grid-template-columns:1fr auto auto 1fr;gap:18px;align-items:center;font-size:15px}.marc b{font:800 54px/1 T,Tx,sans-serif}.marc b+b{border-left:2px solid var(--line);padding-left:18px}.marc span:last-child{text-align:right}.marc span:last-child .p{margin:0 0 0 7px}
.cur{display:grid;grid-template-columns:52px repeat(6,1fr);gap:6px;text-align:center}.ej{display:grid;grid-template-rows:80px 30px 80px;text-align:left;font-size:13px;color:var(--soft)}.ej span{align-self:center}.ej span:first-child{align-self:end}.ej span:last-child{align-self:start}
.col{display:grid;grid-template-rows:80px 30px 80px}.col b{align-self:center;font-size:16px}.arr{display:flex;flex-direction:column;justify-content:flex-end;gap:3px}.aba{display:flex;flex-direction:column;gap:3px}.col i{background:var(--ink);border-radius:4px 4px 0 0}.aba i{background:var(--gris);border-radius:0 0 4px 4px}.col span{font-size:13px}
.emp ul{list-style:none}.emp li{display:flex;justify-content:space-between;gap:8px;border-top:1px solid var(--line);padding:6px 0;font-size:13px;line-height:1.3}.emp{gap:24px}.emp small{display:block;border-top:1px solid var(--line);padding-top:6px}
.abr{gap:24px}.abr b{display:block;font-size:17px}.liga{padding:18px 28px 0;font-size:12.5px;color:var(--soft)}
.tit{padding:20px 28px 4px}.tit h1{font-size:44px;line-height:1;margin-bottom:8px}
article{margin:0 28px;padding:14px 0 13px;border-top:1px solid var(--line)}.lin{display:grid;grid-template-columns:1fr auto;gap:24px;align-items:center}.lin p{display:flex;align-items:baseline;font-size:16px;color:var(--soft);padding:2px 0}.lin p b{margin-left:auto;font-weight:400}.lin p.fv{color:var(--ink);font-weight:700}.lin p.fv b{font-weight:700}article strong{font-size:52px;min-width:84px;text-align:right}
.ch{margin:12px 0 9px}.ch .via{height:8px;background:#ece7e4}.ch .via i{height:8px}.ch .via::after{background:var(--ink);height:16px}.ch u{display:none}.det{display:flex;justify-content:space-between;gap:12px;font-size:13px}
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
