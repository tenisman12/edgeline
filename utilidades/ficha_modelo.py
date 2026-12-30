# -*- coding: utf-8 -*-
"""Dashboard de un partido: todo lo que da el modelo en una imagen, sin elegir pick ni monto.

    python utilidades/ficha_modelo.py --liga lmp                       # uno por juego y el resumen del dia
    python utilidades/ficha_modelo.py "tomateros"
    python utilidades/ficha_modelo.py --liga lmp --novedades nov.json  # abridores de prensa

Probabilidades, marcador y angulos: la lectura unica (salida/lectura.json) y su ficha en proximos.json. No calcula probabilidades: el momio justo es 1/p.
Abridores y tendencia de la temporada: rama datos (trabajo/datos/datos, o --datos). Sin esos archivos la seccion no sale.
nov.json: {"<id>": {"visita": "abridor", "local": "abridor", "nota": "...", "omitir": ["angulo tal como viene en la lectura"]}}.
"""
import argparse, csv, io, json, math, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ficha_partido as F
import ficha_abridores as FA
from ficha_partido import e, pct

ANCHO = 900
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


def ganador(L):
    return next(o for o in L["predicciones"] if o["mercado"] == "Ganador")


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


LADOS = ("away", "home")
SIN = '<span class="sd">sin dato</span>'
num = lambda v, f="%.1f": SIN if v is None else re.sub(r"^[-+](0(\.0+)?)$", r"\1", f % v)
pc = lambda v, d=1: SIN if v is None else "%.*f %%" % (d, 100 * v)
punto = lambda l: '<i class="p %s"></i>' % l[0]


def amer(a):
    a = float(a)
    return "%+.0f" % a


def justo(p):
    d = math.ceil(100 / p - 1e-9) / 100
    return "%.2f <small>(%+.0f)</small>" % (d, 100 * (d - 1) if d >= 2 else -100 / (d - 1))


def leyenda(L):
    return '<p class="ley2">%s</p>' % "".join("<span>%s%s</span>" % (punto(l), e(corto(L[l]))) for l in LADOS)


def tablero(L, rec):
    """Marcador esperado, probabilidad de cada uno y datos de fuerza."""
    g, m, fo = ganador(L), L.get("marcador") or {}, rec.get("forma") or {}
    p = {g["lado"]: g["p"]}
    p["home" if g["lado"] == "away" else "away"] = 1 - g["p"]
    o = []
    for l in LADOS:
        f = fo.get(l) or {}
        pw = f.get("power") or {}
        d = [("Récord", (f.get("record") or {}).get("temp")), ("De visita" if l == "away" else "En casa", (f.get("record") or {}).get("visita" if l == "away" else "local")),
             ("Racha", f.get("racha")), ("ELO", "%.0f" % f["elo"] if f.get("elo") else None), ("Fuerza", "%s de %s" % (pw.get("rank"), pw.get("de")) if pw.get("rank") else None)]
        o.append('<div class="eqp %s"><h1>%s</h1><small>%s</small><dl>%s</dl></div>' % (l[0], e(corto(L[l])), "Visita" if l == "away" else "Local",
                 "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (k, e(str(v))) for k, v in d if v)))
    medio = '<div class="esp"><small>Marcador esperado</small><b>%.1f<em>a</em>%.1f</b><small>Total %.1f</small></div>' % (m["away"], m["home"], m["total"]) if m else ""
    return ('<div class="tab"><div class="tres">%s%s%s</div><div class="gana"><b>%.1f %%</b><div class="bg"><i class="a" style="width:%.2f%%"></i><i class="h" style="width:%.2f%%"></i><u></u></div><b>%.1f %%</b></div>'
            '<p class="gtx">Probabilidad de ganar. La marca es 50 %%.</p></div>') % (o[0], medio, o[1], 100 * p["away"], 100 * p["away"], 100 * p["home"], 100 * p["home"])


def momio_hoy(rec, merc, lado, linea):
    c = rec.get("cuotas") or {}
    k = {"Ganador": "ml_" + lado}.get(merc)
    if merc == "Total" and c.get("total") == linea:
        k = lado + "_odds"
    return amer(c[k]) if k and c.get(k) else '<span class="pend">Pendiente</span>'


FUENTE = {"modelo": "modelo", "recalibrado": "modelo recalibrado", "tasa": "histórico de la liga", "casa": "línea de la casa"}


def lineas(L, rec):
    """Cada mercado con sus dos lados: probabilidad publicada, la del modelo solo y el momio justo."""
    F_, uni = [], "Carreras" if L["liga"] in BEISBOL else "Goles"
    for x in rec.get("publicada") or []:
        k, lin = x["mercado"].split()[0], x["mercado"].split()[-1]
        rc = ((rec.get("modelo") or {}).get("recalibracion") or {}).get(x["mercado"].rsplit(" ", 1)[0] + " O/U") or {}
        if x.get("fuente") == "recalibrado" and rc.get("p_modelo") is not None:       # p_modelo viene ya recalibrada: aqui va la del modelo solo
            x = dict(x, p_modelo=rc["p_modelo"] if x["lado"] == "over" else 1 - rc["p_modelo"])
        otro = {"home": "away", "away": "home", "over": "under", "under": "over"}.get(x["lado"])
        for lado, p, pm in ((x["lado"], x["p"], x.get("p_modelo")), (otro, 1 - x["p"], None if x.get("p_modelo") is None else 1 - x["p_modelo"])):
            if k == "Ganador":
                n, gr = corto(L[lado]), "Ganador"
            elif k == "Spread":
                v = float(lin) if lado == x["lado"] else -float(lin)
                n, gr = "%s\u00a0%+g" % (corto(L[lado]), v), "Hándicap"
            elif k == "Total":
                n, gr = "%s %s" % (lado.capitalize(), lin), "Total"
            else:
                de = "home" if "local" in x["mercado"] else "away"
                n, gr = "%s %s" % (lado.capitalize(), lin), "%s de %s" % (uni, corto(L[de]))
            F_.append((gr, n, p, pm, FUENTE.get(x["fuente"], x["fuente"]), momio_hoy(rec, k, lado, lin), lado == x["lado"]))
    c = curva(rec)
    gi = [k for k in giro(c) if k] if c else []
    for k in gi if not any(f[0] == "Total" for f in F_) else []:
        v = dict(c)[k]
        n = "Over" if v >= .5 else "Under"
        F_.append(("Total", "%s %g" % (n, k), max(v, 1 - v), max(v, 1 - v), "modelo", '<span class="pend">Pendiente</span>', True))
    t, ant = [], None
    for gr, n, p, pm, fu, mo, si in F_:
        t.append('<tr class="%s%s"><td>%s</td><td>%s</td><td class="pb"><div><i style="width:%.1f%%"></i><u></u></div><b>%.1f %%</b></td><td class="n">%s</td><td class="n">%s</td><td class="n">%s</td><td>%s</td></tr>' % (
            "" if gr == ant else "gr ", "si" if si else "no", e(gr) if gr != ant else "", e(n), 100 * p, 100 * p, pc(pm), justo(p), mo, fu if gr != ant else ""))
        ant = gr
    return '<table class="lin"><tr><th>Mercado</th><th>Lado</th><th>Probabilidad</th><th class="n">Modelo solo</th><th class="n">Momio justo</th><th class="n">Momio hoy</th><th>De dónde sale</th></tr>%s</table>' % "".join(t) if t else ""


def cierre_ayer(L):
    """Ultimo cierre de Pinnacle entre estos dos equipos en los 3 dias anteriores, si fue a 9 entradas."""
    ruta = F.RAIZ / "salida" / "lmp_apertura_cierre.csv"
    if L["liga"] != "lmp" or not ruta.exists():
        return ""
    ini = lambda s: F.plano(s)[:8]
    xs = [r for r in csv.DictReader(io.open(ruta, encoding="utf-8-sig")) if ini(r["local"]) == ini(L["home"]) and ini(r["visita"]) == ini(L["away"]) and r["fecha_cdmx"] < L["fecha"]
          and int(L["fecha"][8:]) - int(r["fecha_cdmx"][8:]) in (1, 2, 3) and r["fecha_cdmx"][:7] == L["fecha"][:7] and r["ml_local_ci"] and "nning" not in r["local"]]
    if not xs:
        return ""
    r = xs[-1]
    return " Referencia, cierre de Pinnacle del %s: %s %s, %s %s, total %s." % (F.fecha_txt(r["fecha_cdmx"]), corto(L["away"]), amer(r["ml_visita_ci"]), corto(L["home"]), amer(r["ml_local_ci"]), r["total_ci"])


def modelos(L, rec):
    """Lo que dice cada modelo por separado: probabilidad del local y total."""
    mo, b = rec.get("modelo") or {}, {}
    mc = mo.get("motor_carreras") or {}
    try:
        b = next((x for x in F.leer("bayes_lmp.json")["partidos"] if "mlbapi-%s" % x["id"] == L["id"]), {}) if L["liga"] == "lmp" else {}
    except (OSError, SystemExit, KeyError):
        pass
    fl = lambda v: float(v) if v not in (None, "") else None
    X = [("Modelo principal", mo.get("p_home"), mo.get("total_modelo") or mo.get("total")), ("Motor de carreras", mc.get("p_home"), mc.get("total")), ("Modelo bayesiano", fl(b.get("p_local")), fl(b.get("total")))]
    X = [x for x in X if x[1] is not None]
    if len(X) < 2:
        return ""
    f = "".join('<div class="mod"><span>%s</span><div class="pis"><u></u><i class="pt %s" style="left:%.1f%%"></i></div><b>%.1f %%</b><b>%s</b></div>' % (
        n, "h" if p >= .5 else "a", 100 * (p - .2) / .6, 100 * max(p, 1 - p), num(t)) for n, p, t in ((n, round(p, 4), t) for n, p, t in X))
    return ('<div class="mod cabm"><span></span><div class="ext"><span>%s</span><span>50 %%</span><span>%s</span></div><small>Favorito</small><small>Total</small></div>%s' % (e(corto(L["away"])), e(corto(L["home"])), f))


OSC = [("forma", "Forma", 1), ("ataque", "Ataque", 1), ("defensa", "Defensa", -1), ("dif5", "Diferencia, últimos 5", 1)]


def osciladores(L, rec):
    fo = {l: (rec.get("forma") or {}).get(l) or {} for l in LADOS}
    z = {l: (fo[l].get("osciladores") or {}).get("z") or {} for l in LADOS}
    te = {l: fo[l].get("osciladores_tecnicos") or {} for l in LADOS}
    de = {l: fo[l].get("osciladores_detalle") or {} for l in LADOS}
    if not any(z.values()):
        return ""
    def pista(xs, lo, hi, cl, f):
        ps = {l: 100 * (min(max(v, lo), hi) - lo) / (hi - lo) for l, v in xs.items() if v is not None}
        w = '<em style="left:%.1f%%;width:%.1f%%"></em>' % (min(ps.values()), abs(ps["home"] - ps["away"])) if len(ps) == 2 else ""
        return '<div class="pis %s"><u></u>%s%s</div>%s' % (cl, w, "".join('<i class="pt %s" style="left:%.1f%%"></i>' % (l[0], ps[l]) for l in ps),
                "".join("<b>%s</b>" % (num(xs[l], f)) for l in LADOS))
    cab = '<div class="ren cab2"><span></span><div class="ext">%s</div>' + "".join("<small>%s</small>" % punto(l) for l in LADOS) + "</div>"
    iz = cab % "<span>Peor</span><span>Normal</span><span>Mejor</span>" + "".join('<div class="ren"><span>%s</span>%s</div>' % (n, pista({l: None if z[l].get(k) is None else s * z[l][k] for l in LADOS}, -3, 3, "zz", "%+.1f")) for k, n, s in OSC)
    de_ = cab % "<span>Frío 30</span><span></span><span>70 Caliente</span>" + "".join('<div class="ren"><span>%s</span>%s</div>' % (n, pista({l: te[l].get(k) for l in LADOS}, 0, 100, "rs", "%.0f"))
                 for k, n in (("rsi5", "RSI 5"), ("rsi10", "RSI 10"), ("rsi15", "RSI 15"), ("estocastico_k", "Estocástico %K"), ("estocastico_d", "Estocástico %D")))
    T = [("Tendencia", lambda l: e(((fo[l].get("osciladores") or {}).get("tendencia") or ""))or SIN), ("MACD", lambda l: num(te[l].get("macd"), "%+.2f")), ("Histograma MACD", lambda l: num(te[l].get("macd_hist"), "%+.2f")),
         ("Bollinger %B", lambda l: num(te[l].get("bb_pct_b"), "%.2f")), ("Cambio de ELO, 10 juegos", lambda l: num(de[l].get("elo_mom10"), "%+.1f")), ("Volatilidad, 10 juegos", lambda l: num(de[l].get("volatilidad10"), "%.1f")),
         ("Pitágoras", lambda l: pc(te[l].get("pitagorico"))), ("Récord contra Pitágoras", lambda l: SIN if te[l].get("residuo_pitagorico") is None else "%+.1f pp" % (100 * te[l]["residuo_pitagorico"]))]
    mini = "".join("<div><small>%s</small><p>%s</p></div>" % (n, "".join("<span>%s%s</span>" % (punto(l), f(l)) for l in LADOS)) for n, f in T)
    return leyenda(L) + '<div class="col2"><div>%s</div><div>%s</div></div><div class="mini">%s</div>' % (iz, de_, mini)


def leer_juegos(datos, liga):
    r, p = {}, Path(datos) / "beisbol.csv"
    if liga not in BEISBOL or not p.exists():
        return r
    with io.open(p, encoding="utf-8-sig", newline="") as fh:
        for x in csv.DictReader(fh):
            if x["league"].lower() == liga and x["runs"] not in ("", None) and x["runs_opp"] not in ("", None):
                r.setdefault((x["team"], int(float(x["season"]))), []).append((x["game_date"][:10], str(x["gamePk"]), float(x["runs"]) - float(x["runs_opp"])))
    return r


def tendencia(L, J):
    """Promedio movil de 10 juegos de la diferencia de carreras en la temporada."""
    t = max((s for _, s in J), default=None)
    S = {}
    for l in LADOS:
        d = [x[2] for x in sorted(J.get((L[l], t)) or []) if x[0] < L["fecha"]]
        if len(d) >= 15:
            S[l] = [sum(d[i - 9:i + 1]) / 10 for i in range(9, len(d))]
    if len(S) < 2:
        return ""
    W, H, n = 400, 190, max(map(len, S.values()))
    tope = max(2, math.ceil(max(abs(v) for s in S.values() for v in s)))
    X = lambda i, s: 26 + (W - 72) * (i + n - len(s)) / (n - 1)
    Y = lambda v: H / 2 - v * (H / 2 - 10) / tope
    o = ['<line x1="26" x2="%d" y1="%.1f" y2="%.1f" class="%s"/><text x="20" y="%.1f" text-anchor="end">%s</text>' % (W - 46, Y(v), Y(v), "cero" if v == 0 else "rej", Y(v) + 4, "%+g" % v if v else "0") for v in (-tope, -tope / 2, 0, tope / 2, tope)]
    fin = {l: Y(S[l][-1]) for l in S}
    if abs(fin["home"] - fin["away"]) < 15:
        a, b = sorted(fin, key=fin.get)
        m = (fin[a] + fin[b]) / 2
        fin[a], fin[b] = m - 8, m + 8
    for l in LADOS:
        s = S[l]
        o.append('<polyline points="%s" class="ln %s"/><circle cx="%.1f" cy="%.1f" r="4.5" class="c%s"/><text x="%.1f" y="%.1f" class="fi">%+.1f</text>' % (
            " ".join("%.1f,%.1f" % (X(i, s), Y(v)) for i, v in enumerate(s)), l[0], X(len(s) - 1, s), Y(s[-1]), l[0], W - 38, fin[l] + 5, s[-1]))
    return '%s<svg class="gt2" viewBox="0 0 %d %d">%s</svg>' % (leyenda(L), W, H, "".join(o))


def radar(P):
    """P = {lado: perfil o None}. Anillo marcado = percentil 50. Linea punteada = muestra corta."""
    C, R, n = (190, 168), 118, len(FA.EJES)
    xy = lambda i, v: (C[0] + R * v / 100 * math.sin(2 * math.pi * i / n), C[1] - R * v / 100 * math.cos(2 * math.pi * i / n))
    pts = lambda q: " ".join("%.1f,%.1f" % a for a in q)
    o = ['<polygon points="%s" class="an%s"/>' % (pts([xy(i, v) for i in range(n)]), " med" if v == 50 else "") for v in (25, 50, 75, 100)]
    o += ['<line x1="%d" y1="%d" x2="%.1f" y2="%.1f" class="rej"/>' % (C + xy(i, 100)) for i in range(n)]
    for l in LADOS:
        if P.get(l):
            q = [xy(i, max(v, 3)) for i, v in enumerate(P[l]["radar"]) if v is not None]
            o.append('<polygon points="%s" class="ra %s%s"/>%s' % (pts(q), l[0], " cor" if P[l]["bf"] < 120 or not P[l]["actual"] else "", "".join('<circle cx="%.1f" cy="%.1f" r="4" class="c%s"/>' % (a + (l[0],)) for a in q)))
    for i, t in enumerate(FA.EJES):
        x, y = xy(i, 114)
        an = "middle" if i in (0, 3) else "start" if i < 3 else "end"
        o.append('<text x="%.1f" y="%.1f" text-anchor="%s" class="ej">%s</text>' % (x, y + (12 if i == 3 else 0 if i == 0 else 4), an, t))
    return '<svg class="rad" viewBox="-14 14 408 312">%s</svg>' % "".join(o)


def abridores(L, nov, A):
    N = {l: nov.get("visita" if l == "away" else "local") for l in LADOS}
    if not any(N.values()):
        return ""
    P = {l: A.perfil(N[l]) if N[l] and A else None for l in LADOS}
    def de(l):
        p = P[l]
        if not p:
            return "Sin datos suficientes en LMP, LIDOM, LVBP o ABL."
        t = "%s %d-%02d" % (p["liga"], p["temporada"], (p["temporada"] + 1) % 100)
        return "%s: %d apertura%s en %d juegos, %d bateadores.%s%s" % (t, p["gs"], "" if p["gs"] == 1 else "s", p["g"], p["bf"], "" if p["actual"] else " Esta temporada no tiene muestra.", " Muestra corta." if p["bf"] < 120 else "")
    cab = '<div class="duelo">%s</div>' % "".join('<div class="%s"><small>%s%s</small><b>%s</b><small>%s</small></div>' % (l[0], punto(l), e(corto(L[l])), e(N[l] or "Sin anunciar"), de(l)) for l in LADOS)
    g = lambda l, k: (P[l] or {}).get(k)
    M = [("Ponches por bateador (K%)", "k", pc, 1), ("Bases por bateador (BB%)", "bb", pc, -1), ("K% menos BB%", "kbb", pc, 1), ("FIP", "fip", lambda v: num(v, "%.2f"), -1), ("Strikes por lanzamiento", "strikes", pc, 1),
         ("Roletazos entre outs en juego", "gb", pc, 1), ("Jonrones por 9 entradas", "hr9", lambda v: num(v, "%.2f"), -1), ("Lanzamientos por bateador", "ppb", lambda v: num(v, "%.2f"), -1), ("Entradas por apertura", "ipa", num, 1)]
    f = []
    for t, k, fm, s in M:
        a, h = g("away", k), g("home", k)
        mejor = None if a is None or h is None or abs(a - h) < 1e-9 else "away" if s * a > s * h else "home"
        f.append('<tr><td class="%s">%s</td><td>%s</td><td class="%s">%s</td></tr>' % ("mej" if mejor == "away" else "", fm(a), t, "mej" if mejor == "home" else "", fm(h)))
    ul = "".join('<div><h3>%sÚltimas salidas de %s</h3>%s</div>' % (punto(l), e(N[l].split()[-1]), "".join("<p><span>%s, %s</span><span>%s IP, %d K, %d BB, %d lanz.</span></p>" % (
        re.sub(r"(\w{3})\w*$", r"\1", F.fecha_txt(u["fecha"]).split(" ", 1)[1].replace(" de ", " ")), e(corto(u["rival"]).split(" del ")[0]), u["ip"], u["k"], u["bb"], u["pit"]) for u in P[l]["ultimas"])) for l in LADOS if P[l] and P[l]["actual"])
    return cab + ('<div class="col2 rd"><div>%s</div><table class="cmp"><tr><th>%s</th><th></th><th>%s</th></tr>%s</table></div>' % (radar(P), e((N["away"] or "").split(" ")[-1]), e((N["home"] or "").split(" ")[-1]), "".join(f)) if any(P.values()) else "") + '<div class="col2 ul">%s</div>' % ul


def equipos(L, rec):
    """Tasas de la temporada y de los ultimos 10, calculadas de los promedios por juego."""
    E = rec.get("estadisticas_equipo") or {}
    if L["liga"] not in BEISBOL or not all((E.get(l) or {}).get("temp") for l in LADOS):
        return ""
    d = lambda a, b: a / b if a is not None and b else None
    M = [("Carreras a favor", lambda s: s.get("runs"), "%.1f", 1), ("Carreras en contra", lambda s: s.get("runs_opp"), "%.1f", -1),
         ("Embasarse (OBP)", lambda s: d(s["bat_hits"] + s["bat_baseOnBalls"] + s["bat_hitByPitch"], s["bat_atBats"] + s["bat_baseOnBalls"] + s["bat_hitByPitch"] + s["bat_sacFlies"]), "%.3f", 1),
         ("Slugging", lambda s: d(s["bat_totalBases"], s["bat_atBats"]), "%.3f", 1), ("Poder aislado (ISO)", lambda s: d(s["bat_totalBases"] - s["bat_hits"], s["bat_atBats"]), "%.3f", 1),
         ("Bateo: K%", lambda s: 100 * d(s["bat_strikeOuts"], s["bat_plateAppearances"]), "%.1f", -1), ("Bateo: BB%", lambda s: 100 * d(s["bat_baseOnBalls"], s["bat_plateAppearances"]), "%.1f", 1),
         ("Pitcheo: K% menos BB%", lambda s: 100 * d(s["pit_strikeOuts"] - s["pit_baseOnBalls"], s["pit_battersFaced"]), "%.1f", 1), ("Pitcheo: jonrones por 9", lambda s: 9 * d(s["pit_homeRuns"], s["pit_outs"] / 3), "%.2f", -1)]
    f = []
    for t, fn, fm, s in M:
        try:
            v = {(l, w): fn(E[l][w]) for l in LADOS for w in ("temp", "L10")}
        except (KeyError, TypeError):
            continue
        mejor = "" if abs(v["away", "temp"] - v["home", "temp"]) < 1e-9 else "away" if s * v["away", "temp"] > s * v["home", "temp"] else "home"
        f.append('<tr><td class="%s">%s</td><td class="s">%s</td><td>%s</td><td class="s">%s</td><td class="%s">%s</td></tr>' % ("mej" if mejor == "away" else "", fm % v["away", "temp"], fm % v["away", "L10"], t, fm % v["home", "L10"], "mej" if mejor == "home" else "", fm % v["home", "temp"]))
    return '<table class="cmp eqs"><tr><th>%s</th><th>Últ. 10</th><th></th><th>Últ. 10</th><th>%s</th></tr>%s</table>' % (e(corto(L["away"])), e(corto(L["home"])), "".join(f))


def descanso(L, rec):
    JK, fo, H, f = rec.get("jugadores_clave") or {}, rec.get("forma") or {}, rec.get("h2h_datos") or {}, []
    for t, fn in (("Lanzamientos del bullpen, 3 días", lambda l: ((JK.get(l) or {}).get("bullpen") or {}).get("pitches_total")), ("Relevistas usados, 3 días", lambda l: ((JK.get(l) or {}).get("bullpen") or {}).get("relevistas_usados")),
                  ("Juegos en 7 días", lambda l: (((fo.get(l) or {}).get("osciladores_detalle") or {}).get("carga") or {}).get("juegos_7d"))):
        a, h = fn("away"), fn("home")
        if a is not None and h is not None:
            f.append("<tr><td>%.0f</td><td>%s</td><td>%.0f</td></tr>" % (a, t, h))
    if H.get("partidos"):
        f.append("<tr><td>%d</td><td>Ganados entre ellos, de %d</td><td>%d</td></tr>" % (H["gana_b"], H["partidos"], H["gana_a"]))
    return '<table class="cmp"><tr><th>%s</th><th></th><th>%s</th></tr>%s</table>' % (e(corto(L["away"])), e(corto(L["home"])), "".join(f)) if f else ""


def bates(L, rec):
    o = []
    for l in LADOS:
        B = [(b["obp"] + b["slg"], b) for b in (((rec.get("jugadores_clave") or {}).get(l) or {}).get("bateadores") or {}).get("jugadores") or [] if (b.get("pa") or 0) >= 25 and b.get("obp") is not None and b.get("slg") is not None]
        o += ['<p>%s<span>%s</span><b>%.3f</b><small>%.0f HR, %.0f BB, %.0f K</small></p>' % (punto(l), e(b["jugador"]), v, b["hr"], b["bb"], b["k"]) for v, b in sorted(B, key=lambda x: -x[0])[:3]]
    return '<div class="bat">%s</div>' % "".join(o) if o else ""


def angulos(L, P, omitir):
    """Todos los activos, por nombre, con los puntos que moverian. El mismo hecho con varios nombres sale una vez."""
    col, S, X = [], {}, {}
    for l in LADOS:
        xs, vistos = [], set()
        for lado, n, v in sorted(P["ang"], key=lambda x: -x[2]):
            i = next((i for i, s in enumerate(MISMO) if n in s), None)
            if lado != l or n in omitir or (i is not None and i in vistos):
                continue
            vistos.add(i)
            xs.append((TITULO.get(i) or F.angulo(n), v))
        X[l] = xs
    tope = max([.5] + [v for l in X for _, v in X[l]])
    for l in LADOS:
        col.append('<div><h3>%s%s <span>%d ángulos, %.1f pp</span></h3>%s</div>' % (punto(l), e(corto(L[l])), len(X[l]), sum(v for _, v in X[l]),
                   "".join('<div class="an2"><span>%s</span><div><i class="%s" style="width:%.1f%%"></i></div><b>%.1f</b></div>' % (e(n), l[0], 100 * v / tope, v) for n, v in X[l]) or "<p>Ninguno activo.</p>"))
    return '<div class="col2">%s</div>' % "".join(col)


def angulos_total(P):
    if not P["tot"]:
        return ""
    tope = max(.3, max(abs(v) for _, v, _ in P["tot"]))
    return "".join('<div class="an2 to"><span>%s</span><div><u></u><i class="%s" style="%s:50%%;width:%.1f%%"></i></div><b>%+.2f</b></div>' % (e(F.angulo(n)), "ov" if v > 0 else "un", "left" if v > 0 else "right", 48 * abs(v) / tope, v) for n, v, _ in sorted(P["tot"], key=lambda x: -abs(x[1])))


def documento(titulo, cuerpo):
    h = "<!DOCTYPE html><html lang=es-MX><meta charset=utf-8><title>%s</title><style>%s%s%s</style><body><main>%s</main></body></html>" % (e(titulo), F.tipografia(), F.CSS, CSS, cuerpo)
    for a, b in NOMBRES.items():
        h = re.sub(r"\b%s\b" % a, b, h)
    return h


def cabeza(L, texto):
    return '<header><b class="marca">Edgeline</b><span>%s</span><span>%s</span></header>' % (e(F.LIGAS.get(L["liga"], L["liga"].upper())), texto)


def pie(L, gen):
    est = "Lectura fija." if L.get("estado") == "fija" else "Lectura preliminar: puede moverse cuando entren abridores y momios."
    return "<footer><b>%s</b> Datos del %s CDMX.</footer>" % (est, e(gen.replace("T", " ")[:16]))


def pagina(L, rec, nov, gen, A=None, J=None):
    P, c = F.partes(L), curva(rec)
    omitir = set(nov.get("omitir") or [])
    if "sin anunciar" in P["lineas"].get("Abridores", ""):        # esos angulos salen de un abridor proyectado, no del anunciado
        omitir |= {n for _, n, _ in P["ang"] if "abridor" in n}
    bs = L["liga"] in BEISBOL
    lugar = [e(rec["estadio"])] if rec.get("estadio") else []
    par = lambda a, b: '<div class="par"><div>%s</div><div>%s</div></div>' % (a, b) if a and b else a or b
    con = any(n.startswith("frio contra caliente") for _, n, _ in P["ang"])
    ab = abridores(L, nov, A)
    s = [cabeza(L, ", ".join([F.fecha_txt(L["fecha"]).capitalize(), e(L["hora"]) + " h CDMX"] + lugar)), tablero(L, rec),
         '<p class="aviso">%s</p>' % e(P["aviso"]) if P["aviso"] else "",
         F.seccion("Líneas y probabilidades", lineas(L, rec), "En negro, el lado al que apunta cada mercado. El momio justo es el que empata a la larga; por arriba de ese, conviene." + cierre_ayer(L)),
         par(F.seccion("Total: " + frase_giro(c), carreras(c), "Qué lado pasa de la mitad en cada línea, en %.") if c else "",
             F.seccion("Cada modelo por separado", modelos(L, rec), "Probabilidad de ganar y total de carreras que espera cada uno."  + (" El total publicado es el bayesiano." if ((rec.get("modelo") or {}).get("total_bayes") or {}).get("aplicado") else "")) + (F.seccion("Ángulos del total", angulos_total(P), "Carreras que moverían hacia Under (izquierda) u Over (derecha).") if c else "")),
         F.seccion("Abridores", ab, "Radar: percentil contra los abridores de su liga; más afuera es mejor y el anillo oscuro es la mitad. Eficiencia es gastar pocos lanzamientos por bateador; duración, entradas por apertura. Línea punteada: muestra corta o de otra temporada. Anunciados en prensa; el modelo todavía no los toma en cuenta." + (" " + e(nov["nota"]) if nov.get("nota") else "")),
         F.seccion("Osciladores", osciladores(L, rec), "Los últimos 10 juegos contra lo normal de cada equipo, en errores estándar: pasando de 2 es fuera de lo común. En defensa, a la derecha permite menos."),
         par(F.seccion("Tendencia de la temporada", tendencia(L, J or {}), "Diferencia de carreras por juego, promedio de 10 juegos. Arriba de 0 anota más de lo que recibe."),
             F.seccion("Últimos 10 juegos", racha(L, rec), "Lleno ganó, hueco perdió. El tamaño es la diferencia; el más nuevo, a la derecha.")),
         par(F.seccion("Bateo y pitcheo del equipo", equipos(L, rec), "En negritas, el mejor de la temporada."), F.seccion("Carga y serie entre ellos", descanso(L, rec), "Relevo, calendario e historial.") + F.seccion("Bates más calientes", bates(L, rec), "OPS en los últimos 14 juegos del equipo, con 25 apariciones o más.")),
         F.seccion("Ángulos a favor de cada uno", angulos(L, P, omitir), "En puntos porcentuales. " + ("El de equipo frío contra caliente ya está dentro de la probabilidad; los demás son contexto." if con else "Son contexto: no están sumados a la probabilidad.")),
         "" if c else F.seccion("Ángulos del total", angulos_total(P))]
    return documento("%s en %s" % (L["away"], L["home"]), "".join(s) + pie(L, gen))


def dia(xs, P, gen, N=None):
    N, f = N or {}, []
    for L in sorted(xs, key=lambda L: (L["hora"], L["home"])):
        g, c, m, nv = ganador(L), curva(P.get(L["id"]) or {}), L.get("marcador"), N.get(L["id"]) or {}
        p = g["p"] if g["lado"] == "away" else 1 - g["p"]
        eq = lambda l, k: '<div class="%s"><h2>%s</h2><small>%s</small></div>' % (l[0], e(corto(L[l])), e(nv.get(k) or "Abridor sin anunciar") if L["liga"] in BEISBOL else "")
        f.append('<article><div class="tres">%s<div class="esp"><b>%s</b><small>%s h</small></div>%s</div><div class="gana"><b>%.1f %%</b><div class="bg"><i class="a" style="width:%.2f%%"></i><i class="h" style="width:%.2f%%"></i><u></u></div><b>%.1f %%</b></div><p class="gtx">%s</p></article>' % (
            eq("away", "visita"), "%.1f<em>a</em>%.1f" % (m["away"], m["home"]) if m else "", e(L["hora"]), eq("home", "local"), 100 * p, 100 * p, 100 - 100 * p, 100 - 100 * p,
            ("Total esperado %.1f. " % m["total"] if m else "") + frase_giro(c).replace(" y ", ", ")))
    return documento("Resumen del día", cabeza(xs[0], F.fecha_txt(xs[0]["fecha"]).capitalize()) + '<div class="resu"><p class="ley2"><span><i class="p a"></i>Visita</span><span><i class="p h"></i>Local</span><span>Marcador esperado y probabilidad de ganar; la marca es 50 %%.</span></p>%s</div>' % "".join(f) + pie(xs[0], gen))


CSS = """
:root{--ov:#f5ad14;--un:#154a72;--pl:#f5f2f0}
body{width:900px;font-size:15px}header{padding:14px 32px;font-size:14px}section{padding:28px 32px 0}section h2{font-size:28px}.nota{font-size:13.5px;margin-bottom:14px;max-width:760px}small{font-size:13px}
.tab{padding:24px 32px 18px;border-bottom:1px solid var(--line)}.tres{display:grid;grid-template-columns:1fr auto 1fr;gap:20px;align-items:start}
.eqp h1{font-size:46px}.eqp.h,.tres>.h{text-align:right}.eqp dl{display:flex;gap:16px;margin-top:12px}.eqp.h dl{justify-content:flex-end}.eqp dt,.eqp dd{border:0;padding:0}.eqp dt{font-size:12.5px}.eqp dd{font-weight:600;white-space:nowrap}
.esp{text-align:center}.esp b{display:block;font:800 60px/1.05 T,Tx,sans-serif;white-space:nowrap}.esp em{font:400 17px I,Ix,sans-serif;color:var(--soft);margin:0 11px;vertical-align:middle}
.gana{display:grid;grid-template-columns:auto 1fr auto;gap:16px;align-items:center;margin-top:20px}.gana b{font:800 34px/1 T,Tx,sans-serif}.bg{position:relative;display:flex;gap:2px;height:20px}.bg i{border-radius:4px}.bg u{position:absolute;left:50%;top:-5px;bottom:-5px;border-left:2px solid #fff;outline:1px solid var(--ink)}.gtx{text-align:center;color:var(--soft);font-size:13px;margin-top:8px}
.sd,.pend{color:var(--soft);font-weight:400;font-size:13px}
.lin td{padding:7px 14px 7px 0;border:0;vertical-align:middle}.lin td:first-child{width:auto;color:var(--ink);font-weight:600}.lin th{padding-right:14px}.lin .gr td{border-top:1px solid var(--line)}.lin .no td{color:var(--soft)}.lin .si td:nth-child(2){font-weight:600}.lin td:nth-child(2){white-space:nowrap}.lin td small{display:inline}.lin .n{text-align:right;padding-left:0}.lin td:last-child,.lin th:last-child{padding-right:0;color:var(--soft);font-size:13px}
.pb{white-space:nowrap}.pb>div{position:relative;display:inline-block;width:130px;height:10px;background:var(--pl);border-radius:3px;vertical-align:middle;margin-right:10px}.pb i{height:10px;background:var(--gris);border-radius:3px}.si .pb i{background:var(--ink)}.pb u{position:absolute;left:50%;top:-3px;bottom:-3px;border-left:1.5px solid var(--gris)}.pb b{font-weight:400}.si .pb b{font-weight:600}
.par,.col2{display:grid;grid-template-columns:1fr 1fr}.par>div:first-child section{padding-right:18px}.par>div:last-child section{padding-left:18px}.par h2{font-size:25px}.par{align-items:start}.col2{gap:36px}
.ley2{margin-bottom:10px;font-size:13.5px}.q{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:7px}.ov{background:var(--ov);color:var(--ink)}.un{background:var(--un);color:#fff}.mitad{margin-left:auto;color:var(--soft)}.mitad::before{content:"";display:inline-block;width:20px;border-top:2px dashed var(--ink);vertical-align:middle;margin-right:7px}
.tubos{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:4px;position:relative}.tubos::after{content:"";position:absolute;left:-5px;right:-5px;top:110px;border-top:2px dashed var(--ink)}.tubo{height:220px;display:flex;flex-direction:column;gap:2px;border-radius:6px;overflow:hidden}.tubo i{display:flex;justify-content:center;font:800 22px/1 T,Tx,sans-serif;padding:9px 0}.tubo .ov{align-items:flex-end}.ln b{display:block;text-align:center;margin-top:7px;font-size:14px}.pieg{text-align:center;color:var(--soft);font-size:13px;margin-top:2px}
.pis{position:relative;height:24px;background:linear-gradient(var(--line),var(--line)) 0 50%/100% 2px no-repeat}.pis u{position:absolute;left:50%;top:3px;bottom:3px;border-left:1.5px solid var(--gris)}.pis em{position:absolute;top:11px;height:2px;background:var(--gris)}.pis.rs{background:linear-gradient(var(--line),var(--line)) 0 50%/100% 2px no-repeat,linear-gradient(90deg,#e4eaef 30%,transparent 30%,transparent 70%,#fbe9e2 70%)}.pis.rs u{display:none}.pt{width:13px;height:13px;top:12px}.pis .pt.h{background:var(--red)}
.ren{display:grid;grid-template-columns:104px 1fr 38px 38px;gap:8px;align-items:center;min-height:33px;font-size:13.5px;line-height:1.2}.ren b{text-align:right;font-weight:600}.ren small{text-align:right;white-space:nowrap;font-size:12px}.ren small .p{width:8px;height:8px;margin-right:4px}.ext{display:flex;justify-content:space-between;color:var(--soft);font-size:12px}
.mini{display:grid;grid-template-columns:repeat(4,1fr);gap:12px 20px;margin-top:16px}.mini>div{border-top:1px solid var(--line);padding-top:7px}.mini p{display:flex;gap:16px;font-weight:600;white-space:nowrap;font-size:14px}.mini .p{width:8px;height:8px;margin-right:5px}
.mod{display:grid;grid-template-columns:118px 1fr 52px 36px;gap:10px;align-items:center;min-height:34px;font-size:13.5px}.mod b,.mod small{text-align:right;font-weight:600}.mod small{font-weight:400}.cabm{min-height:22px}
.gt2{overflow:visible}.gt2 text{font-size:12px;fill:var(--soft)}.gt2 .fi{font-size:15px;font-weight:600;fill:var(--ink)}.rej{stroke:var(--line)}.cero{stroke:var(--soft)}.ln.a,.ln.h{fill:none;stroke-width:2.4;stroke-linejoin:round}.ln.a{stroke:var(--ink)}.ln.h{stroke:var(--red)}.ca{fill:var(--ink);stroke:#fff;stroke-width:1.5}.ch{fill:var(--red);stroke:#fff;stroke-width:1.5}
.rac{max-width:420px}.rac p{font-size:14px}.rac svg{margin:0 0 4px;overflow:visible}.rac circle.a{fill:var(--ink);stroke:var(--ink)}.rac circle.h{fill:var(--red);stroke:var(--red)}.rac circle.hueco{fill:#fff;stroke-width:2.6}.rac text{font-size:15px;fill:var(--soft)}
.duelo{display:grid;grid-template-columns:1fr 1fr;gap:36px}.duelo b{display:block;font:800 36px/1.1 T,Tx,sans-serif;margin:2px 0 4px}.duelo .h{text-align:right}.duelo small{line-height:1.35}
.rd{align-items:center;margin-top:4px}.rad{overflow:visible;margin:0}.an{fill:none;stroke:var(--line)}.an.med{stroke:#8d837d;stroke-width:1.6}.ra{stroke-width:2.6;stroke-linejoin:round}.ra.a{fill:rgba(20,17,15,.16);stroke:var(--ink)}.ra.h{fill:rgba(230,60,12,.18);stroke:var(--red)}.ra.cor{stroke-dasharray:6 4}.ej{font-size:14px;font-weight:600;fill:var(--ink)}
.cmp td,.cmp td:first-child{padding:6px 0;text-align:center;width:auto;color:var(--ink);font-size:14px;vertical-align:middle}.cmp td:nth-child(2){color:var(--soft)}.cmp td:first-child,.cmp th:first-child{text-align:left}.cmp td:last-child,.cmp th:last-child{text-align:right}.cmp th{color:var(--ink);font-weight:600;font-size:13.5px;padding:0 0 6px}.cmp td.mej{font-weight:700}.cmp .mej::after{content:""}
.eqs td.s,.eqs th:nth-child(2),.eqs th:nth-child(4){color:var(--soft);font-size:13px;font-weight:400;white-space:nowrap}.eqs td:nth-child(3){color:var(--soft);line-height:1.25}.eqs td.s,.eqs th{padding-left:6px!important;padding-right:6px!important}.eqs td:first-child,.eqs th:first-child{padding-left:0!important}.eqs td:last-child,.eqs th:last-child{padding-right:0!important}
.bat p{display:flex;align-items:center;gap:4px;border-top:1px solid var(--line);padding:5px 0;font-size:14px}.bat span{flex:1}.bat small{width:120px;text-align:right}.ul{margin-top:12px}.ul p{display:flex;justify-content:space-between;gap:10px;border-top:1px solid var(--line);padding:5px 0;font-size:13.5px}.ul p span:first-child{color:var(--soft)}
h3 span{font-weight:400;color:var(--soft);margin-left:6px}.an2{display:grid;grid-template-columns:1fr 100px 32px;gap:10px;align-items:center;border-top:1px solid var(--line);padding:5px 0;font-size:13.5px;line-height:1.25}.an2 b{text-align:right;font-weight:600}.an2 i{height:9px;border-radius:0 3px 3px 0}.an2 .a{background:var(--ink)}.an2 .h{background:var(--red)}.an2.to{grid-template-columns:1fr 110px 44px}.an2.to>div{position:relative;height:16px}.an2.to i{position:absolute;top:3px;border-radius:3px;min-width:2px}.an2 u{position:absolute;left:50%;top:0;bottom:0;border-left:1.5px solid var(--gris)}
footer{margin:28px 32px 0;font-size:13.5px}
.resu{padding:20px 32px 0}article{border-top:1px solid var(--line);padding:18px 0 16px}article h2{font-size:36px}article .esp b{font-size:42px}article .gana{margin-top:10px}article .gana b{font-size:27px}article .bg{height:16px}
"""


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("equipo", nargs="?"); a.add_argument("--liga"); a.add_argument("--fecha"); a.add_argument("--novedades")
    a.add_argument("--datos", default=str(next((d for d in (F.RAIZ / "trabajo" / "datos" / "datos", F.RAIZ / "datos") if (d / "abridores").exists()), F.RAIZ / "datos")))
    a.add_argument("--salida", default=str(F.RAIZ / "trabajo" / "fichas"))
    o = a.parse_args()
    if not (o.equipo or o.liga):
        a.error("di un equipo o una --liga")
    lec = F.leer("lectura.json")
    datos = Path(o.datos)
    xs = F.buscar(lec, o.equipo, o.liga, o.fecha)
    P = {str(x["id"]): x for x in F.leer("proximos.json").get("partidos") or []}
    nov = json.loads(Path(o.novedades).read_text(encoding="utf-8")) if o.novedades else {}
    pre = "%s-%s-dashboard" % (xs[0]["fecha"], xs[0]["liga"])
    if o.liga and len(xs) > 1:
        print(F.imagen(dia(xs, P, lec["generado"], nov), Path(o.salida) / (pre + "-00-resumen-del-dia.png"), ANCHO))
    A = FA.Abridores(datos, xs[0]["liga"]) if nov and xs[0]["liga"] in BEISBOL else None
    J = leer_juegos(datos, xs[0]["liga"])
    for L in xs:
        n = re.sub(r"[^a-z0-9]+", "-", F.plano("%s en %s" % (corto(L["away"]), corto(L["home"])))).strip("-")
        print(F.imagen(pagina(L, P.get(L["id"]) or {}, nov.get(L["id"]) or {}, lec["generado"], A, J), Path(o.salida) / ("%s-%s.png" % (pre, n)), ANCHO))


if __name__ == "__main__":
    main()
