# -*- coding: utf-8 -*-
"""
utilidades/validar_mercados.py - MISMA validacion para TODOS los deportes y TODOS los mercados.

Para cada deporte hace walk-forward sin fuga: parte los ultimos N meses en bloques, entrena el
modelo SOLO con juegos anteriores al bloque (mismo entrenar()/predecir() que usa la plataforma)
y predice los juegos del bloque. Compara contra una linea base sin modelo (frecuencia historica
previa / promedio previo) y reporta la mejora.

Mercados que evalua
  hockey    ganador, total goles (esperado y over/under), puck line +-1.5 (NHL, SHL, Liiga, AHL y DEL, cada una con su modelo)
  nfl       ganador, margen y spread, total puntos (esperado y over/under)
  nba       ganador, margen y spread, total puntos (esperado y over/under)
  futbol    1X2, total goles (esperado y over 1.5/2.5/3.5), handicap +-0.5/+-1.5
  tenis     ganador, total de games (3 y 5 sets por separado), sets corridos, breaks;
            por circuito (ATP/WTA)
  beisbol   (opcional --beisbol) totales y run line con nucleo.evaluar

Uso (PowerShell):
    cd C:\\Edgeline_repo
    $env:EDGELINE_BASE = "C:\\Edgeline_repo"
    python utilidades\\validar_mercados.py                       (todos)
    python utilidades\\validar_mercados.py --deporte tenis,nba
    python utilidades\\validar_mercados.py --meses 18 --bloque 30
    python utilidades\\validar_mercados.py --beisbol
Lectura: Brier / MAE mas bajo es mejor; "mejora" = cuanto le gana a la linea base.
"""
import argparse, csv, datetime as dt, io as _io, math, os, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)
from nucleo import io
from modelos import hockey, americano, nba, futbol, tenis as T
from nucleo import capa_totales as CT
from nucleo import anclaje as AN, lineas_hist as LH
from nucleo import recalibrar as RC


# ------------------------------------------------------------------ metricas
def _f(x):
    try:
        v = float(x); return None if v != v else v
    except (TypeError, ValueError):
        return None


RESULT = {}
LINEA = {}       # liga -> [apuesta en la linea real de la casa] (ver en_la_linea)
BASES = {}        # clave -> distribuciones historicas (total, local, visita, margen, local gana) para la base en produccion
AJUSTES = {}      # circuito -> {formato: sesgo de games vigente al final de la validacion}
AJUSTES_BR = {}   # circuito -> {formato: sesgo de breaks vigente al final de la validacion}
RESB = {}         # (circuito, formato) -> residuos de breaks (real - modelo), en orden
Z_MIN = 2.0; CAL_MAX = 0.04
PRECAL = 24       # meses de precalentamiento ANTES de la ventana calificada: solo sirven para que la capa de totales
                  # (nucleo/capa_totales.py) tenga predicciones previas con que ajustarse; no entran a ningun mercado


def guardar_bases(clave, pares):
    """pares [(anota_local, anota_visita)] de TODA la historia de la liga -> conteos por valor. plataforma.py saca de aqui la
    linea base (tasa historica) que usa la recalibracion en cualquier linea del mercado (nucleo/recalibrar.base_*)."""
    def cnt(v):
        c = {}
        for x in v:
            k = str(int(round(x))) if abs(x - round(x)) < 1e-9 else str(x)
            c[k] = c.get(k, 0) + 1
        return c
    BASES[clave] = {"n": len(pares), "total": cnt([h + a for h, a in pares]), "local": cnt([h for h, _ in pares]),
                    "visita": cnt([a for _, a in pares]), "margen": cnt([h - a for h, a in pares]),
                    "local_gana": round(sum(1 for h, a in pares if h > a) / max(len(pares), 1), 4)}


def brier(P):  return sum((p - y) ** 2 for p, y, *_ in P) / len(P)
def brier_base(P): return sum((b - y) ** 2 for _, y, b, *_ in P) / len(P)


def z_partido(d, g):
    """z pareada con el error agrupado POR PARTIDO (27-dic-2026). Tres lineas de un mismo partido no son tres pruebas: si el
    total sale alto, las tres salen over juntas. Antes contaban como independientes y la z de los over/under salia inflada
    hasta raiz de 3. Devuelve (media, z, partidos)."""
    n = len(d); md = sum(d) / n; S = {}
    for x, k in zip(d, g):
        S[k] = S.get(k, 0.0) + x - md
    G = len(S)
    se = math.sqrt(sum(v * v for v in S.values()) * G / max(G - 1, 1)) / n
    return md, (md / se if se > 0 else 0.0), G


class Rep:
    """Acumula registros por mercado e imprime la tabla."""
    def __init__(self):
        self.prob = {}     # mercado -> [(p, y, p_base)]
        self.val = {}      # mercado -> [(pred, real, base)]
        self.multi = {}    # mercado -> [((p...), idx_real, (base...))]
        self.orden = []
        self.gp = None
        self.pre = None    # Rep del precalentamiento (no se califica; entrena la recalibracion as-of, nucleo/recalibrar.py)

    def _reg(self, m):
        if m not in self.orden: self.orden.append(m)

    def partido(self, k):
        """llave del partido al que pertenecen los registros que siguen (para la z por partido)."""
        self.gp = k

    def _llave(self, d):
        return self.gp if self.gp is not None else len(d)

    def add_prob(self, m, p, y, base, g=None):
        self._reg(m); d = self.prob.setdefault(m, [])
        d.append((min(max(p, 1e-6), 1 - 1e-6), y, base, g if g is not None else self._llave(d)))

    def add_val(self, m, pred, real, base, g=None):
        self._reg(m); d = self.val.setdefault(m, [])
        d.append((pred, real, base, g if g is not None else self._llave(d)))

    def add_multi(self, m, ps, idx, base):
        self._reg(m); self.multi.setdefault(m, []).append((ps, idx, base))

    def resultados(self):
        """Estado de cada mercado con el criterio estricto: n>=300, mejora a la base, z>=2.0 (error pareado),
        mejora en las DOS mitades de la ventana, y calibrado (prob.) / sin sesgo grande (conteos)."""
        out = {}
        def est(d, g, extra_ok=True):
            md, z, G = z_partido(d, g)
            n = len(d); h = n // 2; m1 = sum(d[:h]) / max(h, 1); m2 = sum(d[h:]) / max(n - h, 1)
            ok = G >= 300 and md > 0 and z >= Z_MIN and m1 > 0 and m2 > 0 and extra_ok
            return round(z, 2), ("publicable" if ok else "sin_validar"), m1 > 0 and m2 > 0, G
        for m in self.orden:
            if m in self.prob:
                P = self.prob[m]; n = len(P)
                d = [(b - y) ** 2 - (p - y) ** 2 for p, y, b, _ in P]
                bm, bb = brier(P), brier_base(P)
                pm = sum(p for p, *_ in P) / n; fr = sum(y for _, y, *_ in P) / n
                z, e, dos, G = est(d, [x[3] for x in P], abs(pm - fr) <= CAL_MAX)
                fav = [(max(p, 1 - p), 1 if (p >= .5) == (y == 1) else 0) for p, y, *_ in P]
                out[m] = {"tipo": "prob", "n": n, "partidos": G, "promete": round(sum(x for x, _ in fav) / n, 3),
                          "acierto": round(sum(x for _, x in fav) / n, 3), "skill": round(1 - bm / bb, 4) if bb else 0, "z": z,
                          "p_media": round(pm, 3), "tasa_real": round(fr, 3), "dos_mitades": dos, "estado": e}
                out[m]["recal"] = self._recal(m, "prob", est)
            elif m in self.val:
                V = self.val[m]; n = len(V)
                d = [abs(b - r) - abs(a - r) for a, r, b, _ in V]
                mm = sum(abs(a - r) for a, r, *_ in V) / n; mb = sum(abs(b - r) for _, r, b, _ in V) / n
                sesgo = sum(a - r for a, r, *_ in V) / n
                sd = math.sqrt(sum((a - r - sesgo) ** 2 for a, r, *_ in V) / max(n - 1, 1))
                z, e, dos, G = est(d, [x[3] for x in V], abs(sesgo) <= 0.10 * sd)
                out[m] = {"tipo": "conteo", "n": n, "partidos": G, "error": round(mm, 3), "error_base": round(mb, 3), "skill": round(1 - mm / mb, 4) if mb else 0, "z": z,
                          "sesgo": round(sesgo, 3), "dos_mitades": dos, "estado": e}
                out[m]["recal"] = self._recal(m, "conteo", est)
        for m, r in out.items():
            # uso en produccion (11-dic-2026): modelo tal cual si pasa; si no, recalibrado si pasa asi; si no, decide el mercado (p del modelo solo lectura)
            r["uso"] = "modelo" if r["estado"] == "publicable" else (
                "recalibrado" if (r.get("recal") or {}).get("estado") == "publicable" else "mercado")
        return out

    def _recal(self, m, tipo, est):
        """Recalibracion walk-forward del mercado m (nucleo/recalibrar.py) calificada con el mismo criterio."""
        pre_src = (self.pre.prob if tipo == "prob" else self.pre.val).get(m, []) if self.pre else []
        cal_src = self.prob[m] if tipo == "prob" else self.val[m]
        R, coef = RC.walk_forward([x[:3] for x in pre_src], [x[:3] for x in cal_src], tipo)
        n = len(R); gs = [x[3] for x in cal_src][len(cal_src) - n:]     # las primeras filas pueden quedar sin ajuste
        if n < 30 or coef is None:
            return {"n": n, "estado": "sin_validar"}
        if tipo == "prob":
            d = [(b - y) ** 2 - (p - y) ** 2 for p, y, b in R]
            bm = sum((p - y) ** 2 for p, y, _ in R) / n; bb = sum((b - y) ** 2 for _, y, b in R) / n
            pm = sum(p for p, _, _ in R) / n; fr = sum(y for _, y, _ in R) / n
            z, e, dos, _ = est(d, gs, abs(pm - fr) <= CAL_MAX)
            o = {"n": n, "skill": round(1 - bm / bb, 4) if bb else 0, "z": z, "p_media": round(pm, 3),
                 "tasa_real": round(fr, 3), "promete": round(sum(max(p, 1 - p) for p, _, _ in R) / n, 3),
                 "acierto": round(sum(1 for p, y, _ in R if (p >= .5) == (y == 1)) / n, 3)}
        else:
            d = [abs(b - r) - abs(a - r) for a, r, b in R]
            mm = sum(abs(a - r) for a, r, _ in R) / n; mb = sum(abs(b - r) for _, r, b in R) / n
            sesgo = sum(a - r for a, r, _ in R) / n
            sd = math.sqrt(sum((a - r - sesgo) ** 2 for a, r, _ in R) / max(n - 1, 1))
            z, e, dos, _ = est(d, gs, abs(sesgo) <= 0.10 * sd)
            o = {"n": n, "skill": round(1 - mm / mb, 4) if mb else 0, "z": z, "sesgo": round(sesgo, 3)}
        o.update({"dos_mitades": dos, "estado": e, "coef": [round(x, 5) for x in coef],
                  "peso_modelo": RC.peso_modelo(coef, tipo), "n_pre": len(pre_src)})
        return o

    def imprimir(self, titulo, clave=None):
        ST = {}
        if clave:
            RESULT[clave] = self.resultados()
            ST = {m: r["estado"] for m, r in RESULT[clave].items()}
        print("\n" + "=" * 92); print(titulo); print("=" * 92)
        print("%-34s %6s %9s %9s %9s   %s" % ("MERCADO", "n", "MODELO", "BASE", "MEJORA", "detalle"))
        print("-" * 92)
        for m in self.orden:
            if m in self.prob:
                P = self.prob[m]; n = len(P)
                bm, bb = brier(P), brier_base(P)
                acc = sum(1 for p, y, *_ in P if (p >= .5) == (y == 1)) / n
                pm = sum(p for p, *_ in P) / n; fr = sum(y for _, y, *_ in P) / n
                print("%-34s %6d %9.4f %9.4f %8.1f%%   acierto %.1f%% | p prom %.3f vs real %.3f | %s" % (
                    m + " (Brier)", n, bm, bb, 100 * (bb - bm) / bb if bb else 0, 100 * acc, pm, fr, ST.get(m, "")))
                rc = (RESULT.get(clave) or {}).get(m, {}).get("recal") if clave else None
                if rc and rc.get("coef") and ST.get(m) != "publicable":
                    print("%-34s %6d %29s skill %+.1f%% z %.2f | acierto %.1f%% | p prom %.3f vs real %.3f | peso modelo %.2f | %s" % (
                        "   recalibrado", rc["n"], "", 100 * rc["skill"], rc["z"], 100 * rc["acierto"], rc["p_media"],
                        rc["tasa_real"], rc["peso_modelo"], rc["estado"]))
            elif m in self.val:
                V = self.val[m]; n = len(V)
                mm = sum(abs(a - r) for a, r, *_ in V) / n; mb = sum(abs(b - r) for _, r, b, _ in V) / n
                sesgo = sum(a - r for a, r, *_ in V) / n
                sd = math.sqrt(sum((a - r - sesgo) ** 2 for a, r, *_ in V) / max(n - 1, 1))
                print("%-34s %6d %9.3f %9.3f %8.1f%%   sesgo %+.3f | desv. residual %.2f | %s" % (
                    m + " (MAE)", n, mm, mb, 100 * (mb - mm) / mb if mb else 0, sesgo, sd, ST.get(m, "")))
                rc = (RESULT.get(clave) or {}).get(m, {}).get("recal") if clave else None
                if rc and rc.get("coef") and ST.get(m) != "publicable":
                    print("%-34s %6d %29s skill %+.1f%% z %.2f | sesgo %+.3f | peso modelo %.2f | %s" % (
                        "   recalibrado", rc["n"], "", 100 * rc["skill"], rc["z"], rc["sesgo"], rc["peso_modelo"], rc["estado"]))
            elif m in self.multi:
                M = self.multi[m]; n = len(M)
                def br(ps, i): return sum((p - (1 if k == i else 0)) ** 2 for k, p in enumerate(ps))
                bm = sum(br(ps, i) for ps, i, _ in M) / n; bb = sum(br(b, i) for _, i, b in M) / n
                acc = sum(1 for ps, i, _ in M if max(range(len(ps)), key=lambda k: ps[k]) == i) / n
                print("%-34s %6d %9.4f %9.4f %8.1f%%   acierto %.1f%%" % (
                    m + " (Brier)", n, bm, bb, 100 * (bb - bm) / bb if bb else 0, 100 * acc))
        print("-" * 92)


# ------------------------------------------------------------------ deportes de equipos
CFG = {
    "hockey":  {"mod": hockey,   "dep": "hockey",    "ms": (("goals", "goals_opp"),), "total_step": 1.0, "spread": (),            "titulo": "HOCKEY (NHL)", "liga": "NHL"},
    # SHL, Liiga, AHL y DEL (10-oct-2026): el mismo modelo de hockey entrenado por liga, con la misma validacion que NHL.
    "hockey_shl":   {"mod": hockey, "dep": "hockey", "ms": (("goals", "goals_opp"),), "total_step": 1.0, "spread": (), "titulo": "HOCKEY (SHL)", "liga": "SHL"},
    "hockey_liiga": {"mod": hockey, "dep": "hockey", "ms": (("goals", "goals_opp"),), "total_step": 1.0, "spread": (), "titulo": "HOCKEY (LIIGA)", "liga": "LIIGA"},
    "hockey_ahl":   {"mod": hockey, "dep": "hockey", "ms": (("goals", "goals_opp"),), "total_step": 1.0, "spread": (), "titulo": "HOCKEY (AHL)", "liga": "AHL"},
    "hockey_del":   {"mod": hockey, "dep": "hockey", "ms": (("goals", "goals_opp"),), "total_step": 1.0, "spread": (), "titulo": "HOCKEY (DEL)", "liga": "DEL"},
    # OJO (6-oct-2026): nfl y nba NO tenian clave "liga", asi que _juegos(None) cargaba las DOS ligas del archivo
    # juntas (NFL+NCAAF y NBA+NCAA basquet). Eso mezclaba el promedio de anotacion de la liga (NBA ~225 de total,
    # NCAA ~147) e inflaba la linea base: el MAE base del total de "NBA" salia en 29.3 y de ahi el +50% de skill,
    # que era un artefacto de la mezcla, no ventaja. Ahora cada una entrena con su liga.
    "nfl":     {"mod": americano, "dep": "americano", "ms": (("points", "points_opp"),), "total_step": 6.0, "spread": (-6.5, -2.5, 2.5, 6.5), "titulo": "NFL", "liga": "NFL"},
    "nba":     {"mod": nba,      "dep": "nba",       "ms": (("points", "points_opp"),), "total_step": 8.0, "spread": (-8.5, -4.5, 0.5, 4.5, 8.5), "titulo": "NBA", "liga": "NBA"},
    "ncaafb":  {"mod": americano, "dep": "americano", "ms": (("points", "points_opp"),), "total_step": 6.0, "spread": (-10.5, -6.5, -2.5, 2.5, 6.5, 10.5), "titulo": "NCAA FUTBOL AMERICANO", "liga": "NCAAFB"},
    "ncaamb":  {"mod": nba,      "dep": "nba",       "ms": (("points", "points_opp"),), "total_step": 8.0, "spread": (-8.5, -4.5, 0.5, 4.5, 8.5), "titulo": "NCAA BASQUET", "liga": "NCAAMB"},
    "futbol":  {"mod": futbol,   "dep": "futbol",    "ms": (("goals", "goals_opp"),), "total_step": 1.0, "spread": (),            "titulo": "FUTBOL (5 ligas)"},
}


def evaluar_capa(rep, filas, clave, unidad_cal=True):
    """Capa de totales walk-forward: en cada bloque calificado ajusta T* = a + b*T + c*M + d*E + nivel solo con los bloques
    anteriores (precalentamiento incluido) y agrega 'Total esperado (capa)' y 'Over/Under (capa)' al reporte
    (nucleo/capa_totales.py; C6 + C7 de trabajo/minar/2026-10-09_capa_totales.md)."""
    bloques = sorted({x["b"] for x in filas})
    for b in bloques:
        cur = [x for x in filas if x["b"] == b]
        if not cur:
            continue
        cal = cur[0]["cal"]
        prev = [x for x in filas if x["b"] < b]
        if len(prev) < CT.MIN_PREV:
            continue
        dest = rep if cur[0]["cal"] else rep.pre      # bloques de precalentamiento: entrenan la recalibracion
        if dest is None:
            continue
        coef, res = CT.entrenar([(x["pred"], x["real"], x["M"], x["E"], x["f"]) for x in prev])
        # basquet (10-oct-2026): capa con posesiones donde hay P; sin P (inicio de temporada) la capa de siempre
        pv = [x for x in prev if x.get("P") is not None]
        cp = rp = None
        if len(pv) >= CT.MIN_PREV:
            cp, rp = CT.entrenar_pos([(x["pred"], x["real"], x["M"], x["E"], x["P"], x["f"]) for x in pv])
        for x in cur:
            if cp is not None and x.get("P") is not None:
                t, rr = CT.total_pos(cp, x["pred"], x["M"], x["E"], x["P"]), rp
            else:
                t, rr = CT.total(coef, x["pred"], x["M"], x["E"]), res
            if x.get("casa"):
                en_la_linea(x["casa"][0], x["f"], x["gp"], b, cal, "Total (capa)", lambda L: CT.p_over(rr, t, L), x["casa"][1], x["real"], x["casa"][2])
            dest.partido(x["gp"])
            dest.add_val("Total esperado (capa)", t, x["real"], x["base"])
            for L, y, fr in x["ou"]:
                dest.add_prob("Over/Under (capa)", CT.p_over(rr, t, L), y, fr)


def guardar_capa(filas, clave):
    """Coeficientes y residuos de toda la muestra (precalentamiento + ventana) -> modelos/capa_totales.json."""
    if len(filas) < CT.MIN_PREV:
        return
    coef, res = CT.entrenar([(x["pred"], x["real"], x["M"], x["E"], x["f"]) for x in filas])
    est = ((RESULT.get(clave) or {}).get("Over/Under (capa)") or {}).get("estado", "sin_validar")
    pv = [x for x in filas if x.get("P") is not None]
    pos = None
    if len(pv) >= CT.MIN_PREV:
        cp, rp = CT.entrenar_pos([(x["pred"], x["real"], x["M"], x["E"], x["P"], x["f"]) for x in pv])
        pos = (cp, rp, len(pv))
    CT.guardar(io.BASE, clave, coef, res, len(filas), min(x["f"] for x in filas), max(x["f"] for x in filas), est, pos)


def en_la_linea(liga, f, gp, b, cal, mercado, p_gana, linea, valor, q):
    """Registra la prediccion en la linea REAL de la casa: P(valor > linea), sin contar lo que se devuelve."""
    if q is None or linea is None: return
    y, w = AN.resultado(valor, linea)
    if w: LINEA.setdefault(liga, []).append((f, str(gp), b, cal, mercado, AN.en_linea(p_gana, linea), q, y, w))


def marcador(h, campos):
    for a, b in campos:
        x, y = _f(h.get(a)), _f(h.get(b))
        if x is not None and y is not None:
            return x, y
    return None


def medio(x): return math.floor(x) + 0.5


def validar_equipos(clave, meses, bloque, liga=None):
    c = dict(CFG[clave]); mod = c["mod"]
    es_hockey = c["dep"] == "hockey"
    clave_json = clave if clave != "futbol" else "futbol_" + str(liga).lower()
    liga = liga or c.get("liga")
    if liga and clave == "futbol": c["titulo"] = "FUTBOL %s" % liga.upper()
    todos = mod._juegos(liga)
    G = []
    for f, gp, h, a in todos:
        m = marcador(h, c["ms"])
        if m: G.append((f, gp, h, a, m[0], m[1]))
    if len(G) < 500:
        print("\n%s: muestra insuficiente (%d juegos)." % (c["titulo"], len(G))); return
    ultimo = dt.date.fromisoformat(G[-1][0]); ini = ultimo - dt.timedelta(days=int(meses * 30.4))
    fechas = sorted({g[0] for g in G if g[0] >= ini.isoformat()})
    if not fechas:
        print("\n%s: sin juegos en la ventana." % c["titulo"]); return
    rep = Rep(); orig = io.cargar_juegos
    lgc = io.norm(liga); casa = LH.cargar(lgc)
    d_cal = dt.date.fromisoformat(fechas[0])
    con_capa = clave != "futbol" and PRECAL > 0
    n_pre = int(math.ceil(PRECAL * 30.4 / bloque)) if con_capa else 0
    d0 = d_cal - dt.timedelta(days=bloque * n_pre); nbl = 0; nb_tot = 0
    capa, ritmo = [], (CT.Ritmo([(g[0], g[2].get("team"), g[3].get("team"), g[4] + g[5]) for g in G]) if con_capa else None)
    posesiones = CT.Posesiones([(g[0], g[2].get("team"), g[3].get("team"), CT.posesiones_juego(g[2])) for g in G]) \
        if (con_capa and clave in ("nba", "ncaamb")) else None
    rep_cal = rep; rep_cal.pre = Rep()
    while d0 <= ultimo:
        d1 = d0 + dt.timedelta(days=bloque)
        blk = [g for g in G if d0.isoformat() <= g[0] < d1.isoformat()]
        prev = [g for g in G if g[0] < d0.isoformat()]
        cal = d0 >= d_cal
        rep = rep_cal if cal else rep_cal.pre     # precalentamiento: no se califica; entrena la recalibracion
        if blk and len(prev) >= 300:
            corte = d0.isoformat()
            io.cargar_juegos = lambda x, liga=None, _o=orig, _c=corte: [
                r for r in _o(x, liga) if (r.get("game_date") or "")[:10] < _c]
            try:
                est = mod.entrenar(liga)
            finally:
                io.cargar_juegos = orig
            nbl += 1 if cal else 0; nb_tot += 1
            tot_prev = [g[4] + g[5] for g in prev]; mar_prev = [g[4] - g[5] for g in prev]
            base_tot = sum(tot_prev) / len(tot_prev); base_mar = sum(mar_prev) / len(mar_prev)
            hw = sum(1 for g in prev if g[4] > g[5]) / len(prev)
            d_prev = sum(1 for g in prev if g[4] == g[5]) / len(prev)
            a_prev = 1 - hw - d_prev
            emp_prev = [1 if g[2].get("ended_in") in ("OT", "SO") else 0 for g in prev if g[2].get("ended_in") in ("REG", "OT", "SO")] if es_hockey else []
            emp_base = (sum(emp_prev) / len(emp_prev)) if len(emp_prev) >= 100 else None
            lineas = [medio(base_tot + k * c["total_step"]) for k in (-1, 0, 1)]
            fr_over = {L: sum(1 for t in tot_prev if t > L) / len(tot_prev) for L in lineas}
            for f, gp, h, a, gh, ga in blk:
                th, ta = h.get("team"), a.get("team")
                if es_hockey:
                    r = mod.predecir(est, th, ta, linea_total=lineas[1])
                elif clave == "futbol":
                    r = mod.predecir(est, th, ta, linea_total=2.5, handicap=0.0)
                else:
                    r = mod.predecir(est, th, ta, linea_total=lineas[1], linea_spread=0.0)
                if not r: continue
                rep.partido(gp)
                tot = gh + ga; mar = gh - ga
                if clave == "futbol":
                    real = 0 if gh > ga else (1 if gh == ga else 2)
                    rep.add_multi("1X2", (r["p_home"], r["p_draw"], r["p_away"]), real, (hw, d_prev, a_prev))
                    rep.add_prob("Local gana (sin empate)", r["p_home"], 1 if gh > ga else 0, hw)
                else:
                    rep.add_prob("Ganador", r["p_home"], 1 if gh > ga else 0, hw)
                k = casa.get(gp, f, th, ta) or {}
                reg = lambda m_, fn, ln, v, q_: en_la_linea(lgc, f, gp, nb_tot, cal, m_, fn, ln, v, q_)
                if clave == "futbol":
                    if k.get("q_1x2"):
                        for i_, (m_, p_) in enumerate((("Gana local", r["p_home"]), ("Empate", r["p_draw"]), ("Gana visita", r["p_away"]))):
                            reg(m_, lambda L, p_=p_: p_, 0.5, 1 if real == i_ else 0, k["q_1x2"][i_])
                    reg("Total", lambda L: mod.predecir(est, th, ta, linea_total=L, handicap=0.0)["p_over"], k.get("total"), tot, k.get("q_over"))
                    reg("Spread", lambda L: mod.predecir(est, th, ta, linea_total=2.5, handicap=-L)["p_handicap_home"],
                        -k["spread_home"] if k.get("spread_home") is not None else None, mar, k.get("q_cubre_home"))
                else:
                    if gh != ga: reg("Ganador", lambda L: r["p_home"], 0.5, 1 if gh > ga else 0, k.get("q_home"))
                    reg("Total", lambda L: mod.predecir(est, th, ta, linea_total=L)["p_over"], k.get("total"), tot, k.get("q_over"))
                    if not es_hockey:
                        reg("Spread", lambda L: mod.predecir(est, th, ta, linea_total=None, linea_spread=L)["p_cubre_home"],
                            -k["spread_home"] if k.get("spread_home") is not None else None, mar, k.get("q_cubre_home"))
                tp = r.get("total") if es_hockey else r.get("total_esperado")
                rep.add_val("Total esperado", tp, tot, base_tot)
                fila_capa = None
                if con_capa and tp is not None:
                    st = ritmo.estado(f, th, ta)
                    if st:
                        fila_capa = {"b": nb_tot, "cal": cal, "f": f, "gp": gp, "pred": tp, "real": tot, "base": base_tot,
                                     "M": st[0], "E": st[1], "ou": [], "casa": (lgc, k["total"], k["q_over"]) if k.get("total") else None,
                                     "P": posesiones.estado(f, th, ta) if posesiones is not None else None}
                        capa.append(fila_capa)
                if clave in ("nfl", "nba"):
                    rep.add_val("Margen esperado (local)", r["margen_esperado"], mar, base_mar)
                if es_hockey:
                    rep.add_val("Goles local esperados", r["xg_home"], gh, sum(g[4] for g in prev) / len(prev))
                    rep.add_val("Goles visita esperados", r["xg_away"], ga, sum(g[5] for g in prev) / len(prev))
                    # totales por equipo (10-oct-2026): O/U de los goles de cada equipo a la linea ~promedio de su lado,
                    # con los goles esperados del modelo (Poisson + prorroga, nucleo/motor_goles.mercados)
                    from nucleo import motor_goles as _MG
                    lq = (medio(sum(g[4] for g in prev) / len(prev)), medio(sum(g[5] for g in prev) / len(prev)))
                    mq = _MG.mercados(max(r["xg_home"], 0.2), max(r["xg_away"], 0.2), 1000, hockey.OT_LOCAL, [], lq)
                    rep.add_prob("Goles local O/U", mq["eq_h"], 1 if gh > lq[0] else 0, sum(1 for g in prev if g[4] > lq[0]) / len(prev))
                    rep.add_prob("Goles visita O/U", mq["eq_a"], 1 if ga > lq[1] else 0, sum(1 for g in prev if g[5] > lq[1]) / len(prev))
                if clave == "futbol":
                    for L in (1.5, 2.5, 3.5):
                        rr = mod.predecir(est, th, ta, linea_total=L, handicap=0.0)
                        fb = sum(1 for t in tot_prev if t > L) / len(tot_prev)
                        rep.add_prob("Over %.1f goles" % L, rr["p_over"], 1 if tot > L else 0, fb)
                    for hd in (-1.5, -0.5, 0.5, 1.5):
                        rr = mod.predecir(est, th, ta, linea_total=2.5, handicap=hd)
                        fb = sum(1 for m_ in mar_prev if m_ + hd > 0) / len(mar_prev)
                        rep.add_prob("Handicap local %+.1f" % hd, rr["p_handicap_home"], 1 if mar + hd > 0 else 0, fb)
                else:
                    for L in lineas:
                        rr = mod.predecir(est, th, ta, linea_total=L) if es_hockey else \
                            mod.predecir(est, th, ta, linea_total=L, linea_spread=None)
                        rep.add_prob("Over/Under (lineas ~promedio)", rr["p_over"], 1 if tot > L else 0, fr_over[L])
                        if fila_capa is not None:
                            fila_capa["ou"].append((L, 1 if tot > L else 0, fr_over[L]))
                if es_hockey and h.get("ended_in") in ("REG", "OT", "SO"):
                    # empate a los 60 minutos = termino en prorroga o shootout (las filas sin 'ended_in' no cuentan)
                    if emp_base is not None:
                        rep.add_prob("Empate a 60 min", r["p_60"]["empate"], 1 if h["ended_in"] in ("OT", "SO") else 0, emp_base)
                if es_hockey:
                    rep.add_prob("Puck line local -1.5", r["p_pl_home"], 1 if mar >= 2 else 0,
                                 sum(1 for m_ in mar_prev if m_ >= 2) / len(mar_prev))
                    rep.add_prob("Puck line visita +1.5", r["p_pl_away"], 1 if mar < 2 else 0,
                                 sum(1 for m_ in mar_prev if m_ < 2) / len(mar_prev))
                for s in c["spread"]:
                    rr = mod.predecir(est, th, ta, linea_total=None, linea_spread=float(s))
                    fb = sum(1 for m_ in mar_prev if m_ > s) / len(mar_prev)
                    rep.add_prob("Local cubre margen > %+g" % s, rr["p_cubre_home"], 1 if mar > s else 0, fb)
        d0 = d1
    rep = rep_cal
    guardar_bases(clave_json, [(g[4], g[5]) for g in G])
    if con_capa:
        evaluar_capa(rep, capa, clave_json)
    rep.imprimir("%s | ultimos %d meses, %d bloques de %d dias, entrenando solo con lo anterior%s" % (
        c["titulo"], meses, nbl, bloque, (" (capa de totales con %d meses previos de precalentamiento)" % PRECAL) if con_capa else ""), clave=clave_json)
    if con_capa:
        guardar_capa(capa, clave_json)


# ------------------------------------------------------------------ beisbol (MLB, NPB, KBO, ligas de invierno)
MESES_INVIERNO = 72


def validar_beisbol(liga, meses, bloque):
    """Walk-forward de beisbol con el mismo criterio que los demas deportes: Ganador (logistica entrenada solo con lo
    anterior), Total esperado, Over/Under en lineas ~promedio, Run line local -1.5 / visita +1.5 y run line a la linea
    del favorito. Escribe RESULT["beisbol_<liga>"]; plataforma lo lee para MLB/NPB/KBO."""
    from nucleo import features as F
    from modelos import beisbol as B
    feats, _ = F.construir("beisbol", liga, 5)
    lg = io.norm(liga)
    G = [r for r in feats if r["league"] == lg and r.get("y_home") is not None and r.get("total") is not None]
    G.sort(key=lambda r: r["game_date"])
    if len(G) < 500:
        print("\nBEISBOL %s: muestra insuficiente (%d juegos)." % (liga, len(G))); return
    ultimo = dt.date.fromisoformat(G[-1]["game_date"][:10]); ini = ultimo - dt.timedelta(days=int(meses * 30.4))
    from nucleo import abridores as AB
    VAB = AB.historicos(io.BASE, lg) if AB.aplica(lg) else {}
    K_AB, ESC_AB = AB.coeficientes(lg)
    from nucleo import parques as PQ
    VPQ = PQ.historicos(io.BASE, lg) if PQ.aplica(lg) else {}
    rep = Rep(); d_cal = max(ini, dt.date.fromisoformat(G[0]["game_date"][:10])); nbl = 0; nb_tot = 0
    n_pre = int(math.ceil(PRECAL * 30.4 / bloque)) if PRECAL > 0 else 0
    d0 = max(d_cal - dt.timedelta(days=bloque * n_pre), dt.date.fromisoformat(G[0]["game_date"][:10]))
    if d0 < d_cal:          # que los bloques de la ventana calificada empiecen donde empezaban sin precalentamiento
        d0 = d_cal - dt.timedelta(days=bloque * ((d_cal - d0).days // bloque))
    capa = []; ritmo = CT.Ritmo([(r["game_date"], r["home"], r["away"], r["total"]) for r in G]) if PRECAL > 0 else None
    # totales por equipo (10-oct-2026): motor de carreras as-of (nucleo/motor_carreras.py, parametros de
    # modelos/motor_carreras.json afinados antes de esta ventana) -> "Carreras local O/U" y "Carreras visita O/U"
    PMC, CMC = {}, None
    try:
        from nucleo import motor_carreras as MC
        CMC = MC.cfg_liga(lg)
        if CMC:
            _GM = MC.juegos(lg)
            _ABR, _ = MC.abridores_rel(lg, _GM)
            PMC = MC.correr(_GM, CMC["parametros"], _ABR, MC.parques_delta(lg, _GM), CMC["r_nb"])
    except Exception as e:
        print("  motor de carreras no disponible para %s: %s" % (lg, e))
    rep_cal = rep; rep_cal.pre = Rep(); lgc = lg.lower(); casa = LH.cargar(lgc)
    while d0 <= ultimo:
        d1 = d0 + dt.timedelta(days=bloque)
        blk = [r for r in G if d0.isoformat() <= r["game_date"][:10] < d1.isoformat()]
        prev = [r for r in G if r["game_date"][:10] < d0.isoformat()]
        cal = d0 >= d_cal
        rep = rep_cal if cal else rep_cal.pre
        if blk and len(prev) >= 300:
            modelo = B.entrenar_logistica(prev)
            if modelo:
                nbl += 1 if cal else 0; nb_tot += 1
                tot_prev = [r["total"] for r in prev]; mar_prev = [r["marg_home"] for r in prev]
                base_tot = sum(tot_prev) / len(tot_prev); hw = sum(r["y_home"] for r in prev) / len(prev)
                lineas = [medio(base_tot + k) for k in (-1, 0, 1)]
                fr_over = {L: sum(1 for t in tot_prev if t > L) / len(tot_prev) for L in lineas}
                fb_rl = sum(1 for m_ in mar_prev if m_ >= 2) / len(mar_prev)
                for r in blk:
                    p = B.prob(modelo, r)
                    xh, xa = B.carreras_esperadas(r)
                    if xh is None: continue
                    if B.COHERENTE:
                        xh, xa = B.ajustar_carreras(xh, xa, p)
                    if VAB:
                        # capa de abridores de KBO (nucleo/abridores.py, medida en utilidades/medir_abridores_kbo.py)
                        vh, va = VAB.get((r["gamePk"], r["home"])), VAB.get((r["gamePk"], r["away"]))
                        if vh and va:
                            sh, sa = AB.carreras_salvadas(r.get("df_home"), vh), AB.carreras_salvadas(r.get("df_away"), va)
                            p = 1 / (1 + math.exp(-(math.log(p / (1 - p)) + K_AB * (sh - sa))))
                            xh, xa = max(xh - ESC_AB * sa, 0.5), max(xa - ESC_AB * sh, 0.5)
                    if VPQ:
                        # capa de parque y clima (nucleo/parques.py, medida en utilidades/capas_totales_beisbol.py):
                        # el total del modelo no sabia donde se juega. Solo toca el total, no el ganador.
                        v = VPQ.get((r["gamePk"], r["home"]))
                        if v:
                            xh, xa = PQ.ajustar(xh, xa, lg, v[0], v[1], v[2])
                    tot, mar = r["total"], r["marg_home"]
                    f = r["game_date"][:10]; k = casa.get(r["gamePk"], f, r["home"], r["away"]) or {}
                    en_la_linea(lgc, f, r["gamePk"], nb_tot, cal, "Ganador", lambda L: p, 0.5, r["y_home"], k.get("q_home"))
                    en_la_linea(lgc, f, r["gamePk"], nb_tot, cal, "Total", lambda L: B.prob_over(r, L, xh, xa)[0], k.get("total"), tot, k.get("q_over"))
                    rep.partido(r["gamePk"])
                    rep.add_prob("Ganador", p, r["y_home"], hw)
                    rep.add_val("Total esperado", xh + xa, tot, base_tot)
                    fila_capa = None
                    if ritmo is not None:
                        st = ritmo.estado(r["game_date"][:10], r["home"], r["away"])
                        if st:
                            fila_capa = {"b": nb_tot, "cal": cal, "f": r["game_date"][:10], "gp": r["gamePk"], "pred": xh + xa, "real": tot,
                                         "base": base_tot, "M": st[0], "E": st[1], "ou": [], "casa": (lgc, k["total"], k["q_over"]) if k.get("total") else None}
                            capa.append(fila_capa)
                    for L in lineas:
                        po, _ = B.prob_over(r, L, xh, xa)
                        if po is not None and tot != L:
                            rep.add_prob("Over/Under (lineas ~promedio)", po, 1 if tot > L else 0, fr_over[L])
                            if fila_capa is not None:
                                fila_capa["ou"].append((L, 1 if tot > L else 0, fr_over[L]))
                    mc_ = PMC.get(str(r["gamePk"]))
                    if mc_ and CMC:
                        rh_ = (tot + mar) / 2.0; ra_ = tot - rh_
                        hp = [(x["total"] + x["marg_home"]) / 2.0 for x in prev]; ap_ = [x["total"] - y for x, y in zip(prev, hp)]
                        lq = (medio(sum(hp) / len(hp)), medio(sum(ap_) / len(ap_)))
                        mq = MC.mercados(mc_[0], mc_[1], CMC["r_nb"], [L for L in lineas if tot != L], lq)
                        # motor de carreras en el TOTAL (11-dic-2026): total esperado y O/U del motor, calificados igual
                        rep.add_val("Total esperado (motor)", mc_[0] + mc_[1], tot, base_tot)
                        for L, po_m in mq["over"].items():
                            rep.add_prob("Over/Under (motor)", po_m, 1 if tot > L else 0, fr_over[L])
                        rep.add_prob("Carreras local O/U", mq["eq_h"], 1 if rh_ > lq[0] else 0, sum(1 for v in hp if v > lq[0]) / len(hp))
                        rep.add_prob("Carreras visita O/U", mq["eq_a"], 1 if ra_ > lq[1] else 0, sum(1 for v in ap_ if v > lq[1]) / len(ap_))
                    rlh, rla = B.prob_run_line(r, 1.5, xh=xh, xa=xa)
                    if rlh is not None:
                        rep.add_prob("Run line local -1.5", rlh, 1 if mar >= 2 else 0, fb_rl)
                        rep.add_prob("Run line visita +1.5", rla, 1 if mar < 2 else 0, 1 - fb_rl)
                        # run line del FAVORITO del modelo (lo que cotiza la casa): -1.5 al favorito
                        if p >= 0.5:
                            rep.add_prob("Run line favorito -1.5", rlh, 1 if mar >= 2 else 0, fb_rl)
                        else:
                            fa = sum(1 for m_ in mar_prev if m_ <= -2) / len(mar_prev)
                            pf = sum(B._nb_pmf(i, xa) * B._nb_pmf(j, xh) for i in range(20) for j in range(20) if i - j >= 2)
                            rep.add_prob("Run line favorito -1.5", pf, 1 if mar <= -2 else 0, fa)
        d0 = d1
    rep = rep_cal
    guardar_bases("beisbol_" + lg.lower(), [((r["total"] + r["marg_home"]) / 2.0, (r["total"] - r["marg_home"]) / 2.0) for r in G])
    if ritmo is not None:
        evaluar_capa(rep, capa, "beisbol_" + lg.lower())
    rep.imprimir("BEISBOL %s | ultimos %d meses, %d bloques de %d dias, entrenando solo con lo anterior%s" % (
        liga.upper(), meses, nbl, bloque, (" (capa de totales con %d meses previos de precalentamiento)" % PRECAL) if ritmo is not None else ""),
        clave="beisbol_" + lg.lower())
    if ritmo is not None:
        guardar_capa(capa, "beisbol_" + lg.lower())


# ------------------------------------------------------------------ tenis
def _games_sets(score):
    """-> (games, sets, completo). Marcadores con RET/W/O/DEF no se usan."""
    s = (score or "").strip()
    if not s or any(ch.isalpha() for ch in s):
        return None, None, False
    g = ns = 0
    for tok in s.split():
        tok = tok.split("(")[0]
        if "-" not in tok: return None, None, False
        a, b = tok.split("-", 1)
        try: g += int(a) + int(b); ns += 1
        except ValueError: return None, None, False
    return g, ns, True


def _validar_breaks(ruta, corte, reps):
    """Breaks de tenis con el modelo de produccion (nucleo/breaks_tenis.py): ronda por ronda y con los coeficientes
    entrenados antes del ano de cada partido. Base: la historia de breaks de su circuito y formato."""
    from nucleo import breaks_tenis as BT
    H = {}; pend = []; ronda = None
    filas = BT.leer(ruta)
    con_pred = {id(r): x for r, x in BT.recorrer(filas, corte)}
    for r in filas:
        if (r["fecha"], r["ronda"]) != ronda:            # la base aprende de una ronda cuando ya termino
            for k, b in pend: H.setdefault(k, []).append(b)
            pend, ronda = [], (r["fecha"], r["ronda"])
        if r["breaks"] is None: continue
        clave = (r["tour"], r["bo"]); pend.append((clave, r["breaks"]))
        x, B = con_pred.get(id(r)), H.get(clave) or []
        m = BT.coeficientes(r["tour"], r["bo"], r["fecha"][:4]) if x else None
        if not m or len(B) <= 200: continue
        pmf, brk, mb = BT.distribucion(m, x), r["breaks"], sum(B) / len(B)
        rp_ = reps.setdefault(r["tour"], Rep()); tag = "%d sets" % r["bo"]; rp_.partido(id(r))
        rp_.add_val("Breaks totales [%s]" % tag, BT.media(pmf), brk, mb)
        for L in (medio(mb) - 1, medio(mb), medio(mb) + 1):
            rp_.add_prob("Breaks over/under [%s]" % tag, BT.p_linea(pmf, L)[0], 1 if brk > L else 0, sum(1 for b in B if b > L) / len(B))


def _validar_handicap(ruta, corte, reps):
    """Handicap de tenis (nucleo/handicap_tenis.py), ronda por ronda y con los coeficientes entrenados antes del ano de cada
    partido. Games: tres lineas del mejor ranking; sets: -1.5 (y -2.5 a cinco). Base: con que frecuencia cubria el mejor ranking."""
    from nucleo import handicap_tenis as HT
    H = {}; pend = []; ronda = None
    filas = HT.leer(ruta)
    con_pred = {id(r): x for r, x in HT.recorrer(filas, corte)}
    for r in filas:
        if (r["fecha"], r["ronda"]) != ronda:            # la base aprende de una ronda cuando ya termino
            for k, b in pend:                            # H[clave] = [partidos, {dif. de games: veces}, {dif. de sets: veces}]
                h = H.setdefault(k, [0, {}, {}]); h[0] += 1
                for c, v in zip(h[1:], b): c[v] = c.get(v, 0) + 1
            pend, ronda = [], (r["fecha"], r["ronda"])
        if not r["sets"] or None in r["rank"]: continue
        clave = (r["tour"], r["bo"]); fav = 1 if r["rank"][0] <= r["rank"][1] else -1
        games = fav * sum(a - b for a, b in r["sets"]); sets = fav * sum(1 if a > b else -1 for a, b in r["sets"])
        pend.append((clave, (games, sets)))
        x, B = con_pred.get(id(r)), H.get(clave) or [0, {}, {}]
        m = HT.coeficientes(r["tour"], r["bo"], r["fecha"][:4]) if x else None
        if not m or B[0] <= 200: continue
        tasa = lambda c, L: sum(n for v, n in c.items() if v + L > 0) / B[0]
        x = ([fav * v for v in x[0]], x[1])              # rasgos vistos desde el mejor ranking
        rp_ = reps.setdefault(r["tour"], Rep()); tag = "%d sets" % r["bo"]
        rp_.partido(id(r))
        dg, ds = HT.distribucion(m, x), HT.distribucion(m, x, "sets")
        rp_.add_prob("Ganador (modelo de handicap)", HT.p_linea(ds, 0)[0], 1 if sets > 0 else 0, 0.5)
        rp_.add_val("Diferencia de games [%s]" % tag, HT.media(dg), games, sum(v * n for v, n in B[1].items()) / B[0])
        for L in ((-1.5, -3.5, -5.5) if r["bo"] == 3 else (-3.5, -6.5, -9.5)):
            rp_.add_prob("Handicap games [%s]" % tag, HT.p_linea(dg, L)[0], 1 if games + L > 0 else 0, tasa(B[1], L))
        for L in ((-1.5,) if r["bo"] == 3 else (-1.5, -2.5)):
            rp_.add_prob("Handicap sets %+.1f [%s]" % (L, tag), HT.p_linea(ds, L)[0], 1 if sets + L > 0 else 0, tasa(B[2], L))


def validar_tenis(meses, min_j=10):
    ruta = os.path.join(io.BASE, "datos", "tenis.csv")
    if not os.path.exists(ruta):
        print("\nTENIS: falta datos\\tenis.csv"); return
    with _io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as fh:
        rows = list(csv.DictReader(fh))
    # orden por torneo y RONDA (27-dic-2026). Antes era por nombre del ganador dentro del torneo, asi que un partido de primera
    # ronda podia ver la final. Cada ronda se predice completa antes de que los jugadores aprendan de ella.
    from nucleo.breaks_tenis import RONDA
    ronda_de = lambda r: (r.get("tourney_date", ""), RONDA.get(r.get("round"), 3))
    rows.sort(key=ronda_de)
    # el mismo partido llega dos veces cuando ESPN y TML nombran distinto al torneo: misma pareja y mismos sets en 30 dias o
    # menos. Se queda la fila que trae el saque (27-dic-2026: 58 repetidos de 2026).
    def _dia(r):
        t = r.get("tourney_date", ""); return dt.date(int(t[:4]), int(t[4:6]), int(t[6:8])).toordinal() if len(t) >= 8 else 0
    vistos, quitar = {}, set()
    for i, r in enumerate(rows):
        k = (r.get("winner_name"), r.get("loser_name"), " ".join(x.split("(")[0] for x in (r.get("score") or "").split()))
        j = vistos.get(k)
        if k[2] and j is not None and _dia(r) - _dia(rows[j]) <= 30:
            if _f(r.get("w_svpt")) and not _f(rows[j].get("w_svpt")): quitar.add(j); vistos[k] = i
            else: quitar.add(i)
        else: vistos[k] = i
    rows = [r for i, r in enumerate(rows) if i not in quitar]
    ult = max((r.get("tourney_date", "") for r in rows), default="")
    if len(ult) < 8:
        print("\nTENIS: fechas no legibles"); return
    d_ult = dt.date(int(ult[:4]), int(ult[4:6]), int(ult[6:8]))
    corte = (d_ult - dt.timedelta(days=int(meses * 30.4))).strftime("%Y%m%d")
    reps = {}
    J = {}
    def g(n): return J.setdefault(n, {"sp": 0., "spw": 0., "rp": 0., "rpw": 0., "elo": {}})
    tsp = {}                      # circuito -> [puntos al saque, ganados]
    HH = {}   # lineas base (solo pasado) POR CIRCUITO: ATP y WTA tienen niveles de breaks muy distintos
    pend, ronda = [], None
    def aprender():
        for w, l, sup, wsv, wsw, lsv, lsw, tt, hist, bo, ok, games, nsets, brk, pr in pend:
            jw, jl = g(w), g(l)
            ew = jw["elo"].get(sup, 1500.0); el = jl["elo"].get(sup, 1500.0)
            if ok and games:
                if pr: hist.setdefault("res%d" % bo, []).append(games - pr["games_sin_ajuste"])
                hist["g%d" % bo].append(games); hist["ss%d" % bo].append(1 if nsets == (2 if bo == 3 else 3) else 0)
            if brk is not None:
                hist["br%d" % bo].append(brk)
                if pr: RESB.setdefault((hist["tour"], bo), []).append(brk - pr["breaks_esperados"])
            jw["sp"] += wsv; jw["spw"] += wsw; jw["rp"] += lsv; jw["rpw"] += (lsv - lsw)
            jl["sp"] += lsv; jl["spw"] += lsw; jl["rp"] += wsv; jl["rpw"] += (wsv - wsw)
            exp = 1 / (1 + 10 ** (-(ew - el) / 400)); jw["elo"][sup] = ew + 24 * (1 - exp); jl["elo"][sup] = el - 24 * (1 - exp)
            tt[0] += wsv + lsv; tt[1] += wsw + lsw
        del pend[:]
    for r in rows:
        if ronda_de(r) != ronda:
            aprender(); ronda = ronda_de(r)
        w, l = r.get("winner_name"), r.get("loser_name")
        sup = (r.get("surface") or "Hard").strip() or "Hard"
        bo = 5 if str(r.get("best_of")).split(".")[0] == "5" else 3
        try:
            wsv = float(r["w_svpt"]); wsw = float(r["w_1stWon"]) + float(r["w_2ndWon"])
            lsv = float(r["l_svpt"]); lsw = float(r["l_1stWon"]) + float(r["l_2ndWon"])
        except (KeyError, ValueError, TypeError):
            continue
        if not w or not l or wsv <= 0 or lsv <= 0: continue
        jw, jl = g(w), g(l)
        tour = (r.get("tour") or "TOUR").upper()
        tt = tsp.setdefault(tour, [0.0, 0.0])
        hist = HH.setdefault(tour, {"g3": [], "g5": [], "ss3": [], "ss5": [], "br3": [], "br5": [], "tour": tour})
        tour_spw = (tt[1] / tt[0]) if tt[0] else 0.635
        games, nsets, ok = _games_sets(r.get("score"))
        bpw, bpl = _f(r.get("w_bpFaced")), _f(r.get("l_bpFaced"))
        brk = None
        if None not in (bpw, bpl, _f(r.get("w_bpSaved")), _f(r.get("l_bpSaved"))):
            brk = (bpw - _f(r["w_bpSaved"])) + (bpl - _f(r["l_bpSaved"]))
        en_ventana = r.get("tourney_date", "") >= corte
        pr = None
        if en_ventana and jw["sp"] >= min_j * 50 and jl["sp"] >= min_j * 50:
            p1n, p2n = (w, l) if w < l else (l, w)
            j1, j2 = g(p1n), g(p2n)
            d1 = {"spw": j1["spw"] / j1["sp"], "rpw": j1["rpw"] / max(j1["rp"], 1)}
            d2 = {"spw": j2["spw"] / j2["sp"], "rpw": j2["rpw"] / max(j2["rp"], 1)}
            e1 = j1["elo"].get(sup, 1500.0); e2 = j2["elo"].get(sup, 1500.0)
            lineas = (20.5, 22.5, 24.5) if bo == 3 else (34.5, 38.5, 42.5)
            RES = hist.setdefault("res%d" % bo, [])
            aj = (sum(RES[-400:]) / len(RES[-400:])) if len(RES) >= 150 else 0.0     # sesgo de games, solo con el pasado
            pr = T.predecir(d1, d2, sup, bo, tour_spw, lineas[1], e1, e2, aj)
            AJUSTES.setdefault(tour, {})[str(bo)] = round(aj, 2)
            rp_ = reps.setdefault(tour, Rep()); tag = "%d sets" % bo; rp_.partido(id(r))
            y = 1 if p1n == w else 0
            fw = 0.5
            rp_.add_prob("Ganador", pr["p1"], y, fw)
            if ok and games:
                H = hist["g%d" % bo]
                if len(H) > 200:
                    mu0 = sum(H) / len(H)
                    rp_.add_val("Total games [%s]" % tag, pr["games_esperados"], games, mu0)
                    for L in lineas:
                        fb = sum(1 for x in H if x > L) / len(H)
                        rp_.add_prob("Over/Under games [%s]" % tag, (T.p_over_linea(pr, L) if hasattr(T, "p_over_linea") else T._p_over_games(pr["games_esperados"], L, T.SD_GAMES[bo])),
                                     1 if games > L else 0, fb)
                    S = hist["ss%d" % bo]
                    if len(S) > 200:
                        ps = pr["p_set_j1"]; n_need = 2 if bo == 3 else 3
                        pcor = pr.get("p_sets_corridos", ps ** n_need + (1 - ps) ** n_need)
                        rp_.add_prob("Ganador en sets corridos [%s]" % tag, pcor,
                                     1 if nsets == n_need else 0, sum(S) / len(S))
            if brk is not None and len(hist["br%d" % bo]) > 200:
                B = hist["br%d" % bo]
                RB = RESB.setdefault((tour, bo), [])
                ajb = (sum(RB[-400:]) / len(RB[-400:])) if len(RB) >= 150 else 0.0     # sesgo de breaks, solo con el pasado
                AJUSTES_BR.setdefault(tour, {})[str(bo)] = round(ajb, 2)     # solo lo usa la formula de respaldo de plataforma
        pend.append((w, l, sup, wsv, wsw, lsv, lsw, tt, hist, bo, ok, games, nsets, brk, pr))     # aprende al cerrar la ronda
    aprender()
    _validar_breaks(ruta, corte, reps)
    _validar_handicap(ruta, corte, reps)
    if not reps:
        print("\nTENIS: sin partidos en la ventana."); return
    for tour, rp_ in sorted(reps.items()):
        rp_.imprimir("TENIS %s | ultimos %d meses (as-of partido a partido)" % (tour, meses), clave="tenis_" + tour)


def medir_linea():
    """Modelo contra la casa en la linea REAL (LINEA), con todas las predicciones as-of que tienen linea historica. Por
    (liga, mercado): lo que promete y acierta el modelo, la casa sin comision y el modelo anclado a la casa
    (nucleo/anclaje.py, ajustado bloque a bloque con lo anterior). uso = "modelo" solo si el modelo o su version anclada le gana
    a la casa con el criterio de siempre; si no, "casa": la probabilidad que se publica es la de la casa."""
    ll = lambda p, y: -math.log(min(max(p if y else 1 - p, 1e-6), 1))
    def lado(P):
        P = [(max(p, 1 - p), 1 if (p >= .5) == (y == 1) else 0, w) for p, y, w in P if abs(p - .5) > 1e-9]; W = sum(x[2] for x in P)
        return {"promete": round(sum(x[0] * x[2] for x in P) / W, 3), "acierto": round(sum(x[1] * x[2] for x in P) / W, 3)} if W else None
    def contra(R, i, j):
        d = [r[8] * (ll(r[j], r[7]) - ll(r[i], r[7])) for r in R]; m, z, G = z_partido(d, [r[1] for r in R]); h = len(d) // 2
        ok = G >= 300 and m > 0 and z >= Z_MIN and sum(d[:h]) > 0 and sum(d[h:]) > 0
        return {"milesimas": round(1000 * m, 2), "z": round(z, 2), "pasa": ok}
    out = {}
    for lg_, F in LINEA.items():
        for m in dict.fromkeys(r[4] for r in F):
            R = sorted((r for r in F if r[4] == m), key=lambda r: r[0]); A = []
            for b in sorted({r[2] for r in R}):
                pr = [(r[5], r[6], r[7], r[8]) for r in R if r[2] < b]
                co = AN.ajustar(pr) if len(pr) >= AN.MIN_AJUSTE else (0.0, 0.0)
                A += [tuple(r) + (AN.aplicar(r[5], r[6], co),) for r in R if r[2] == b]
            if len(A) < 100: continue
            mod, anc = contra(A, 5, 6), contra(A, 9, 6); a, b = AN.ajustar([(r[5], r[6], r[7], r[8]) for r in R])
            out.setdefault(lg_, {})[m] = {"n": len(A), "desde": R[0][0], "hasta": R[-1][0],
                "modelo": lado([(r[5], r[7], r[8]) for r in A]), "casa": lado([(r[6], r[7], r[8]) for r in A]),
                "anclado": lado([(r[9], r[7], r[8]) for r in A]), "modelo_vs_casa": mod, "anclado_vs_casa": anc,
                "a": round(a, 4), "b": round(b, 4), "uso": "modelo" if mod["pasa"] else ("anclado" if anc["pasa"] else "casa")}
            x = out[lg_][m]; v = lambda d: "%4.1f / %4.1f" % (100 * d["promete"], 100 * d["acierto"]) if d else "   moneda  "
            print("%-10s %-13s n %5d | promete / acierta: modelo %s, casa %s | modelo contra casa z %+.2f, anclado z %+.2f | manda: %s" % (
                lg_, m, len(A), v(x["modelo"]), v(x["casa"]), mod["z"], anc["z"], x["uso"]))
    return out


def guardar_linea():
    """salida/validacion_linea_casa.json (la lee nucleo/anclaje.py). Una corrida parcial solo actualiza sus ligas."""
    import json
    if not LINEA: return
    ruta = io.ruta("salida", "validacion_linea_casa.json"); d = {"ligas": {}}
    try: d = json.load(open(ruta, encoding="utf-8"))
    except Exception: pass
    print("\nEN LA LINEA DE LA CASA (toda la historia con linea; lo que se devuelve no cuenta)")
    d["ligas"].update(medir_linea()); d["generado"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    json.dump(d, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def guardar():
    """Escribe salida/validacion_mercados.json (la lee plataforma.py). Mezcla con lo que ya habia: una corrida
    parcial (--deporte nba) solo actualiza ese deporte."""
    import json
    ruta = io.ruta("salida", "validacion_mercados.json"); d = {"deportes": {}}
    try:
        d = json.load(open(ruta, encoding="utf-8"))
    except Exception:
        pass
    if AJUSTES: d["ajustes_tenis"] = AJUSTES
    if AJUSTES_BR: d["ajustes_tenis_breaks"] = AJUSTES_BR
    d["generado"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    d["criterio"] = "n>=300, mejora a la base, z>=%.1f, mejora en las dos mitades, calibrado (prob |p media - tasa|<=%.2f) o sesgo<=0.10 desv. (conteos)" % (Z_MIN, CAL_MAX)
    d.setdefault("deportes", {}).update({k: v for k, v in RESULT.items() if not k.startswith("futbol_")})
    d.setdefault("bases", {}).update({k: v for k, v in BASES.items() if not k.startswith("futbol_")})
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    json.dump(d, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\nEscrito:", ruta)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deporte", default="hockey,nfl,nba,futbol,tenis")
    ap.add_argument("--meses", type=int, default=24)
    ap.add_argument("--bloque", type=int, default=30)
    ap.add_argument("--ligas", default="premier,laliga,seriea,bundesliga,ligue1,ligamx,mls",
                    help="ligas de futbol, cada una se valida con su propio modelo y su propia linea base")
    ap.add_argument("--beisbol", action="store_true", help="tambien totales y run line de beisbol (nucleo.evaluar)")
    a = ap.parse_args()
    for d in [x.strip() for x in a.deporte.split(",") if x.strip()]:
        if d == "tenis": validar_tenis(a.meses)
        elif d == "futbol":
            for lg in [x.strip() for x in a.ligas.split(",") if x.strip()]:
                validar_equipos(d, a.meses, a.bloque, lg)
        elif d == "beisbol":
            for lg in ("MLB", "NPB", "KBO", "LMP"):
                validar_beisbol(lg, a.meses, a.bloque)
            # 27-nov-2026 (Alejandro: "ya no quiero que nada este sin validar"): las ligas de invierno juegan ~35 juegos por
            # equipo al ano; con 24 meses no llegan a n 300. Se validan con 72 meses (6 temporadas), mismo criterio.
            for lg in ("LVBP", "LIDOM", "ABL"):
                validar_beisbol(lg, max(a.meses, MESES_INVIERNO), a.bloque)
        elif d == "hockey":
            for x in ("hockey", "hockey_shl", "hockey_liiga", "hockey_ahl", "hockey_del"): validar_equipos(x, a.meses, a.bloque)
        elif d == "ncaa":
            for x in ("ncaafb", "ncaamb"): validar_equipos(x, a.meses, a.bloque)
        elif d in CFG: validar_equipos(d, a.meses, a.bloque)
        else: print("deporte desconocido:", d)
    guardar(); guardar_linea()
    if os.environ.get("VOLCAR_LINEA"):
        import json; json.dump(LINEA, open(os.environ["VOLCAR_LINEA"], "w"))
    if a.beisbol:
        from nucleo import evaluar
        from modelos import beisbol
        for lg in ("MLB", "NPB", "KBO"):
            print("\n=== BEISBOL %s: totales ===" % lg)
            try: evaluar.correr_totales("beisbol", beisbol, lg)
            except Exception as e: print("  (%s)" % e)
            print("\n=== BEISBOL %s: run line ===" % lg)
            try: evaluar.correr_runline("beisbol", beisbol, lg)
            except Exception as e: print("  (%s)" % e)


if __name__ == "__main__":
    main()
