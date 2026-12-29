# -*- coding: utf-8 -*-
"""
utilidades/decidir_v2.py - DECISION POR CAPAS para todos los deportes menos beisbol (beisbol: utilidades/decidir.py).

Razona como lo hacemos a mano, con pesos medidos y todo guardado:
  1. Mercado: probabilidad sharp (Pinnacle; si no hay, consenso de casas) por lado, con la mejor cuota.
  (10-oct-2026: P_DESDE "modelo": p_final = p del modelo en todos los deportes; Pinnacle es referencia y la mezcla de
   abajo queda como sombra en p_mezcla / ev_mezcla.)
  2. Modelo: vota SOLO si ese mercado esta validado en esa liga (salida/validacion_mercados.json). Mezcla en logit: p_final = inv(logit(p_sharp) + w*(logit(p_modelo) - logit(p_sharp))),
     con w por liga (NHL 0.5, NFL 0.5 con -3.4 pp al over, NBA/NCAAF/tenis/futbol 0.35). Si el modelo esta
     "sin_validar" en ese mercado, pesa la mitad.
  3. EV = p_final * cuota - 1; confianza alta >= 8%, media 4-8%, baja 1-4%, minima < 1%; unidades 3/2/1/0.
     Cuota minima 1.70; sin cuota maxima. Solo Ganador y Total (nunca Spread). Siempre un lado del total.
  4. Brecha modelo-mercado en el lado del pick: ganador >= 10 pp -> minima y "revisar"; >= 15 pp -> "buscar la causa".
     Total: 10-15 pp baja un nivel de confianza (la probabilidad del total se mueve mas); >= 15 pp minima.
  5. Senales a favor / en contra (cada una con su fuente y su peso medido): modelo, mercado, movimiento de linea,
     capas medidas (tiros/PDO en NHL, L5/diferencial en NFL), back-to-back del rival, rebote tras 3+ derrotas,
     portero/abridor confirmado.
  6. Dudas medidas: bloques sin dato, modelo sin validar, una sola casa, portero sin confirmar, pocos juegos de
     temporada, capas no aplicadas; cada duda dice cuanto puede mover la decision.
Devuelve por partido: ganador (lado, p_final, cuota, EV, confianza, unidades, cuota_min, conteo, por_que_si, por_que_no),
total (igual, siempre con lado), dudas y un texto de razonamiento. picks_del_dia.py lo usa para la lista oficial.

    python utilidades\\decidir_v2.py            (imprime las decisiones de hoy; no escribe nada: lo escribe picks_del_dia)
Solo stdlib.
"""
import argparse, datetime as dt, io, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from nucleo import sharp as _sharp
except Exception:
    _sharp = None
try:
    from modelos import beisbol as _bb          # binomial negativa con la dispersion medida por liga
except Exception:
    _bb = None
try:
    from nucleo import capa_angulos as _capa_ang   # 27-nov-2026: angulos combinados en logit sobre el mercado
except Exception:
    _capa_ang = None


_DOBLES = None
DH_EFECTO = {"lmp": -2.09, "lvbp": -1.76, "abl": -1.53, "lidom": None, "mlb": -0.44}


def _doble_cartelera(rec):
    """27-nov-2026: True si en proximos.json hay otro juego de los mismos dos equipos el mismo dia (doble cartelera; en
    ligas de invierno se juegan a 7 entradas)."""
    global _DOBLES
    if _DOBLES is None:
        _DOBLES = {}
        try:
            sal = os.path.join(REPO, "salida") if os.path.exists(os.path.join(REPO, "salida", "proximos.json")) else os.path.join(BASE, "salida")
            with io.open(os.path.join(sal, "proximos.json"), encoding="utf-8") as f:
                for q in json.load(f).get("partidos") or []:
                    if q.get("deporte") == "beisbol":
                        k = (q.get("liga"), q.get("fecha"), frozenset((q["home"]["nombre"], q["away"]["nombre"])))
                        _DOBLES[k] = _DOBLES.get(k, 0) + 1
        except Exception:
            pass
    k = (rec.get("liga"), rec.get("fecha"), frozenset((rec["home"]["nombre"], rec["away"]["nombre"])))
    return _DOBLES.get(k, 0) >= 2


def _senal_doble(rec, tipo, lado):
    if tipo != "Total" or rec.get("deporte") != "beisbol" or lado not in ("over", "under") or not _doble_cartelera(rec):
        return []
    ef = DH_EFECTO.get(rec.get("liga"))
    txt = ("%+.2f carreras contra la media de la liga (medido 27-nov-2026)" % ef) if ef is not None else "sin medicion en esta liga"
    return [{"capa": "doble cartelera (juegos a 7 entradas en invierno)", "dir": 1 if lado == "under" else -1, "valor": txt,
             "peso": "contexto: en LMP el under pego 62 % contra 50 % del precio (n 100, z 2.39, muestra corta)"}]


def _senal_sombra(p, ps, dec):
    """27-nov-2026 (Alejandro: "dejalo asi pero que se considere"): la capa en sombra no mueve p ni EV, pero entra al conteo
    de senales a favor / en contra cuando mueve 1 pp o mas."""
    if ps is None or abs(ps - p) < 0.01:
        return []
    ev = (" (EV con capa %+.1f%%)" % (100 * (ps * dec - 1))) if dec else ""
    return [{"capa": "capa de angulos en sombra", "dir": 1 if ps > p else -1, "valor": "%+.1f pp%s" % (100 * (ps - p), ev),
             "peso": "sombra: medida contra el mercado, sin activar (claude/capa-bayesiana-nhl-2026-11-27.md)"}]


def _senales_angulos(act, pp):
    """Una senal por angulo de la capa bayesiana (dir segun el signo de su aporte al lado)."""
    out = []
    if not act:
        return out
    tot = sum(a["beta"] * a["x"] for a in act) or 1e-9
    for a in act:
        parte = pp * (a["beta"] * a["x"]) / tot        # pp que este angulo aporta al lado evaluado
        out.append({"capa": "angulo %s (%s)" % (a["codigo"], a["descripcion"]), "dir": 1 if parte > 0 else -1 if parte < 0 else 0,
                    "valor": "%+.1f pp" % (100 * parte), "peso": "capa bayesiana, beta %+.3f (sd %.3f)" % (a["beta"], a["sd_post"])})
    return out

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# NFL 0.5 -> 0.0 (10-oct-2026, aprobado por Alejandro; trabajo/minar/2026-10-10_motor_puntos.md): contra el cierre de 2023-2026
# (n ~900) cualquier peso del modelo empeora la probabilidad del mercado: con 0.5, moneyline z -2.59, spread -2.57, total
# -2.13; con 0.1 ya resta (z -1.1). El motor de puntos tampoco suma (apilado con el cierre: z -0.24 / -1.50 / -1.04).
PESO_MODELO = {"nhl": 0.5, "shl": 0.5, "liiga": 0.5, "ahl": 0.5, "del": 0.5, "nfl": 0.0, "ncaafb": 0.35, "nba": 0.35, "ncaamb": 0.35, "atp": 0.35, "wta": 0.35}
PESO_DEFAULT = 0.25                     # futbol y lo demas
# REGLA 4-oct (tarde): solo se apuesta lo VALIDADO. Si utilidades/validar_mercados.py no certifico ese mercado en esa
# liga (walk-forward, n>=300, z>=2, mejora en las dos mitades, calibrado), no hay pick: ni con peso reducido ni con
# nota al pie. El modelo se sigue mostrando como lectura, con 0 unidades.
SOLO_VALIDADO = True
AJUSTE_OVER = {"nfl": -0.034}           # el modelo de NFL sobreestima el over 3.4 pp (medido)
# 11-oct-2026 (aprobado por Alejandro: "si 1 y 2"): picks en su rango de tipster, cuota 1.80 a 4.50; fuera los perros puros
# (p del modelo < 40 % en el ganador: medido -5.7 % con p < 35 %, n 7,101, z -3.3) y fuera si la linea sharp se movio 1 pp o
# mas en contra. Etiqueta "por medir en vivo": ninguna regla en este rango paso la validacion
# (trabajo/minar/2026-10-11_cuotas_chidas.md); se miden en el track record.
CUOTA_MIN = 1.80
CUOTA_MAX_PICK = 4.50
P_MIN_GANADOR = 0.40
MOV_CONTRA = -1.0                       # pp en el lado del pick (mercado_publico / movs)
ETIQUETA = "estilo Alejandro: cuota 1.80-4.50, modelo >= 40 %, linea sin moverse en contra (por medir en vivo)"
CUOTA_LONGSHOT = 4.0                    # arriba de +300 la confianza baja un nivel
UNIDADES = {"alta": 3, "media": 2, "baja": 1, "minima": 0, "sin_cuota": 0, "solo_mercado": 0}
BRECHA_REVISAR, BRECHA_BUSCAR = 0.10, 0.15
# 11-oct-2026: un equipo con menos de MIN_HISTORIA partidos en los datos (ascendido, nuevo, o un hueco del colector)
# no genera pick: el modelo lo lee con casi nada (Hull City con 5, Krefeld con 3 en la DEL).
MIN_HISTORIA = 15
TZ = -6
# total: desviacion del total real alrededor del esperado del modelo, por deporte (de los MAE medidos: sd ~ 1.25*MAE)
SD_TOTAL = {"americano": 13.0, "nba": 19.0, "beisbol": 4.3, "tenis": 4.5}
# 10-oct-2026 (Alejandro: "yo tengo mi modelo y angulos y todo mi poder estadistico y luego buscar en que casa paga bien;
# Pinnacle puede ser una referencia"): en todos los deportes p_final = p del modelo (con sus capas). Pinnacle queda como
# referencia (p_sharp y la diferencia en pp) y la mezcla de antes se guarda como sombra (p_mezcla, ev_mezcla) para medir
# en vivo cual de los dos rinde. El aviso de diferencia (BRECHA_REVISAR) sigue: 10+ pp arriba de Pinnacle = revisar, 0 u.
# EDGELINE_P_DESDE=mezcla regresa al sistema anterior.
P_DESDE = os.environ.get("EDGELINE_P_DESDE", "mezcla")
# 18-oct-2026 (Alejandro, opcion 2): p_final = mezcla en logit con Pinnacle, peso FIJO del modelo: ganador 0.35 (NFL 0.0,
# medido 10-oct), total 0.0. Simulacion 1-18 oct (trabajo/minar/2026-10-18_mezcla_pinnacle.md, n 947): Pinnacle predice
# mejor que el modelo (z 2.46); en totales el mejor peso del modelo es 0; modelo solo -37.32 u en 314, w 0.35 -10.82 u en 161.
# Los pesos dinamicos quedan solo como medicion (salida/pesos_dinamicos.json).
PESO_FIJO = {"Ganador": 0.35, "Total": 0.0}
PESO_FIJO_LIGA = {("nfl", "Ganador"): 0.0, ("lmp", "Ganador"): 0.0, ("lvbp", "Ganador"): 0.0, ("lidom", "Ganador"): 0.0,
                  ("abl", "Ganador"): 0.0}
# 27-nov-2026 (Alejandro: "ya no quiero que nada este sin validar"): en LVBP, LIDOM y ABL el modelo de ganador no le gana a la
# tasa historica (walk-forward 72 meses: z -1.19, -1.24, +1.57 con n 183). Ahi el ganador sale del MERCADO (Pinnacle sin vig
# + capa de angulos): el precio de Pinnacle es la probabilidad validada y el pick sale de comprar mejor cuota.
# 27-dic-2026 (trabajo/minar/2026-12-27_linea_casa.md): donde la historia con cuotas dice que la casa predice mejor que el modelo
# (salida/validacion_linea_casa.json: NBA, NCAA, NFL, NHL, MLB y 7 ligas de futbol), el modelo pesa 0 en vez de 0.35.
# EDGELINE_PESO_CASA=0 regresa al 0.35.
def peso_fijo(liga, tipo):
    from nucleo import anclaje
    return 0.0 if anclaje.manda_casa(liga, tipo) else PESO_FIJO_LIGA.get((liga, tipo), PESO_FIJO.get(tipo, 0.0))


MERCADO_BASE = {"lmp", "lvbp", "lidom", "abl"}
# 27-nov-2026 (Alejandro: "lo que quiero es ganar"): en LMP la mezcla 0.35 empeora al cierre de BetExplorer (z -1.88, 6 de 7
# temporadas; CLAUDE.md "LMP, mediciones del 27-nov-2026"): p = mercado + capa de angulos. El modelo queda como FILTRO:
# si le da al lado del pick MENOS que el mercado (va en contra de la ventaja), 0 u.
FILTRO_DIRECCION = {"lmp"}
EV_MAX_LINEA = 0.12          # una linea con mas de 12% de EV contra el modelo mezclado suele ser vieja o de otro mercado: se ignora
_EVENTOS = None


def _lg(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _inv(z):
    return 1.0 / (1.0 + math.exp(-z))


def confianza(ev):
    if ev is None:
        return "sin_cuota"
    return "alta" if ev >= 0.08 else "media" if ev >= 0.04 else "baja" if ev >= 0.01 else "minima"


UNIDADES_CERO = ("minima", "sin_cuota", "solo_mercado")


def _lados(rec, tipo):
    """{lado: entrada de rec['picks']} del mercado (Ganador / Total)."""
    out = {}
    for k in rec.get("picks") or []:
        if k["mercado"].split()[0] == tipo and k.get("lado") in ("home", "away", "over", "under"):
            out[k["lado"]] = k
    return out


def _w_txt(rec, tipo):
    return peso_fijo(rec.get("liga"), tipo)


def _senales(rec, tipo, lado, p_mod, p_sharp, mov):
    """Lista de senales con direccion (+1 a favor del lado, -1 en contra, 0 neutra), fuente y peso medido."""
    s = []
    m = rec.get("modelo") or {}
    if p_mod is not None and p_sharp is not None:
        dif = p_mod - p_sharp
        s.append({"capa": "modelo vs mercado", "dir": 1 if dif >= 0.01 else (-1 if dif <= -0.01 else 0), "valor": "%+.1f pp" % (100 * dif), "peso": ("modelo %.0f %% + Pinnacle %.0f %%" % (100 * _w_txt(rec, tipo), 100 * (1 - _w_txt(rec, tipo)))) if P_DESDE == "mezcla" else "voto completo (w por liga)"})
    elif p_mod is not None:
        s.append({"capa": "modelo", "dir": 1 if p_mod > 0.5 else -1, "valor": round(p_mod, 3), "peso": "sin cuota: el modelo es la unica probabilidad"})
    if mov is not None and abs(mov) >= 1.0:
        s.append({"capa": "movimiento de linea", "dir": 1 if mov > 0 else -1, "valor": round(mov, 1), "peso": "informacion, no ventaja (medido en futbol: apostar al movimiento pierde)"})
    cm = m.get("capas_medidas") or {}
    if tipo == "Ganador" and cm.get("aplicado"):
        pp = cm.get("ajuste_pp") or 0.0
        d = 1 if (pp > 0) == (lado == "home") else -1
        if abs(pp) >= 1.0:
            s.append({"capa": "capas medidas (%s)" % ("tiros L10 y PDO" if rec["liga"] == "nhl" else "L5 y diferencial"), "dir": d, "valor": round(abs(pp), 1),
                      "peso": "ya dentro del modelo: %+.1f pp" % pp})
    dsc = m.get("descanso") or {}
    if tipo == "Ganador" and (dsc.get("home_b2b") or dsc.get("away_b2b")):
        rival_b2b = dsc.get("away_b2b") if lado == "home" else dsc.get("home_b2b")
        propio_b2b = dsc.get("home_b2b") if lado == "home" else dsc.get("away_b2b")
        if rival_b2b and not propio_b2b:
            s.append({"capa": "rival en back-to-back", "dir": 1, "valor": 1, "peso": "+1.7 milesimas; cansado gana 44% vs 51% (ya en el modelo)"})
        elif propio_b2b and not rival_b2b:
            s.append({"capa": "propio back-to-back", "dir": -1, "valor": 1, "peso": "idem"})
    fr = rec.get("forma") or {}
    if tipo == "Ganador" and rec.get("deporte") in ("beisbol", "hockey"):
        for side, sign in (("home", 1 if lado == "home" else -1), ("away", 1 if lado == "away" else -1)):
            racha = str(((fr.get(side) or {}).get("racha")) or "")
            try:
                n = int(racha[1:])
            except ValueError:
                n = 0
            if racha.startswith("L") and n >= 3:
                s.append({"capa": "%s viene de %d derrotas" % (side, n), "dir": sign, "valor": racha, "peso": "+2-3 pp de rebote (medido)"})
            elif racha.startswith("W") and n >= 3:
                s.append({"capa": "%s viene de %d victorias" % (side, n), "dir": -sign, "valor": racha, "peso": "-1 a -2 pp (medido)"})
    por = m.get("porteros") or {}
    if tipo == "Ganador" and rec.get("liga") == "nhl":
        for side, sign in (("home", 1 if lado == "home" else -1), ("away", 1 if lado == "away" else -1)):
            p = por.get(side) or {}
            if p and str(p.get("estado", "")).lower().startswith("confirm"):
                s.append({"capa": "portero %s confirmado (%s)" % (side, p.get("portero")), "dir": 0, "valor": p.get("sv_ventana"), "peso": "contexto: sv% de 10 juegos no predice (medido ~0)"})
    return s


def _dudas(rec, tipo, lado_k, p_sharp, fuente):
    d = []
    m = rec.get("modelo") or {}
    val = (rec.get("validacion") or {}).get(tipo)
    if val and val != "publicable":
        d.append({"duda": "mercado %s: el modelo todavia no le gana a la tasa historica en esta liga" % tipo, "efecto": "el modelo no vota: p_final = mercado; no se apuesta"})
    if p_sharp is None:
        d.append({"duda": "sin cuota de mercado", "efecto": "p_final = modelo; el pick vale solo si pagan la cuota minima"})
    elif fuente == "una_casa":
        d.append({"duda": "una sola casa (no Pinnacle)", "efecto": "la probabilidad de mercado puede estar 1-2 pp desviada"})
    bl = rec.get("bloques") or {}
    for b, v in bl.items():
        if isinstance(v, dict) and not v.get("ok") and b in ("forma", "estadisticas_equipo", "jugadores_clave", "movimiento"):
            d.append({"duda": "sin %s (%s)" % (b, v.get("motivo") or "sin dato"), "efecto": "contexto incompleto; no cambia p_final"})
    cm = m.get("capas_medidas")
    if cm is not None and not cm.get("aplicado") and not cm.get("contexto"):
        d.append({"duda": "capas medidas no aplicadas (%s)" % cm.get("motivo", ""), "efecto": "faltan hasta +-6 pp de ajuste"})
    if rec.get("liga") == "nhl" and tipo == "Ganador":
        por = m.get("porteros") or {}
        for side in ("home", "away"):
            p = por.get(side)
            if not p:
                d.append({"duda": "portero de %s sin anunciar" % side, "efecto": "titular vs suplente: 3.5 pp en bruto, ~0 tras controlar por equipo"})
            elif not str(p.get("estado", "")).lower().startswith("confirm"):
                d.append({"duda": "portero de %s sin confirmar (%s)" % (side, p.get("portero")), "efecto": "idem"})
    for side in ("home", "away"):
        n = (((rec.get("forma") or {}).get(side) or {}).get("osciladores_detalle") or {}).get("n_temporada")
        if n is not None and n < 5:
            d.append({"duda": "%s con %d juegos de temporada" % (side, n), "efecto": "diferencial de temporada poco fiable; el ELO manda"})
            break
    return d


def _eventos():
    """salida/cuotas_casas.json (todas las casas, todas las lineas) cargado una vez."""
    global _EVENTOS
    if _EVENTOS is None:
        _EVENTOS = []
        if _sharp is not None:
            for base in (os.path.join(REPO, "salida"), os.path.join(BASE, "salida")):
                ruta = os.path.join(base, "cuotas_casas.json")
                if os.path.exists(ruta):
                    _EVENTOS = _sharp.cargar(ruta)[0] or []
                    break
    return _EVENTOS


def _pois_cdf(k, mu):
    """P(X <= k) Poisson."""
    if k < 0:
        return 0.0
    t = math.exp(-mu); acc = t
    for i in range(1, int(k) + 1):
        t *= mu / i; acc += t
    return min(1.0, acc)


def _apilar_motor(rec, linea, r):
    """MLB (motor de carreras, 10-oct-2026, z 2.11 contra la capa): over/under = logistica sobre [logit capa, logit motor].
    Solo en lineas .5 (sin push) y donde modelos/motor_carreras.json trae apilado_ou."""
    mc = (rec.get("modelo") or {}).get("motor_carreras") or {}
    if not mc or abs(linea - round(linea)) < 1e-9 or not (mc.get("aplicado") or {}).get("ou_apilado"):
        return r
    try:
        from nucleo import motor_carreras as _MC
        c = _MC.cfg_liga(rec.get("liga"))
        pm = _MC.mercados(mc["x_home"], mc["x_away"], c["r_nb"], [linea], (mc["linea_home"], mc["linea_away"]))["over"][linea]
        pa = _MC.apilar_over(rec.get("liga"), r[0], pm)
        return (pa, 1 - pa, 0.0) if pa is not None else r
    except Exception:
        return r


def p_over_modelo(rec, linea):
    """Probabilidad del modelo de que el total pase la linea: (p_over, p_under, p_push) desde el total esperado."""
    m = rec.get("modelo") or {}
    mu = m.get("total")
    if mu is None:
        return None
    P = {float(k): v for k, v in ((m.get("total_bayes") or {}).get("p_over_por_linea") or {}).items()}
    if linea in P: return P[linea], 1 - P[linea], 0.0            # LMP: distribucion del modelo bayesiano (29-dic-2026)
    if linea - .5 in P and linea + .5 in P: return P[linea + .5], 1 - P[linea - .5], P[linea - .5] - P[linea + .5]
    ct = m.get("capa_totales") or {}
    if ct.get("aplicado") and ct.get("clave"):
        # capa de totales (nucleo/capa_totales.py): la distribucion es la de sus residuos, la misma con que se valido
        try:
            from nucleo import capa_totales as _CT
            r = _CT.probs_linea(BASE, ct["clave"], ct["total"], linea, ct.get("residuos") or "residuos")
            if r:
                return _apilar_motor(rec, linea, r)
        except Exception:
            pass
    dep = rec.get("deporte"); tipo = rec.get("tipo")
    entera = abs(linea - round(linea)) < 1e-9
    if dep == "beisbol" and _bb is not None:
        rd = _bb.disp_total(rec.get("liga"))
        piso = int(math.floor(linea))
        pu = sum(_bb._nb_pmf(k, mu, rd) for k in range(0, piso + 1))
        if entera:
            push = _bb._nb_pmf(int(linea), mu, rd)
            return 1 - pu, max(0.0, pu - push), push
        return 1 - pu, pu, 0.0
    if dep in ("hockey", "futbol"):
        if entera:
            po = 1 - _pois_cdf(linea, mu); pu = _pois_cdf(linea - 1, mu)
        else:
            po = 1 - _pois_cdf(math.floor(linea), mu); pu = 1 - po
        return po, pu, max(0.0, 1 - po - pu)
    sd = SD_TOTAL.get("tenis" if tipo == "tenis" else dep, 10.0)
    def phi(z): return 0.5 * (1 + math.erf(z / math.sqrt(2)))
    if tipo == "tenis" and m.get("p_over") is not None and m.get("linea_total") is not None:
        # Tenis: el total de games es bimodal (2 o 3 sets) y el modelo calcula p_over en su linea con su propia distribucion.
        # La normal se centra para reproducir ESA probabilidad en esa linea (antes se centraba en el total esperado y
        # podia dar el lado contrario: 6-oct, Kovacevic-Berrettini, modelo 47.9% al over de 23.5 y la normal 64%).
        from statistics import NormalDist
        po0 = min(max(float(m["p_over"]), 0.01), 0.99)
        mu = float(m["linea_total"]) - sd * NormalDist().inv_cdf(1 - po0)
    if entera:
        po = 1 - phi((linea + 0.5 - mu) / sd); pu = phi((linea - 0.5 - mu) / sd)
    else:
        po = 1 - phi((linea - mu) / sd); pu = 1 - po
    return po, pu, max(0.0, 1 - po - pu)


def _dec_am(x):
    x = float(x)
    return 1 + x / 100.0 if x > 0 else 1 + 100.0 / abs(x)


def comprar_linea(rec, w, excluir_casas=None):
    """Recorre TODAS las lineas de total de todas las casas y devuelve el (lado, linea, casa) con mejor EV, mezclando el
    modelo (p a esa linea) con el mercado de esa casa sin vig con el peso w. El margen en totales suele estar en la
    linea (6.0 vs 6.5), no en la cuota. Devuelve None si no hay evento o no hay lineas con los dos lados."""
    ev = None
    if _sharp is not None and _eventos():
        try:
            ev = _sharp._ev_de_partido(_eventos(), rec["liga"], _sharp.utc_de(rec), rec["home"]["nombre"], rec["away"]["nombre"])
        except Exception:
            ev = None
    if not ev:
        return None
    excl = set(excluir_casas or (getattr(_sharp, "EXCLUIR", set()) if _sharp else set()))
    lados = _sharp._lados(ev, "totals")
    opciones = []
    for casa, d in lados.items():
        if casa in excl or "over" not in d or "under" not in d:
            continue
        (co, pto), (cu, ptu) = d["over"], d["under"]
        if pto is None or ptu is None or abs(float(pto) - float(ptu)) > 1e-6:
            continue
        L = float(pto); do, du = _dec_am(co), _dec_am(cu)
        po_m, pu_m = 1.0 / do, 1.0 / du; s_ = po_m + pu_m
        po_mkt, pu_mkt = po_m / s_, pu_m / s_
        pm = p_over_modelo(rec, L)
        if pm is None:
            continue
        po_mod, pu_mod, push = pm
        # mezcla sobre probabilidad condicional a no-push
        def mix(p_mkt, p_mod):
            return _inv(_lg(p_mkt) + w * (_lg(p_mod) - _lg(p_mkt)))
        po_f = mix(po_mkt, po_mod / max(1e-6, 1 - push)) * (1 - push)
        pu_f = mix(pu_mkt, pu_mod / max(1e-6, 1 - push)) * (1 - push)
        for lado, dec, pf, pmk, pmo in (("over", do, po_f, po_mkt, po_mod), ("under", du, pu_f, pu_mkt, pu_mod)):
            evv = pf * dec - 1 + push * 1.0 * 0  # push devuelve la apuesta: EV = pf*dec + push*1 - 1
            evv = pf * dec + push - 1
            if evv > EV_MAX_LINEA:
                continue
            opciones.append({"casa": casa, "linea": L, "lado": lado, "decimal": round(dec, 3), "cuota_am": co if lado == "over" else cu,
                             "p_mercado": round(pmk, 4), "p_modelo": round(pmo, 4), "p_final": round(pf, 4), "p_push": round(push, 4), "ev": round(evv, 4)})
    if not opciones:
        return None
    opciones.sort(key=lambda o: -o["ev"])
    mejor = opciones[0]
    lineas = sorted({o["linea"] for o in opciones})
    return {"mejor": mejor, "n_casas": len({o["casa"] for o in opciones}), "lineas_disponibles": lineas,
            "top": opciones[:5]}


def decidir_mercado(rec, tipo, movs=None):
    """Decision de un mercado (Ganador o Total): evalua los dos lados y se queda con el de mejor EV (o mayor p sin cuota)."""
    m = rec.get("modelo") or {}
    liga = rec["liga"]
    if P_DESDE == "mezcla":
        w0 = peso_fijo(liga, tipo)
    else:
        w0 = PESO_MODELO.get(liga, PESO_DEFAULT)
        try:
            # peso dinamico (10-oct-2026): el previo de la liga se mezcla con el peso que mejor predice EN VIVO frente a la foto
            # de Pinnacle al registrar (utilidades/pesos_dinamicos.py -> salida/pesos_dinamicos.json), segun la muestra.
            from nucleo import pesos_dinamicos as _PD
            w0 = _PD.peso(liga, tipo, w0)
        except Exception:
            pass
    val = (rec.get("validacion") or {}).get(tipo)
    validado = (val == "publicable")
    w = w0 if validado else 0.0        # sin validacion el modelo no vota: la probabilidad es la del mercado
    lados = _lados(rec, tipo)
    if (not validado and tipo == "Ganador" and liga in MERCADO_BASE and w0 == 0.0
            and any((k or {}).get("p_sharp") is not None for k in lados.values())):
        validado = True                # la probabilidad es la de Pinnacle (validada por el mercado), no la del modelo
    if not lados:
        if tipo == "Ganador" and m.get("p_home") is not None:
            lados = {"home": {"p_modelo": m["p_home"], "p_sharp": None, "decimal": None, "cuota": None, "fuente": "sin_cuota", "mercado": "Ganador"},
                     "away": {"p_modelo": m["p_away"], "p_sharp": None, "decimal": None, "cuota": None, "fuente": "sin_cuota", "mercado": "Ganador"}}
        elif tipo == "Total" and m.get("p_over") is not None and m.get("linea_total") is not None:
            lados = {"over": {"p_modelo": m["p_over"], "p_sharp": None, "decimal": None, "cuota": None, "fuente": "sin_cuota", "mercado": "Total %s" % m["linea_total"]},
                     "under": {"p_modelo": 1 - m["p_over"], "p_sharp": None, "decimal": None, "cuota": None, "fuente": "sin_cuota", "mercado": "Total %s" % m["linea_total"]}}
        else:
            return None
    evals = []
    for lado, k in lados.items():
        p_mod = k.get("p_modelo"); p_sh = k.get("p_sharp"); dec = k.get("decimal")
        if p_mod is None and p_sh is None:
            continue
        if tipo == "Total" and p_mod is not None and liga in AJUSTE_OVER and not (m.get("capa_totales") or {}).get("aplicado"):
            # (con la capa de totales el over ya sale calibrado en la validacion: no se corrige dos veces)
            p_mod = min(max(p_mod + (AJUSTE_OVER[liga] if lado == "over" else -AJUSTE_OVER[liga]), 0.01), 0.99)
        if p_sh is None:
            p_mez = p_mod
        elif p_mod is None:
            p_mez = p_sh
        else:
            p_mez = _inv(_lg(p_sh) + w * (_lg(p_mod) - _lg(p_sh)))
        p_fin = p_mod if (P_DESDE == "modelo" and p_mod is not None) else p_mez
        # capa bayesiana de angulos sobre el mercado (27-nov-2026, nucleo/capa_angulos.py): suma en logit los angulos
        # activos con sus pesos ajustados en conjunto; solo grupos que no empeoran la log-loss fuera de muestra
        p_sin_ang, ang_apl, ang_pp = p_fin, [], 0.0
        if _capa_ang is not None:
            try:
                ph = (lados.get("home") or {}).get("p_sharp") if tipo == "Ganador" else None
                if ph is None and tipo == "Ganador":
                    # sin Pinnacle: precio sin vig de las cuotas que haya (consenso, casa pegada por el usuario)
                    dh, da = (lados.get("home") or {}).get("decimal"), (lados.get("away") or {}).get("decimal")
                    if dh and da and dh > 1 and da > 1:
                        ph = (1 / dh) / ((1 / dh) + (1 / da))
                p_fin, ang_apl, ang_pp = _capa_ang.aplicar(rec, tipo, lado, p_fin, ph)
            except Exception:
                p_fin, ang_apl, ang_pp = p_sin_ang, [], 0.0
        p_sombra = None
        if _capa_ang is not None:
            try:
                p_sombra = _capa_ang.sombra(rec, tipo, lado, p_fin, None)[0]
            except Exception:
                p_sombra = None
        ev = (p_fin * dec - 1) if dec else None
        ev_mez = (p_mez * dec - 1) if dec else None
        mov = None
        if movs:
            mov = movs.get((tipo, lado))
        brecha = (p_mod - p_sh) if (p_mod is not None and p_sh is not None) else None
        evals.append({"lado": lado, "mercado": k.get("mercado", tipo), "p_modelo": None if p_mod is None else round(p_mod, 4),
                      "p_sharp": None if p_sh is None else round(p_sh, 4), "p_final": round(p_fin, 4), "peso_modelo": w,
                      "p_mezcla": round(p_mez, 4), "ev_mezcla": None if ev_mez is None else round(ev_mez, 4),
                      "cuota": k.get("cuota"), "decimal": dec, "casa": k.get("casa"), "fuente": k.get("fuente"),
                      "ev": None if ev is None else round(ev, 4), "brecha_modelo_mercado": None if brecha is None else round(brecha, 4),
                      "mov_linea": mov, "senales": _senales(rec, tipo, lado, p_mod, p_sh, mov) + _senales_angulos(ang_apl, ang_pp) + _senal_sombra(p_fin, p_sombra, dec) + _senal_doble(rec, tipo, lado),
                      "p_sin_angulos": round(p_sin_ang, 4), "angulos_capa": ang_apl, "angulos_pp": round(100 * ang_pp, 2),
                      "p_capa_sombra": None if p_sombra is None else round(p_sombra, 4),
                      "ev_capa_sombra": None if (p_sombra is None or not dec) else round(p_sombra * dec - 1, 4)})
    if not evals:
        return None
    con_ev = [e for e in evals if e["ev"] is not None]
    mejor = max(con_ev, key=lambda e: e["ev"]) if con_ev else max(evals, key=lambda e: e["p_final"])
    compra = None
    if tipo == "Total":
        try:
            compra = comprar_linea(rec, 1.0 if P_DESDE == "modelo" else w)
        except Exception:
            compra = None
        if compra and (mejor["ev"] is None or compra["mejor"]["ev"] > (mejor["ev"] or -1) + 0.005):
            b = compra["mejor"]
            # la linea alternativa sustituye a la de referencia: misma estructura, con casa y linea propias
            ref = dict(mejor)
            mejor = {"lado": b["lado"], "mercado": "Total %g" % b["linea"], "p_modelo": b["p_modelo"], "p_sharp": b["p_mercado"], "p_final": b["p_final"],
                     "peso_modelo": w, "p_mezcla": None, "ev_mezcla": None,
                     "cuota": b["cuota_am"], "decimal": b["decimal"], "casa": b["casa"], "fuente": "linea_comprada",
                     "ev": b["ev"], "brecha_modelo_mercado": round(b["p_modelo"] - b["p_mercado"], 4), "mov_linea": ref.get("mov_linea"),
                     "senales": _senales(rec, tipo, b["lado"], b["p_modelo"], b["p_mercado"], ref.get("mov_linea")),
                     "linea_referencia": {"mercado": ref["mercado"], "lado": ref["lado"], "ev": ref["ev"], "decimal": ref["decimal"]}}
    conf = confianza(mejor["ev"])
    razones_no = []
    if SOLO_VALIDADO and not validado:
        razones_no.append("mercado %s de %s: el modelo todavia no le gana a la tasa historica (walk-forward), lectura, no pick" % (tipo, liga.upper()))
        conf = "solo_mercado"
    if mejor["decimal"] is not None and mejor["decimal"] < CUOTA_MIN:
        razones_no.append("cuota %.2f menor a %.2f" % (mejor["decimal"], CUOTA_MIN)); conf = "minima" if conf != "sin_cuota" else conf
    br = mejor["brecha_modelo_mercado"]
    if br is not None and br >= BRECHA_BUSCAR:
        razones_no.append("modelo %.0f pp arriba del mercado: buscar la causa (lesion, alineacion, portero) antes de apostar" % (100 * br)); conf = "minima" if conf != "sin_cuota" else conf
    elif br is not None and br >= BRECHA_REVISAR:
        if tipo == "Ganador":
            razones_no.append("modelo %.0f pp arriba del mercado: revisar" % (100 * br)); conf = "minima" if conf != "sin_cuota" else conf
        else:
            razones_no.append("modelo %.0f pp arriba del mercado en el total: baja un nivel" % (100 * br))
            conf = {"alta": "media", "media": "baja", "baja": "minima"}.get(conf, conf)
    if mejor["decimal"] is not None and mejor["decimal"] > CUOTA_MAX_PICK:
        razones_no.append("cuota %.2f mayor a %.2f" % (mejor["decimal"], CUOTA_MAX_PICK)); conf = "minima" if conf != "sin_cuota" else conf
    if tipo == "Ganador" and mejor.get("p_modelo") is not None and mejor["p_modelo"] < P_MIN_GANADOR:
        razones_no.append("perro puro: el modelo le da %.0f %% (minimo %.0f %%)" % (100 * mejor["p_modelo"], 100 * P_MIN_GANADOR))
        conf = "minima" if conf not in ("sin_cuota", "solo_mercado") else conf
    if (tipo == "Ganador" and liga in FILTRO_DIRECCION and mejor.get("p_modelo") is not None and mejor.get("p_sharp") is not None
            and mejor["p_modelo"] < mejor["p_sharp"]):
        razones_no.append("el modelo le da a este lado menos que el mercado (%.0f %% contra %.0f %%): filtro de direccion" % (
            100 * mejor["p_modelo"], 100 * mejor["p_sharp"]))
        conf = "minima" if conf not in ("sin_cuota", "solo_mercado") else conf
    if mejor.get("mov_linea") is not None and mejor["mov_linea"] <= MOV_CONTRA:
        razones_no.append("la linea se movio %.1f pp en contra" % mejor["mov_linea"])
        conf = "minima" if conf not in ("sin_cuota", "solo_mercado") else conf
    if mejor["decimal"] is not None and mejor["decimal"] > CUOTA_LONGSHOT and conf in ("alta", "media", "baja"):
        razones_no.append("cuota %.2f: el EV de un longshot depende de 1-2 pp de probabilidad que el modelo no afina; baja un nivel" % mejor["decimal"])
        conf = {"alta": "media", "media": "baja", "baja": "minima"}[conf]
    # capa QB (NFL, 11-oct-2026): el modelo no ve al QB; el motor de puntos dice cuanto valdria su baja
    qb_si = []
    for e in (((rec.get("modelo") or {}).get("capa_qb") or {}).get("equipos") or []):
        mv = ""
        if e.get("mueve_pp_local") is not None:
            pp_eq = e["mueve_pp_local"] if e["lado"] == "home" else -e["mueve_pp_local"]
            mv = " (sin el, el motor: %+.1f pp a %s, %+.1f puntos al total)" % (pp_eq, e["equipo"], e.get("mueve_total") or 0)
        txt = "QB titular de %s (%s) %s%s" % (e["equipo"], e["qb"], e["estado"], mv)
        if not e.get("fuera"):
            razones_no.append(txt + ": en duda, revisar antes de apostar")
        elif tipo == "Ganador" and mejor["lado"] == e["lado"]:
            razones_no.append(txt + ": el modelo no lo ve; pick en minima")
            conf = "minima" if conf not in ("sin_cuota", "solo_mercado") else conf
        elif tipo == "Ganador":
            qb_si.append(txt + ": juega a favor del pick (el mercado normalmente ya lo trae)")
        else:
            razones_no.append(txt + ": el total del modelo no lo ve; baja un nivel")
            conf = {"alta": "media", "media": "baja", "baja": "minima"}.get(conf, conf)
    if rec.get("pretemporada"):
        razones_no.append("pretemporada"); conf = "minima"
    for _lado in ("home", "away"):
        _nh = ((rec.get("forma") or {}).get(_lado) or {}).get("partidos_historia")
        if _nh is not None and _nh < MIN_HISTORIA and conf not in ("sin_cuota", "solo_mercado"):
            razones_no.append("%s con %d partidos en tus datos: el modelo lo lee con casi nada; revisar" % (rec[_lado]["nombre"], _nh))
            conf = "minima"
    favor = [s for s in mejor["senales"] if s["dir"] > 0]; contra = [s for s in mejor["senales"] if s["dir"] < 0]
    if len(contra) > len(favor) and conf in ("alta", "media", "baja"):
        razones_no.append("mas senales en contra (%d) que a favor (%d): baja un nivel" % (len(contra), len(favor)))
        conf = {"alta": "media", "media": "baja", "baja": "minima"}[conf]
    for s in contra:
        razones_no.append("%s en contra (%s)" % (s["capa"], s["valor"]))
    razones_si = ["%s a favor (%s; %s)" % (s["capa"], s["valor"], s["peso"]) for s in favor] + qb_si
    if mejor["ev"] is not None:
        razones_si.insert(0, "modelo %.1f%% (cuota justa %.2f) contra %.2f en %s%s" % (
            100 * mejor["p_final"], 1.0 / max(mejor["p_final"], 1e-6), mejor["decimal"], mejor.get("casa") or "-",
            ("; Pinnacle %.1f%% (%+.1f pp)" % (100 * mejor["p_sharp"], 100 * (mejor["p_final"] - mejor["p_sharp"]))) if mejor.get("p_sharp") is not None else ""))
        razones_si.append("EV %+.1f%%" % (100 * mejor["ev"]))
    if mejor.get("linea_referencia"):
        lr = mejor["linea_referencia"]
        razones_si.append("linea comprada en %s (%s): mejor que la de referencia %s %s (EV %s)" % (
            mejor["casa"], mejor["mercado"], lr["lado"], lr["mercado"], ("%+.1f%%" % (100 * lr["ev"])) if lr["ev"] is not None else "-"))
    cuota_min = round(max(CUOTA_MIN, 1.0 / mejor["p_final"]), 2)
    texto = {"home": rec["home"]["nombre"], "away": rec["away"]["nombre"], "over": "Over", "under": "Under"}[mejor["lado"]]
    if tipo == "Total" and " " in mejor["mercado"]:
        texto = "%s %s" % (texto, mejor["mercado"].split(" ", 1)[1])
        if mejor.get("fuente") == "linea_comprada":
            texto += " (%s)" % mejor["casa"]
    return {"mercado": mejor["mercado"], "lado": mejor["lado"], "pick": texto, "p_final": mejor["p_final"], "p_modelo": mejor["p_modelo"],
            "p_sharp": mejor["p_sharp"], "peso_modelo": w, "p_desde": P_DESDE if mejor.get("p_modelo") is not None else "mercado",
            "p_mezcla": mejor.get("p_mezcla"), "ev_mezcla": mejor.get("ev_mezcla"), "cuota": mejor["cuota"], "decimal": mejor["decimal"], "casa": mejor["casa"], "fuente": mejor["fuente"],
            "ev": mejor["ev"], "cuota_min": cuota_min, "confianza": conf, "unidades": UNIDADES.get(conf, 0),
            "brecha_modelo_mercado": mejor["brecha_modelo_mercado"], "mov_linea": mejor["mov_linea"],
            "conteo": {"a_favor": len(favor), "en_contra": len(contra)}, "por_que_si": razones_si, "por_que_no": razones_no,
            "etiqueta": ETIQUETA,
            "senales": mejor["senales"], "dudas": _dudas(rec, tipo, mejor, mejor["p_sharp"], mejor["fuente"]), "lados": evals,
            "compra_linea": compra, "linea_referencia": mejor.get("linea_referencia")}


def decidir_partido(rec, movs=None):
    """{'ganador': ..., 'total': ..., 'razonamiento': texto} para un partido que no es beisbol."""
    g = decidir_mercado(rec, "Ganador", movs)
    t = decidir_mercado(rec, "Total", movs)
    m = rec.get("modelo") or {}
    partes = []
    if rec.get("torneo"):
        partes.append("%s%s%s." % (rec["torneo"], (", " + rec["ronda"]) if rec.get("ronda") else "",
                                   (", " + str(rec.get("cancha") or rec.get("superficie") or "")) if (rec.get("cancha") or rec.get("superficie")) else ""))
    if m.get("x_home") is not None:
        partes.append("Modelo: %s %.1f - %s %.1f (total %.1f%s); gana %s %.0f%%." % (
            rec["home"]["nombre"], m["x_home"], rec["away"]["nombre"], m["x_away"], m.get("total") or 0,
            (" vs linea %s" % m["linea_total"]) if m.get("linea_total") is not None else "",
            rec["home"]["nombre"] if (m.get("p_home") or 0) >= 0.5 else rec["away"]["nombre"], 100 * max(m.get("p_home") or 0, m.get("p_away") or 0)))
    if m.get("nota"):
        partes.append(m["nota"])
    for nom, d in (("Ganador", g), ("Total", t)):
        if not d:
            partes.append("%s: sin modelo ni cuota." % nom); continue
        partes.append("%s: %s, modelo %s (Pinnacle de referencia %s)%s -> %s, %d u. A favor %d / en contra %d. Si: %s. No: %s. Dudas: %s." % (
            nom, d["pick"], ("%.1f%%" % (100 * d["p_modelo"])) if d["p_modelo"] is not None else "-",
            ("%.1f%%" % (100 * d["p_sharp"])) if d["p_sharp"] is not None else "sin cuota",
            (", cuota %.2f EV %+.1f%%" % (d["decimal"], 100 * d["ev"])) if d["ev"] is not None else (", cuota minima %.2f" % d["cuota_min"]),
            d["confianza"], d["unidades"], d["conteo"]["a_favor"], d["conteo"]["en_contra"],
            "; ".join(d["por_que_si"]) or "-", "; ".join(d["por_que_no"]) or "-", "; ".join(x["duda"] for x in d["dudas"]) or "ninguna"))
    return {"ganador": g, "total": t, "razonamiento": " ".join(partes)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=1)
    a = ap.parse_args()
    sal = os.path.join(REPO, "salida") if os.path.exists(os.path.join(REPO, "salida", "proximos.json")) else os.path.join(BASE, "salida")
    with io.open(os.path.join(sal, "proximos.json"), encoding="utf-8") as f:
        D = json.load(f)
    hoy = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=TZ)).date()
    fechas = {(hoy + dt.timedelta(days=i)).isoformat() for i in range(a.dias)}
    for p in D["partidos"]:
        if p.get("fecha") not in fechas or p.get("deporte") == "beisbol" or not p.get("modelo"):
            continue
        d = decidir_partido(p)
        print("\n%s %s %s  %s @ %s" % (p["liga"], p["fecha"], p.get("hora"), p["away"]["nombre"], p["home"]["nombre"]))
        print("  " + d["razonamiento"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
