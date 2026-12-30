# -*- coding: utf-8 -*-
"""
nucleo/angulos.py - CAPA CUALITATIVA: angulos situacionales activos en un partido, con lo que se midio de cada uno.

Que hace:
  - Para un partido de salida/proximos.json calcula los angulos situacionales activos (descanso, segunda noche, gira,
    rachas, revancha, bajon, sandwich, primer juego en casa, fin de temporada, tras perder por mucho...) con las MISMAS
    definiciones que se midieron en utilidades/minar_situacionales.py (tanda 1, 8-oct-2026) y
    utilidades/minar_cualitativos.py (9-oct-2026). Usa datos/<deporte>.csv (juegos ya jugados) y proximos.json
    (el siguiente rival).
  - A cada angulo le pega su medicion fuera de muestra (modelos/angulos_medidos.json): cuanto rindio el lado al que
    apunta el angulo contra el modelo (pp), casos, z y veredicto; en los cualitativos tambien el TMLE con su IC 95 %.
  - NO cambia probabilidades, salvo las dos capas que pasaron y aprobo Alejandro (9-oct-2026): K14 ausencias en NBA y
    T1 minutos del partido anterior en ATP, que plataforma.py suma al logit con aplicar_capa(). El resto se muestra,
    se cuentan a favor / en contra del pick y se registran en salida/historial_angulos.csv para medirlos en vivo
    (utilidades/medir_angulos_vivo.py). Un angulo gana peso solo si pasa el protocolo con datos en vivo y Alejandro
    lo aprueba (regla 2 de CLAUDE.md).

Catalogo:  python -m nucleo.angulos --catalogo     (lee trabajo/minar/*_resultados.json y escribe modelos/angulos_medidos.json)
Solo stdlib.
"""
import bisect, csv, datetime as dt, io as _io, json, math, os, sys

try:
    from nucleo import io
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from nucleo import io

CODIGO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA_CATALOGO = os.path.join(CODIGO, "modelos", "angulos_medidos.json")
FUERTE, DEBIL, MIN_J = 0.60, 0.40, 8          # iguales a minar_cualitativos.py
NEUTRO_PP = 1.0                               # |efecto medido| menor a esto no cuenta ni a favor ni en contra

NOMBRES = {
    "S1": "tras ganar por mucho", "S2": "racha de victorias cortada", "S3": "racha de derrotas cortada",
    "S4": "frio contra caliente (hacia el frio)", "S7": "sequia de anotacion", "S9": "abridor vapuleado en su salida anterior",
    "F18": "derbi (el no favorito)",
    "H1": "visita en segunda noche, local descansado", "H2": "local en segunda noche, visita descansada",
    "H4": "un dia de diferencia de descanso", "H6": "tercer juego en 4 noches", "H7": "carga de 7 dias",
    "H8": "regreso de pausa de 7+ dias", "H13": "gira del visitante (2+ seguidos de visita)", "H14": "regreso a casa tras gira de 3+",
    "H15": "ultimo juego de gira del visitante", "H16": "ida y vuelta: revancha inmediata", "H17": "tras prorroga o shootout",
    "H21": "tras perder por 4 o mas", "H22": "tras perder en prorroga/SO",
    "K1": "segunda noche", "K2": "tercer juego en 4 noches", "K3": "diferencia de descanso", "K4": "descanso de 4+ dias",
    "K8a": "gira del visitante (2+ seguidos de visita)", "K8b": "regreso a casa tras gira 3+", "K10": "tras perder por 20 o mas",
    "K11": "tras prorroga",
    "N4": "tras jugar lunes", "N5": "sale de bye contra semana corta", "N8": "segundo juego seguido de visita",
    "N12": "tras perder por 20 o mas",
    "B2": "primer juego tras dia libre", "B5": "dias seguidos jugando", "B10": "primer juego de serie",
    "B11": "ultimo juego de serie (getaway)", "B12": "evitar la barrida", "B13": "gira del visitante (2+ seguidos de visita)",
    "B14": "regreso a casa tras gira de 6+", "B15": "tras extra innings", "B21": "tras perder por 7 o mas",
    "F1": "diferencia de descanso", "F13": "tras perder por 3 o mas",
    "Q1": "revancha (perdio el ultimo cruce)", "Q2": "bajon tras ganarle a un fuerte", "Q3": "mirando adelante",
    "Q4": "sandwich", "Q5": "primer juego en casa", "Q6a": "racha de 5+ derrotas", "Q6b": "racha de 5+ victorias",
    "Q7": "fin de temporada: debil vs en contienda", "Q8": "partido divisional (local)", "Q9": "entrenador nuevo",
    "H18": "partido anterior fisico (castigos)", "N13": "tras ganar en tiempo extra",
    # tanda 3 (9-oct-2026)
    "H23": "cuarto juego en 6 noches", "H24": "altitud (Colorado, Utah)", "K12": "cuarto juego en 6 noches",
    "K13": "altitud (Denver, Utah)", "K14": "ausencias (minutos de los que faltan)",
    "P1": "rebote en playoffs (perdio el anterior)", "P2": "al borde de la eliminacion", "P3": "juego 7",
    "N14": "partido en jueves", "N15": "costa oeste a la 1 pm en el este", "N17": "perro divisional",
    "B25": "altitud (Coors Field)", "F14": "altitud en Liga MX", "F15": "favorito tras fecha FIFA",
    "F16": "Champions entre semana", "F17": "pelea por no descender",
    "T1": "minutos del partido anterior", "T2": "partido anterior a la distancia", "T3": "carga de 14 dias",
    "T4": "cambio de superficie", "T5": "primer torneo tras un Grand Slam",
    # tanda 7 (10-oct-2026): suerte contra rendimiento; tanda 8: ponches, bullpen y pitcheos del abridor
    "L1": "Pitagoras (record arriba de su diferencial)", "L2": "record en juegos cerrados", "L3": "dominio de tiros o yardas",
    "L4": "conversion neta (PDO, BABIP, triples, perdidas)", "R1": "ventaja de ponches (pitcheo - bateo)",
    "R2": "bullpen cargado (entradas de relevo en 3 dias)", "R3": "abridor con 105+ pitcheos en su salida anterior",
    # tanda 11 (13-oct-2026): secuencia y senal del modelo, todos los deportes
    "S11": "perdio su ultimo juego", "S12": "racha en dosis (el mas caliente)", "S13": "perdio cerrado su ultimo juego",
    "S15": "persecucion: el modelo lo eligio, perdio y hoy lo vuelve a elegir", "S16": "supera al modelo en sus ultimos 10",
    # 28-oct-2026 (angulos de abridor de Roberto; utilidades/minar_angulos_rober.py, LMP 2014-2025): contexto, sin peso
    "R4": "contra el abridor suertudo (su FIP 1.5+ peor que su ERA)", "R5": "abridor con peor ERA pero mejor FIP que el rival",
    "R6": "contra el abridor caliente (su equipo +3 o mas en sus aperturas)", "R7": "underdog con mejor abridor por FIP",
    "R8": "favorito con peor abridor por FIP", "R9": "primera apertura de la temporada",
    "R10": "abridor con 8 a 14 dias de descanso", "R11": "a favor del abridor caliente (su equipo +3 o mas en sus aperturas)",
    # 28-oct-2026: angulos de ML de Roberto (momios de cierre LMP 2021-26), medidos tambien contra ELO en LMP 2014-2025
    "M1": "REBOTE: underdog que viene de 3+ derrotas", "M2": "ANTI-BARRIDA: el que va 0-2 en la serie, en el juego 3",
    "M3": "BARRIDA: el que va 2-0 en la serie, en el juego 3", "M4": "RESACA: contra el equipo que viene de ganar por 7+",
    "M5": "FAV INFLADO: favorito que viene de 3+ victorias", "M6": "PAREJO: visitante con momios parejos (1.80-2.05)",
    "M7": "FAV CORTO: favorito de -143 o mas corto",
}

# liga en vivo -> grupos del catalogo donde se midio cada familia de codigos (el primero que tenga el codigo)
_BEIS = ("mlb", "npb", "kbo", "lmp", "lvbp", "lidom", "abl")
_FUT = ("premier", "laliga", "seriea", "bundesliga", "ligue1", "ligamx", "mls")
# SHL, Liiga, AHL y DEL (10-oct-2026): los mismos angulos de NHL, medidos en cada liga por separado
# (utilidades/minar_angulos_hockey_ligas.py -> trabajo/minar/2026-10-10_hockey_ligas_resultados.json)
_HOCKEY_NUEVAS = {"shl": "SHL", "liiga": "LIIGA", "ahl": "AHL", "del": "DEL"}
HOCKEY5 = {"NHL", "SHL", "LIIGA", "AHL", "DEL"}
RUTA_HOCKEY_LIGAS = os.path.join("trabajo", "minar", "2026-10-10_hockey_ligas_resultados.json")


def _grupos(liga):
    lg = (liga or "").lower()
    if lg == "nhl": return {"H": ["NHL"], "Q": ["NHL"], "P": ["NHL"], "S": ["NHL"], "L": ["NHL"]}
    if lg in _HOCKEY_NUEVAS: return {"H": [_HOCKEY_NUEVAS[lg]], "Q": [_HOCKEY_NUEVAS[lg]], "S": [_HOCKEY_NUEVAS[lg]]}
    if lg == "nba": return {"K": ["NBA"], "Q": ["NBA"], "P": ["NBA"], "S": ["NBA"], "L": ["NBA"]}
    if lg == "atp": return {"T": ["ATP"]}
    if lg == "wta": return {"T": ["WTA"]}
    if lg == "ncaamb": return {"K": ["NCAAMB"], "S": ["NCAAMB"], "L": ["NCAAMB"]}
    if lg == "nfl": return {"N": ["NFL"], "Q": ["NFL"], "S": ["NFL"], "L": ["NFL"]}
    if lg == "ncaafb": return {"N": ["NCAAFB"], "S": ["NCAAFB"], "L": ["NCAAFB"]}
    if lg == "mlb": return {"B": ["MLB", "TODAS"], "Q": ["BEISBOL"], "S": ["BEISBOL"], "L": ["BEISBOL"], "R": ["BEISBOL", "LMP+NPB", "LMP"], "M": ["LMP"]}
    if lg in _BEIS: return {"B": ["TODAS"], "Q": ["BEISBOL"], "S": ["BEISBOL"], "L": ["BEISBOL"], "R": ["BEISBOL", "LMP+NPB", "LMP"], "M": ["LMP"]}
    if lg in _FUT: return {"F": ["7 ligas", "LigaMX", "5 ligas"], "Q": ["FUTBOL"], "S": ["FUTBOL"], "L": ["FUTBOL"]}
    return {}


# ------------------------------------------------------------------ catalogo de mediciones
def construir_catalogo():
    """Lee los resultados del minado (base = modelo) y escribe modelos/angulos_medidos.json. Ningun numero se escribe a mano."""
    fuentes = [("trabajo/minar/2026-10-08_situacionales_tanda1_resultados.json", "trabajo/minar/2026-10-08_situacionales_tanda1.md"),
               ("trabajo/minar/2026-10-09_cualitativos_resultados.json", "trabajo/minar/2026-10-09_cualitativos.md"),
               ("trabajo/minar/2026-10-09_tanda3_resultados.json", "trabajo/minar/2026-10-09_tanda3.md")]
    cat = {}
    for ruta, md in fuentes:
        with _io.open(os.path.join(CODIGO, ruta), encoding="utf-8") as f:
            for r in json.load(f):
                if r.get("base") != "modelo":
                    continue
                k = "%s|%s" % (r["liga"], r["codigo"])
                cat[k] = {"grupo": r["liga"], "codigo": r["codigo"], "angulo": r["angulo"], "veredicto": r["veredicto"],
                          "n_activo_prueba": r.get("n_activo_prueba"), "z": r.get("z"), "efecto_pp": r.get("residuo_firmado_pp"),
                          "tmle_pp": r.get("tmle_pp"), "tmle_ic95": r.get("tmle_ic95"), "desde_prueba": r.get("desde_prueba"),
                          # +1: la hipotesis registrada dice que el lado al que apunta el angulo rinde MAS que el modelo
                          "signo_esperado": None if r.get("beta") is None else (1 if r["beta"] > 0 else -1) * (1 if r.get("direccion_ok") else -1),
                          "fuente": md}
    # SHL, Liiga, AHL y DEL: mismas definiciones de NHL, cada liga sola (minar_angulos_hockey_ligas.py)
    hl = None
    ruta_hl = os.path.join(CODIGO, RUTA_HOCKEY_LIGAS)
    if os.path.exists(ruta_hl):
        with _io.open(ruta_hl, encoding="utf-8") as f:
            hl = json.load(f)
        for r in hl.get("ganador") or []:
            if r.get("base") != "modelo":
                continue
            cat["%s|%s" % (r["liga"], r["codigo"])] = {
                "grupo": r["liga"], "codigo": r["codigo"], "angulo": r["angulo"], "veredicto": r["veredicto"],
                "n_activo_prueba": r.get("n_activo_prueba"), "z": r.get("z"), "efecto_pp": r.get("residuo_firmado_pp"),
                "tmle_pp": r.get("tmle_pp"), "tmle_ic95": r.get("tmle_ic95"), "desde_prueba": r.get("desde_prueba"),
                "signo_esperado": None if r.get("beta") is None else (1 if r["beta"] > 0 else -1) * (1 if r.get("direccion_ok") else -1),
                "fuente": "trabajo/minar/2026-10-10_hockey_ligas_resultados.json"}
    # tanda 5 (resultados por deporte, base modelo) y nuevos de la tanda 4 (F18 derbi, T6 jugador local)
    ruta5 = os.path.join(CODIGO, "trabajo", "minar", "2026-10-09_tanda5_resultados.json")
    t5 = None
    if os.path.exists(ruta5):
        with _io.open(ruta5, encoding="utf-8") as f:
            t5 = json.load(f)
        for rr in t5.get("ganador") or []:
            k = "%s|%s" % (rr["liga"], rr["codigo"])
            cat[k] = {"grupo": rr["liga"], "codigo": rr["codigo"], "angulo": rr["angulo"], "veredicto": rr["veredicto"],
                      "n_activo_prueba": rr.get("n_activo_prueba"), "z": rr.get("z"), "efecto_pp": rr.get("residuo_firmado_pp"),
                      "tmle_pp": None, "tmle_ic95": None, "desde_prueba": rr.get("desde_prueba"),
                      "signo_esperado": None, "fuente": "trabajo/minar/2026-10-09_tanda5.md"}
    ruta4n = os.path.join(CODIGO, "trabajo", "minar", "2026-10-09_tanda4_resultados.json")
    if os.path.exists(ruta4n):
        with _io.open(ruta4n, encoding="utf-8") as f:
            for rr in json.load(f).get("D_nuevos") or []:
                if rr.get("base") != "modelo":
                    continue
                k = "%s|%s" % (rr["liga"], rr["codigo"])
                cat[k] = {"grupo": rr["liga"], "codigo": rr["codigo"], "angulo": rr["angulo"], "veredicto": rr["veredicto"],
                          "n_activo_prueba": rr.get("n_activo_prueba"), "z": rr.get("z"), "efecto_pp": rr.get("residuo_firmado_pp"),
                          "tmle_pp": None, "tmle_ic95": None, "desde_prueba": rr.get("desde_prueba"), "signo_esperado": None,
                          "fuente": "trabajo/minar/2026-10-09_tanda4.md", "_pp_toda": rr.get("pp_50_toda"), "_ic_toda": rr.get("ic95_toda")}
    # tanda 4, parte A: efecto en TODA la muestra (offset sobre el modelo) y encogido por Bayes empirico entre angulos
    ruta4 = os.path.join(CODIGO, "trabajo", "minar", "2026-10-09_tanda4_resultados.json")
    if os.path.exists(ruta4):
        with _io.open(ruta4, encoding="utf-8") as f:
            t4 = json.load(f)
        tau2 = (t4.get("tau_logit") or 0.0) ** 2
        for e in t4.get("A_estimacion") or []:
            k = "%s|%s" % (e["liga"], e["codigo"])
            if k not in cat or e.get("beta") is None:
                continue
            s = (e["ee"] or 0.0) * (e["x_tipico"] or 0.0)
            f_enc = tau2 / (tau2 + s * s) if tau2 > 0 else 0.0
            cat[k].update({"beta_toda": e["beta"], "ee_toda": e["ee"], "x_tipico": e["x_tipico"], "n_toda": e["n"],
                           "n_activos_toda": e["n_activos"], "beta_encogido": round(e["beta"] * f_enc, 5),
                           "mueve_pp": e.get("pp_50_encogido"), "mueve_ic95_sin_encoger": e.get("ic95_50")})
    # tanda 5 y nuevos: efecto de toda la muestra (x de -1/0/+1) encogido con el mismo tau
    tau2_ = ((t4.get("tau_logit") if os.path.exists(ruta4) else 0.0924) or 0.0924) ** 2 if os.path.exists(ruta4) else 0.0924 ** 2
    lg_ = lambda q: math.log(q / (1 - q))
    for e in ((t5 or {}).get("estimacion") or []) + ((hl or {}).get("estimacion") or []):
        k = "%s|%s" % (e["liga"], e["codigo"])
        if k in cat and e.get("pp_50") is not None:
            b = lg_(0.5 + e["pp_50"] / 100); lo, hi = e["ic95_50"]
            se = (lg_(0.5 + hi / 100) - lg_(0.5 + lo / 100)) / 3.92
            cat[k].update({"beta_toda": round(b, 4), "ee_toda": round(se, 4), "x_tipico": 1, "n_toda": e["n"], "n_activos_toda": e["n_activos"],
                           "beta_encogido": round(b * tau2_ / (tau2_ + se * se), 5), "mueve_pp": e.get("pp_50_encogido"),
                           "mueve_ic95_sin_encoger": e["ic95_50"]})
    # tandas 7 y 8 (10-oct-2026): x continuo; beta por unidad de x en toda la muestra, encogido con el mismo tau
    for ruta78, md78 in (("2026-10-10_tanda7_resultados.json", "trabajo/minar/2026-10-10_tanda7.md"),
                         ("2026-10-10_tanda8_resultados.json", "trabajo/minar/2026-10-10_tanda8.md"),
                         ("2026-10-13_tanda11_resultados.json", "trabajo/minar/2026-10-13_tanda11.md"),
                         ("2026-10-28_rober_abridores_resultados.json", "trabajo/minar/2026-10-28_rober_abridores.md")):
        rr = os.path.join(CODIGO, "trabajo", "minar", ruta78)
        if not os.path.exists(rr):
            continue
        with _io.open(rr, encoding="utf-8") as f:
            t78 = json.load(f)
        for r in t78.get("ganador") or []:
            if r.get("base") != "modelo" or r.get("liga") == "todos":
                continue
            cat["%s|%s" % (r["liga"], r["codigo"])] = {
                "grupo": r["liga"], "codigo": r["codigo"], "angulo": r["angulo"], "veredicto": r["veredicto"],
                "n_activo_prueba": r.get("n_activo_prueba"), "z": r.get("z"), "efecto_pp": r.get("residuo_firmado_pp"),
                "tmle_pp": None, "tmle_ic95": None, "desde_prueba": r.get("desde_prueba"),
                "signo_esperado": None if r.get("beta") is None else (1 if r["beta"] > 0 else -1) * (1 if r.get("direccion_ok") else -1),
                "fuente": md78, **{kk: r[kk] for kk in ("roi_rober", "n_rober", "q_rober", "sin_2022_24_pp", "temporadas_a_favor", "mitades") if kk in r}}
        for e in t78.get("estimacion") or []:
            k = "%s|%s" % (e.get("liga"), e.get("codigo"))
            if k not in cat or e.get("beta") is None or not e.get("x_tipico"):
                continue
            s_ = (e.get("ee") or 0.0) * e["x_tipico"]
            cat[k].update({"beta_toda": e["beta"], "ee_toda": e.get("ee"), "x_tipico": e["x_tipico"], "n_toda": e["n"],
                           "n_activos_toda": e["n_activos"], "beta_encogido": round(e["beta"] * tau2_ / (tau2_ + s_ * s_), 6),
                           "mueve_pp": e.get("pp_50_encogido"), "mueve_ic95_sin_encoger": e.get("ic95_50")})
    for k, v in cat.items():
        if v.get("_pp_toda") is not None and v.get("_ic_toda"):
            b = lg_(0.5 + v["_pp_toda"] / 100); lo, hi = v["_ic_toda"]
            se = (lg_(0.5 + hi / 100) - lg_(0.5 + lo / 100)) / 3.92
            be = b * tau2_ / (tau2_ + se * se)
            v.update({"beta_toda": round(b, 4), "ee_toda": round(se, 4), "x_tipico": 1, "beta_encogido": round(be, 5),
                      "mueve_pp": round(100 * (1 / (1 + math.exp(-be)) - 0.5), 2), "mueve_ic95_sin_encoger": v["_ic_toda"]})
        v.pop("_pp_toda", None); v.pop("_ic_toda", None)
    out = {"generado": dt.date.today().isoformat(),
           "como_leer": "efecto_pp = cuanto gano de mas (+) o de menos (-) el lado al que apunta el angulo contra el modelo "
                        "recalibrado, en el 30 % final (fuera de muestra). tmle_pp = efecto ajustado por la probabilidad del modelo "
                        "y la sede, en toda la muestra, con IC 95 %. beta_encogido = efecto en logit por unidad de x en toda la "
                        "muestra, encogido por Bayes empirico (tanda 4); mueve_pp = lo que moveria un partido de 50 % con el x "
                        "tipico. Ninguno cambia p salvo los aplicados con peso (K14 NBA, T1 ATP). Futbol de las tandas 1 y 2 se "
                        "midio con el modelo de K 20 sin olvido; la tanda 3 con K 40 y olvido 0.98.",
           "angulos": cat}
    with _io.open(RUTA_CATALOGO, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


_CAT = None


def catalogo():
    global _CAT
    if _CAT is None:
        try:
            with _io.open(RUTA_CATALOGO, encoding="utf-8") as f:
                _CAT = json.load(f).get("angulos") or {}
        except Exception:
            _CAT = {}
    return _CAT


def medicion(liga, codigo):
    g = _grupos(liga).get(codigo[0], [])
    for grupo in g:
        m = catalogo().get("%s|%s" % (grupo, codigo))
        if m:
            return m
    return None


# ------------------------------------------------------------------ calendario por equipo (juegos ya jugados)
def _f(x):
    try:
        v = float(x); return None if v != v else v
    except (TypeError, ValueError):
        return None


def _d(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


_CAL = {}


def _calendario(liga):
    """liga -> {equipo: [juego, ...]} ordenado. juego: fecha, gp, local, gf, ga, rival, ot, ip, pim."""
    lg = (liga or "").lower()
    if lg in _CAL:
        return _CAL[lg]
    dep = io.deporte_de(lg)
    T = {}
    try:
        filas = io.cargar_juegos(lg, lg)          # (lg, lg): "nba" sola tambien es el nombre del deporte (traeria NCAAMB)
    except Exception:
        filas = []
    for r in filas:
        if dep == "futbol":
            gf, ga = _f(r.get("goals")), _f(r.get("goals_opp"))
        elif dep == "hockey":
            gf, ga = _f(r.get("goals")), _f(r.get("goals_opp"))
        elif dep == "beisbol":
            gf, ga = _f(r.get("runs")), _f(r.get("runs_opp"))
        else:
            gf, ga = _f(r.get("points")), _f(r.get("points_opp"))
        f = _d(r.get("game_date"))
        if gf is None or ga is None or f is None:
            continue
        fin = (r.get("ended_in") or "").strip()
        ot = None
        if dep == "hockey":
            ot = (fin in ("OT", "SO")) if fin else None
        elif lg == "nba":
            mins = _f(r.get("nba_min")); ot = bool(mins and mins > 241)
        gpk = str(r.get("gamePk") or r.get("game_id") or "")
        post = (r.get("tipo") == "POST") or (dep == "hockey" and len(gpk) == 10 and gpk[4:6] == "03")
        T.setdefault(r.get("team"), []).append(dict(fecha=f, gp=gpk, local=str(r.get("is_home")) in ("1", "1.0", "True"), gf=gf, ga=ga,
                                                    rival=r.get("opp"), ot=ot, ip=_f(r.get("pit_inningsPitched")),
                                                    pim=_f(r.get("pim")), post=post, estadio=r.get("estadio"),
                                                    bx={k: v for k in BOX if (v := _f(r.get(k))) is not None}))
    if dep == "futbol":                                   # Champions solo para el descanso (como en el minado)
        ruta = io.ruta("datos", "equipos", "espn_champions_equipos.csv")
        if os.path.exists(ruta) and T:
            with _io.open(ruta, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    if r.get("team") in T and _d(r.get("game_date")):
                        T[r["team"]].append(dict(fecha=_d(r["game_date"]), gp="ch" + str(r.get("game_id")), local=str(r.get("is_home")) in ("1", "1.0"),
                                                 gf=None, ga=None, rival=r.get("opp"), ot=None, ip=None, champions=True))
    for L in T.values():
        L.sort(key=lambda g: (g["fecha"], g["gp"]))
    if dep == "beisbol":
        _completar_beisbol(T)
    _CAL[lg] = T
    return T


def _completar_beisbol(T):
    """Dos datos del JUEGO que la fila de un equipo no dice sola (30-dic-2026):
    ip: entradas del que mas lanzo. Al que pierde de visita en extra innings le faltan outs (9.2) y salia como juego normal.
    casa: si el equipo estuvo en su propio parque. En una reposicion con el local cambiado el "visitante" juega en casa."""
    ip, parque = {}, {}
    for e, L in T.items():
        for g in L:
            if g.get("ip") is not None:
                ip[g["gp"]] = max(ip.get(g["gp"], 0.0), g["ip"])
            if g["local"] and g.get("estadio"):
                c = parque.setdefault((e, _anio_temporada(g["fecha"])), {}); c[g["estadio"]] = c.get(g["estadio"], 0) + 1
    suyo = {k: max(c, key=c.get) for k, c in parque.items()}
    for e, L in T.items():
        for g in L:
            if g.get("ip") is not None:
                g["ip"] = ip[g["gp"]]
            a = _anio_temporada(g["fecha"]); mio, otro = suyo.get((e, a)), suyo.get((g["rival"], a))
            g["casa"] = g["local"]
            if g.get("estadio") and mio and otro and mio != otro:
                if g["local"] and g["estadio"] == otro: g["casa"] = False
                elif not g["local"] and g["estadio"] == mio: g["casa"] = True


def _anio_temporada(f):
    """las ligas de invierno cruzan enero: enero-marzo cuenta con el ano anterior."""
    return f.year if f.month >= 4 else f.year - 1


def _en_casa(g):
    return g.get("casa", g["local"])


# Horas que hay que sumar a la hora de CDMX para tener el dia con que la fuente fecha el juego. Corea, Japon y Australia
# van con su dia local; las fuentes de Liga MX y MLS fechan en UTC. Sin esto el descanso y "ayer" salian corridos un dia.
_DESFASE_H = {"kbo": 15, "npb": 15, "abl": 16, "ligamx": 6, "mls": 6}


def _fecha(p):
    """dia del partido en el mismo calendario que datos/<deporte>.csv."""
    f = _d(p.get("fecha")); h = _DESFASE_H.get((p.get("liga") or "").lower())
    if h and p.get("fecha_utc"):                      # partido crudo del colector (plataforma.py): trae la hora en UTC
        try:
            return (dt.datetime.fromisoformat(p["fecha_utc"].replace("Z", "")[:19]) + dt.timedelta(hours=h - 6)).date()
        except ValueError:
            return f
    if not f or not h:
        return f
    try:
        hh, mm = str(p.get("hora") or "").split(":")[:2]
        return (dt.datetime(f.year, f.month, f.day, int(hh), int(mm)) + dt.timedelta(hours=h)).date()
    except ValueError:
        return f


def _previos(L, fecha):
    """juegos antes de la fecha (sin el de hoy)."""
    k = bisect.bisect_left([g["fecha"] for g in L], fecha)
    return L[:k]


def _temporada(P, fecha):
    """juegos de la temporada en curso: hacia atras sin hueco de mas de 60 dias (hoy incluido como punto final)."""
    if not P or (fecha - P[-1]["fecha"]).days > 60:
        return []
    i = len(P) - 1
    while i > 0 and (P[i]["fecha"] - P[i - 1]["fecha"]).days <= 60:
        i -= 1
    return P[i:]


def _temporada_anterior(P, fecha):
    T = _temporada(P, fecha)
    resto = P[:len(P) - len(T)]
    if not resto:
        return []
    return _temporada(resto, resto[-1]["fecha"] + dt.timedelta(days=1))


def _wpct(L, fecha):
    """% de victorias de la temporada antes de la fecha (empate medio), con 8 juegos o mas; si no, None."""
    S = [g for g in _temporada(_previos(L, fecha), fecha) if g["gf"] is not None]
    if len(S) < MIN_J:
        return None
    return sum(1.0 if g["gf"] > g["ga"] else (0.5 if g["gf"] == g["ga"] else 0.0) for g in S) / len(S)


def _en_ventana(P, fecha, dias):
    return sum(1 for g in P if (fecha - g["fecha"]).days <= dias)


def _visitas_seguidas(P, local_hoy, incluye_actual=True):
    c = 1 if (incluye_actual and not local_hoy) else 0
    if incluye_actual and local_hoy:
        return 0
    j = len(P) - 1
    while j >= 0 and not _en_casa(P[j]) and ((P[j + 1]["fecha"] if j + 1 < len(P) else P[j]["fecha"]) - P[j]["fecha"]).days <= 60:
        c += 1; j -= 1                       # una gira no cruza de una temporada a otra
    return c


def _dias_seguidos(P, fecha):
    fechas = {g["fecha"] for g in P}; c = 0
    while (fecha - dt.timedelta(days=c + 1)) in fechas:
        c += 1
    return c


def _ind(v):
    return 1 if v else 0


def _nom(t):
    """nombre de jugador sin acentos, puntos ni dobles espacios (la prensa escribe "Ivan" y el box "Iván")."""
    import unicodedata
    t = unicodedata.normalize("NFKD", t or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).lower().replace(".", " ").split())


# ------------------------------------------------------------------ tanda 5 (9-oct-2026): mismas definiciones del minado
PARAM5 = {"NHL": dict(m=4, larga=5, fc=3, gap=20), "NBA": dict(m=20, larga=5, fc=3, gap=20), "NCAAMB": dict(m=20, larga=5, fc=3, gap=20),
          "NFL": dict(m=20, larga=3, fc=2, gap=21), "NCAAFB": dict(m=20, larga=3, fc=2, gap=21),
          "BEISBOL": dict(m=7, larga=5, fc=3, gap=20), "FUTBOL": dict(m=3, larga=3, fc=2, gap=30)}
for _k in ("SHL", "LIIGA", "AHL", "DEL"):           # mismos parametros que NHL (asi se midieron)
    PARAM5[_k] = dict(PARAM5["NHL"])


def _dep5(liga):
    lg = (liga or "").lower()
    if lg in _BEIS: return "BEISBOL"
    if lg in _FUT: return "FUTBOL"
    if lg in _HOCKEY_NUEVAS: return _HOCKEY_NUEVAS[lg]
    return {"nhl": "NHL", "nba": "NBA", "ncaamb": "NCAAMB", "nfl": "NFL", "ncaafb": "NCAAFB"}.get(lg)


def _estado5(P, fecha, dep):
    """S1, S2, S3, frio, caliente y sequia de un equipo con sus juegos anteriores de la misma temporada."""
    k = PARAM5[dep]
    Q = []; f = fecha
    for g in reversed(P):
        if g.get("gf") is None:
            continue
        if (f - g["fecha"]).days > k["gap"]:
            break
        Q.append(g); f = g["fecha"]
    res = lambda g: "W" if g["gf"] > g["ga"] else ("L" if g["gf"] < g["ga"] else "D")
    d = {"S1": 0, "S2": 0, "S3": 0, "frio": False, "cal": False, "S7": False, "paliza": 0}
    if not Q:
        return d
    u = Q[0]; resto = Q[1:1 + k["larga"]]
    d["S1"] = _ind(u["gf"] - u["ga"] >= k["m"]); d["paliza"] = _ind(abs(u["gf"] - u["ga"]) >= k["m"])
    d["S2"] = _ind(res(u) != "W" and len(resto) == k["larga"] and all(res(g) == "W" for g in resto))
    d["S3"] = _ind(res(u) == "W" and len(resto) == k["larga"] and all(res(g) == "L" for g in resto))
    d["frio"] = len(Q) >= k["fc"] and all(res(g) == "L" for g in Q[:k["fc"]])
    d["cal"] = len(Q) >= k["fc"] and all(res(g) == "W" for g in Q[:k["fc"]])
    if dep == "BEISBOL":
        d["S7"] = len(Q) >= 3 and all(g["gf"] <= 2 for g in Q[:3])
    elif dep in HOCKEY5:
        d["S7"] = len(Q) >= 3 and all(g["gf"] <= 1 for g in Q[:3])
    elif dep in ("NBA", "NCAAMB"):
        d["S7"] = None if len(Q) < 8 else all(g["gf"] < 0.9 * sum(x["gf"] for x in Q) / len(Q) for g in Q[:3])
    elif dep in ("NFL", "NCAAFB"):
        d["S7"] = len(Q) >= 2 and all(g["gf"] <= 13 for g in Q[:2])
    else:
        d["S7"] = len(Q) >= 2 and all(g["gf"] == 0 for g in Q[:2])
    return d


# S4 (beisbol) y T1 (ATP) entran en la probabilidad: corregir su fecha (KBO, NPB y ABL de dia) y los nombres de torneo cambia p, y eso lo
# aprueba Alejandro. False = p como hasta hoy; en la lectura de angulos ya van corregidos.
PESO_CORREGIDO = False


def x_frio_caliente(p, fecha):
    """S4 para la capa con peso de beisbol: +1 local frio contra visita caliente, -1 al reves, 0 si no; None sin calendario."""
    hoy = (_fecha(p) if PESO_CORREGIDO and p.get("fecha_utc") else None) or (fecha if isinstance(fecha, dt.date) else _d(fecha))
    dep = _dep5(p.get("liga"))
    if not hoy or not dep:
        return None
    T = _calendario(p.get("liga"))
    eh, ea = _equipo(p, "home"), _equipo(p, "away")
    if eh not in T or ea not in T:
        return None
    h, a = _estado5(_previos(T[eh], hoy), hoy, dep), _estado5(_previos(T[ea], hoy), hoy, dep)
    return 1 if (h["frio"] and a["cal"]) else (-1 if (a["frio"] and h["cal"]) else 0)


_LMP_ABR = None


def _vapuleado_lmp(nombre, fecha):
    """1 si el abridor anunciado de LMP permitio 5+ carreras limpias en su salida anterior (20 dias o menos); None sin dato."""
    global _LMP_ABR
    if not nombre:
        return None
    if _LMP_ABR is None:
        _LMP_ABR = {}
        ruta = io.ruta("datos", "abridores", "lmp_lanzadores.csv")
        if os.path.exists(ruta):
            with _io.open(ruta, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    if str(r.get("abridor")) in ("1", "1.0", "True"):
                        _LMP_ABR.setdefault(_nom(r.get("jugador")), []).append((_d(r.get("game_date")), _f(r.get("er"))))
            for L in _LMP_ABR.values():
                L.sort(key=lambda t: t[0] or dt.date.min)
    L = [t for t in _LMP_ABR.get(_nom(nombre), []) if t[0] and t[0] < fecha]
    if not L or (fecha - L[-1][0]).days > 20 or L[-1][1] is None:
        return None
    return _ind(L[-1][1] >= 5)


_CIUDADES = None


def _derbi(p, eh, ea):
    global _CIUDADES
    if _CIUDADES is None:
        try:
            with _io.open(os.path.join(CODIGO, "modelos", "ciudades_futbol.json"), encoding="utf-8") as f:
                _CIUDADES = json.load(f)["ciudades"]
        except Exception:
            _CIUDADES = {}
    lgn = {"premier": "Premier", "laliga": "LaLiga", "seriea": "SerieA", "bundesliga": "Bundesliga", "ligue1": "Ligue1",
           "ligamx": "LigaMX", "mls": "MLS"}.get((p.get("liga") or "").lower())
    C = _CIUDADES.get(lgn) or {}
    a, b = C.get(eh), C.get(ea)
    return None if a is None or b is None else a == b


# ------------------------------------------------------------------ tandas 7 y 8 (10-oct-2026): suerte contra rendimiento,
# ponches, bullpen. MISMAS definiciones de utilidades/minar_angulos_tanda7.py y minar_angulos_tanda8.py.
BOX = ("shots", "shots_opp", "shots_target", "shots_target_opp", "yards_total", "yards_total_opp", "turnovers", "turnovers_opp",
       "nba_fg3m", "nba_fg3a", "nba_fg3m_opp", "nba_fg3a_opp", "nba_fga", "nba_fga_opp", "nba_fta", "nba_fta_opp", "nba_tov",
       "nba_tov_opp", "nba_oreb", "nba_oreb_opp", "bat_hits", "bat_homeRuns", "bat_atBats", "bat_strikeOuts", "bat_sacFlies",
       "bat_plateAppearances", "pit_hits", "pit_homeRuns", "pit_atBats", "pit_strikeOuts", "pit_sacFlies", "pit_battersFaced")
REND = {"NHL", "NBA", "NCAAMB", "NFL", "NCAAFB", "BEISBOL", "FUTBOL"}
EXP7 = {"BEISBOL": 1.83, "NHL": 2.0, "NBA": 14.0, "NCAAMB": 11.5, "NFL": 2.37, "NCAAFB": 2.37, "FUTBOL": 1.3}
MIN7 = {"BEISBOL": 15, "NHL": 10, "NBA": 10, "NCAAMB": 10, "NFL": 4, "NCAAFB": 4, "FUTBOL": 8}
CORTO7 = {"BEISBOL": 1, "NHL": 1, "NBA": 3, "NCAAMB": 3, "NFL": 7, "NCAAFB": 7, "FUTBOL": 1}
_TASAS = {}


def _bx(g, *ks):
    b = g.get("bx") or {}
    v = [b.get(k) for k in ks]
    return None if any(x is None for x in v) else v


def _pos(b):
    return b[4] + 0.44 * b[6] + b[8] - b[10] + b[5] + 0.44 * b[7] + b[9] - b[11]


_NBK = ("nba_fg3m", "nba_fg3a", "nba_fg3m_opp", "nba_fg3a_opp", "nba_fga", "nba_fga_opp", "nba_fta", "nba_fta_opp", "nba_tov",
        "nba_tov_opp", "nba_oreb", "nba_oreb_opp")
_BBK = ("bat_hits", "bat_homeRuns", "bat_atBats", "bat_strikeOuts", "bat_sacFlies", "pit_hits", "pit_homeRuns", "pit_atBats",
        "pit_strikeOuts", "pit_sacFlies")


def _babip(g):
    b = _bx(g, *_BBK)
    if not b: return None
    bn, bd = b[0] - b[1], b[2] - b[3] - b[1] + b[4]; pn, pd = b[5] - b[6], b[7] - b[8] - b[6] + b[9]
    return None if bd <= 0 or pd <= 0 else (bn, bd, pn, pd)


def _tasa(liga, clave, fecha):
    """tasa de la liga hasta el dia anterior (juegos contados una vez, fila del local), como Tasa del minado. None con <50."""
    lg = (liga or "").lower()
    if lg not in _TASAS:
        L = {}; dep = io.deporte_de(lg)
        for e, J in _calendario(lg).items():
            for g in J:
                if not g.get("local") or g.get("gf") is None:
                    continue
                f = g["fecha"]
                b = _bx(g, "shots", "shots_opp")
                if dep != "futbol" and b and b[0] > 0 and b[1] > 0:
                    L.setdefault("conv", []).append((f, g["gf"] + g["ga"], b[0] + b[1])); L.setdefault("vol", []).append((f, b[0] + b[1], 1.0))
                b = _bx(g, "shots_target", "shots_target_opp")
                if dep == "futbol" and b:
                    L.setdefault("conv", []).append((f, g["gf"] + g["ga"], b[0] + b[1])); L.setdefault("vol", []).append((f, b[0] + b[1], 1.0))
                b = _bx(g, *_NBK)
                if b and b[1] and b[3]:
                    L.setdefault("pos", []).append((f, _pos(b), 1.0)); L.setdefault("3r", []).append((f, b[1] + b[3], b[4] + b[5]))
                bb = _babip(g)
                if bb:
                    L.setdefault("babip", []).append((f, bb[0] + bb[2], bb[1] + bb[3]))
                b = _bx(g, "bat_strikeOuts", "bat_plateAppearances")
                if b and b[1] > 0:
                    L.setdefault("k", []).append((f, b[0], b[1]))
        A = {}
        for c, V in L.items():
            V.sort(key=lambda t: t[0]); fs = [t[0] for t in V]; cn, cd = [], []; sn = sd = 0.0
            for _, a, b in V: sn += a; sd += b; cn.append(sn); cd.append(sd)
            A[c] = (fs, cn, cd)
        _TASAS[lg] = A
    fs, cn, cd = _TASAS[lg].get(clave, ([], [], []))
    k = bisect.bisect_left(fs, fecha)
    if k < 50 or cd[k - 1] <= 0:
        return None
    return cn[k - 1] / cd[k - 1]


def _rend(dep, liga, P, fecha):
    """valores de un equipo (tandas 7 y 8): L1-L4, R1 y las piezas de los totales. P: juegos anteriores (viejo -> nuevo)."""
    gap = PARAM5[dep]["gap"]; Q = []; f = fecha
    for g in reversed(P):
        if g.get("gf") is None:
            continue
        if (f - g["fecha"]).days > gap:
            break
        Q.append(g); f = g["fecha"]
    v = {}; n = len(Q)
    if n >= MIN7[dep]:
        gf = sum(g["gf"] for g in Q); ga = sum(g["ga"] for g in Q)
        w = sum(1.0 if g["gf"] > g["ga"] else (0.5 if g["gf"] == g["ga"] else 0.0) for g in Q) / n
        k = EXP7[dep]
        if gf + ga > 0:
            v["L1"] = w - gf ** k / (gf ** k + ga ** k)
        c = CORTO7[dep]
        v["L2"] = (sum(1 for g in Q if 0 < g["gf"] - g["ga"] <= c) - sum(1 for g in Q if 0 < g["ga"] - g["gf"] <= c)) / n
    if dep == "NHL":
        U = [(g, b) for g in Q[:10] for b in [_bx(g, "shots", "shots_opp")] if b and b[0] > 0 and b[1] > 0]
        if len(U) >= 5:
            s_ = sum(b[0] for g, b in U); so = sum(b[1] for g, b in U); g_ = sum(g["gf"] for g, b in U); go = sum(g["ga"] for g, b in U)
            v["L3"] = s_ / (s_ + so) - 0.5; v["L4"] = g_ / s_ - go / so
            lc, lv = _tasa(liga, "conv", fecha), _tasa(liga, "vol", fecha)
            if lc: v["TL1"] = (g_ + go) / (s_ + so) - lc
            if lv: v["TL5"] = (s_ + so) / len(U) / lv - 1
    elif dep in ("NBA", "NCAAMB"):
        ok = lambda L: [b for b in (_bx(g, *_NBK) for g in L) if b and b[1] and b[3]]
        U5, UA, U10 = ok(Q[:5]), ok(Q), ok(Q[:10])
        net = lambda U: sum(b[0] for b in U) / sum(b[1] for b in U) - sum(b[2] for b in U) / sum(b[3] for b in U)
        t3 = lambda U: sum(b[0] + b[2] for b in U) / sum(b[1] + b[3] for b in U)
        lp, l3 = _tasa(liga, "pos", fecha), _tasa(liga, "3r", fecha)
        if len(U5) >= 4 and len(UA) >= 10:
            v["L4"] = net(U5) - net(UA); v["TL2"] = t3(U5) - t3(UA)
            if lp: v["TL7"] = sum(_pos(b) for b in U5) / len(U5) / lp - 1
        if len(U5) >= 4 and lp:
            v["_pos5"] = sum(_pos(b) for b in U5) / len(U5); v["_lp"] = lp
        if len(U10) >= 5 and l3:
            v["_3r"] = sum(b[1] + b[3] for b in U10) / sum(b[4] + b[5] for b in U10); v["_l3"] = l3
    elif dep in ("NFL", "NCAAFB"):
        U4 = [b for b in (_bx(g, "yards_total", "yards_total_opp") for g in Q[:4]) if b and b[0] + b[1] > 0]
        if len(U4) >= 2:
            y = sum(b[0] for b in U4); yo = sum(b[1] for b in U4); v["L3"] = y / (y + yo) - 0.5
        UA = [b for b in (_bx(g, "turnovers", "turnovers_opp") for g in Q) if b]
        if len(UA) >= 3:
            v["L4"] = sum(b[1] - b[0] for b in UA) / len(UA)
    elif dep == "FUTBOL":
        U = [(g, b) for g in Q[:5] for b in [_bx(g, "shots_target", "shots_target_opp")] if b]
        if len(U) >= 3:
            s_ = sum(b[0] for g, b in U); so = sum(b[1] for g, b in U); g_ = sum(g["gf"] for g, b in U); go = sum(g["ga"] for g, b in U)
            if s_ + so > 0: v["L3"] = s_ / (s_ + so) - 0.5
            if s_ > 0 and so > 0: v["L4"] = g_ / s_ - go / so
            lc, lv = _tasa(liga, "conv", fecha), _tasa(liga, "vol", fecha)
            if lc and s_ + so > 0: v["TL4"] = (g_ + go) / (s_ + so) - lc
            if lv: v["TL6"] = (s_ + so) / len(U) / lv - 1
    elif dep == "BEISBOL":
        U = [b for b in (_babip(g) for g in Q[:10]) if b]
        if len(U) >= 6:
            bn, bd, pn, pd = (sum(b[i] for b in U) for i in range(4))
            v["L4"] = bn / bd - pn / pd
            lb = _tasa(liga, "babip", fecha)
            if lb: v["TL3"] = (bn + pn) / (bd + pd) - lb
        UK = [b for b in (_bx(g, "bat_strikeOuts", "bat_plateAppearances", "pit_strikeOuts", "pit_battersFaced") for g in Q[:15])
              if b and b[1] > 0 and b[3] > 0]
        if len(UK) >= 8:
            v["_kb"] = sum(b[0] for b in UK) / sum(b[1] for b in UK); v["_kp"] = sum(b[2] for b in UK) / sum(b[3] for b in UK)
            v["R1"] = v["_kp"] - v["_kb"]
    return v


_LANZ = None


def _lanzadores():
    """LMP/NPB: outs de relevo por (liga, equipo, fecha) y salidas de cada abridor [(fecha, pitcheos)] por nombre."""
    global _LANZ
    if _LANZ is None:
        rel, abr = {}, {}
        for lg in ("lmp", "npb"):
            ruta = io.ruta("datos", "abridores", "%s_lanzadores.csv" % lg)
            if not os.path.exists(ruta):
                continue
            with _io.open(ruta, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    o, f = _f(r.get("orden_salida")), _d(r.get("game_date"))
                    if o is None or not f:
                        continue
                    if o == 1:
                        pit = _f(r.get("pitches")) or _f(r.get("pit_numberOfPitches"))
                        abr.setdefault(_nom(r.get("jugador")), []).append((f, pit))
                    elif _f(r.get("outs")) is not None:
                        k = (lg, r.get("team"), f); rel[k] = rel.get(k, 0.0) + _f(r["outs"])
        for L in abr.values():
            L.sort(key=lambda t: t[0])
        _LANZ = (rel, abr)
    return _LANZ


def _bullpen(liga, equipo, fecha):
    """R2: entradas de relevo en los 3 dias anteriores; None si el equipo no tiene bitacora en los ultimos 29 dias."""
    rel, _ = _lanzadores(); lg = (liga or "").lower()
    if not any((lg, equipo, fecha - dt.timedelta(days=k)) in rel for k in range(1, 30)):
        return None
    return sum(rel.get((lg, equipo, fecha - dt.timedelta(days=k)), 0.0) for k in (1, 2, 3)) / 3.0


def _pitcheos_previos(nombre, fecha):
    """R3: 1 si el abridor anunciado tiro 105+ pitcheos en su salida anterior (20 dias o menos); None sin dato."""
    if not nombre:
        return None
    _, abr = _lanzadores()
    L = [t for t in abr.get(_nom(nombre), []) if t[0] < fecha]
    if not L or (fecha - L[-1][0]).days > 20 or L[-1][1] is None:
        return None
    return _ind(L[-1][1] >= 105)


# ------------------------------------------------------------------ 28-oct-2026: angulos de abridor de Roberto (R4-R11)
_ROB = None


def _rober_datos():
    """Lineas de lanzadores de la temporada en curso (datos/jugadores_recientes/mlb_lanzadores.csv: MLB, LMP, LVBP, LIDOM,
    KBO, NPB) y resultado del equipo por juego (datos/beisbol.csv). Mismas definiciones que utilidades/minar_angulos_rober.py."""
    global _ROB
    if _ROB is None:
        lin, tot, gano = {}, {}, {}
        rb = io.ruta("datos", "beisbol.csv")
        if os.path.exists(rb):
            with _io.open(rb, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    a, b = _f(r.get("runs")), _f(r.get("runs_opp"))
                    if a is not None and b is not None and a != b:
                        gano[(r.get("gamePk"), r.get("team"))] = a > b
        rl = io.ruta("datos", "jugadores_recientes", "mlb_lanzadores.csv")
        if os.path.exists(rl):
            with _io.open(rl, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    fe = _d(r.get("game_date"))
                    if not fe:
                        continue
                    ip_ = _f(r.get("ip")) or 0.0
                    ip_ = int(ip_) + round((ip_ - int(ip_)) * 10) / 3.0
                    v = {"fecha": fe, "liga": (r.get("liga") or "").lower(), "season": r.get("season"), "ip": ip_,
                         "er": _f(r.get("er")) or 0.0, "hr": _f(r.get("hr")) or 0.0, "bb": (_f(r.get("bb")) or 0.0) + (_f(r.get("hbp")) or 0.0),
                         "k": _f(r.get("k")) or 0.0, "ab": (r.get("abridor") or "") in ("1", "1.0", "True"), "team": r.get("team"),
                         "gano": gano.get((r.get("game_id"), r.get("team")))}
                    lin.setdefault(_nom(r.get("jugador")), []).append(v)
                    t = tot.setdefault((v["liga"], v["season"]), [0.0] * 5)
                    t[0] += v["ip"]; t[1] += v["er"]; t[2] += v["hr"]; t[3] += v["bb"]; t[4] += v["k"]
        const = {k: (9 * t[1] / t[0] - (13 * t[2] + 3 * t[3] - 2 * t[4]) / t[0]) for k, t in tot.items() if t[0] > 50}
        _ROB = (lin, const)
    return _ROB


def _rober_abridor(liga, nombre, fecha):
    """Stats as-of del abridor anunciado en esta liga y temporada: era, fip, ip, gs, wl (record del equipo en sus aperturas),
    desc (dias desde su ultima aparicion en cualquier liga). None si el nombre no aparece en la bitacora."""
    if not nombre:
        return None
    lin, const = _rober_datos()
    L = [v for v in lin.get(_nom(nombre), []) if v["fecha"] < fecha]
    if not L:
        return None
    desc = (fecha - max(v["fecha"] for v in L)).days
    M = [v for v in L if v["liga"] == liga]
    temp = max((v["season"] for v in M), default=None)
    M = [v for v in M if v["season"] == temp and (fecha - v["fecha"]).days <= 200]
    ip = sum(v["ip"] for v in M)
    out = {"desc": desc, "ip": ip, "gs": sum(1 for v in M if v["ab"]),
           "wl": sum(1 if v["gano"] else -1 for v in M if v["ab"] and v["gano"] is not None), "era": None, "fip": None}
    c = const.get((liga, temp))
    if ip >= 10 and c is not None:
        out["era"] = 9 * sum(v["er"] for v in M) / ip
        out["fip"] = (13 * sum(v["hr"] for v in M) + 3 * sum(v["bb"] for v in M) - 2 * sum(v["k"] for v in M)) / ip + c
    return out


_CONF = None


def _abridor_confirmado(p, lado):
    """El abridor que ya se sabe: el anunciado del partido; en LMP tambien el de la pizarra oficial (vigia_lmp.py) o el capturado en
    semillas/lmp_abridores_2026.csv. Nunca uno proyectado por turno: de nov-20 a dic-29 de 2026 la proyeccion acerto 65 % en LMP,
    49 % en LIDOM y 42 % en LVBP, y con dos abridores el angulo salia mal mas de la mitad de las veces."""
    global _CONF
    n = (p.get(lado) or {}).get("probable")
    if n or (p.get("liga") or "").lower() != "lmp":
        return n or None
    if _CONF is None:
        import glob
        _CONF = {}
        for ruta in glob.glob(os.path.join(CODIGO, "semillas", "lmp_abridores_*.csv")):
            with _io.open(ruta, encoding="utf-8-sig", newline="") as fh:
                for r in csv.DictReader(fh):
                    _CONF[(r.get("fecha"), io.norm(r.get("equipo") or ""))] = r.get("abridor")
        filas = []
        for ruta in glob.glob(os.path.join(CODIGO, "salida", "lmp_alineaciones_*.csv")):
            with _io.open(ruta, encoding="utf-8-sig", newline="") as fh:
                filas += [r for r in csv.DictReader(fh) if r.get("orden") == "0" and r["visto_utc"] <= r["inicio_utc"]]
        for r in sorted(filas, key=lambda r: int(r["version"])):
            _CONF[(r["game_id"], "home" if r["es_local"] == "1" else "away")] = r["jugador"]
    return (_CONF.get((_id_juego(p), lado)) or _CONF.get((p.get("fecha"), io.norm(_equipo(p, lado))))) or None


def _id_juego(p):
    return str(p.get("id") or "").replace("mlbapi-", "")


def _rober_x(p, liga, fecha):
    """x de R4-R11 (+1 apunta al local, -1 a la visita), mismas condiciones que el minado."""
    nh, na = _abridor_confirmado(p, "home"), _abridor_confirmado(p, "away")
    if not nh or not na:
        return {}
    p["_abridores_angulos"] = {"home": nh, "away": na, "proyectado": False}
    h = _rober_abridor(liga, nh, fecha)
    a = _rober_abridor(liga, na, fecha)
    if not h or not a:
        return {}
    x = {}
    ok = lambda s: s["era"] is not None
    x["R4"] = _ind(ok(a) and a["fip"] - a["era"] >= 1.5) - _ind(ok(h) and h["fip"] - h["era"] >= 1.5)
    if ok(h) and ok(a):
        x["R5"] = _ind(h["era"] > a["era"] and h["fip"] < a["fip"]) - _ind(a["era"] > h["era"] and a["fip"] < h["fip"])
    x["R6"] = _ind(a["wl"] >= 3) - _ind(h["wl"] >= 3)
    x["R11"] = _ind(h["wl"] >= 3) - _ind(a["wl"] >= 3)
    x["R9"] = _ind(h["gs"] == 0) - _ind(a["gs"] == 0)
    x["R10"] = _ind(8 <= h["desc"] <= 14) - _ind(8 <= a["desc"] <= 14)
    q = _p_ml(p)
    if q is not None and ok(h) and ok(a):
        ph = q[0]
        x["R7"] = _ind(ph <= 0.47 and h["fip"] < a["fip"]) - _ind(1 - ph <= 0.47 and a["fip"] < h["fip"])
        x["R8"] = _ind(ph >= 0.53 and h["fip"] > a["fip"]) - _ind(1 - ph >= 0.53 and a["fip"] > h["fip"])
    return x


def _momio(m):
    """cuota decimal de un momio americano; None si no hay o no es valido."""
    m = _f(m)
    return None if m is None or abs(m) < 100 else (1 + m / 100.0 if m > 0 else 1 + 100.0 / -m)


def _p_ml(p):
    """Probabilidad de la casa sin margen (local, visita) y cuotas decimales. None sin momio de los dos lados: decir "favorito",
    "underdog" o "momio parejo" exige un momio de este partido (30-dic-2026; antes se usaba la del modelo)."""
    c = p.get("cuotas") or {}
    dh, da, dd = _momio(c.get("ml_home")), _momio(c.get("ml_away")), _momio(c.get("ml_draw"))
    if not dh or not da:
        return None
    t = 1 / dh + 1 / da + (1 / dd if dd else 0.0)
    return 1 / dh / t, 1 / da / t, dh, da


def _serie_en_casa(Ph, ea, fecha):
    """Juegos previos de esta serie: seguidos del local contra este rival en casa (dias consecutivos), del mas viejo al mas nuevo.
    Una reposicion con el local cambiado, jugada el mismo dia que un juego normal de la serie (doble cartelera), pertenece a otra
    serie: se salta. Antes cortaba la cuenta y el juego 3 salia como "primer juego de serie"."""
    prev, pf = [], fecha
    for i in range(len(Ph) - 1, -1, -1):
        g = Ph[i]
        if g["rival"] != ea or (pf - g["fecha"]).days > 1:
            break
        if not g["local"]:
            if any(o["local"] and o["rival"] == ea and o["fecha"] == g["fecha"] for o in Ph[max(0, i - 2):i + 3]):
                continue
            break
        prev.append(g); pf = g["fecha"]
    return prev[::-1]


def _rober_ml(p, Ph, Pa, ea, fecha):
    """M1-M7 (+1 apunta al local). Mismas definiciones que utilidades/minar_angulos_rober.py."""
    q = _p_ml(p)
    x = {}
    def racha(P):
        temp = [g for g in P if (fecha - g["fecha"]).days <= 20]      # como en el minado: 20 dias o menos, misma temporada
        w = l = 0
        for g in reversed(temp):
            if g["gf"] > g["ga"] and l == 0: w += 1
            elif g["gf"] < g["ga"] and w == 0: l += 1
            else: break
        ult = temp[-1] if temp else None
        return w, l, (ult["gf"] - ult["ga"]) if ult else None
    wh, lh, mh = racha(Ph); wa, la, ma = racha(Pa)
    # serie: juegos seguidos del local contra este rival en casa (dias consecutivos)
    prev = _serie_en_casa(Ph, ea, fecha)
    if len(prev) == 2:
        gh = sum(1 for g in prev if g["gf"] > g["ga"])
        x["M2"] = _ind(gh == 0) - _ind(gh == 2)
        x["M3"] = _ind(gh == 2) - _ind(gh == 0)
    x["M4"] = _ind(ma is not None and ma >= 7) - _ind(mh is not None and mh >= 7)
    if q is not None:
        ph, pa_, dh, da = q
        x["M1"] = _ind(ph < 0.5 and lh >= 3) - _ind(pa_ < 0.5 and la >= 3)          # underdog = paga mas que el rival
        x["M5"] = _ind(ph >= 0.53 and wh >= 3) - _ind(pa_ >= 0.53 and wa >= 3)
        x["M6"] = -_ind(1.80 <= da <= 2.05)
        corto = 1 + 100.0 / 143.0
        x["M7"] = _ind(dh <= corto + 1e-9) - _ind(da <= corto + 1e-9)
    return x


# ------------------------------------------------------------------ angulos de un partido
def _equipo(p, lado):
    e = (p.get("emparejado") or {}).get(lado)
    if e:
        return e
    fo = ((p.get("forma") or {}).get(lado) or {}).get("equipo")
    return fo or p[lado]["nombre"]


def _siguiente(p, equipo, todos):
    """siguiente juego del equipo en proximos.json despues de este: (fecha, rival, local) o None."""
    mejor = None
    for q in todos:
        if q is p or q.get("liga") != p.get("liga") or q.get("id") == p.get("id") or _hora(q) <= _hora(p):
            continue
        for lado, otro in (("home", "away"), ("away", "home")):
            if _equipo(q, lado) == equipo:
                c = (_fecha(q).isoformat(), _equipo(q, otro), lado == "home")
                if mejor is None or c[0] < mejor[0]:
                    mejor = c
    return mejor


# ------------------------------------------------------------------ ayudas de la tanda 3 y de los medidos que faltaban
ALT_NHL = {"COL", "UTA"}
ALT_NBA = {"DEN", "UTA"}
ALT_MX = {"Toluca", "Club America", "Cruz Azul", "UNAM Pumas", "Pachuca", "Puebla"}
# Ventanas FIFA de selecciones mayores. Hasta 2025 caian en las mismas quincenas (2022 cambio por el Mundial de Qatar); de 2026 en
# adelante, las fechas aprobadas (en.wikipedia.org/wiki/FIFA_International_Match_Calendar). Despues de 2030 hay que agregarlas.
_FIFA = {2022: ((1, 27, 2, 1), (3, 21, 3, 29), (9, 19, 9, 27)), 2026: ((3, 23, 3, 31), (9, 21, 10, 6), (11, 9, 11, 17)),
         2027: ((3, 22, 3, 30), (6, 7, 6, 15), (9, 20, 10, 5), (11, 8, 11, 16)), 2028: ((3, 20, 3, 28), (5, 29, 6, 6), (9, 18, 10, 3), (11, 13, 11, 21)),
         2029: ((3, 19, 3, 27), (6, 4, 6, 12), (9, 24, 10, 9), (11, 12, 11, 20)), 2030: ((3, 18, 3, 26), (6, 3, 6, 11), (9, 23, 10, 8), (11, 11, 11, 19))}


def _hubo_fifa(desde, hasta):
    """hubo una ventana FIFA completa entre el ultimo partido (desde) y hoy: un hueco de 12 dias en Navidad no es fecha FIFA."""
    for a in {desde.year, hasta.year}:
        for m1, d1, m2, d2 in _FIFA.get(a, ((3, 21, 3, 29), (6, 5, 6, 12), (9, 2, 9, 10), (10, 6, 10, 14), (11, 10, 11, 18)) if a < 2026 else ()):
            if desde <= dt.date(a, m1, d1) + dt.timedelta(days=2) and dt.date(a, m2, d2) - dt.timedelta(days=2) <= hasta:
                return True
    return False


DESCENSO = {"premier", "laliga", "seriea", "bundesliga", "ligue1"}
PAC_NFL = {"SEA", "SF", "LA", "LAC", "LV"}
ESTE_NFL = {"ATL", "BAL", "BUF", "CAR", "CIN", "CLE", "DET", "IND", "JAX", "MIA", "NE", "NYG", "NYJ", "PHI", "PIT", "TB", "WAS"}
_ALIAS_NFL = {"LAR": "LA", "WSH": "WAS", "JAC": "JAX", "OAK": "LV", "SD": "LAC", "STL": "LA"}
SLAMS = ("australian open", "roland garros", "french open", "wimbledon", "us open")


def _alias_nfl(t):
    return _ALIAS_NFL.get(t, t)


def _hora_et(p):
    """hora de inicio en el este (texto 'HH:MM', 24 h) desde el estado de ESPN ('10/12 - 1:00 PM EDT'); None si no viene."""
    import re
    m = re.search(r"(\d{1,2}):(\d{2})\s*([AP]M)\s*E[DS]T", str(p.get("estado") or ""))
    if not m:
        return None
    h = int(m.group(1)) % 12 + (12 if m.group(3) == "PM" else 0)
    return "%02d:%s" % (h, m.group(2))


_NFL = None


def _nfl_lineas():
    """de datos/mercado/nfl_lineas.csv: pares divisionales, quien gano en tiempo extra y la secuencia de entrenadores."""
    global _NFL
    if _NFL is not None:
        return _NFL
    _NFL = {"div": set(), "ot_gano": {}, "coach": {}}
    ruta = io.ruta("datos", "mercado", "nfl_lineas.csv")
    if not os.path.exists(ruta):
        return _NFL
    with _io.open(ruta, encoding="utf-8-sig") as fh:
        for x in csv.DictReader(fh):
            h, a = _alias_nfl(x.get("home_team")), _alias_nfl(x.get("away_team"))
            f = (x.get("gameday") or "")[:10]
            if x.get("div_game") == "1":
                _NFL["div"].add(frozenset((h, a)))
            hs, as_ = _f(x.get("home_score")), _f(x.get("away_score"))
            if x.get("overtime") == "1" and hs is not None and as_ is not None:
                _NFL["ot_gano"][(h if hs > as_ else a, f)] = True
            for t, c in ((h, x.get("home_coach")), (a, x.get("away_coach"))):
                if c and hs is not None:
                    _NFL["coach"].setdefault(t, []).append((f, c))
    for v in _NFL["coach"].values():
        v.sort()
    return _NFL


def _coach_nuevo(L, team, fecha):
    """igual que minar_cualitativos: primeros 3 juegos tras un cambio de entrenador a media temporada. Hoy se asume el
    entrenador del ultimo juego."""
    S = [c for c in L["coach"].get(team, []) if c[0] < fecha.isoformat()]
    if len(S) < 2:
        return False
    hoy = S[-1][1]; cambio = None
    for i in range(1, len(S)):
        mismo = (_d(S[i][0]) - _d(S[i - 1][0])).days <= 60
        if mismo and S[i][1] != S[i - 1][1]:
            cambio = i
        elif not mismo:
            cambio = None
    if (fecha - _d(S[-1][0])).days > 60 or cambio is None:
        return False
    return len(S) - cambio < 3 and S[cambio][1] == hoy


def _playoffs(Ph, eh, ea, fecha):
    """serie de playoffs en curso entre los dos (juegos POST de la temporada entre ellos, el ultimo hace 7 dias o menos)."""
    S = _temporada(Ph, fecha)
    juegos = [g for g in S if g.get("post") and g["rival"] == ea]
    if not juegos or (fecha - juegos[-1]["fecha"]).days > 7:
        return {}
    wh = sum(1 for g in juegos if g["gf"] > g["ga"]); wa = len(juegos) - wh
    out = {"P1": 1 if juegos[-1]["gf"] < juegos[-1]["ga"] else -1, "P3": 1 if (wh == 3 and wa == 3) else 0}
    out["P2"] = 0 if out["P3"] else (1 if (wa == 3 and wh < 3) else (-1 if (wh == 3 and wa < 3) else 0))
    return out


def _descenso(T, eh, ea, fecha):
    """F17: tabla as-of con los juegos de liga de la temporada en curso (3 puntos por victoria)."""
    tab = {}
    for e, L in T.items():
        S = [g for g in _temporada([g for g in _previos(L, fecha) if g["gf"] is not None], fecha)]
        if S:
            tab[e] = (sum(3 if g["gf"] > g["ga"] else (1 if g["gf"] == g["ga"] else 0) for g in S), len(S))
    n = len(tab)
    if n < 16 or eh not in tab or ea not in tab:
        return None
    tot = 2 * (n - 1)
    orden = sorted((v[0] for v in tab.values()), reverse=True)
    linea, cuarto = orden[n - 4], orden[3]
    amen = lambda e: tab[e][1] >= tot - 10 and tab[e][0] <= linea + 3
    tranq = lambda e: linea + 8 < tab[e][0] < cuarto - 8
    return 1 if (amen(eh) and tranq(ea)) else (-1 if (amen(ea) and tranq(eh)) else 0)


_NBA_MIN = None


def _ausencias_nba(p, fecha):
    """K14 en vivo: jugadores 'Out' en el reporte de ESPN que en los ultimos 5 juegos del equipo jugaron 3 o mas con 20+
    minutos de promedio (misma regla que utilidades/nba_ausencias.py). x = (minutos de la visita - del local) / 48."""
    global _NBA_MIN
    les = (p.get("contexto") or {}).get("lesiones") or {}
    if not les:
        return None
    if _NBA_MIN is None:
        _NBA_MIN = {}
        for sub in ("jugadores", "jugadores_recientes"):
            ruta = io.ruta("datos", sub, "espn_nba_jugadores.csv")
            if not os.path.exists(ruta):
                continue
            with _io.open(ruta, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    if (r.get("liga") or "nba").lower() != "nba":
                        continue
                    g = _NBA_MIN.setdefault(r.get("team"), {}).setdefault((r.get("game_date") or "")[:10] + "|" + str(r.get("game_id")), {})
                    g[r.get("jugador")] = _f(r.get("minutes")) or 0.0
    def perdidos(lado):
        juegos = sorted((k, v) for k, v in (_NBA_MIN.get(p[lado]["nombre"]) or {}).items() if k[:10] < fecha.isoformat())[-5:]
        if len(juegos) < 3:
            return None
        tot = 0.0
        for l in les.get(lado) or []:
            if (l.get("estado") or "") != "Out":
                continue
            ms = [v.get(l.get("jugador"), 0.0) for _, v in juegos]
            jugados = [m for m in ms if m > 0]
            if len(jugados) >= 3 and sum(jugados) / len(jugados) >= 20.0:
                tot += sum(jugados) / len(jugados)
        return tot
    mh, ma = perdidos("home"), perdidos("away")
    if mh is None or ma is None:
        return None
    if p.get("_minutos"):
        return mh, ma
    return (ma - mh) / 48.0


def minutos_ausencias_nba(g, fecha):
    """(minutos de los ausentes del local, de la visita) con la misma regla que K14; None sin reporte (tanda 9)."""
    hoy = fecha if isinstance(fecha, dt.date) else _d(fecha)
    return _ausencias_nba({"contexto": g.get("contexto") or {}, "home": g["home"], "away": g["away"], "_minutos": True}, hoy) if hoy else None


_TEN = None
_RONDA = {"Q1": 0, "Q2": 1, "Q3": 2, "Q4": 3, "ER": 3.5, "R128": 4, "R64": 5, "R32": 6, "RR": 6.5, "R16": 7, "QF": 8, "SF": 9, "BR": 9.5, "F": 10}


_TEN_BRUTO = {}                  # sin quitar repetidos: lo usa T1 mientras PESO_CORREGIDO sea False


def _tenis_hist():
    global _TEN
    if _TEN is not None:
        return _TEN
    _TEN = {}
    ruta = io.ruta("datos", "tenis.csv")
    if not os.path.exists(ruta):
        return _TEN
    with _io.open(ruta, encoding="utf-8-sig", errors="replace") as fh:
        for r in csv.DictReader(fh):
            td = r.get("tourney_date") or ""
            try:
                f = dt.date(int(td[:4]), int(td[4:6]), int(td[6:8]))
            except ValueError:
                continue
            if f.year < 2025:
                continue
            bo = 5 if str(r.get("best_of")) == "5" else 3
            sc = str(r.get("score") or "")
            sets = sum(1 for t in sc.split() if "-" in t and t[:1].isdigit())
            m = {"fecha": f, "tid": r.get("tourney_id"), "torneo": (r.get("tourney_name") or "").lower(), "sup": r.get("surface"),
                 "nivel": r.get("tourney_level"), "min": _f(r.get("minutes")), "orden": (td, _RONDA.get(r.get("round"), 5)),
                 "distancia": sets >= bo and "RET" not in sc and "W/O" not in sc,
                 "clave": (r.get("winner_name"), r.get("loser_name"), sc.strip()), "torneos": {(r.get("tourney_name") or "").lower()} - {""}}
            for n in (r.get("winner_name"), r.get("loser_name")):
                if n:
                    _TEN.setdefault(n, []).append(dict(m))
    for n, v in _TEN.items():
        v.sort(key=lambda m: m["orden"])
        # el mismo partido viene de ESPN y de TML con otro nombre de torneo: cuenta una vez (se queda el que trae minutos)
        _TEN_BRUTO[n] = [dict(m) for m in v]
        ult, out = {}, []
        for m in v:
            i = ult.get(m["clave"]) if m["clave"][2] else None
            if i is not None and (m["fecha"] - out[i]["fecha"]).days <= 14:
                if out[i]["min"] is None and m["min"] is not None:
                    out[i] = dict(out[i], min=m["min"])
                out[i]["torneos"] = out[i]["torneos"] | m["torneos"]
                continue
            ult[m["clave"]] = len(out); out.append(m)
        _TEN[n] = out
    return _TEN


# ------------------------------------------------------------------ capas con peso (aprobadas el 9-oct-2026)
ROBER_R = {"R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11"}
CON_PESO = {("nba", "K14"), ("atp", "T1")} | {(lg, "S4") for lg in ("mlb", "npb", "kbo", "lmp", "lvbp", "lidom", "abl")}     # ya entran en p (plataforma.py); en la capa cualitativa no se cuentan dos veces
_CAPAS = None


def capas_aprobadas():
    """modelos/capas_ausencias_minutos.json (utilidades/pesos_ausencias_minutos.py)."""
    global _CAPAS
    if _CAPAS is None:
        try:
            with _io.open(os.path.join(CODIGO, "modelos", "capas_ausencias_minutos.json"), encoding="utf-8") as f:
                _CAPAS = json.load(f)
        except Exception:
            _CAPAS = {}
    return _CAPAS


def _min_previo(nombre, torneo, hoy):
    """minutos del ultimo partido del jugador en este torneo (mismo criterio que la tanda 3); None si no jugo o sin dato."""
    torneo = (torneo or "").lower()
    H = _tenis_hist()
    L = [m for m in (H if PESO_CORREGIDO else _TEN_BRUTO).get(nombre, []) if m["fecha"] <= hoy and (hoy - m["fecha"]).days <= 14
         and (any(t in torneo for t in m["torneos"]) if PESO_CORREGIDO else m["torneo"] and m["torneo"] in torneo)]
    return L[-1]["min"] if L else None


def x_minutos_atp(j_home, j_away, torneo, fecha):
    """T1: (minutos previos del visitante - del local) / 60; None si alguno no ha jugado en el torneo."""
    hoy = fecha if isinstance(fecha, dt.date) else _d(fecha)
    if not hoy:
        return None
    mh, ma = _min_previo(j_home, torneo, hoy), _min_previo(j_away, torneo, hoy)
    if not mh or not ma:
        return None
    return (ma - mh) / 60.0


def x_ausencias_nba(g, fecha):
    """K14 desde el registro del partido (contexto.lesiones de ESPN, nombres completos de los equipos)."""
    hoy = fecha if isinstance(fecha, dt.date) else _d(fecha)
    return _ausencias_nba({"contexto": g.get("contexto") or {}, "home": g["home"], "away": g["away"]}, hoy) if hoy else None


def aplicar_capa(p_home, liga, codigo, x):
    """logit(p) + beta * x con el beta de modelos/capas_ausencias_minutos.json. Devuelve (p, detalle)."""
    import math as _m
    clave = {("nba", "K14"): "nba_K14", ("atp", "T1"): "atp_T1"}.get(((liga or "").lower(), codigo))
    if codigo == "S4" and (liga or "").lower() in _BEIS:
        clave = "beisbol_S4"
    c = (capas_aprobadas() or {}).get(clave) or {}
    if x is None or c.get("beta") is None:
        return p_home, {"aplicado": False, "motivo": "sin dato para %s" % codigo if x is None else "sin coeficiente"}
    p0 = min(max(p_home, 1e-4), 1 - 1e-4)
    p1 = 1.0 / (1.0 + _m.exp(-(_m.log(p0 / (1 - p0)) + c["beta"] * x)))
    return p1, {"aplicado": True, "codigo": codigo, "nombre": NOMBRES.get(codigo), "x": round(x, 3), "beta": c["beta"],
                "ajuste_pp": round(100 * (p1 - p0), 1), "p_sin_capa": round(p0, 4),
                "fuente": "modelos/capas_ausencias_minutos.json (tandas 3 y 5, aprobadas 9-oct-2026)"}


def _tenis(p, liga):
    """T1-T5 en vivo con las definiciones de minar_angulos_tanda3.tenis. x + apunta al jugador local (home)."""
    H = _tenis_hist()
    hoy = _d(p.get("fecha"))
    torneo = (p.get("torneo") or "").lower(); sup = p.get("superficie") or p.get("superficie_estimada")
    if not hoy or not H:
        return []
    def info(lado):
        n = ((p.get("forma") or {}).get(lado) or {}).get("jugador") or p[lado]["nombre"]
        L = [m for m in H.get(n, []) if m["fecha"] <= hoy]
        if not L:
            return None
        mismo = [m for m in L if (hoy - m["fecha"]).days <= 14 and any(t in torneo for t in m["torneos"])]
        ini = mismo[0]["fecha"] if mismo else hoy
        prev_t = mismo[-1] if mismo else None
        carga = len(mismo) + sum(1 for m in L if m not in mismo and 0 < (ini - m["fecha"]).days <= 14)
        antes = [m for m in L if m not in mismo]
        prev = antes[-1] if antes else None
        cambio = None if (prev is None or (ini - prev["fecha"]).days > 60) else (False if mismo else (prev["sup"] != sup))
        gs = (not any(s in torneo for s in SLAMS)) and any(m["nivel"] == "G" and 0 < (ini - m["fecha"]).days <= 28 for m in antes[-12:])
        return prev_t, carga, cambio, gs
    ih, ia = info("home"), info("away")
    if not ih or not ia:
        return []
    x = {}
    mh, ma = (ih[0] or {}).get("min"), (ia[0] or {}).get("min")
    if mh and ma:
        x["T1"] = (ma - mh) / 60.0
    if ih[0] and ia[0]:
        x["T2"] = _ind(ia[0]["distancia"]) - _ind(ih[0]["distancia"])
    x["T3"] = (ia[1] - ih[1]) / 5.0
    if ih[2] is not None and ia[2] is not None:
        x["T4"] = _ind(ia[2]) - _ind(ih[2])
    x["T5"] = _ind(ia[3]) - _ind(ih[3])
    out = []
    for c, v in x.items():
        if v:
            lado = "home" if v > 0 else "away"
            out.append({"codigo": c, "nombre": NOMBRES.get(c, c), "lado": lado, "equipo": p[lado]["nombre"], "otro": p["away" if lado == "home" else "home"]["nombre"], "x": round(v, 3),
                        "medicion": medicion(liga, c), "con_peso": (liga, c) in CON_PESO})
            out[-1].update(describir(p, out[-1]))
    return out


# Angulos que hablan del ultimo resultado o de la racha: si el equipo tiene un juego pendiente antes de este (o ya jugado sin
# marcador en los datos), no se sabe como llega y no se activan.
DEL_ULTIMO = {"H16", "H17", "H18", "H21", "H22", "K10", "K11", "N12", "N13", "B12", "B15", "B21", "F13", "Q1", "Q2", "Q4", "Q6a", "Q6b", "P1", "P2",
              "P3", "S1", "S2", "S3", "S4", "S7", "S11", "S12", "S13", "S15", "M1", "M2", "M3", "M4", "M5", "R2", "R3"}
# Angulos de sede: en cancha neutral nadie es local ni visitante.
DE_SEDE = {"H1", "H2", "H13", "H14", "H15", "H24", "K8a", "K8b", "K13", "N8", "N14", "N15", "Q5", "Q8", "B10", "B11", "B13", "B14", "B25", "F14", "M6",
           "P3"}
# Con un juego de los ultimos dias que se predijo y sigue sin marcador (jugado o pospuesto, no se sabe), tampoco se afirma el descanso.
DEL_CALENDARIO = {"H1", "H2", "H4", "H6", "H7", "H8", "H13", "H14", "H15", "H23", "K1", "K2", "K3", "K4", "K8a", "K8b", "K12", "N4", "N5", "N8", "B2",
                  "B5", "B10", "B11", "B13", "B14", "F1", "F15", "Q5"}
SERIE = {"B10", "B11", "B12", "M2", "M3"}           # serie corta de temporada regular: en playoffs la serie cambia de sede y sigue


def _neutral(p):
    """sede neutral segun ESPN (proximos.json 'neutral'); en proximos.json viejos, los tazones de NCAAF."""
    if p.get("neutral") is not None:
        return bool(p["neutral"])
    return (p.get("liga") or "").lower() == "ncaafb" and "bowl" in (p.get("nota") or "").lower()


def _hora(q):
    return (str(q.get("fecha") or "")[:10], str(q.get("hora") or "00:00")[:5])


def _pendientes(p, equipo, T, todos):
    """juegos de ese equipo antes de este que aun no tienen marcador en los datos: los programados en proximos.json y los que ya se
    jugaron en los ultimos 3 dias (historial_predicciones.csv) sin resultado. Formato de juego del calendario, sin marcador."""
    if not todos:
        return []
    out, duda = {}, set()
    hoy = _fecha(p)
    for q in todos:
        if q is p or q.get("liga") != p.get("liga") or q.get("id") == p.get("id") or _hora(q) >= _hora(p):
            continue
        for lado, otro in (("home", "away"), ("away", "home")):
            if _equipo(q, lado) == equipo:
                out[(_fecha(q), _equipo(q, otro))] = lado == "home"
    liga = (p.get("liga") or "").lower()
    H = _hist_modelo(); L = T.get(equipo) or []
    for k in range(1, 4):
        f = hoy - dt.timedelta(days=k); corr = 1 if liga in _DESFASE_H else 0
        for d in range(corr + 1):
            for rival, _, _ in H.get((liga, (f - dt.timedelta(days=d)).isoformat(), equipo), {}).values():
                if not any(g["rival"] == rival and abs((g["fecha"] - f).days) <= corr for g in L) and not any(kk[1] == rival for kk in out):
                    out[(f, rival)] = _hist_local(liga, f - dt.timedelta(days=d), equipo); duda.add((f, rival))
    ya = {(g["fecha"], g["rival"]) for g in L if g["fecha"] >= hoy - dt.timedelta(days=4)}
    return [dict(fecha=f, gp="pend", local=loc, casa=loc, gf=None, ga=None, rival=riv, ot=None, ip=None, pim=None, post=False, bx={}, pend=True, duda=(f, riv) in duda)
            for (f, riv), loc in out.items() if f <= hoy and (f, riv) not in ya]


def _hist_local(liga, f, equipo):
    return bool((_hist_modelo().get(("local", liga)) or {}).get((f.isoformat(), equipo)))


def _hoy_mismo_dia(p, L, fecha, todos):
    """doble cartelera de beisbol: el primer juego, ya con marcador, tambien es un juego anterior a este."""
    if not todos or io.deporte_de((p.get("liga") or "").lower()) != "beisbol":
        return []
    return [g for g in L if g["fecha"] == fecha and g["gp"] != _id_juego(p) and g["gf"] is not None]


# De quien habla cada angulo (30-dic-2026). x > 0 apunta al local, pero el hecho puede ser del rival ("segunda noche" apunta al que
# descanso y habla del cansado). {S} = equipo del que habla, {R} = el otro.
HABLA_RIVAL = {"H1", "H6", "H7", "H13", "H15", "H17", "H18", "H23", "K1", "K2", "K8a", "K11", "K12", "K14", "N4", "N8", "N13", "N15", "B5", "B13", "B15",
               "F16", "T1", "T2", "T3", "T4", "T5", "R4", "R6", "M4"}
HECHOS = {
    "H1": "{S} juega en noches seguidas y {R} descansó", "H2": "{S} juega en noches seguidas en casa y {R} descansó",
    "H4": "{S} descansó un día más que {R}", "H6": "tercer juego de {S} en 4 noches", "H7": "{S} trae más juegos que {R} en los últimos 7 días",
    "H8": "{S} regresa de una pausa de 7 días o más", "H13": "{S} lleva 2 o más juegos seguidos de visita", "H14": "{S} vuelve a casa tras una gira de 3 o más",
    "H15": "último juego de la gira de {S}", "H16": "{S} perdió contra {R} en el juego anterior de los dos", "H17": "{S} viene de tiempo extra o shootout",
    "H18": "{S} trae más castigos que {R} en su último partido", "H21": "{S} perdió su último juego por 4 o más",
    "H22": "{S} perdió su último juego en tiempo extra o shootout", "H23": "cuarto juego de {S} en 6 noches", "H24": "{S} juega en su altitud",
    "K1": "{S} juega en noches seguidas y {R} descansó", "K2": "tercer juego de {S} en 4 noches", "K3": "{S} descansó más que {R}",
    "K4": "{S} trae 4 días o más de descanso", "K8a": "{S} lleva 2 o más juegos seguidos de visita", "K8b": "{S} vuelve a casa tras una gira de 3 o más",
    "K10": "{S} perdió su último juego por 20 o más", "K11": "{S} viene de tiempo extra", "K12": "cuarto juego de {S} en 6 noches",
    "K13": "{S} juega en su altitud", "K14": "{S} trae más minutos fuera por lesión que {R}",
    "N4": "{S} jugó el lunes", "N5": "{S} viene de semana libre y {R} de semana corta", "N8": "segundo juego seguido de visita de {S}",
    "N12": "{S} perdió su último juego por 20 o más", "N13": "{S} ganó su último juego en tiempo extra", "N14": "{S} es local en jueves",
    "N15": "{S} es de la costa oeste y juega a la 1 pm en el este", "N17": "{S} es el no favorito en partido divisional", "Q8": "{S} es local en partido divisional",
    "Q9": "{S} estrena entrenador", "B2": "{S} viene de día libre", "B5": "{S} lleva más días seguidos jugando que {R}",
    "B10": "{S} es local en el primer juego de la serie", "B11": "{S} es local en el último juego de la serie", "B12": "{S} perdió los juegos anteriores de la serie",
    "B13": "{S} lleva 2 o más juegos seguidos de visita", "B14": "{S} vuelve a casa tras una gira de 6 o más", "B15": "{S} viene de extra innings",
    "B21": "{S} perdió su último juego por 7 o más", "B25": "{S} juega en Coors Field", "F1": "{S} descansó más que {R}",
    "F13": "{S} perdió su último partido por 3 o más", "F14": "{S} juega en su altitud", "F15": "{S} es favorito tras la fecha FIFA",
    "F16": "{S} jugó Champions en los últimos 4 días", "F17": "{S} pelea por no descender y {R} ya no juega por nada", "F18": "{S} es el no favorito del derbi",
    "Q1": "{S} perdió el último cruce contra {R}", "Q2": "{S} viene de ganarle a un fuerte y hoy enfrenta a un débil",
    "Q3": "{S} enfrenta hoy a un débil y después a un fuerte", "Q4": "{S} enfrenta a un débil entre dos fuertes", "Q5": "primer juego en casa de {S} en la temporada",
    "Q6a": "{S} trae 5 o más derrotas seguidas", "Q6b": "{S} trae 5 o más victorias seguidas", "Q7": "{S} es débil al final de la temporada y {R} sigue en contienda",
    "P1": "{S} perdió el juego anterior de la serie", "P2": "{S} está al borde de la eliminación", "P3": "{S} es local en el juego 7",
    "S1": "{S} ganó su último juego por mucho", "S2": "a {S} le acaban de cortar una racha de victorias", "S3": "{S} acaba de cortar una racha de derrotas",
    "S4": "{S} viene frío y {R} caliente", "S7": "{S} trae sequía de anotación", "S9": "al abridor de {S} lo castigaron en su salida anterior",
    "S11": "{S} perdió su último juego y {R} no", "S12": "{S} llega con mejor racha que {R}", "S13": "{S} perdió cerrado su último juego",
    "S15": "el modelo eligió a {S}, perdió y hoy lo vuelve a elegir", "S16": "{S} ha rendido más de lo que esperaba el modelo que {R} en sus últimos 10",
    "L1": "{S} trae más victorias de las que dice su diferencial que {R}", "L2": "{S} ha ganado más juegos cerrados que {R}",
    "L3": "{S} domina más que {R} en tiros o yardas", "L4": "{S} viene con mejor conversión que {R}", "R1": "{S} trae mejor balance de ponches que {R}",
    "R2": "{S} trae el bullpen más cargado que {R}", "R3": "el abridor de {S} hizo 105 o más pitcheos en su salida anterior",
    "R4": "el abridor de {S} ha tenido suerte (FIP 1.5 o más arriba de su ERA)", "R5": "el abridor de {S} trae peor ERA y mejor FIP que el de {R}",
    "R6": "{S} manda a un abridor caliente", "R7": "{S} es el no favorito y trae mejor abridor por FIP", "R8": "{S} es favorito y trae peor abridor por FIP",
    "R9": "primera apertura de la temporada del abridor de {S}", "R10": "el abridor de {S} trae de 8 a 14 días de descanso",
    "R11": "{S} manda a un abridor caliente", "M1": "{S} es el no favorito y trae 3 o más derrotas seguidas", "M2": "{S} va 0-2 en la serie y hoy es el juego 3",
    "M3": "{S} va 2-0 en la serie y hoy es el juego 3", "M4": "{S} ganó su último juego por 7 o más", "M5": "{S} es favorito y trae 3 o más victorias seguidas",
    "M6": "{S} es visitante con momio de 1.80 a 2.05", "M7": "{S} es favorito de -143 o más corto",
    "T1": "{S} jugó más minutos que {R} en su partido anterior", "T2": "{S} viene de un partido a la distancia", "T3": "{S} trae más partidos que {R} en 14 días",
    "T4": "{S} cambia de superficie", "T5": "{S} juega su primer torneo tras un Grand Slam", "T6": "{S} es jugador local"}


def describir(p, a, hecho=None):
    """{'sujeto': equipo del que habla el angulo, 'detalle': el hecho en una frase}. El lado que favorece lo da favorece()."""
    otro = "away" if a["lado"] == "home" else "home"
    ls, lr = (otro, a["lado"]) if a["codigo"] in HABLA_RIVAL else (a["lado"], otro)
    S, R = p[ls]["nombre"], p[lr]["nombre"]
    t = HECHOS.get(a["codigo"])
    d = None if t is None else t.format(S=S, R=R)
    if hecho and a["codigo"] in ("H13", "K8a", "B13"):
        d = "%s juega su partido %d seguido de visita" % (S, _visitas_seguidas(hecho["CH" if ls == "home" else "CA"], False))
    if hecho and a["codigo"] == "S12":
        e = [_estado11(hecho["H" if l == "home" else "A"], hecho["fecha"], _dep5((p.get("liga") or "").lower())) for l in (ls, lr)]
        f = lambda k: "sin racha (empató)" if k == 0 else "%d%s %s" % (abs(k), " o más" if abs(k) == 5 else "", ("victoria" if k > 0 else "derrota") + ("s" if abs(k) != 1 else ""))
        d += ": %s contra %s" % (f(e[0]["racha"]), f(e[1]["racha"]))
    return {"sujeto": S, "lado_sujeto": ls, "detalle": d}


def marcar_repetidos(angs, ultimo_entre_ellos):
    """el mismo hecho con dos nombres cuenta una vez: 'repite' = codigo con el que ya cuenta. Se sigue midiendo aparte."""
    por = {a["codigo"]: a for a in angs}
    pares = [("B12", "M2"), ("M3", "M2"), ("R6", "R11"), ("R8", "R7"), ("S1", "M4")]
    if ultimo_entre_ellos:                              # el ultimo juego de los dos fue entre ellos: perderlo es un solo hecho
        pares += [("S11", "P1"), ("H16", "P1"), ("Q1", "P1"), ("S11", "Q1"), ("H16", "Q1")]
    for c, base in pares:
        if c in por and base in por and not por[base].get("repite") and (c != "S1" or por[c]["lado_sujeto"] == por[base]["lado_sujeto"]):
            por[c].setdefault("repite", base)


def calcular(p, todos=None):
    """Angulos activos del partido. Devuelve lista de dicts: codigo, nombre, lado (home/away al que apunta el angulo),
    equipo, x, medicion (o None). Vacia si no hay calendario o la liga no tiene angulos medidos."""
    liga = (p.get("liga") or "").lower()
    G = _grupos(liga)
    if not G or p.get("pretemporada"):
        return []
    if "T" in G:
        return _tenis(p, liga)
    fecha = _fecha(p)
    T = _calendario(liga)
    eh, ea = _equipo(p, "home"), _equipo(p, "away")
    if not fecha or eh not in T or ea not in T:
        return []
    Ph, Pa = _previos(T[eh], fecha) + _hoy_mismo_dia(p, T[eh], fecha, todos), _previos(T[ea], fecha) + _hoy_mismo_dia(p, T[ea], fecha, todos)
    if not Ph or not Pa:
        return []
    ph, pa = Ph[-1], Pa[-1]                                 # ultimo juego con marcador (resultados y rachas)
    zh, za = _pendientes(p, eh, T, todos), _pendientes(p, ea, T, todos)
    orden = lambda L: sorted(L, key=lambda g: g["fecha"])
    Ch, Ca = orden(Ph + zh), orden(Pa + za)                 # calendario completo, con lo pendiente (descanso, giras, serie)
    ch_, ca_ = Ch[-1], Ca[-1]
    rh, ra = (fecha - ch_["fecha"]).days, (fecha - ca_["fecha"]).days
    dep = io.deporte_de(liga)
    x = {}
    if "H" in G and rh <= 60 and ra <= 60:                 # el primer juego de la temporada no trae descanso ni gira
        bh, ba = rh == 1, ra == 1
        x["H1"] = _ind(ba and not bh)
        x["H2"] = _ind(bh and not ba)
        dd = rh - ra
        x["H4"] = (1 if dd == 1 else -1) if abs(dd) == 1 else 0
        x["H6"] = _ind(_en_ventana(Ca, fecha, 3) >= 2) - _ind(_en_ventana(Ch, fecha, 3) >= 2)
        c7 = _en_ventana(Ca, fecha, 7) - _en_ventana(Ch, fecha, 7)
        x["H7"] = c7
        x["H8"] = _ind(rh >= 7) - _ind(ra >= 7)
        vs = _visitas_seguidas(Ca, False)
        x["H13"] = min(max(vs - 1, 0), 5)
        x["H14"] = _ind(_visitas_seguidas(Ch, True, incluye_actual=False) >= 3)
        sa = _siguiente(p, ea, todos or [])
        x["H15"] = _ind(sa is not None and sa[2] and vs >= 3)
        x16 = 0
        if ph["rival"] == ea and pa["rival"] == eh and ph["fecha"] == pa["fecha"] and rh <= 3:
            x16 = 1 if ph["gf"] < ph["ga"] else -1
        x["H16"] = x16
        if ph["ot"] is not None and pa["ot"] is not None:
            x["H17"] = _ind(pa["ot"]) - _ind(ph["ot"])
            x["H22"] = _ind(ph["ot"] and ph["gf"] < ph["ga"]) - _ind(pa["ot"] and pa["gf"] < pa["ga"])
        x["H21"] = _ind(ph["ga"] - ph["gf"] >= 4) - _ind(pa["ga"] - pa["gf"] >= 4)
    if "K" in G and rh <= 30 and ra <= 30:
        x["K1"] = _ind(ra == 1) - _ind(rh == 1)
        x["K2"] = _ind(_en_ventana(Ca, fecha, 3) >= 2) - _ind(_en_ventana(Ch, fecha, 3) >= 2)
        x["K3"] = max(-2, min(2, rh - ra))
        x["K4"] = _ind(rh >= 4) - _ind(ra >= 4)
        x["K8a"] = min(max(_visitas_seguidas(Ca, False) - 1, 0), 5)
        x["K8b"] = _ind(_visitas_seguidas(Ch, True, incluye_actual=False) >= 3)
        x["K10"] = _ind(ph["ga"] - ph["gf"] >= 20) - _ind(pa["ga"] - pa["gf"] >= 20)
        if liga == "nba":
            x["K11"] = _ind(pa["ot"]) - _ind(ph["ot"])
    if "N" in G and rh <= 40 and ra <= 40:
        if liga == "nfl":
            x["N4"] = _ind(ca_["fecha"].weekday() == 0) - _ind(ch_["fecha"].weekday() == 0)
        x["N5"] = 1 if (rh >= 13 and ra <= 5) else (-1 if (ra >= 13 and rh <= 5) else 0)
        x["N8"] = _ind(not ca_["local"])
        x["N12"] = _ind(ph["ga"] - ph["gf"] >= 20) - _ind(pa["ga"] - pa["gf"] >= 20)
    if "B" in G and rh <= 20 and ra <= 20:
        x["B2"] = _ind(rh >= 2) - _ind(ra >= 2)
        x["B5"] = (min(_dias_seguidos(Ca, fecha), 20) - min(_dias_seguidos(Ch, fecha), 20)) / 10.0
        # serie desde el calendario del local
        previos = _serie_en_casa(Ch, ea, fecha); num = len(previos) + 1
        sh = _siguiente(p, eh, todos or [])
        ultimo = not (sh is not None and sh[1] == ea and sh[2] and (_d(sh[0]) - fecha).days <= 1)
        if sh is None and not any(q.get("liga") == p.get("liga") and _hora(q) > _hora(p) and q["fecha"] > p["fecha"] for q in todos or []):
            ultimo = False                       # el calendario bajado termina hoy: no se sabe si la serie sigue
        x["B10"] = _ind(num == 1)
        x["B11"] = _ind(ultimo and num >= 2) if todos is not None else 0
        x["B12"] = (_ind(all(g["gf"] < g["ga"] for g in previos)) - _ind(all(g["gf"] > g["ga"] for g in previos))) if len(previos) >= 2 and not any(g.get("pend") for g in previos) else 0
        x["B13"] = min(max(_visitas_seguidas(Ca, False) - 1, 0), 12) / 10.0
        x["B14"] = _ind(_visitas_seguidas(Ch, True, incluye_actual=False) >= 6)
        ext = lambda g: bool(g["ip"] is not None and g["ip"] >= 9.95)
        x["B15"] = _ind(ext(pa)) - _ind(ext(ph))
        x["B21"] = _ind(ph["ga"] - ph["gf"] >= 7) - _ind(pa["ga"] - pa["gf"] >= 7)
    if "F" in G and rh <= 30 and ra <= 30:
        x["F1"] = max(-3, min(3, rh - ra)) / 3.0
        perdio3 = lambda g: g["gf"] is not None and g["ga"] - g["gf"] >= 3      # el anterior puede ser de Champions (sin marcador)
        x["F13"] = _ind(perdio3(ph)) - _ind(perdio3(pa))
    if "Q" in G:
        info = {}
        for lado, e, opp, P, C, loc in (("H", eh, ea, Ph, Ch, True), ("A", ea, eh, Pa, Ca, False)):
            Pl = [g for g in P if g["gf"] is not None]          # solo liga (sin Champions)
            S = _temporada(Pl, fecha)
            opp_w = _wpct(T[opp], fecha)
            hoy_debil = opp_w is not None and opp_w <= DEBIL
            prev = S[-1] if S else None
            pw = _wpct(T.get(prev["rival"], []), prev["fecha"]) if prev else None
            nx = _siguiente(p, e, todos or [])
            nw = _wpct(T.get(nx[1], []), _d(nx[0])) if nx and (_d(nx[0]) - fecha).days <= 60 else None
            rev = False
            for g in reversed(S):
                if g["rival"] == opp:
                    rev = g["gf"] < g["ga"]; break
            rl = rw = 0
            for g in reversed(S):
                if g["gf"] < g["ga"]: rl += 1
                else: break
            for g in reversed(S):
                if g["gf"] > g["ga"]: rw += 1
                else: break
            my_w = _wpct(T[e], fecha)
            tot = len([g for g in _temporada_anterior(Pl, fecha)])
            k = len(S) + 1
            info[lado] = dict(
                Q1=rev,
                Q2=bool(prev and prev["gf"] > prev["ga"] and pw is not None and pw >= FUERTE and hoy_debil),
                Q3=bool(hoy_debil and nw is not None and nw >= FUERTE),
                Q4=bool(hoy_debil and pw is not None and pw >= FUERTE and nw is not None and nw >= FUERTE),
                Q5=bool(loc and not any(_en_casa(g) for g in _temporada([g for g in C if g.get("gf") is not None or g.get("pend")], fecha))),
                Q6a=rl >= 5, Q6b=rw >= 5,
                Q7=bool(tot >= 20 and k > 0.85 * tot and my_w is not None and my_w <= DEBIL and opp_w is not None and opp_w >= 0.55))
        for c in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6a", "Q6b", "Q7"):
            h, a = info["H"][c], info["A"][c]
            x[c] = 0 if (h and a) else (1 if h else (-1 if a else 0))
    # ---------------- medidos en la tanda 1 que faltaban en vivo, y tanda 3 (9-oct-2026)
    if "H" in G:
        if ph.get("pim") is not None and pa.get("pim") is not None:
            x["H18"] = (pa["pim"] - ph["pim"]) / 10.0
        x["H23"] = _ind(_en_ventana(Ca, fecha, 5) >= 3) - _ind(_en_ventana(Ch, fecha, 5) >= 3)
        x["H24"] = 1 if (eh in ALT_NHL and ea not in ALT_NHL) else 0
    if "K" in G and liga == "nba":
        x["K12"] = _ind(_en_ventana(Ca, fecha, 5) >= 3) - _ind(_en_ventana(Ch, fecha, 5) >= 3)
        x["K13"] = 1 if (eh in ALT_NBA and ea not in ALT_NBA) else 0
        k14 = _ausencias_nba(p, fecha)
        if k14 is not None:
            x["K14"] = k14
    if "P" in G:
        x.update(_playoffs(Ph, eh, ea, fecha))
    if liga == "nfl":
        L = _nfl_lineas()
        hk, ak = _alias_nfl(eh), _alias_nfl(ea)
        x["N14"] = 1 if fecha.weekday() == 3 else 0
        et = _hora_et(p)
        x["N15"] = 1 if (ak in PAC_NFL and hk in ESTE_NFL and et is not None and et < "14:00") else 0
        div = frozenset((hk, ak)) in L["div"]
        x["Q8"] = 1 if div else 0
        q17 = _p_ml(p)
        x["N17"] = ((1 if q17[0] < q17[1] else -1) if (div and q17 and q17[0] != q17[1]) else 0)
        x["N13"] = _ind(L["ot_gano"].get((ak, pa["fecha"].isoformat()))) - _ind(L["ot_gano"].get((hk, ph["fecha"].isoformat())))
        x["Q9"] = _ind(_coach_nuevo(L, hk, fecha)) - _ind(_coach_nuevo(L, ak, fecha))
        if abs(x["Q9"]) != 1:
            x["Q9"] = 0
    if liga == "ncaafb":
        x["N14"] = 1 if fecha.weekday() == 3 else 0
    if liga == "mlb":
        x["B25"] = 1 if eh == "Colorado Rockies" else 0
    if "F" in G:
        if liga == "ligamx":
            x["F14"] = 1 if (eh in ALT_MX and ea not in ALT_MX) else 0
        lh = next((g for g in reversed(Ph) if g["gf"] is not None), None); la = next((g for g in reversed(Pa) if g["gf"] is not None), None)
        if lh and la:
            dh, da = (fecha - lh["fecha"]).days, (fecha - la["fecha"]).days
            q15 = _p_ml(p)
            if 12 <= dh <= 30 and 12 <= da <= 30 and _hubo_fifa(lh["fecha"], fecha) and _hubo_fifa(la["fecha"], fecha) and q15 and q15[0] != q15[1]:
                x["F15"] = 1 if q15[0] > q15[1] else -1
        ch = lambda P: any(str(g["gp"]).startswith("ch") and 0 < (fecha - g["fecha"]).days <= 4 for g in P[-3:])
        x["F16"] = _ind(ch(Pa)) - _ind(ch(Ph))
        if liga in DESCENSO:
            f17 = _descenso(T, eh, ea, fecha)
            if f17 is not None:
                x["F17"] = f17
    # ---------------- tanda 5 (9-oct-2026) y nuevos de la tanda 4
    dep5 = _dep5(liga)
    if dep5:
        h5, a5 = _estado5(Ph, fecha, dep5), _estado5(Pa, fecha, dep5)
        x["S1"] = h5["S1"] - a5["S1"]; x["S2"] = h5["S2"] - a5["S2"]; x["S3"] = h5["S3"] - a5["S3"]
        x["S4"] = 1 if (h5["frio"] and a5["cal"]) else (-1 if (a5["frio"] and h5["cal"]) else 0)
        if h5["S7"] is not None and a5["S7"] is not None:
            x["S7"] = _ind(h5["S7"]) - _ind(a5["S7"])
        if liga == "lmp":
            vh, va = _vapuleado_lmp(_abridor_confirmado(p, "home"), fecha), _vapuleado_lmp(_abridor_confirmado(p, "away"), fecha)
            if vh is not None and va is not None:
                x["S9"] = vh - va
    # ---------------- tanda 11 (13-oct-2026): secuencia y senal del modelo (mismas definiciones que minar_angulos_tanda11.py)
    if dep5 in CERRADO11:
        sh11, sa11 = _estado11(Ph, fecha, dep5), _estado11(Pa, fecha, dep5)
        if sh11 and sa11:
            x["S11"] = sh11["perdio"] - sa11["perdio"]
            x["S12"] = round((sh11["racha"] - sa11["racha"]) / 5.0, 3)
            x["S13"] = sh11["cerrado"] - sa11["cerrado"]
            m_ = p.get("modelo") or {}
            if m_.get("p_home") is not None and m_.get("p_away") is not None:
                hh, ha = _senal_modelo(liga, eh, ph), _senal_modelo(liga, ea, pa)
                if hh is not None and ha is not None:
                    hoy_h = m_["p_home"] > m_["p_away"]
                    x["S15"] = _ind(hoy_h and hh == 1 and ph["gf"] < ph["ga"]) - _ind((not hoy_h) and ha == 1 and pa["gf"] < pa["ga"])
                # futbol fuera: con empate, "gano menos la p de ganar" se midio mal (al visitante se le sumaba el empate)
                rh16, ra16 = (None, None) if liga in _FUT else (_deriva_modelo(liga, eh, T[eh], fecha), _deriva_modelo(liga, ea, T[ea], fecha))
                if rh16 is not None and ra16 is not None:
                    x["S16"] = round(rh16 - ra16, 4)
    # ---------------- tandas 7 y 8 (10-oct-2026): suerte contra rendimiento, ponches, bullpen
    if dep5 in REND and "L" in G:
        rh7, ra7 = _rend(dep5, liga, Ph, fecha), _rend(dep5, liga, Pa, fecha)
        for c in ("L1", "L2", "L3", "L4", "R1"):
            if c in rh7 and c in ra7:
                x[c] = round(rh7[c] - ra7[c], 5)
        if liga in ("lmp", "npb"):
            bh, ba = _bullpen(liga, eh, fecha), _bullpen(liga, ea, fecha)
            if bh is not None and ba is not None:
                x["R2"] = round(bh - ba, 3)
            qh, qa = _pitcheos_previos(_abridor_confirmado(p, "home"), fecha), _pitcheos_previos(_abridor_confirmado(p, "away"), fecha)
            if qh is not None and qa is not None:
                x["R3"] = qh - qa
    if liga in _BEIS:
        try:
            x.update(_rober_x(p, liga, fecha))
        except Exception:
            pass
    if "M" in G:
        try:
            x.update(_rober_ml(p, Ph, Pa, ea, fecha))
        except Exception:
            pass
    if "F" in G:
        q18 = _p_ml(p)
        if _derbi(p, eh, ea) and q18 and q18[0] != q18[1]:
            x["F18"] = 1 if q18[0] < q18[1] else -1
    # ---------------- lo que no se puede afirmar de este partido no se activa (30-dic-2026)
    quita = set()
    if zh or za:
        quita |= DEL_ULTIMO
        if not any(g["rival"] in (eh, ea) for g in zh + za):
            quita.discard("Q1")                              # el ultimo cruce entre ellos si se conoce
    if any(g.get("duda") for g in zh + za):
        quita |= DEL_CALENDARIO
    if _neutral(p):
        quita |= DE_SEDE
    if dep == "beisbol" and (p.get("nota") or "Regular Season") != "Regular Season":
        quita |= SERIE
    # x con el MISMO signo que en el minado: + apunta al local, - a la visita. El efecto medido es para ese lado.
    out = []
    for c, v in x.items():
        if not v or c in quita:
            continue
        lado = "home" if v > 0 else "away"
        out.append({"codigo": c, "nombre": NOMBRES.get(c, c), "lado": lado, "equipo": p[lado].get("abrev") or p[lado]["nombre"],
                    "otro": p["away" if lado == "home" else "home"].get("abrev") or p["away" if lado == "home" else "home"]["nombre"],
                    "x": v, "medicion": medicion(liga, c), "con_peso": (liga, c) in CON_PESO,
                    **({"abridores": p.get("_abridores_angulos")} if c in ROBER_R and p.get("_abridores_angulos") else {})})
    p.pop("_abridores_angulos", None)
    hecho = {"H": Ph, "A": Pa, "CH": Ch, "CA": Ca, "fecha": fecha, "previos": _serie_en_casa(Ph, ea, fecha) if dep == "beisbol" else []}
    for a in out:
        a.update(describir(p, a, hecho))
    marcar_repetidos(out, ph["rival"] == ea and pa["rival"] == eh and ph["fecha"] == pa["fecha"])
    return out


# ------------------------------------------------------------------ tanda 11 (13-oct-2026): helpers en vivo
CERRADO11 = {"BEISBOL": 1, "NHL": 1, "NBA": 3, "NCAAMB": 3, "NFL": 3, "NCAAFB": 3, "FUTBOL": 1}


def _estado11(P, fecha, dep):
    """perdio el ultimo, racha firmada (tope 5, empate la corta) y derrota cerrada; temporada = sin hueco de 60 dias."""
    Q = []; f = fecha
    for g in reversed(P):
        if g.get("gf") is None:
            continue
        if (f - g["fecha"]).days > 60:
            break
        Q.append(g); f = g["fecha"]
    if not Q:
        return None
    res = [1 if g["gf"] > g["ga"] else (0 if g["gf"] < g["ga"] else None) for g in Q]
    k = 0
    for v in res:
        if v is not None and v == res[0]: k += 1
        else: break
    racha = 0 if res[0] is None else (k if res[0] == 1 else -k)
    mg = Q[0]["gf"] - Q[0]["ga"]
    return {"perdio": _ind(mg < 0), "racha": max(-5, min(5, racha)), "cerrado": _ind(-CERRADO11[dep] <= mg < 0)}


_HP = None


def _hist_modelo():
    """(liga, fecha, equipo) -> [(rival, p del modelo para ese equipo o None, el modelo lo eligio)], de salida/historial_predicciones.csv.
    Los nombres se pasan a los del calendario con los pares que guarda salida/historial_angulos.csv."""
    global _HP
    if _HP is None:
        _HP = {}; clave = {}
        def filas(nombre):
            ruta = os.path.join(CODIGO, "salida", nombre)
            ruta = ruta if os.path.exists(ruta) else io.ruta("salida", nombre)
            if not os.path.exists(ruta):
                return []
            with _io.open(ruta, encoding="utf-8-sig") as fh:
                return list(csv.DictReader(fh))
        for r in filas("historial_angulos.csv"):
            for l in ("home", "away"):
                clave[(r["liga"], r[l])] = r.get(l + "_key") or r[l]
        for r in filas("historial_predicciones.csv"):
            pm = _f(r.get("p_modelo"))
            if (r.get("mercado") or "").lower() != "ganador" or pm is None or r.get("lado") not in ("home", "away"):
                continue
            lg = (r.get("liga") or "").lower()
            h, a = (clave.get((lg, r[l]), r[l]) for l in ("home", "away"))
            eleg_h = r["lado"] == "home"
            _HP.setdefault(("local", lg), {})[(r["fecha"][:10], h)] = True
            otro = None if lg in _FUT else 1 - pm                    # en futbol 1 - p incluye el empate: no es la p del otro
            _HP.setdefault((lg, r["fecha"][:10], h), {})[r.get("id")] = (a, pm if eleg_h else otro, eleg_h)
            _HP.setdefault((lg, r["fecha"][:10], a), {})[r.get("id")] = (h, otro if eleg_h else pm, not eleg_h)
    return _HP


def _modelo_previo(liga, equipo, g):
    """(p, elegido) del modelo en el juego g ya jugado de ese equipo, contra ESE rival; None sin registro o con doble cartelera."""
    H = _hist_modelo()
    for d in ((0, -1) if liga in _DESFASE_H else (0,)):         # el historial va en dia de CDMX; esas ligas fechan un dia despues
        v = [t for t in H.get((liga, (g["fecha"] + dt.timedelta(days=d)).isoformat(), equipo), {}).values() if t[0] == g["rival"]]
        if v:
            return v[0][1:] if len(v) == 1 else None
    return None


def _senal_modelo(liga, equipo, g):
    """1 si el modelo eligio a ese equipo en el juego g, 0 si no, None sin registro."""
    v = _modelo_previo(liga, equipo, g)
    return None if v is None else _ind(v[1])


def _deriva_modelo(liga, equipo, L, fecha):
    """resultado - p del modelo en sus ultimos 10 juegos con registro (minimo 6, sin empates)."""
    rr = []
    for g in reversed(_previos(L, fecha)):
        if g.get("gf") is None or g["gf"] == g["ga"]:
            continue
        v = _modelo_previo(liga, equipo, g)
        if v is not None and v[0] is not None:
            rr.append((1 if g["gf"] > g["ga"] else 0) - v[0])
        if len(rr) >= 10:
            break
    return sum(rr) / len(rr) if len(rr) >= 6 else None


# ------------------------------------------------------------------ probabilidad ajustada con TODOS los angulos (13-oct-2026)
# Familias: angulos que miden lo mismo (p. ej. tres formas de la racha). Dentro de una familia solo cuenta el que mas mueve,
# para no sumar la misma situacion dos o tres veces.
FAMILIA = {}
for _fam, _cods in (("racha", ("S2", "S3", "S4", "S12", "Q6a", "Q6b", "M1", "M5")),
                    ("serie", ("B12", "M2", "M3")), ("abridor", ("R4", "R5", "R7", "R8")), ("abridor caliente", ("R6", "R11")),
                    ("precio", ("M6", "M7")),
                    ("ultimo juego", ("S1", "S11", "S13", "H21", "H22", "K10", "N12", "B21", "F13", "S9", "M4", "H16", "P1")),
                    ("descanso", ("H1", "H2", "H4", "H6", "H7", "H8", "H23", "K1", "K2", "K3", "K4", "K12", "B2", "B5", "F1",
                                  "N4", "N5", "F16", "T1", "T3")),
                    ("gira", ("H13", "H14", "H15", "K8a", "K8b", "B13", "B14", "N8", "Q5")),
                    ("senal del modelo", ("S15", "S16")),
                    ("altitud", ("H24", "K13", "B25", "F14"))):
    for _c in _cods:
        FAMILIA[_c] = _fam
TOPE_AJUSTE_PP = 5.0          # el ajuste total nunca mueve la probabilidad del modelo mas de 5 pp


def _lgt(q):
    q = min(max(q, 1e-4), 1 - 1e-4)
    return math.log(q / (1 - q))


def _sgm(z):
    return 1 / (1 + math.exp(-z))


def ajustar(p, angs):
    """probabilidad del modelo y probabilidad ajustada con los angulos activos (efecto encogido de cada uno).
    No cambia p del modelo: es un segundo numero. Los angulos con peso ya estan dentro de p y no se suman otra vez."""
    m = p.get("modelo") or {}
    ph, pa = m.get("p_home"), m.get("p_away")
    if ph is None or pa is None or not angs:
        return None
    pdraw = max(0.0, 1.0 - ph - pa)
    mejor = {}
    for a in angs:
        if a.get("con_peso") or a.get("repite"):
            continue
        e = mueve(a)
        if e is None or e == 0:
            continue
        d = (1 if a["lado"] == "home" else -1) * _lgt(0.5 + max(-49.0, min(49.0, e)) / 100.0)
        k = FAMILIA.get(a["codigo"], a["codigo"])
        if k not in mejor or abs(d) > abs(mejor[k][0]):
            mejor[k] = (d, a["codigo"])
    if not mejor:
        return {"p_home_modelo": round(ph, 4), "p_home_ajustada": round(ph, 4), "ajuste_pp": 0.0, "usados": [], "tope": False}
    dz = sum(v[0] for v in mejor.values())
    q = _sgm(_lgt(ph) + dz)
    tope = abs(q - ph) * 100 > TOPE_AJUSTE_PP
    if tope:
        q = ph + (TOPE_AJUSTE_PP / 100.0) * (1 if q > ph else -1)
    out = {"p_home_modelo": round(ph, 4), "p_away_modelo": round(pa, 4), "p_home_ajustada": round(q, 4),
           "ajuste_pp": round(100 * (q - ph), 2), "usados": sorted(v[1] for v in mejor.values()), "tope": tope}
    if pdraw > 0.001:                       # futbol 1X2: el empate conserva su parte, local y visita se reparten el resto
        qa = _sgm(_lgt(pa) - dz) if not tope else max(0.0, pa - (q - ph))
        s_ = q + qa + pdraw
        out.update({"p_draw_modelo": round(pdraw, 4), "p_home_ajustada": round(q / s_, 4), "p_away_ajustada": round(qa / s_, 4),
                    "p_draw_ajustada": round(pdraw / s_, 4)})
    else:
        out["p_away_ajustada"] = round(1 - q, 4)
    gan_m = "home" if ph >= pa else "away"
    gan_a = "home" if out["p_home_ajustada"] >= out["p_away_ajustada"] else "away"
    out["ganador_modelo"], out["ganador_ajustado"] = p[gan_m]["nombre"], p[gan_a]["nombre"]
    out["cambia_ganador"] = gan_m != gan_a
    return out


def balance(p, angs):
    """por equipo: angulos que lo favorecen (con lo que mueve cada uno), cuantos y la suma; y quien trae mejores angulos."""
    out = {}
    for lado in ("home", "away"):
        out[lado] = {"equipo": p[lado]["nombre"], "angulos": [], "n": 0, "suma_pp": 0.0}
    for a in angs:
        e = mueve(a)
        if e is None or e == 0 or a.get("repite"):
            continue
        ld = a["lado"] if e > 0 else ("away" if a["lado"] == "home" else "home")
        out[ld]["angulos"].append({"codigo": a["codigo"], "nombre": a["nombre"], "pp": round(abs(e), 2),
                                   "familia": FAMILIA.get(a["codigo"]), "ya_en_modelo": bool(a.get("con_peso")),
                                   "veredicto": (a.get("medicion") or {}).get("veredicto")})
    for lado in ("home", "away"):
        L = sorted(out[lado]["angulos"], key=lambda r: -r["pp"])
        out[lado]["angulos"] = L
        out[lado]["n"] = sum(1 for r in L if r["pp"] >= NEUTRO_PP)
        mx = {}                                  # la suma cuenta una vez cada familia (el que mas mueve), como el ajuste
        for r in L:
            if r["ya_en_modelo"]:
                continue
            k = r["familia"] or r["codigo"]
            mx[k] = max(mx.get(k, 0.0), r["pp"])
        out[lado]["suma_pp"] = round(sum(mx.values()), 2)
    dif = out["home"]["suma_pp"] - out["away"]["suma_pp"]
    out["ventaja"] = None if abs(dif) < NEUTRO_PP else ("home" if dif > 0 else "away")
    out["ventaja_equipo"] = None if out["ventaja"] is None else p[out["ventaja"]]["nombre"]
    out["diferencia_pp"] = round(abs(dif), 2)
    return out


def mueve(a):
    """pp que moveria un partido de 50 % hacia el lado al que apunta el angulo, con el x de hoy y el efecto encogido de toda
    la muestra (tanda 4). Sin esa estimacion, el efecto fuera de muestra del minado."""
    m = a.get("medicion") or {}
    b = m.get("beta_encogido")
    if b is not None and a.get("x") is not None:
        xa = abs(a["x"])
        if m.get("x_tipico"):
            xa = min(xa, 2 * m["x_tipico"])      # sin extrapolar: tope de 2 veces el x tipico de los casos medidos
        return round(100 * (1 / (1 + math.exp(-b * xa)) - 0.5), 2)
    return encoger_crudo(m)


TAU_LOGIT = 0.0924      # dispersion real entre angulos (tanda 4, Bayes empirico)


def encoger_crudo(m):
    """sin estimacion de toda la muestra (cualitativos Q y angulos con pocos casos): el efecto fuera de muestra encogido con
    el mismo tau. Error estandar binomial de un partido de 50 %: 2/raiz(n) en logit. Con n 16, +18.6 pp queda en +0.6 pp."""
    e, n = m.get("efecto_pp"), m.get("n_activo_prueba")
    if e is None:
        return None
    if not n:
        return 0.0
    q = min(max(0.5 + e / 100.0, 0.01), 0.99)
    b, se2 = math.log(q / (1 - q)), 4.0 / n
    be = b * TAU_LOGIT ** 2 / (TAU_LOGIT ** 2 + se2)
    return round(100 * (1 / (1 + math.exp(-be)) - 0.5), 2)


def efecto(a):
    """efecto para el lado al que apunta el angulo (pp) y su signo de conteo: +1 a favor de ese lado, -1 en contra, 0 neutro."""
    e = mueve(a)
    if e is None:
        return None, 0
    if a.get("repite"):
        return e, 0                      # el mismo hecho ya cuenta con otro nombre
    if a.get("con_peso"):
        return e, 0                      # ya esta dentro de la probabilidad: contarlo otra vez seria doble
    return e, (0 if abs(e) < NEUTRO_PP else (1 if e > 0 else -1))


def _miles(n):
    return "{:,}".format(n) if isinstance(n, int) else str(n)


def favorece(a):
    e = mueve(a)
    if e is None:
        return None
    return a["equipo"] if e >= 0 else (a.get("otro") or "el rival")


def texto(a):
    """una linea: que angulo, a quien favorece hoy, cuanto moveria y con cuanta muestra se midio."""
    m = a.get("medicion")
    base = "%s %s%s" % (a["codigo"], a["nombre"], " [%s]" % a["detalle"] if a.get("detalle") else "")
    e = mueve(a)
    if not m or e is None:
        return base + ": sin medicion"
    n = m.get("n_activos_toda") or m.get("n_activo_prueba")
    if a.get("con_peso"):
        return "%s: favorece a %s; ya esta dentro de la probabilidad del modelo (%s partidos, z fuera de muestra %s)" % (
            base, favorece(a), _miles(n), m.get("z"))
    return "%s: favorece a %s, moveria %+.1f pp (%s partidos con el angulo; z fuera de muestra %s)" % (
        base, favorece(a), abs(e), _miles(n), m.get("z"))


def conteo(angs):
    """angulos que favorecen a cada lado segun lo medido (los neutros, |efecto| < 1 pp, no cuentan)."""
    c = {"home": 0, "away": 0}
    for a in angs:
        e, s = efecto(a)
        if s:
            c[a["lado"] if s > 0 else ("away" if a["lado"] == "home" else "home")] += 1
    return c


def resumen_json(a):
    m = a.get("medicion") or {}
    return {"codigo": a["codigo"], "nombre": a["nombre"], "lado": a["lado"], "equipo": a["equipo"], "x": a["x"], "con_peso": bool(a.get("con_peso")),
            "sujeto": a.get("sujeto"), "detalle": a.get("detalle"), "familia": FAMILIA.get(a["codigo"]), "repite": a.get("repite"),
            "efecto_pp": m.get("efecto_pp"), "mueve_pp": mueve(a), "favorece": favorece(a), "otro": a.get("otro"),
            "n_medido": m.get("n_activos_toda") or m.get("n_activo_prueba"), "z": m.get("z"), "veredicto": m.get("veredicto"),
            "tmle_pp": m.get("tmle_pp"), "tmle_ic95": m.get("tmle_ic95"), "texto": texto(a)}


def para_pick(angs, lado_pick):
    """(a_favor, en_contra, textos_si, textos_no) de los angulos respecto al lado del pick (home/away)."""
    fav = con = 0; si = []; no = []
    for a in angs:
        e, s = efecto(a)
        if s == 0:
            continue
        s = s if a["lado"] == lado_pick else -s
        if s > 0:
            fav += 1; si.append("angulo " + texto(a))
        else:
            con += 1; no.append("angulo " + texto(a))
    return fav, con, si, no



# ------------------------------------------------------------------ angulos de TOTALES (tandas 4 y 5): lo que moverian en goles,
# carreras o puntos. Efecto de toda la muestra contra el total esperado as-of (tasas de anotacion), con su IC 95 %.
NOMBRES_T = {"TH1": "segunda noche", "TH2": "juegos de los dos en 7 dias contra lo normal", "TH3": "prorroga en el anterior",
             "TH4": "castigos del partido anterior contra lo normal", "TH5": "altitud (Colorado, Utah)", "TH6": "gira del visitante 3+",
             "TH8": "descanso largo de los dos (3+ dias)", "TK1": "segunda noche", "TK2": "tercer juego en 4 noches",
             "TK3": "altitud (Denver, Utah)", "TK4": "prorroga en el anterior", "TK5": "descanso largo de los dos (3+ dias)",
             "TK6": "gira del visitante 3+", "TB1": "Coors Field", "TB2": "extra innings en el anterior",
             "TB3": "dias seguidos jugando contra lo normal", "TB4": "los dos vienen de dia libre", "TB5": "gira del visitante 6+",
             "TF1": "Champions entre semana", "TF2": "descanso corto, 3 dias o menos", "TF3": "regreso de fecha FIFA",
             "TF4": "altitud en Liga MX", "TF6": "pelea por no descender", "TF7": "derbi (misma ciudad)", "TN1": "partido en jueves",
             "TN2": "viene de semana libre", "TN3": "semana corta", "TN5": "partido divisional",
             "TS1": "tras paliza", "TS5": "los dos frios", "TS6": "los dos calientes", "TS7": "sequia de anotacion",
             # tandas 7 y 8 (10-oct-2026)
             "TL1": "conversion de tiros en sus juegos", "TL2": "triples en sus juegos contra su temporada",
             "TL3": "BABIP en sus juegos", "TL4": "goles por tiro a puerta en sus juegos", "TL5": "volumen de tiros en sus juegos",
             "TL6": "volumen de tiros a puerta en sus juegos", "TL7": "posesiones en sus juegos", "TR1": "ponches esperados del juego",
             "TR2": "relevo de los dos en 3 dias contra lo normal", "TR3": "tasa de triples de los dos", "TR4": "choque de ritmos contra lo normal"}
# Medidas de nivel: casi nunca valen 0 (los dos equipos siempre traen relevo encima), asi que su efecto se cuenta contra el juego tipico.
# Hasta el 30-dic-2026 se contaba desde 0 y todos los juegos de LMP salian con +1.2 a +2.0 carreras "del bullpen".
NIVEL_T, NIVEL_E = {"TR2", "TR4", "TH2", "TH4", "TB3"}, {"carga7", "pim", "dseg"}
_TOT = None


def catalogo_totales():
    global _TOT
    if _TOT is None:
        _TOT = {}
        for ruta, clave in (("2026-10-09_tanda4_resultados.json", "C_totales"), ("2026-10-09_tanda5_resultados.json", "totales"),
                            (os.path.basename(RUTA_HOCKEY_LIGAS), "totales"), ("2026-10-10_tanda7_resultados.json", "totales"),
                            ("2026-10-10_tanda8_resultados.json", "totales")):
            rr = os.path.join(CODIGO, "trabajo", "minar", ruta)
            if not os.path.exists(rr):
                continue
            with _io.open(rr, encoding="utf-8") as f:
                for r in json.load(f).get(clave) or []:
                    if r.get("base") != "total esperado" or r.get("efecto_toda_muestra") is None or r.get("descriptivo"):
                        continue
                    _TOT["%s|%s" % (r["liga"], r["codigo"])] = r
    return _TOT


def _grupo_total(liga):
    lg = (liga or "").lower()
    if lg in ("lmp", "npb"): return ["BEISBOL", "LMP+NPB"]
    if lg in _BEIS: return ["BEISBOL"]
    if lg in _FUT: return ["7 ligas", "FUTBOL"]
    if lg in _HOCKEY_NUEVAS: return [_HOCKEY_NUEVAS[lg]]
    return [{"nhl": "NHL", "nba": "NBA", "ncaamb": "NCAAMB", "nfl": "NFL", "ncaafb": "NCAAFB"}.get(lg, "?")]


def calcular_totales(p, todos=None):
    """angulos de totales activos: codigo, nombre, x, moveria (unidades del deporte), ic95, z, n, unidad."""
    liga = (p.get("liga") or "").lower()
    dep5 = _dep5(liga)
    fecha = _fecha(p)
    if not dep5 or not fecha or p.get("pretemporada"):
        return []
    T = _calendario(liga)
    eh, ea = _equipo(p, "home"), _equipo(p, "away")
    if eh not in T or ea not in T:
        return []
    Ph, Pa = _previos(T[eh], fecha) + _hoy_mismo_dia(p, T[eh], fecha, todos), _previos(T[ea], fecha) + _hoy_mismo_dia(p, T[ea], fecha, todos)
    if not Ph or not Pa:
        return []
    Lh = [g for g in Ph if g["gf"] is not None]; La = [g for g in Pa if g["gf"] is not None]
    if not Lh or not La:
        return []
    ph, pa = Lh[-1], La[-1]
    zh, za = _pendientes(p, eh, T, todos), _pendientes(p, ea, T, todos)
    Rh, Ra = Ph, Pa                                         # solo con marcador
    Ph, Pa = (sorted(L, key=lambda g: g["fecha"]) for L in (Ph + zh, Pa + za))
    rh, ra = (fecha - Ph[-1]["fecha"]).days, (fecha - Pa[-1]["fecha"]).days
    x = {}
    if liga == "nhl" or liga in _HOCKEY_NUEVAS:
        x["TH1"] = _ind(rh == 1) + _ind(ra == 1)
        x["TH2"] = _en_ventana(Ph, fecha, 7) + _en_ventana(Pa, fecha, 7) if rh <= 20 and ra <= 20 else None
        if ph.get("ot") is not None and pa.get("ot") is not None:
            x["TH3"] = _ind(ph["ot"]) + _ind(pa["ot"])
        if ph.get("pim") is not None and pa.get("pim") is not None:
            x["TH4"] = (ph["pim"] + pa["pim"]) / 10.0
        if liga == "nhl":
            x["TH5"] = 1 if (eh in ALT_NHL and ea not in ALT_NHL) else 0
        x["TH6"] = _ind(_visitas_seguidas(Pa, False) >= 3)
        x["TH8"] = _ind(rh >= 3 and ra >= 3)
    elif liga in ("nba", "ncaamb"):
        x["TK1"] = _ind(rh == 1) + _ind(ra == 1)
        x["TK2"] = _ind(_en_ventana(Ph, fecha, 3) >= 2) + _ind(_en_ventana(Pa, fecha, 3) >= 2)
        if liga == "nba":
            x["TK3"] = 1 if (eh in ALT_NBA and ea not in ALT_NBA) else 0
            if ph.get("ot") is not None and pa.get("ot") is not None:
                x["TK4"] = _ind(ph["ot"]) + _ind(pa["ot"])
        x["TK5"] = _ind(rh >= 3 and ra >= 3)
        x["TK6"] = _ind(_visitas_seguidas(Pa, False) >= 3)
    elif dep5 == "BEISBOL":
        if liga == "mlb":
            x["TB1"] = 1 if eh == "Colorado Rockies" else 0
        if ph.get("ip") is not None and pa.get("ip") is not None:
            x["TB2"] = _ind(ph["ip"] >= 9.95) + _ind(pa["ip"] >= 9.95)
        x["TB3"] = (min(_dias_seguidos(Ph, fecha), 20) + min(_dias_seguidos(Pa, fecha), 20)) / 10.0
        x["TB4"] = _ind(rh >= 2 and ra >= 2)
        x["TB5"] = _ind(_visitas_seguidas(Pa, False) >= 6)
    elif dep5 == "FUTBOL":
        ch = lambda P: any(str(g["gp"]).startswith("ch") and 0 < (fecha - g["fecha"]).days <= 4 for g in P[-3:])
        x["TF1"] = _ind(ch(Ph)) + _ind(ch(Pa))
        x["TF2"] = _ind(rh <= 3) + _ind(ra <= 3)
        dh, da = (fecha - ph["fecha"]).days, (fecha - pa["fecha"]).days
        x["TF3"] = _ind(12 <= dh <= 30 and 12 <= da <= 30 and _hubo_fifa(ph["fecha"], fecha) and _hubo_fifa(pa["fecha"], fecha))
        if liga == "ligamx":
            x["TF4"] = 1 if (eh in ALT_MX and ea not in ALT_MX) else 0
        if liga in DESCENSO:
            f17 = _descenso(T, eh, ea, fecha)
            if f17 is not None:
                x["TF6"] = _ind(f17 != 0)
        dz = _derbi(p, eh, ea)
        if dz is not None:
            x["TF7"] = _ind(dz)
    elif dep5 in ("NFL", "NCAAFB"):
        x["TN1"] = 1 if fecha.weekday() == 3 else 0
        x["TN2"] = _ind(13 <= rh <= 20) + _ind(13 <= ra <= 20)
        x["TN3"] = _ind(rh <= 5) + _ind(ra <= 5)
        if liga == "nfl":
            try:
                x["TN5"] = 1 if frozenset((_alias_nfl(eh), _alias_nfl(ea))) in _nfl_lineas()["div"] else 0
            except Exception:
                pass
    if rh > 60 or ra > 60:                                  # primer juego de la temporada: solo valen sede, derbi y division
        x = {c: v for c, v in x.items() if c in ("TH5", "TK3", "TB1", "TF4", "TF7", "TN1", "TN5")}
    h5, a5 = _estado5(Rh, fecha, dep5), _estado5(Ra, fecha, dep5)
    x["TS1"] = h5["paliza"] + a5["paliza"]
    x["TS5"] = _ind(h5["frio"] and a5["frio"]); x["TS6"] = _ind(h5["cal"] and a5["cal"])
    if h5["S7"] is not None and a5["S7"] is not None:
        x["TS7"] = _ind(h5["S7"]) + _ind(a5["S7"])
    # tandas 7 y 8 (10-oct-2026): suma de los dos equipos (TR4 = choque de ritmos, TR1 = ponches esperados)
    if dep5 in REND:
        rh7, ra7 = _rend(dep5, liga, Rh, fecha), _rend(dep5, liga, Ra, fecha)
        for c in ("TL1", "TL2", "TL3", "TL4", "TL5", "TL6", "TL7"):
            if c in rh7 and c in ra7:
                x[c] = round(rh7[c] + ra7[c], 5)
        if "_3r" in rh7 and "_3r" in ra7:
            x["TR3"] = round(rh7["_3r"] + ra7["_3r"] - 2 * rh7["_l3"], 5)
        if "_pos5" in rh7 and "_pos5" in ra7:
            x["TR4"] = round(abs(rh7["_pos5"] - ra7["_pos5"]) / rh7["_lp"], 5)
        if "_kb" in rh7 and "_kb" in ra7:
            lk = _tasa(liga, "k", fecha)
            if lk:
                x["TR1"] = round((rh7["_kb"] + ra7["_kp"]) / 2 + (ra7["_kb"] + rh7["_kp"]) / 2 - 2 * lk, 5)
        if liga in ("lmp", "npb"):
            bh, ba = _bullpen(liga, eh, fecha), _bullpen(liga, ea, fecha)
            if bh is not None and ba is not None:
                x["TR2"] = round(bh + ba, 3)
    if any(g.get("duda") for g in zh + za):
        x = {c: v for c, v in x.items() if c not in ("TH1", "TH2", "TH6", "TH8", "TK1", "TK2", "TK5", "TK6", "TB3", "TB4", "TB5", "TF2", "TF3", "TN2", "TN3")}
    if zh or za:
        x = {c: v for c, v in x.items() if c not in ("TH3", "TH4", "TK4", "TB2", "TS1", "TS5", "TS6", "TS7", "TR2")}
    if _neutral(p):
        x = {c: v for c, v in x.items() if c not in ("TH5", "TH6", "TK3", "TK6", "TB1", "TB5", "TF4")}
    cat = catalogo_totales()
    unidad = ("goles" if dep5 in HOCKEY5 else {"BEISBOL": "carreras", "FUTBOL": "goles"}.get(dep5, "puntos"))
    out = []
    for c, v in x.items():
        if v is None or (not v and c not in NIVEL_T):
            continue
        m = next((cat["%s|%s" % (g, c)] for g in _grupo_total(liga) if "%s|%s" % (g, c) in cat), None)
        if not m:
            continue
        xt = m.get("x_tipico") or 1.0
        por_u = m["efecto_toda_muestra"] / xt
        ic = m.get("ic95_toda_muestra")
        if abs(v) > 2 * xt:                      # sin extrapolar: tope de 2 veces el x tipico de los casos medidos
            v = math.copysign(2 * xt, v)
        x0, v = v, v - (xt if c in NIVEL_T else 0)
        if not v:
            continue
        icv = None if not ic else sorted([ic[0] / xt * v, ic[1] / xt * v])      # con x negativo los extremos se invierten
        out.append({"codigo": c, "nombre": NOMBRES_T.get(c, m.get("angulo") or c), "x": round(x0, 4), "unidad": unidad,
                    "moveria": round(por_u * v, 3), "ic95": None if not icv else [round(icv[0], 3), round(icv[1], 3)],
                    "z": m.get("z"), "n": m.get("n_activo_total"),
                    "texto": "%s %s: moveria %+.2f %s al total (IC %s; %s partidos con el angulo; z fuera de muestra %s)" % (
                        c, NOMBRES_T.get(c, c), por_u * v, unidad,
                        ("%+.2f a %+.2f" % (icv[0], icv[1])) if icv else "sin dato", m.get("n_activo_total"), m.get("z"))})
    return out


def totales_para_pick(angs_t, lado, umbral=None):
    """(a_favor, en_contra, textos_si, textos_no) de los angulos de totales respecto a over/under."""
    fav = con = 0; si = []; no = []
    for a in angs_t or []:
        u = umbral if umbral is not None else {"goles": 0.1, "carreras": 0.2, "puntos": 0.75}.get(a["unidad"], 0.1)
        if abs(a["moveria"]) < u:
            continue
        bueno = (a["moveria"] > 0) == (lado == "over")
        if bueno:
            fav += 1; si.append("angulo total " + a["texto"])
        else:
            con += 1; no.append("angulo total " + a["texto"])
    return fav, con, si, no


# ------------------------------------------------------------------ angulos POR EQUIPO (tanda 6): goles/carreras/puntos de cada quien
# ataque = la situacion del propio equipo; defensa = la situacion del rival (lo que recibe el que esta en la situacion).
# Efecto de toda la muestra (OLS contra la anotacion esperada as-of y el local), encogido con James-Stein por coeficiente
# (factor max(0, 1 - 1/t^2), t = efecto / EE): lo que no se distingue de 0 no mueve el marcador.
NOMBRES_E = {"b2b": "segunda noche", "carga7": "carga de 7 dias (juegos)", "c4en6": "cuarto juego en 6 noches",
             "c3en4": "tercer juego en 4 noches", "desc3": "descanso largo (3+ dias)", "dlibre": "viene de dia libre",
             "dseg": "dias seguidos jugando (/10)", "gira": "gira del visitante", "ot": "prorroga o extra innings en el anterior",
             "pim": "castigos del anterior (/10)", "perdio": "tras perder por mucho", "gano": "tras ganar por mucho",
             "frio": "frio (racha de derrotas)", "cal": "caliente (racha de victorias)", "seq": "sequia de anotacion",
             "alt": "visitante en altura", "corto": "descanso corto (3 dias o menos)", "champ": "Champions entre semana",
             "fifa": "regreso de fecha FIFA (12+ dias)", "corta": "semana corta (5 dias o menos)", "bye": "viene de semana libre",
             "jueves": "jueves por la noche", "vap": "abridor propio vapuleado en su salida anterior"}
_EQ = None


def catalogo_equipos():
    global _EQ
    if _EQ is None:
        _EQ = {}
        filas_eq = []
        for rr, clave in ((os.path.join(CODIGO, "trabajo", "minar", "2026-10-09_tanda6_resultados.json"), "resultados"),
                          (os.path.join(CODIGO, RUTA_HOCKEY_LIGAS), "equipos")):
            if os.path.exists(rr):
                with _io.open(rr, encoding="utf-8") as f:
                    filas_eq += json.load(f).get(clave) or []
        for r in filas_eq:
            ic = r.get("ic95_toda_muestra")
            if r.get("efecto_toda_muestra") is None or not ic:
                continue
            xt = r.get("x_tipico") or 1.0
            e = r["efecto_toda_muestra"] / xt; se = (ic[1] - ic[0]) / 3.92 / xt
            t = e / se if se > 0 else 0.0
            f_js = max(0.0, 1.0 - 1.0 / (t * t)) if t else 0.0
            _EQ[(r["liga"], r["codigo"], r["lectura"])] = dict(r, por_u=e, por_u_encogido=e * f_js, ee_u=se)
    return _EQ


def _situacion_equipo(dep, liga, P, fecha, local, rival, probable=None, pend=(), neutral=False):
    """mismas definiciones que utilidades/minar_angulos_tanda6.situacion, con el partido de hoy."""
    s = {}
    R = P                                                  # con marcador
    P = sorted(list(P) + list(pend), key=lambda g: g["fecha"])
    Pl = [g for g in P if g.get("gf") is not None]
    rest = (fecha - P[-1]["fecha"]).days if P else None
    e5 = _estado5(R, fecha, dep)
    if Pl:
        u = next((g for g in reversed(P) if g.get("gf") is not None), None)
        k = PARAM5[dep]
        if u is not None and (fecha - u["fecha"]).days <= k["gap"]:
            s["perdio"] = _ind(u["ga"] - u["gf"] >= k["m"]); s["gano"] = _ind(u["gf"] - u["ga"] >= k["m"])
        s["frio"] = _ind(e5["frio"]); s["cal"] = _ind(e5["cal"])
        if e5["S7"] is not None: s["seq"] = _ind(e5["S7"])
    win = lambda d: sum(1 for g in P if 0 < (fecha - g["fecha"]).days <= d)
    pv = Pl[-1] if Pl else None
    if dep in HOCKEY5:
        if rest is not None and rest <= 20:
            s["b2b"] = _ind(rest == 1); s["carga7"] = win(7); s["c4en6"] = _ind(win(5) >= 3); s["desc3"] = _ind(rest >= 3)
            if pv is not None and pv.get("ot") is not None: s["ot"] = _ind(pv["ot"])
            if pv is not None and pv.get("pim") is not None: s["pim"] = pv["pim"] / 10.0
        if not local:
            s["gira"] = _ind(_visitas_seguidas(P, False) >= 3)
            if dep == "NHL": s["alt"] = _ind(rival in ALT_NHL)
    elif dep in ("NBA", "NCAAMB"):
        if rest is not None and rest <= 30:
            s["b2b"] = _ind(rest == 1); s["c3en4"] = _ind(win(3) >= 2); s["desc3"] = _ind(rest >= 3)
            if dep == "NBA" and pv is not None and pv.get("ot") is not None: s["ot"] = _ind(pv["ot"])
        if not local:
            s["gira"] = _ind(_visitas_seguidas(P, False) >= 3)
            if dep == "NBA": s["alt"] = _ind(rival in ALT_NBA)
    elif dep == "BEISBOL":
        if rest is not None and rest <= 20:
            s["dlibre"] = _ind(rest >= 2); s["dseg"] = min(_dias_seguidos(P, fecha), 20) / 10.0
            if pv is not None and pv.get("ip") is not None: s["ot"] = _ind(pv["ip"] >= 9.95)
        if not local: s["gira"] = _ind(_visitas_seguidas(P, False) >= 6)
        if liga == "lmp":
            v = _vapuleado_lmp(probable, fecha)
            if v is not None: s["vap"] = v
    elif dep == "FUTBOL":
        if rest is not None and rest <= 30:
            s["corto"] = _ind(rest <= 3)
            s["champ"] = _ind(any(str(g["gp"]).startswith("ch") and 0 < (fecha - g["fecha"]).days <= 4 for g in P[-3:]))
        if pv is not None and (fecha - pv["fecha"]).days <= 30:
            s["fifa"] = _ind((fecha - pv["fecha"]).days >= 12 and _hubo_fifa(pv["fecha"], fecha))
        if not local and liga == "ligamx": s["alt"] = _ind(rival in ALT_MX)
    elif dep in ("NFL", "NCAAFB"):
        if rest is not None and rest <= 21:
            s["corta"] = _ind(rest <= 5); s["bye"] = _ind(13 <= rest <= 20)
        s["jueves"] = _ind(fecha.weekday() == 3)
    if any(g.get("duda") for g in pend):
        for c in ("b2b", "carga7", "c4en6", "c3en4", "desc3", "gira", "dlibre", "dseg", "corto", "corta", "bye", "fifa"): s.pop(c, None)
    if pend:
        for c in ("ot", "pim", "perdio", "gano", "frio", "cal", "seq"): s.pop(c, None)
    if neutral:
        for c in ("gira", "alt"): s.pop(c, None)
    if rest is not None and rest > 60:
        for c in ("gira", "desc3"): s.pop(c, None)
    return s



def calcular_equipos(p, todos=None):
    """marcador con angulos: por equipo, lo que mueve cada situacion (ataque propio y defensa del rival). None sin calendario."""
    liga = (p.get("liga") or "").lower()
    dep = _dep5(liga)
    fecha = _fecha(p)
    m = p.get("modelo") or {}
    if not dep or not fecha or p.get("pretemporada") or m.get("x_home") is None or m.get("x_away") is None:
        return None
    T = _calendario(liga)
    eh, ea = _equipo(p, "home"), _equipo(p, "away")
    if eh not in T or ea not in T:
        return None
    Sh = _situacion_equipo(dep, liga, _previos(T[eh], fecha) + _hoy_mismo_dia(p, T[eh], fecha, todos), fecha, True, ea, _abridor_confirmado(p, "home"), _pendientes(p, eh, T, todos), _neutral(p))
    Sa = _situacion_equipo(dep, liga, _previos(T[ea], fecha) + _hoy_mismo_dia(p, T[ea], fecha, todos), fecha, False, eh, _abridor_confirmado(p, "away"), _pendientes(p, ea, T, todos), _neutral(p))
    cat = catalogo_equipos()
    unidad = ("goles" if dep in HOCKEY5 else {"BEISBOL": "carreras", "FUTBOL": "goles"}.get(dep, "puntos"))
    out = {"unidad": unidad}
    for lado, S_prop, S_riv, nombre in (("home", Sh, Sa, p["home"]["nombre"]), ("away", Sa, Sh, p["away"]["nombre"])):
        lst = []; suma = 0.0
        for c, v in S_prop.items():
            r = cat.get((dep, c, "ataque"))
            if r and (v or c in NIVEL_E):
                mv = r["por_u_encogido"] * (v - ((r.get("x_tipico") or 0) if c in NIVEL_E else 0)); suma += mv
                lst.append({"codigo": c, "nombre": NOMBRES_E.get(c, c), "lectura": "ataque", "x": v, "moveria": round(mv, 3),
                            "sin_encoger": round(r["por_u"] * v, 3), "z": r.get("z"), "veredicto": r.get("veredicto")})
        for c, v in S_riv.items():
            r = cat.get((dep, c, "defensa"))
            if r and (v or c in NIVEL_E):
                mv = r["por_u_encogido"] * (v - ((r.get("x_tipico") or 0) if c in NIVEL_E else 0)); suma += mv
                lst.append({"codigo": c, "nombre": "rival: " + NOMBRES_E.get(c, c), "lectura": "defensa del rival", "x": v,
                            "moveria": round(mv, 3), "sin_encoger": round(r["por_u"] * v, 3), "z": r.get("z"), "veredicto": r.get("veredicto")})
        base = m["x_" + lado]
        out[lado] = {"equipo": nombre, "modelo": base, "angulos": lst, "suma": round(suma, 3), "con_angulos": round(max(base + suma, 0.0), 2)}
    out["total_modelo"] = round(m["x_home"] + m["x_away"], 2)
    out["total_con_angulos"] = round(out["home"]["con_angulos"] + out["away"]["con_angulos"], 2)
    return out

if __name__ == "__main__":
    if "--catalogo" in sys.argv:
        c = construir_catalogo()
        print("modelos/angulos_medidos.json: %d angulos medidos" % len(c["angulos"]))
