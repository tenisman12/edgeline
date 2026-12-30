# -*- coding: utf-8 -*-
"""
PLATAFORMA (borrador 1) - predice los partidos de los proximos dias, todos los deportes.

Flujo:
  1. recolectar_proximos  -> partidos por jugar + cuotas + contexto (ESPN)
  2. modelos/*            -> tus modelos SIN CAMBIOS: ganador, total, spread por partido
  3. nucleo/mercado       -> edge contra la cuota sin vig + Kelly fraccional
  4. salida               -> salida\\proximos.json + salida\\plataforma_draft.html

El contexto de ESPN (abridor, lesiones, H2H, ATS, ultimos 5, predictor) se MUESTRA junto al
pick; nunca entra al entrenamiento de los modelos.

Uso (en C:\\Edgeline):
    python plataforma.py                       (3 dias, todas las ligas)
    python plataforma.py --dias 5 --ligas mlb,nfl,premier
    python plataforma.py --sin-contexto        (mas rapido)
    python plataforma.py --entrada contexto\\proximos_espn.json   (sin volver a bajar de ESPN)
"""
import argparse, csv, io as _io, os, sys, json, datetime as dt

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "colectores"))
from nucleo import anclaje, io, mercado, calibrar, equipos, estado, forma, linea, jugadores, sharp
from modelos import beisbol, hockey, americano, nba, futbol
import recolectar_proximos as RP
import clima as CLIMA
import proximos_beisbol as PB
import proximos_hockey as PH
import pagina_plataforma as PAG

BASE = io.BASE
UMBRAL_EDGE = 0.03        # edge minimo para marcar VALOR
# Pretemporada: ESPN no la marca en NHL, se detecta por fecha de inicio de la temporada regular.
PRE_INICIO = {"nhl": "2026-09-29"}
# Mercados que NO superaron al baseline en walk-forward: se muestran TODOS los datos, pero no se marcan
# VALOR ni se registran como pick. (liga, tipo) con tipo = Ganador | Total | Spread.
_BEIS = ("mlb", "npb", "kbo", "lmp", "lvbp", "lidom", "abl")
NO_PUBLICABLE = set()
RECAL_ACTIVA = os.environ.get("EDGELINE_RECAL", "1") != "0"   # 11-dic-2026: recalibracion validada (nucleo/recalibrar.py)
for _l in ("ncaafb", "ncaamb"):          # universitario: con prediccion, pero sin validar hasta que lo confirme el walk-forward
    for _t in ("Ganador", "Total", "Spread"):
        NO_PUBLICABLE.add((_l, _t))
for _l in _BEIS:
    NO_PUBLICABLE.add((_l, "Total")); NO_PUBLICABLE.add((_l, "Spread"))
for _l in ("kbo", "lmp", "lvbp", "lidom", "abl"):      # ganador de beisbol: solo MLB y NPB superan al baseline
    NO_PUBLICABLE.add((_l, "Ganador"))
NO_PUBLICABLE.add(("nhl", "Total")); NO_PUBLICABLE.add(("nhl", "Spread"))
_HOCKEY_LIGAS = ("shl", "liiga", "ahl", "del")      # SHL, Liiga, AHL y DEL (10-oct-2026): mismo modelo que NHL, entrenado por liga
for _l in _HOCKEY_LIGAS:                            # hasta que validar_mercados.py certifique cada mercado en cada liga
    for _t in ("Ganador", "Total", "Spread"):
        NO_PUBLICABLE.add((_l, _t))
# Futbol: Over/Under 2.5 sin ventaja sobre el baseline en walk-forward (Liga MX -0.1, MLS +0.2, Serie A -0.1);
# tenis: games totales sin ventaja (sesgo de games por set).
for _l in ("ligamx", "mls", "seriea", "atp", "wta"):
    NO_PUBLICABLE.add((_l, "Total"))
for _l in ("atp", "wta"):                # handicap de games: hasta que validar_mercados.py lo certifique
    NO_PUBLICABLE.add((_l, "Spread"))
# Totales por equipo (10-oct-2026): "Carreras local/visita X.5" (beisbol, motor de carreras) y "Goles local/visita X.5"
# (hockey, modelo). Publicables solo donde validar_mercados.py los certifica ("Carreras local O/U", "Goles visita O/U"...).
for _l in _BEIS:
    NO_PUBLICABLE.add((_l, "Carreras local")); NO_PUBLICABLE.add((_l, "Carreras visita"))
for _l in ("nhl",) + _HOCKEY_LIGAS:
    NO_PUBLICABLE.add((_l, "Goles local")); NO_PUBLICABLE.add((_l, "Goles visita"))


AJUSTE_GAMES = {}  # (liga, best_of) -> sesgo de games a corregir (lo calcula validar_mercados.py)
AJUSTE_BREAKS = {} # (liga, best_of) -> sesgo de breaks a corregir (real - modelo, validar_mercados.py)
BREAKS_OK = {}     # (liga, best_of) -> los mercados de breaks (totales y over/under) superan la validacion estricta


def _aplicar_validacion():
    """Si existen salida/validacion_mercados.json y validacion_futbol.json (los escriben los validadores walk-forward),
    ellos deciden que mercados son publicables; lo escrito a mano arriba queda solo como respaldo."""
    def cargar(nombre):
        try:
            with open(io.ruta("salida", nombre), encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}
    def pub(d, k):
        # 11-dic-2026: tambien cuenta el mercado que pasa RECALIBRADO (uso "recalibrado"); _pred le aplica la recalibracion
        x = d.get(k) or {}
        if RECAL_ACTIVA and x.get("uso") == "recalibrado":
            return True
        return x.get("estado") == "publicable"
    def mayoria(d, claves):
        v = [pub(d, k) for k in claves]
        return bool(v) and sum(v) * 2 > len(v)
    def poner(liga, tipo, ok):
        (NO_PUBLICABLE.discard if ok else NO_PUBLICABLE.add)((liga, tipo))
    vm = cargar("validacion_mercados.json")
    for tour, d in (vm.get("ajustes_tenis") or {}).items():
        for bo, v in d.items():
            AJUSTE_GAMES[(tour.lower(), int(bo))] = float(v)
    for tour, d in (vm.get("ajustes_tenis_breaks") or {}).items():
        for bo, v in d.items():
            AJUSTE_BREAKS[(tour.lower(), int(bo))] = float(v)
    dep = vm.get("deportes", {})
    for liga, clave in (("nhl", "hockey"), ("shl", "hockey_shl"), ("liiga", "hockey_liiga"), ("ahl", "hockey_ahl"), ("del", "hockey_del"),
                        ("nfl", "nfl"), ("nba", "nba"), ("ncaafb", "ncaafb"), ("ncaamb", "ncaamb"),
                        ("mlb", "beisbol_mlb"), ("npb", "beisbol_npb"), ("kbo", "beisbol_kbo"), ("lmp", "beisbol_lmp"),
                        ("lvbp", "beisbol_lvbp"), ("lidom", "beisbol_lidom"), ("abl", "beisbol_abl")):
        d = dep.get(clave)
        if not d: continue
        poner(liga, "Ganador", pub(d, "Ganador"))
        # Total: el del modelo o el de la capa de totales (nucleo/capa_totales.py), el que pase la validacion
        poner(liga, "Total", pub(d, "Over/Under (lineas ~promedio)") or pub(d, "Over/Under (capa)"))
        poner(liga, "Spread", mayoria(d, [k for k in d if k.startswith(("Local cubre margen", "Puck line", "Run line"))]))
        for pref in ("Carreras", "Goles"):
            for lado_ in ("local", "visita"):
                if ("%s %s O/U" % (pref, lado_)) in d:
                    poner(liga, "%s %s" % (pref, lado_), pub(d, "%s %s O/U" % (pref, lado_)))
    for liga, clave in (("atp", "tenis_ATP"), ("wta", "tenis_WTA")):
        d = dep.get(clave)
        if not d: continue
        poner(liga, "Ganador", pub(d, "Ganador (modelo de handicap)") or pub(d, "Ganador"))
        ou = [k for k in d if k.startswith("Over/Under games")]
        poner(liga, "Total", bool(ou) and all(pub(d, k) for k in ou))
        hg = [k for k in d if k.startswith("Handicap games")]
        poner(liga, "Spread", bool(hg) and all(pub(d, k) for k in hg))
        for bo in (3, 5):
            ks = [k for k in d if k.startswith("Breaks") and "[%d sets]" % bo in k]
            if ks: BREAKS_OK[(liga, bo)] = all(pub(d, k) for k in ks)
    fut = cargar("validacion_futbol.json").get("ligas", {})
    for nombre, d in fut.items():
        liga = nombre.lower()
        poner(liga, "Ganador", pub(d, "1") and pub(d, "2"))
        poner(liga, "Total", pub(d, "over_2.5"))
    # Medidos contra la LINEA DE CIERRE (lo que se apuesta), no contra la tasa historica: estos mercados quedan sin_validar
    # aunque el validador los apruebe, porque contra la linea de la casa el modelo no elige mejor que una moneda.
    for liga_tipo in CONTRA_CIERRE_NO:
        NO_PUBLICABLE.add(liga_tipo)


# (liga, tipo) que no pasan contra la linea de cierre. Cada uno con su medicion en trabajo/minar/.
#   NFL Total (18-oct-2026, utilidades/medir_total_nfl_cierre.py, 2018-2026, n 2,281 con total_line de cierre):
#   elige el lado correcto 49.8 % (z -0.19); promete 58.9 % al lado elegido; log loss -29.6 milesimas contra p = 0.5
#   (z -5.91, las dos mitades negativas). En vivo: prometio 59.3 % y acerto 41.0 % en 39 (revision.py, z -2.32).
CONTRA_CIERRE_NO = {("nfl", "Total")}


# ---- capas de decision de pick (ver decidir_picks). Backtest: futbol 20,633 partidos con Pinnacle 2018-2026 y NFL 2,220.
EV_PICK, EV_FUERTE = 0.02, 0.04   # ventaja minima contra la MEJOR cuota: pick / fuerte
CUOTA_MAX = 99.0                  # sin tope (acuerdo 6-oct). El backtest viejo dio -4% a -9% de ROI arriba de 3.00: se mide en vivo por rango de cuota
PESO_SHARP = 0.85                 # mezcla: 85% probabilidad sharp (Pinnacle/consenso) + 15% modelo (mas peso al modelo = menos ROI)
EXTRA_SESGO = 0.02                # NFL/NCAAFB: local y over estan sobreapostados (-5% / -6%): piden 2 pts mas de EV
EDGE_REVISAR = 0.10               # edge del modelo arriba de esto = informacion que el modelo no ve: "revisar", no pick
CUOTA_MIN = 1.699          # cuota decimal minima para marcar VALOR/pick (1.70 = -143 americano)
STAKE_PLANO = 1.0      # unidades por pick (stake plano: el track record se mide a 1u por apuesta)
EDGE_SOSPECHOSO = 0.15    # arriba de esto se pide revisar (falta info: lesion, alineacion...)
_aplicar_validacion()
TZ = RP.TZ_MX

DEPORTE = {"mlb": "beisbol", "npb": "beisbol", "kbo": "beisbol", "lmp": "beisbol", "lvbp": "beisbol",
           "lidom": "beisbol", "abl": "beisbol", "nfl": "americano", "ncaafb": "americano", "nhl": "hockey", "nba": "nba", "ncaamb": "nba",
           "shl": "hockey", "liiga": "hockey", "ahl": "hockey", "del": "hockey",
           "premier": "futbol", "laliga": "futbol", "seriea": "futbol", "bundesliga": "futbol",
           "ligue1": "futbol", "ligamx": "futbol", "champions": "futbol", "mls": "futbol",
           "atp": "tenis", "wta": "tenis"}
NOMBRE = {"mlb": "MLB", "npb": "NPB", "kbo": "KBO", "lmp": "LMP", "lvbp": "LVBP", "lidom": "LIDOM", "abl": "ABL",
          "nfl": "NFL", "ncaafb": "NCAA Fútbol Americano", "nhl": "NHL", "nba": "NBA",
          "shl": "SHL", "liiga": "Liiga", "ahl": "AHL", "del": "DEL",
          "ncaamb": "NCAA Basketball", "premier": "Premier League", "laliga": "La Liga",
          "seriea": "Serie A", "bundesliga": "Bundesliga", "ligue1": "Ligue 1", "ligamx": "Liga MX",
          "champions": "Champions League", "mls": "MLS", "atp": "ATP", "wta": "WTA"}
MODS = {"hockey": hockey, "americano": americano, "nba": nba, "futbol": futbol}


# ================================================================== modelos (cache)
class Cache:
    def __init__(self):
        self.est, self.emp, self.avisos, self.ff = {}, {}, [], {}

    def obtener(self, dep, liga):
        k = (dep, "" if dep == "tenis" else liga)      # ATP y WTA comparten el mismo estado
        if k not in self.est:
            try:
                self.est[k] = self._construir(dep, liga)
            except Exception as ex:                     # un deporte roto no tumba a los demas
                self.avisos.append("%s/%s: no se pudo entrenar (%s)" % (dep, liga, str(ex)[:90]))
                self.est[k] = None
        return self.est[k]

    def _construir(self, dep, liga):
        if dep == "beisbol":
            st = estado.beisbol(liga)
            if not st:
                self.avisos.append("%s: datos insuficientes en datos\\beisbol.csv" % liga); return None
            return {"st": st, "emp": equipos.Emparejador(st["nombres"]), "nota": None}
        if dep == "tenis":
            st = estado.tenis()
            if not st:
                self.avisos.append("tenis: falta datos\\tenis.csv"); return None
            return {"st": st, "emp": equipos.EmparejadorJugadores(st["nombres"]), "nota": None}
        mod, nota = MODS[dep], None
        st = mod.entrenar(liga)
        if not st.get("eq"):
            if dep == "futbol" and liga == "champions":
                st = mod.entrenar(None)
                nota = "Modelo entrenado con las 5 ligas europeas (sin historial propio de Champions)."
            elif dep == "americano" and liga != "ncaafb":
                st = mod.entrenar(None)
            if not st.get("eq"):
                self.avisos.append("%s/%s: sin historial en datos\\%s.csv" % (dep, liga, dep)); return None
        return {"st": st, "emp": equipos.Emparejador(list(st["eq"])), "nota": nota}


def _variantes(e):
    v = [e.get("nombre"), e.get("corto"), e.get("loc")]
    if e.get("loc") and e.get("corto"):
        v.append("%s %s" % (e["loc"], e["corto"]))
    return [x for x in v if x]


def _norm_nombre(s):
    import unicodedata
    s = "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(ch)).lower()
    s = "".join(ch if ch.isalnum() or ch == " " else " " for ch in s)
    t = [x for x in s.split() if x not in ("jr", "sr", "ii", "iii", "iv")]
    return t


def _mismo_jugador(a, b):
    ta, tb = _norm_nombre(a), _norm_nombre(b)
    if not ta or not tb:
        return False
    return ta == tb or (ta[-1] == tb[-1] and ta[0][:1] == tb[0][:1])


QB_FUERA = ("out", "doubtful", "injured reserve", "suspension", "physically unable")


def _capa_qb(g, rp, predecir_motor):
    """Capa de contexto NFL: QB titular (segun el motor de puntos) en el reporte de lesiones de ESPN.
    Devuelve {'equipos': [...], 'texto': ...} o None si ningun QB titular aparece en el reporte."""
    les = (g.get("contexto") or {}).get("lesiones") or {}
    eq = []
    for lado in ("home", "away"):
        qb = rp.get("qb_" + lado)
        if not qb:
            continue
        for x in les.get(lado) or []:
            if (x.get("pos") or "").upper() != "QB" or not _mismo_jugador(x.get("jugador"), qb):
                continue
            est = (x.get("estado") or "").strip()
            fuera = any(k in est.lower() for k in QB_FUERA)
            e = {"lado": lado, "equipo": (g.get(lado) or {}).get("nombre"), "qb": qb, "estado": est, "fuera": fuera,
                 "valor_puntos": rp["qb_valor"][lado]}
            try:
                r2 = predecir_motor(**{"qb_" + lado: "__reemplazo__"})
            except Exception:
                r2 = None
            if r2:
                e["mueve_pp_local"] = round(100 * (r2["p_home"] - rp["p_home"]), 1)
                e["mueve_total"] = round(r2["total"] - rp["total"], 1)
            eq.append(e)
            break
    if not eq:
        return None
    partes = []
    for e in eq:
        mv = ""
        if e.get("mueve_pp_local") is not None:
            pp_equipo = e["mueve_pp_local"] if e["lado"] == "home" else -e["mueve_pp_local"]
            mv = "; sin el, el motor mueve %+.1f pp a %s y %+.1f puntos el total" % (pp_equipo, e["equipo"], e["mueve_total"])
        partes.append("QB titular de %s, %s, %s (vale %+.1f puntos en el motor)%s" % (
            e["equipo"], e["qb"], e["estado"], e["valor_puntos"], mv))
    return {"aplicado": False, "equipos": eq,
            "texto": "Capa QB (contexto, el modelo no ve al QB): " + ". ".join(partes) + "."}


def _casar(c, e):
    return c["emp"].buscar(_variantes(e), e.get("abrev"))


# ================================================================== prediccion por deporte
def _conf(p, tres=False):
    top = p
    if tres:
        return "alta" if top >= 0.55 else ("media" if top >= 0.45 else "baja")
    return "alta" if top >= 0.65 else ("media" if top >= 0.57 else "baja")


def _p_cubre(xh, xa, linea_home, pmf, kmax=20):
    """P(local cubre la linea): margen local + linea_home > 0, con marcadores independientes (pmf(k, mu)).
    linea_home = -1.5 -> local gana por 2+; +1.5 -> local pierde por 1 o gana. Sin push (lineas .5)."""
    if xh is None or xa is None or linea_home is None:
        return None
    ph = [pmf(k, xh) for k in range(kmax)]; pa = [pmf(k, xa) for k in range(kmax)]
    return sum(ph[i] * pa[j] for i in range(kmax) for j in range(kmax) if (i - j) + linea_home > 0)


# ------------------------------------------------------------------ porteros titulares (colectores/recolectar_porteros.py) y xG (recolectar_xg_nhl.py)
_PORTEROS_DIA = {}
_XG_NHL = None


_CAL = set()      # (liga, nombre de equipo, fecha CDMX) de TODOS los partidos de ayer en adelante (ESPN, cualquier estado)


def cargar_calendario(filas):
    _CAL.clear()
    for r in filas or []:
        for k in ("home", "away"):
            if r.get(k):
                _CAL.add((r.get("liga"), r[k], r.get("fecha")))


def _jugo_ayer(liga, nombre, fecha):
    """True si el equipo tiene partido el dia anterior en el calendario de ESPN (aunque no este en el historial)."""
    try:
        ayer = (dt.date.fromisoformat(fecha) - dt.timedelta(days=1)).isoformat()
    except Exception:
        return False
    return (liga, nombre, ayer) in _CAL


def _porteros_dia(fecha):
    """{nombre de equipo: {portero, estado}} del archivo trabajo/porteros_<fecha>.json; {} si no existe."""
    if fecha in _PORTEROS_DIA:
        return _PORTEROS_DIA[fecha]
    ruta = os.path.join(BASE, "trabajo", "porteros_%s.json" % fecha)
    out = {}
    try:
        with _io.open(ruta, encoding="utf-8") as f:
            out = (json.load(f) or {}).get("equipos") or {}
    except Exception:
        out = {}
    _PORTEROS_DIA[fecha] = out
    return out


# ------------------------------------------------------------------ capas medidas de NHL (utilidades/pesos_capas_v2.py)
_CAPAS_NHL = None
_PESOS_V2 = None


def _pesos_v2():
    """Coeficientes medidos (modelos/pesos_capas_v2.json). Si no existe, usa los de la medicion del 4-oct-2026."""
    global _PESOS_V2
    if _PESOS_V2 is None:
        _PESOS_V2 = {"tiros": 0.0328, "pdo": -0.0687}
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos", "pesos_capas_v2.json")
        try:
            with _io.open(ruta, encoding="utf-8") as f:
                fin = json.load(f)["hockey"]["ganador"]["final"]
            for v, b in zip(fin["vars"], fin["beta"][1:]):
                if v in ("tiros", "pdo"):
                    _PESOS_V2[v] = b
        except Exception:
            pass
    return _PESOS_V2


def _capas_nhl(team):
    """Ultimos 10 juegos del equipo en datos/equipos/nhl_equipos.csv: diferencial de tiros y PDO (sh% + sv% - 1).
    Son las dos capas que, medidas as-of sobre 2,839 juegos, mejoran la prediccion del ganador por encima de ELO +
    diferencial (tiros +5.0 y PDO +2.2 milesimas de log-loss); el PDO entra con signo negativo (la suerte regresa)."""
    global _CAPAS_NHL
    if _CAPAS_NHL is None:
        _CAPAS_NHL = {}
        ruta = os.path.join(BASE, "datos", "equipos", "nhl_equipos.csv")
        if os.path.exists(ruta):
            por = {}
            with _io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
                for r in csv.DictReader(f):
                    por.setdefault(r.get("team"), []).append(r)
            for t, rows in por.items():
                rows.sort(key=lambda r: (r.get("game_date") or "", r.get("game_id") or ""))
                u = rows[-10:]
                def fl(k):
                    out = []
                    for r in u:
                        try: out.append(float(r.get(k)))
                        except (TypeError, ValueError): pass
                    return out
                tf, ta, gf, ga = fl("tiros"), fl("tiros_opp"), fl("goles"), fl("goles_opp")
                if len(tf) >= 5 and sum(tf) and sum(ta):
                    _CAPAS_NHL[t] = {"n": len(tf), "tiros": round(sum(tf) / len(tf), 1), "tiros_opp": round(sum(ta) / len(ta), 1),
                                     "dif_tiros": round((sum(tf) - sum(ta)) / len(tf), 2),
                                     "sh_pct": round(sum(gf) / sum(tf), 4), "sv_pct": round(1 - sum(ga) / sum(ta), 4),
                                     "pdo": round(sum(gf) / sum(tf) + 1 - sum(ga) / sum(ta) - 1.0, 4), "ultimo": u[-1].get("game_date")}
    return _CAPAS_NHL.get(team)


def _ajuste_capas_nhl(p_home, h, a):
    """Corrige p_home con las capas medidas: logit += b_tiros*(dif_tiros_h - dif_tiros_a) + b_pdo*10*(pdo_h - pdo_a)."""
    ch, ca = _capas_nhl(h), _capas_nhl(a)
    if not ch or not ca:
        return p_home, {"aplicado": False, "motivo": "sin ultimos 10 juegos con tiros de ambos equipos", "home": ch, "away": ca}
    w = _pesos_v2()
    dt_ = ch["dif_tiros"] - ca["dif_tiros"]; dp = (ch["pdo"] - ca["pdo"]) * 10.0
    shift = w["tiros"] * dt_ + w["pdo"] * dp
    import math as _m
    p0 = min(max(p_home, 1e-4), 1 - 1e-4)
    p1 = 1.0 / (1.0 + _m.exp(-(_m.log(p0 / (1 - p0)) + shift)))
    return p1, {"aplicado": True, "home": ch, "away": ca, "dif_tiros": round(dt_, 2), "dif_pdo": round(dp / 10.0, 4),
                "ajuste_logit": round(shift, 4), "ajuste_pp": round(100 * (p1 - p0), 1), "p_sin_ajuste": round(p0, 4),
                "pesos": {"tiros": round(w["tiros"], 4), "pdo_x10": round(w["pdo"], 4)},
                "fuente": "pesos_capas_v2 (as-of, n=2839): tiros L10 +5.0 y PDO L10 +2.2 milesimas de log-loss; portero 10 juegos ~0"}


# ------------------------------------------------------------------ capas medidas de NFL (utilidades/pesos_capas_v2.py, ELO K=20 del modelo)
_CAPAS_NFL = None


def _capas_nfl(team):
    """NFL, as-of: % de victorias en los ultimos 5 juegos (cruza temporadas; datos/americano.csv) y EPA neto por jugada
    de la temporada (ofensiva propia menos la que permite la defensa; datos/equipos/nfl_equipos.csv, nflverse; solo con
    >= 4 juegos). Medido sobre 808 juegos por encima del ELO K=20 del modelo: L5 +7.5, EPA neto de temporada +4.3,
    juntos +9.8 milesimas de log-loss (mejor que L5 + diferencial de puntos, +8.8). Yardas por jugada, turnovers,
    CPOE, sacks y EPA de 10 juegos no agregan nada sobre esas dos."""
    global _CAPAS_NFL
    if _CAPAS_NFL is None:
        _CAPAS_NFL = {}
        por = {}
        ruta = os.path.join(BASE, "datos", "americano.csv")
        if os.path.exists(ruta):
            with _io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
                for r in csv.DictReader(f):
                    if (r.get("league") or "").upper() != "NFL":
                        continue
                    try:
                        pf, pa = float(r.get("points")), float(r.get("points_opp"))
                    except (TypeError, ValueError):
                        continue
                    if pf == pa:
                        continue
                    por.setdefault(r.get("team"), []).append((r.get("game_date") or "", str(r.get("season") or "")[:4], pf, pa))
        # EPA por juego (propio) por (game_id, team), para armar propio y permitido
        epa = {}
        ruta2 = os.path.join(BASE, "datos", "equipos", "nfl_equipos.csv")
        if os.path.exists(ruta2):
            with _io.open(ruta2, encoding="utf-8-sig", errors="replace", newline="") as f:
                for r in csv.DictReader(f):
                    def fl(k):
                        try: return float(r.get(k) or 0)
                        except ValueError: return 0.0
                    jug = fl("attempts") + fl("carries") + fl("sacks_suffered")
                    epa[(str(r.get("game_id")), r.get("team"))] = {"season": str(r.get("season") or "")[:4], "fecha": r.get("game_date") or "",
                                                                    "opp": r.get("opp"), "jug": jug, "epa": fl("passing_epa") + fl("rushing_epa")}
        for t, rows in por.items():
            rows.sort()
            u5 = rows[-5:]
            se = rows[-1][1]
            temp = [x for x in rows if x[1] == se]
            prop = [v for (gid, tm), v in epa.items() if tm == t and v["season"] == se]
            of = sum(v["epa"] for v in prop); jo = sum(v["jug"] for v in prop)
            perm = [epa.get((gid, v["opp"])) for (gid, tm), v in epa.items() if tm == t and v["season"] == se]
            perm = [x for x in perm if x]
            df = sum(v["epa"] for v in perm); jd = sum(v["jug"] for v in perm)
            epa_net = ((of / jo) - (df / jd)) if (len(prop) >= 4 and jo and jd) else None
            _CAPAS_NFL[t] = {"l5": round(sum(1.0 for x in u5 if x[2] > x[3]) / len(u5), 2) if u5 else None, "n_l5": len(u5),
                             "n_temp": len(temp), "dif_temp": round(sum(x[2] - x[3] for x in temp) / len(temp), 2) if len(temp) >= 5 else None,
                             "epa_of_jugada": round(of / jo, 4) if jo else None, "epa_permitido_jugada": round(df / jd, 4) if jd else None,
                             "epa_neto_jugada": None if epa_net is None else round(epa_net, 4), "n_epa": len(prop), "ultimo": rows[-1][0]}
    return _CAPAS_NFL.get(team)


# Capa L5 + EPA de NFL sobre la p calibrada (Platt) del modelo. Apagada el 18-oct-2026: walk-forward 2019-2026 (n 2,039,
# trabajo/minar/2026-10-18_capa_nfl_ganador.md) sin capa promete 64.3 % y acierta 63.6 % (z -0.66); con capa promete
# 70.6 % y acierta 64.8 % (z -6.00) y empeora el log loss 8.9 milesimas (z -1.59). Sus pesos se midieron sobre el ELO crudo,
# antes de Platt. En vivo: prometio 68.0 % y acerto 52.5 % en 40 (revision.py, z -2.09). True la vuelve a aplicar.
CAPA_NFL_ACTIVA = False


def _ajuste_capas_nfl(p_home, h, a):
    ch, ca = _capas_nfl(h), _capas_nfl(a)
    if not ch or not ca or ch["l5"] is None or ca["l5"] is None:
        return p_home, {"aplicado": False, "motivo": "sin ultimos 5 juegos de ambos equipos", "home": ch, "away": ca}
    B_L5, B_EPA, B_DIF = 0.93, 0.187, 0.043          # EPA: por 0.1 EPA/jugada de diferencia neta
    dl5 = ch["l5"] - ca["l5"]
    if ch.get("epa_neto_jugada") is not None and ca.get("epa_neto_jugada") is not None:
        ddif = (ch["epa_neto_jugada"] - ca["epa_neto_jugada"]) * 10.0; capa2 = "epa_neto"
        shift = B_L5 * dl5 + B_EPA * ddif
    else:                                              # sin EPA (archivo viejo): diferencial de puntos
        ddif = (ch["dif_temp"] - ca["dif_temp"]) if (ch["dif_temp"] is not None and ca["dif_temp"] is not None) else 0.0; capa2 = "dif_puntos"
        shift = 1.021 * dl5 + B_DIF * ddif
    import math as _m
    p0 = min(max(p_home, 1e-4), 1 - 1e-4)
    p1 = 1.0 / (1.0 + _m.exp(-(_m.log(p0 / (1 - p0)) + shift)))
    return p1, {"aplicado": True, "home": ch, "away": ca, "dif_l5": round(dl5, 2), "dif_diferencial": round(ddif, 2), "capa2": capa2,
                "ajuste_logit": round(shift, 4), "ajuste_pp": round(100 * (p1 - p0), 1), "p_sin_ajuste": round(p0, 4),
                "pesos": {"l5": B_L5, "epa_neto_x10": B_EPA, "dif_temp": B_DIF},
                "fuente": "pesos_capas_v2 (as-of, n=808, sobre ELO K=20): l5 +7.5, EPA neto temporada +4.3 (juntos +9.8); yardas/jugada, turnovers, CPOE, sacks, tecnicos y descanso ~0"}


# ------------------------------------------------------------------ capas medidas de NBA (utilidades/pesos_capas_v2.py)
_CAPAS_NBA = None


def _capas_nba(team, fecha):
    """datos/nba.csv (NBA): descanso (dias desde el ultimo juego, tope 3), back-to-back y net rating de los ultimos 10
    (puntos por 100 posesiones a favor menos en contra; posesiones = FGA + 0.44 FTA - ORB + TOV). Medido as-of sobre
    3,511 juegos por encima de ELO + diferencial: b2b +2.7, descanso +2.4, net rating L10 +1.4 milesimas de log-loss;
    cuatro factores por separado, L5, L10, racha y tecnicos ~0 (ya van dentro del net rating y del diferencial)."""
    global _CAPAS_NBA
    if _CAPAS_NBA is None:
        _CAPAS_NBA = {}
        ruta = os.path.join(BASE, "datos", "nba.csv")
        if os.path.exists(ruta):
            with _io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
                for r in csv.DictReader(f):
                    if (r.get("league") or "").upper() != "NBA":
                        continue
                    def fl(k):
                        try: return float(r.get(k))
                        except (TypeError, ValueError): return None
                    st = {k: fl("nba_" + k) for k in ("fga", "fta", "oreb", "dreb", "tov")}
                    sto = {k: fl("nba_" + k + "_opp") for k in ("fga", "fta", "oreb", "dreb", "tov")}
                    pf, pa = fl("points"), fl("points_opp")
                    _CAPAS_NBA.setdefault(r.get("team"), []).append(((r.get("game_date") or "")[:10], pf, pa, st, sto))
            for t in _CAPAS_NBA:
                _CAPAS_NBA[t].sort(key=lambda x: x[0])
    rows = _CAPAS_NBA.get(team)
    if not rows:
        return None
    prev = [x for x in rows if x[0] < (fecha or "9999")]
    if not prev:
        return None
    try:
        desc = (dt.date.fromisoformat(fecha) - dt.date.fromisoformat(prev[-1][0])).days
    except Exception:
        desc = 3
    u = [x for x in prev[-10:] if x[1] is not None and all(v is not None for v in x[3].values()) and all(v is not None for v in x[4].values())]
    net = None
    if len(u) >= 5:
        pos_p = sum(x[3]["fga"] + 0.44 * x[3]["fta"] - x[3]["oreb"] + x[3]["tov"] for x in u)
        pos_r = sum(x[4]["fga"] + 0.44 * x[4]["fta"] - x[4]["oreb"] + x[4]["tov"] for x in u)
        if pos_p > 0 and pos_r > 0:
            net = round(100.0 * sum(x[1] for x in u) / pos_p - 100.0 * sum(x[2] for x in u) / pos_r, 2)
    return {"ultimo": prev[-1][0], "descanso_dias": min(desc, 3), "b2b": desc == 1, "net_rating_L10": net, "n_L10": len(u)}


def _ajuste_capas_nba(p_home, h, a, fecha, nom_h=None, nom_a=None):
    ch, ca = _capas_nba(h, fecha), _capas_nba(a, fecha)
    # el juego de ayer puede no estar aun en datos/nba.csv: el calendario de ESPN lo detecta
    if ch and not ch["b2b"] and _jugo_ayer("nba", nom_h, fecha):
        ch = dict(ch, b2b=True, descanso_dias=1, b2b_fuente="calendario ESPN")
    if ca and not ca["b2b"] and _jugo_ayer("nba", nom_a, fecha):
        ca = dict(ca, b2b=True, descanso_dias=1, b2b_fuente="calendario ESPN")
    if not ch or not ca:
        return p_home, {"aplicado": False, "motivo": "sin historial de NBA de ambos equipos", "home": ch, "away": ca}
    B_DESC, B_B2B, B_NET = 0.0664, -0.2336, 0.1664            # pesos_capas_v2.json (ajuste conjunto ELO+dif+descanso+b2b+net10)
    ddesc = ch["descanso_dias"] - ca["descanso_dias"]
    db2b = (1.0 if ch["b2b"] else 0.0) - (1.0 if ca["b2b"] else 0.0)
    dnet = ((ch["net_rating_L10"] - ca["net_rating_L10"]) / 10.0) if (ch["net_rating_L10"] is not None and ca["net_rating_L10"] is not None) else 0.0
    shift = B_DESC * ddesc + B_B2B * db2b + B_NET * dnet
    import math as _m
    p0 = min(max(p_home, 1e-4), 1 - 1e-4)
    p1 = 1.0 / (1.0 + _m.exp(-(_m.log(p0 / (1 - p0)) + shift)))
    return p1, {"aplicado": True, "home": ch, "away": ca, "dif_descanso": ddesc, "dif_b2b": db2b, "dif_net10": round(dnet * 10.0, 2),
                "ajuste_logit": round(shift, 4), "ajuste_pp": round(100 * (p1 - p0), 1), "p_sin_ajuste": round(p0, 4),
                "pesos": {"descanso_dia": B_DESC, "b2b": B_B2B, "net10_x10": B_NET},
                "fuente": "pesos_capas_v2 (as-of, n=3511): b2b +2.7, descanso +2.4, net rating L10 +1.4 milesimas; cuatro factores, L5/L10, racha, tecnicos ~0"}


def _sv_portero(team, nombre_equipo, fecha, probable_espn=None):
    """save% en la ventana de 10 juegos del portero anunciado para ese equipo (de nhl_porteros.csv); None sin dato.
    Anuncio: Daily Faceoff; si no trae a ese equipo, el probable de ESPN."""
    anuncio = _porteros_dia(fecha).get(nombre_equipo)
    if (not anuncio or not anuncio.get("portero")) and probable_espn:
        anuncio = {"portero": probable_espn, "estado": "probable ESPN"}
    if not anuncio or not anuncio.get("portero"):
        return None, None
    apellido = anuncio["portero"].split()[-1].lower()
    info = {"portero": anuncio["portero"], "estado": anuncio.get("estado"), "sv_ventana": None, "apariciones": None}
    try:
        j = jugadores.hockey(team) or {}
        for q in ((j.get("porteros") or {}).get("jugadores") or []):
            if (q.get("jugador") or "").split()[-1].lower() == apellido:
                info["sv_ventana"] = q.get("sv_pct"); info["apariciones"] = q.get("apariciones"); info["gc_por_juego"] = q.get("gc_por_juego")
                if q.get("sv_pct") is not None and (q.get("apariciones") or 0) >= 3:
                    return float(q["sv_pct"]), info
                break
    except Exception:
        pass
    # el portero no aparece en la ventana de su equipo (cambio de equipo, p.ej. Bobrovsky a TOR): sus ultimas 10 aperturas
    # en cualquier equipo, de datos/jugadores_recientes/nhl_porteros.csv
    sv, n, gc = _sv_por_jugador(anuncio["portero"], fecha)
    if sv is not None:
        info.update({"sv_ventana": sv, "apariciones": n, "gc_por_juego": gc, "ventana": "por jugador (todas sus aperturas)"})
        if n >= 3:
            return sv, info
    return None, info


_NHL_PORT = None


def _sv_por_jugador(nombre, fecha, n=10):
    global _NHL_PORT
    if _NHL_PORT is None:
        _NHL_PORT = []
        ruta = os.path.join(BASE, "datos", "jugadores_recientes", "nhl_porteros.csv")
        try:
            with _io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
                for r in csv.DictReader(f):
                    if str(r.get("abridor")) in ("1", "1.0", "True"):
                        _NHL_PORT.append(r)
        except Exception:
            pass
    partes = (nombre or "").split()
    if not partes:
        return None, 0, None
    ape, ini = partes[-1].lower(), partes[0][:1].lower()
    filas = [r for r in _NHL_PORT if (r.get("game_date") or "") < (fecha or "9999")
             and (r.get("jugador") or "").split()[-1].lower() == ape and (r.get("jugador") or "")[:1].lower() == ini]
    filas.sort(key=lambda r: r.get("game_date") or "")
    filas = filas[-n:]
    tiros = paradas = gc = 0.0
    for r in filas:
        try:
            tiros += float(r.get("tiros_contra") or 0); paradas += float(r.get("paradas") or 0); gc += float(r.get("goles_contra") or 0)
        except ValueError:
            pass
    if not filas or tiros <= 0:
        return None, 0, None
    return round(paradas / tiros, 3), len(filas), round(gc / len(filas), 2)


def _xg_nhl(abrev):
    """filas de datos/equipos/nhl_xg.csv para el equipo (temporada actual y anterior, all y 5on5)."""
    global _XG_NHL
    if _XG_NHL is None:
        _XG_NHL = {}
        ruta = os.path.join(BASE, "datos", "equipos", "nhl_xg.csv")
        try:
            with _io.open(ruta, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    _XG_NHL.setdefault((r.get("team") or "").upper(), []).append(r)
        except Exception:
            pass
    rows = _XG_NHL.get((abrev or "").upper()) or []
    if not rows:
        return None
    out = {}
    for r in rows:
        k = "%s_%s" % (r.get("season"), r.get("situacion"))
        out[k] = {c: (float(r[c]) if r.get(c) not in (None, "") and c not in ("team", "team_mp", "nombre", "situacion", "bajado") else r.get(c))
                  for c in ("juegos", "xgf_60", "xga_60", "gf_60", "ga_60", "xg_pct", "corsi_pct", "hd_xgf_60", "hd_xga_60", "suerte_gf", "suerte_ga")}
    return out


def _spread_mercado(q, p_home, xh, xa, pmf):
    """Bloque 'spread' (run line / puck line) a la LINEA DEL MERCADO si existe; si no, -1.5 al favorito del modelo."""
    sp = q.get("spread_home")
    if sp is None:
        sp = -1.5 if p_home >= 0.5 else 1.5
    pc = _p_cubre(xh, xa, float(sp), pmf)
    if pc is None:
        return None
    return {"linea_home": float(sp), "p_home": round(pc, 4), "p_away": round(1 - pc, 4), "linea_es_mercado": q.get("spread_home") is not None}


CAPA_TOT = {"nhl": ("hockey", "NHL", "hockey"),
            "shl": ("hockey", "SHL", "hockey_shl"), "liiga": ("hockey", "LIIGA", "hockey_liiga"),
            "ahl": ("hockey", "AHL", "hockey_ahl"), "del": ("hockey", "DEL", "hockey_del"), "nba": ("nba", "NBA", "nba"), "ncaamb": ("nba", "NCAAMB", "ncaamb"),
            "nfl": ("americano", "NFL", "nfl"), "ncaafb": ("americano", "NCAAFB", "ncaafb"),
            "mlb": ("beisbol", "MLB", "beisbol_mlb"), "npb": ("beisbol", "NPB", "beisbol_npb"),
            "kbo": ("beisbol", "KBO", "beisbol_kbo"), "lmp": ("beisbol", "LMP", "beisbol_lmp"),
            "lvbp": ("beisbol", "LVBP", "beisbol_lvbp"), "lidom": ("beisbol", "LIDOM", "beisbol_lidom")}   # 27-nov-2026


def _pred_capas(g, c, fecha, eventos=None):
    """_pred_base + capa de totales (nucleo/capa_totales.py; minado 9-oct-2026, 2026-10-09_capa_totales.md): en las ligas
    donde 'Over/Under (capa)' quedo publicable en la validacion oficial, el total y el p_over salen de la capa
    (T* = a + b*T_modelo + c*media de liga + d*ritmo de los dos equipos + nivel reciente; over/under con los residuos del
    ultimo ano). El total del modelo queda en total_modelo y los marcadores se escalan para sumar el total de la capa."""
    m, motivo = _pred_base(g, c, fecha, eventos)
    if not m or g.get("liga") not in CAPA_TOT or m.get("total") is None:
        return m, motivo
    try:
        from nucleo import capa_totales as CT
        dep_f, liga_f, clave = CAPA_TOT[g["liga"]]
        h, _ = _casar(c, g["home"]); a, _ = _casar(c, g["away"])
        r = CT.aplicar(BASE, clave, dep_f, liga_f, h, a, fecha, m["total"], m.get("linea_total"))
        if r:
            m["capa_totales"] = r
            t0 = m["total"]
            m["total_modelo"] = t0
            m["total"] = r["total"]
            if r.get("p_over") is not None:
                m["p_over"] = r["p_over"]
            if t0 and m.get("x_home") is not None and m.get("x_away") is not None:
                f = r["total"] / t0
                m["x_home"], m["x_away"] = round(m["x_home"] * f, 2), round(m["x_away"] * f, 2)
    except Exception as e:
        m["capa_totales"] = {"aplicado": False, "motivo": "error: %s" % str(e)[:120]}
    if DEPORTE.get(g.get("liga")) == "beisbol":
        try:
            _motor_beisbol(g, c, fecha, m, eventos)
        except Exception as e:
            m["motor_carreras"] = {"aplicado": False, "motivo": "error: %s" % str(e)[:120]}
    if g.get("liga") == "lmp":
        try:
            _total_bayes_lmp(g, m)
        except Exception as e:
            m["total_bayes"] = {"aplicado": False, "motivo": "error: %s" % str(e)[:120]}
    return m, motivo


def _total_bayes_lmp(g, m):
    """Total de LMP = modelo bayesiano (salida/bayes_lmp.json, utilidades/bayes_lmp_sombra.py; 29-dic-2026, trabajo/minar/2026-12-29_totales_fuerza.md):
    2018-2026, n 3,030, error medio 3.374 contra 3.413 de la capa (z 2.92), y O/U en la linea z 3.24. Es el mismo que ya decide los picks de LMP.
    Trae abridor, parque, temperatura y dobles carteleras a 7 entradas. Sin foto de ese juego (o de mas de 36 h) queda lo de siempre.
    EDGELINE_TOTALES_FUERZA=0 lo apaga."""
    if os.environ.get("EDGELINE_TOTALES_FUERZA", "1") == "0":
        return
    with open(os.path.join(BASE, "salida", "bayes_lmp.json"), encoding="utf-8") as f:
        d = json.load(f)
    edad = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(d["generado"].replace("Z", "+00:00"))
    r = next((x for x in d.get("partidos") or [] if str(x.get("id")) == str(g.get("id")).split("-")[-1]), None)
    if not r or not r.get("total") or edad > dt.timedelta(hours=36):
        return
    m["total_bayes"] = {"aplicado": True, "total": r["total"], "total_antes": m.get("total"), "entradas": r.get("entradas"), "generado": d["generado"],
                        "p_over_por_linea": r.get("p_over_por_linea")}
    m["total"], m["x_home"], m["x_away"] = r["total"], r["carreras_local"], r["carreras_visita"]
    L, P = m.get("linea_total"), {float(k): v for k, v in (r.get("p_over_por_linea") or {}).items()}
    if L is not None:
        L = float(L)
        if L in P:
            po = P[L]
        elif L - .5 in P and L + .5 in P:             # linea entera: sin contar el empate
            po = P[L + .5] / max(1e-9, P[L + .5] + 1 - P[L - .5])
        else:
            po = None
        if po is not None:
            m["p_over"] = round(po, 4); m["total_bayes"]["p_over"] = m["p_over"]


# ================================================================== recalibracion (11-dic-2026)
CLAVE_VAL = {"nhl": "hockey", "shl": "hockey_shl", "liiga": "hockey_liiga", "ahl": "hockey_ahl", "del": "hockey_del",
             "nfl": "nfl", "nba": "nba", "ncaafb": "ncaafb", "ncaamb": "ncaamb", "mlb": "beisbol_mlb", "npb": "beisbol_npb",
             "kbo": "beisbol_kbo", "lmp": "beisbol_lmp", "lvbp": "beisbol_lvbp", "lidom": "beisbol_lidom", "abl": "beisbol_abl",
             "atp": "tenis_ATP", "wta": "tenis_WTA"}
FUT_VAL = {"premier": "Premier", "laliga": "LaLiga", "seriea": "SerieA", "bundesliga": "Bundesliga", "ligue1": "Ligue1",
           "ligamx": "LigaMX", "mls": "MLS"}


def _pred(g, c, fecha, eventos=None):
    """_pred_capas + recalibracion validada (nucleo/recalibrar.py; 11-dic-2026, Alejandro: "quiero que quede validado todo").
    Cada probabilidad sale del mercado de la validacion que la produjo: si paso con el modelo queda igual; si paso
    RECALIBRADA se le aplica su Platt as-of (modelo + tasa historica de la liga); si no paso de ninguna forma, p queda como
    lectura y la decision sale del mercado (NO_PUBLICABLE -> decidir_v2 w = 0). Se ve en modelo.recalibracion
    (p del modelo, p base, p usada, peso del modelo y z)."""
    m, motivo = _pred_capas(g, c, fecha, eventos)
    if m and RECAL_ACTIVA:
        try:
            _recalibrar(g, m)
        except Exception as e:
            m["recalibracion"] = {"error": str(e)[:120]}
    return m, motivo


def _recalibrar(g, m):
    from nucleo import recalibrar as RC
    liga = g.get("liga"); det = {}
    if liga in FUT_VAL:
        cl = "futbol:" + FUT_VAL[liga]
        def bf(k):
            r = RC.info(BASE, cl, k); return (r or {}).get("base_final")
        L = m.get("linea_total")
        k = "over_%s" % L if L in (1.5, 2.5, 3.5) else None
        if k and m.get("p_over") is not None and bf(k) is not None:
            q, d = RC.recalibrar_p(BASE, cl, k, m["p_over"], bf(k))
            if d: m["p_over"] = round(q, 4); det["Total"] = d
        # 1X2: solo lo que pasa recalibrado; se renormaliza a 1
        if m.get("p_draw") is not None:
            ps = {"1": m["p_home"], "X": m["p_draw"], "2": m["p_away"]}; cambio = False
            for k in ps:
                if bf(k) is None:
                    continue
                q, d = RC.recalibrar_p(BASE, cl, k, ps[k], bf(k))
                if d and d["uso"] == "recalibrado":
                    ps[k] = q; det["1X2 " + k] = d; cambio = True
            if cambio:
                t = sum(ps.values())
                m["p_home"], m["p_draw"], m["p_away"] = (round(ps[k] / t, 4) for k in ("1", "X", "2"))
        der = m.get("derivados") or {}
        for k in list(der):
            if k.startswith("_") or not isinstance(der[k], (int, float)) or bf(k) is None:
                continue
            q, d = RC.recalibrar_p(BASE, cl, k, der[k], bf(k))
            if d: der[k] = round(q, 4); det[k] = d
        if det: m["recalibracion"] = det
        return
    cl = CLAVE_VAL.get(liga)
    if not cl or g.get("tipo") == "tenis":
        return
    # total del partido: el mercado de la validacion que produjo p_over
    L = m.get("linea_total")
    if m.get("p_over") is not None and L is not None:
        mc = m.get("motor_carreras") or {}
        if mc.get("p_over") is not None:
            # O/U del motor de carreras (LMP y demas): su propia validacion, "Over/Under (motor)"; queda en motor_carreras
            q, d = RC.recalibrar_p(BASE, cl, "Over/Under (motor)", mc["p_over"], RC.tasa(BASE, cl, "total", float(L)))
            if d:
                det["Over/Under (motor)"] = d
                if d["uso"] == "recalibrado":
                    mc["p_over_recal"] = round(q, 4)
        if (m.get("total_bayes") or {}).get("p_over") is not None:
            mv = None                                      # LMP bayesiano: ya calibrado (minar_bayes_lmp)
        elif mc.get("p_over_capa") is not None:
            mv = None                                      # MLB apilado capa + motor: validado en modelos/motor_carreras.json
        elif (m.get("capa_totales") or {}).get("p_over") is not None:
            mv = "Over/Under (capa)"
        else:
            mv = "Over/Under (lineas ~promedio)"
        if mv:
            q, d = RC.recalibrar_p(BASE, cl, mv, m["p_over"], RC.tasa(BASE, cl, "total", float(L)))
            if d: m["p_over"] = round(q, 4); det["Total"] = d
    # totales por equipo
    te = m.get("totales_equipo") or {}
    pref = te.get("prefijo")
    for lado, nom, serie in (("home", "local", "local"), ("away", "visita", "visita")):
        if pref and te.get("p_over_" + lado) is not None and te.get("linea_" + lado) is not None:
            mv = "%s %s O/U" % (pref, nom)
            q, d = RC.recalibrar_p(BASE, cl, mv, te["p_over_" + lado], RC.tasa(BASE, cl, serie, float(te["linea_" + lado])))
            if d: te["p_over_" + lado] = round(q, 4); det[mv] = d
    # spread / run line / puck line del local
    sp = m.get("spread") or {}
    if sp.get("p_home") is not None and sp.get("linea_home") is not None:
        lh = float(sp["linea_home"])
        if DEPORTE.get(liga) in ("beisbol", "hockey"):
            mv = ("Run line local -1.5" if DEPORTE.get(liga) == "beisbol" else "Puck line local -1.5") if abs(lh + 1.5) < 1e-9 else None
        else:
            mv = "Local cubre margen > %+g" % -lh
        if mv:
            q, d = RC.recalibrar_p(BASE, cl, mv, sp["p_home"], RC.tasa(BASE, cl, "margen", -lh, ">"))
            if d:
                sp["p_home"] = round(q, 4); sp["p_away"] = round(1 - q, 4); det["Spread"] = d
    # ganador (ligas sin empate)
    if m.get("p_home") is not None and m.get("p_draw") is None:
        b = (((RC._cargar(BASE)["vm"].get("bases") or {}).get(cl) or {}).get("local_gana"))
        if b:
            q, d = RC.recalibrar_p(BASE, cl, "Ganador", m["p_home"], b)
            if d and d["uso"] == "mercado": det["Ganador"] = d
            if d and d["uso"] == "recalibrado":       # ganador sin recalibracion que pase: sale del mercado (decidir_v2.MERCADO_BASE)
                m["p_home"] = round(q, 4); m["p_away"] = round(1 - q, 4); det["Ganador"] = d
    if det:
        m["recalibracion"] = det


def _motor_respaldo(g, c, fecha, eventos=None):
    """motor de carreras como contexto cuando el modelo de produccion aun no tiene muestra (inicio de temporada)."""
    dpq = 0.0
    try:
        from nucleo import parques as PQ
        if PQ.aplica(g["liga"]):
            h, _ = _casar(c, g["home"])
            cl = g.get("clima") or {}
            fac, tmp, vto = PQ.actual(BASE, g["liga"], h, fecha, temp=cl.get("temp_f") or cl.get("temperatura"),
                                      viento=cl.get("viento_mph") or cl.get("viento"))
            dpq = PQ.delta(g["liga"], fac, tmp, vto)
    except Exception:
        dpq = 0.0
    m = {"delta_parque": dpq, "linea_total": (g.get("cuotas") or {}).get("total"), "extra": []}
    _motor_beisbol(g, c, fecha, m, eventos)
    r = m.get("motor_carreras")
    if r:
        r["respaldo"] = True
        r["nota"] = ("Inicio de temporada: el modelo de produccion espera 5 juegos por equipo. Motor de carreras con la "
                     "temporada pasada encogida: solo contexto, sin picks.")
    return r


def _motor_beisbol(g, c, fecha, m, eventos=None):
    """MOTOR DE CARRERAS (nucleo/motor_carreras.py; aprobado 10-oct-2026, trabajo/minar/2026-10-10_motor_carreras.md).
    Ataque y defensa por equipo con Kalman + abridor + parque. Se aplica solo lo que paso contra produccion
    (modelos/motor_carreras.json -> aplicar):
      total_motor   (LMP)  total esperado y carreras por equipo del motor; el over/under sigue con la capa de totales.
      ou_apilado    (MLB)  p_over = logistica sobre [logit capa, logit motor].
      equipo_local / equipo_visita (LMP local, MLB los dos, NPB local): mercado 'Carreras local/visita X.5'.
    En las demas ligas el motor se muestra como dato (contexto). El ganador no cambia."""
    from nucleo import motor_carreras as MC
    if not MC.cfg_liga(g["liga"]):
        return
    h, _ = _casar(c, g["home"]); a, _ = _casar(c, g["away"])
    vh = va = None
    if g["liga"] in ("lmp", "npb"):
        from nucleo import abridores as AB
        try:
            vh = AB.actual(BASE, g["home"].get("probable"), fecha, g["liga"], g["home"].get("nombre"))
            va = AB.actual(BASE, g["away"].get("probable"), fecha, g["liga"], g["away"].get("nombre"))
        except Exception:
            vh = va = None
    te = {}
    if eventos:
        try:
            ev = sharp._ev_de_partido(eventos, g["liga"], g.get("fecha_utc") or g.get("fecha"), g["home"]["nombre"], g["away"]["nombre"])
            te = MC.cuotas_equipo(ev, g["home"]["nombre"])
        except Exception:
            te = {}
    leq = None
    if te:
        st = MC.estado(g["liga"])
        leq = ((te.get("home") or {}).get("linea") or st["linea_eq"][0], (te.get("away") or {}).get("linea") or st["linea_eq"][1])
    r = MC.predecir(g["liga"], h, a, fecha, abridor_home=vh, abridor_away=va, dpq=m.get("delta_parque") or 0.0,
                    linea_total=m.get("linea_total"), lineas_equipo=leq)
    if not r:
        return
    ap = r["aplicar"]
    r["cuotas_equipo"] = te
    r["aplicado"] = {k: bool(v) for k, v in ap.items()}
    if ap.get("total_motor"):
        m["total_capa"] = m.get("total")
        m["total"] = r["total"]
        m["x_home"], m["x_away"] = r["x_home"], r["x_away"]
    lt = m.get("linea_total")
    if ap.get("ou_apilado") and m.get("p_over") is not None and r.get("p_over") is not None and lt is not None \
            and abs(float(lt) - round(float(lt))) > 1e-9:        # el apilado se midio en lineas .5
        pa = MC.apilar_over(g["liga"], m["p_over"], r["p_over"])
        if pa is not None:
            r["p_over_capa"] = m["p_over"]
            m["p_over"] = round(pa, 4)
    m["motor_carreras"] = r
    m["totales_equipo"] = {"prefijo": "Carreras", "fuente": "motor de carreras", "x_home": r["x_home"], "x_away": r["x_away"],
                           "linea_home": r["linea_home"], "linea_away": r["linea_away"], "p_over_home": r["p_over_home"],
                           "p_over_away": r["p_over_away"], "cuotas": te}
    m.setdefault("extra", [])
    m["extra"] += [("Motor: carreras local / visita", "%.2f / %.2f" % (r["x_home"], r["x_away"])),
                   ("Motor: total esperado", r["total"]),
                   ("Carreras local over %.1f" % r["linea_home"], r["p_over_home"]),
                   ("Carreras visita over %.1f" % r["linea_away"], r["p_over_away"])]


def _pred_base(g, c, fecha, eventos=None):
    """-> (modelo|None, motivo_si_none). Salida comun a todos los deportes. eventos = cuotas de todas las casas
    (se usa en tenis para tomar la linea de games del mercado)."""
    dep, liga, q = DEPORTE.get(g["liga"]), g["liga"], g.get("cuotas") or {}
    if g["tipo"] != "tenis" and liga not in _HOCKEY_LIGAS and any("/" in (g[l]["nombre"] or "") for l in ("home", "away")):
        return None, "rival por definir (TBD)"            # ganador de una serie aun sin resolver, p. ej. "Phillies/Braves"
    if g["tipo"] == "tenis":
        if "TBD" in ((g["home"]["nombre"] or "").upper(), (g["away"]["nombre"] or "").upper()):
            return None, "rival por definir (TBD)"
        j1, s1 = c["emp"].buscar(g["home"]["nombre"]); j2, s2 = c["emp"].buscar(g["away"]["nombre"])
        if not j1 or not j2:
            return None, "jugador sin historial en tus datos: %s" % (g["home"]["nombre"] if not j1 else g["away"]["nombre"])
        bo = g.get("best_of", 3)
        # linea de games: la del mercado si alguna casa la publica (varia por partido: 18.5, 20.5, 22.5...); si no,
        # la de referencia por formato. Antes siempre era 22.5, que no es linea de mercado y hacia que la prediccion
        # de total no se pudiera comparar con el cierre (quedaba "no comparable" en totales_vs_linea.py).
        linea_mkt = linea_hd = None
        if eventos:
            try:
                _ev = sharp._ev_de_partido(eventos, g["liga"], g.get("fecha_utc") or g.get("fecha"), g["home"]["nombre"], g["away"]["nombre"])
                if _ev:
                    linea_mkt = sharp.linea_comun(_ev, "totals")
                    linea_hd = sharp.linea_comun(_ev, "spreads")
            except Exception:
                linea_mkt = None
        linea = float(linea_mkt) if linea_mkt not in (None, "no") else (22.5 if bo == 3 else 38.5)
        r = estado.tenis_predecir(c["st"], j1, j2, g.get("superficie", "Hard"), bo, linea, tour=g["liga"],
                                  ajuste_games=AJUSTE_GAMES.get((g["liga"], bo), 0.0))
        if not r:
            return None, "muestra insuficiente de saque/resto"
        # velocidad del torneo y saque por superficie (nucleo/velocidad_tenis.py): medido, O/U de breaks z 5-7
        from nucleo import velocidad_tenis as VT
        try:
            _S = VT.produccion(BASE)
            _tor = VT.torneo_tml(_S, g.get("torneo") or "", g["liga"], j1, j2)
            aj_v, v1_, v2_ = VT.ajuste(_S, g["liga"], bo, _tor, j1, j2, g.get("superficie", "Hard"))
        except Exception:
            aj_v, v1_, v2_, _tor = 0.0, 0.0, 0.0, ""
        aj_b = AJUSTE_BREAKS.get((g["liga"], bo), 0.0)
        # breaks: distribucion por numero de sets (nucleo/breaks_tenis.py, medida el 24-dic-2026); si a un jugador le falta
        # historia queda la formula anterior con su ajuste de sesgo y de torneo
        br = None
        try:
            from nucleo import breaks_tenis as BT
            br = BT.predecir(BT.produccion(BASE), g["liga"], bo, g.get("superficie", "Hard"), _tor or g.get("torneo") or "", j1, j2, fecha)
        except Exception as _e:
            print("  breaks_tenis: %s vs %s con la formula anterior (%s)" % (j1, j2, _e))
        if br:
            ex_breaks = [("Breaks esperados", round(br["media"], 1)),
                         ("Ajuste breaks", round(br["media"] - r["breaks_esperados"], 2)),
                         ("Breaks: linea justa", br["linea_justa"]),
                         ("Breaks: Over " + " / ".join(br["over"]), " / ".join("%.0f%%" % (100 * v) for v in br["over"].values()))]
            p_un_break = round(1 - br["dist"][0], 3)
        else:
            ex_breaks = [("Breaks esperados", round(max(0.1, r["breaks_esperados"] + aj_b + aj_v), 1)),
                         ("Ajuste breaks", round(aj_b + aj_v, 2))]
            p_un_break = r["p_al_menos_un_break"]
        # handicap de games y de sets (nucleo/handicap_tenis.py, medido el 27-dic-2026); sin historia suficiente queda sin bloque
        hd = None
        try:
            from nucleo import handicap_tenis as HT
            hd = HT.predecir(HT.produccion(BASE), g["liga"], bo, g.get("superficie", "Hard"), j1, j2, fecha, linea_hd)
        except Exception as _e:
            print("  handicap_tenis: %s vs %s sin handicap (%s)" % (j1, j2, _e))
        ex_hd = [] if not hd else [
            ("Diferencia de games esperada (local)", hd["margen"]), ("Handicap de games: linea justa (local)", hd["linea_justa"]),
            ("Handicap de sets", " | ".join("%s %.0f%%" % (k, 100 * v) for k, v in hd["sets"].items()))]
        p1_, capa_min = r["p1"], None
        if hd:
            # ganador (27-dic-2026): el modelo del handicap le gana al de modelos/tenis.py (24 meses: ATP 66.2 contra 63.7 %, WTA
            # 66.6 contra 64.0 %). Ya trae carga y descanso: encima de el T1 no suma (z 1.01) y queda solo con el modelo anterior.
            p1_ = hd["p_gana_home"]
        elif g["liga"] == "atp":
            # T1 minutos del partido anterior en el torneo (tanda 3, z 3.87; aprobada 9-oct-2026). WTA no paso.
            try:
                from nucleo import angulos as _ANG
                p1_, capa_min = _ANG.aplicar_capa(r["p1"], "atp", "T1", _ANG.x_minutos_atp(j1, j2, g.get("torneo"), fecha))
            except Exception as _e:
                capa_min = {"aplicado": False, "motivo": "error: %s" % _e}
        nota_t = "Superficie estimada: %s. Best of %d." % (g.get("superficie"), bo)
        if capa_min and capa_min.get("aplicado") and capa_min.get("ajuste_pp"):
            nota_t += " Minutos del partido anterior (T1): %+.1f pp al local." % capa_min["ajuste_pp"]
        return {"p_home": round(p1_, 4), "p_away": round(1 - p1_, 4), "unidad": "games", "capa_minutos": capa_min,
                "total": r["games_esperados"], "linea_total": linea, "linea_es_mercado": linea_mkt not in (None, "no"),
                "p_over": r["p_over_games"], "confianza": _conf(max(p1_, 1 - p1_)),
                "breaks": br, "handicap": hd,
                "spread": {k: hd[k] for k in ("linea_home", "p_home", "p_away", "linea_es_mercado")} if hd else None,
                "extra": ex_breaks + ex_hd + [
                          ("Velocidad del torneo (breaks)", round(aj_v, 2)),
                          ("Torneo (historial)", _tor),
                          ("Prob. de al menos un break", p_un_break),
                          ("Hold saque local / visita", "%s / %s" % (r["hold_j1"], r["hold_j2"]))],
                "nota": nota_t}, None

    h, sh = _casar(c, g["home"]); a, sa = _casar(c, g["away"])
    if not h or not a:
        return None, "equipo sin empate en tus datos: %s" % (g["home"]["nombre"] if not h else g["away"]["nombre"])
    tot_m = q.get("total")

    if dep == "beisbol":
        fila = estado.fila_proximo(c["st"], h, a, fecha)
        if not fila:
            return None, "muestra insuficiente esta temporada"
        # Capa de parque y clima para el TOTAL (nucleo/parques.py, medida en utilidades/capas_totales_beisbol.py):
        # baja el MAE del total 26.9 milesimas de carrera en MLB, 28.0 en NPB, 8.3 en KBO y 95.6 en LMP, y sube el
        # over/under de MLB de -0.67% de skill a +0.04% (deja de ser peor que la base). No toca el ganador.
        dpq = 0.0
        try:
            from nucleo import parques as PQ
            if PQ.aplica(g["liga"]):
                cl = g.get("clima") or {}
                fac, tmp, vto = PQ.actual(BASE, g["liga"], h, fecha,
                                          temp=cl.get("temp_f") or cl.get("temperatura"),
                                          viento=cl.get("viento_mph") or cl.get("viento"))
                dpq = PQ.delta(g["liga"], fac, tmp, vto)
        except Exception:
            dpq = 0.0
        r = beisbol.predecir(c["st"]["modelo"], fila, tot_m, delta_total=dpq)
        pa_, pb_ = calibrar.cargar("beisbol", c["st"]["liga"])
        p = calibrar.aplicar(r["p_home"], pa_, pb_)
        capa_ab = None
        from nucleo import abridores as AB
        if g["liga"] in AB.RUTAS and AB.aplica(g["liga"]):
            # capa de abridores (nucleo/abridores.py): KBO medida (ganador z 3.57, total MAE z 5.4); LMP solo si su medicion paso
            K_AB, ESC_AB = AB.coeficientes(g["liga"])
            vh = AB.actual(BASE, g["home"].get("probable"), fecha, g["liga"], g["home"].get("nombre"))
            va = AB.actual(BASE, g["away"].get("probable"), fecha, g["liga"], g["away"].get("nombre"))
            if vh and va:
                sh, sa = AB.carreras_salvadas(fila.get("df_home"), vh), AB.carreras_salvadas(fila.get("df_away"), va)
                import math as _m
                p0 = min(max(p, 1e-4), 1 - 1e-4)
                p = 1 / (1 + _m.exp(-(_m.log(p0 / (1 - p0)) + K_AB * (sh - sa))))
                r["esperado_home"] = round(max(r["esperado_home"] - ESC_AB * sa, 0.5), 2)
                r["esperado_away"] = round(max(r["esperado_away"] - ESC_AB * sh, 0.5), 2)
                r["total"] = round(r["esperado_home"] + r["esperado_away"], 2)
                capa_ab = {"aplicado": True, "local": {"abridor": g["home"].get("probable"), "fip": round(vh[0], 2), "ip": round(vh[1], 1),
                                                         "aperturas": vh[2], "carreras_salvadas": round(sh, 2)},
                           "visita": {"abridor": g["away"].get("probable"), "fip": round(va[0], 2), "ip": round(va[1], 1),
                                      "aperturas": va[2], "carreras_salvadas": round(sa, 2)},
                           "ajuste_pp": round(100 * (p - p0), 1)}
            else:
                capa_ab = {"aplicado": False, "motivo": "abridor anunciado sin aperturas en %s" % os.path.basename(AB._ruta(BASE, g["liga"]))}
        # S4 frio contra caliente (tanda 5, z 2.02; aprobado 9-oct-2026 "se aplica todo a beisbol"): +1 local con 3 derrotas
        # seguidas contra visita con 3 victorias seguidas, -1 al reves. nucleo/angulos.py + modelos/capas_ausencias_minutos.json
        capa_fc = None
        try:
            from nucleo import angulos as _ANG
            p, capa_fc = _ANG.aplicar_capa(p, g["liga"], "S4", _ANG.x_frio_caliente(g, fecha))
        except Exception as _e:
            capa_fc = {"aplicado": False, "motivo": "error: %s" % _e}
        m = {"p_home": p, "p_away": 1 - p, "unidad": "carreras", "capa_abridores": capa_ab, "capa_frio_caliente": capa_fc,
             "delta_parque": round(dpq, 3),
             "x_home": r["esperado_home"], "x_away": r["esperado_away"], "total": r["total"],
             "linea_total": tot_m, "linea_es_mercado": tot_m is not None, "p_over": r.get("p_over"),
             "confianza": _conf(max(p, 1 - p)), "extra": []}
        if r.get("p_rl_home") is not None:
            m["extra"] += [("Run line local -1.5", r["p_rl_home"]), ("Run line visita +1.5", r["p_rl_away"])]
        cm = (g.get("clima") or {}).get("mlb") or {}
        if cm.get("ajuste_total_carreras") is not None:
            # clima medido (utilidades/medir_clima_mlb.py: MSE z 3.5). El total del modelo queda igual; se muestra al lado.
            m["extra"] += [("Ajuste clima (carreras)", cm["ajuste_total_carreras"]),
                           ("Total con clima", round((r["total"] or 0) + cm["ajuste_total_carreras"], 2))]
        m["spread"] = _spread_mercado(q, p, r["esperado_home"], r["esperado_away"], beisbol._nb_pmf)
        return m, None

    if dep == "hockey":
        sv_h, por_h = _sv_portero(h, g["home"]["nombre"], fecha, g["home"].get("probable"))
        sv_a, por_a = _sv_portero(a, g["away"]["nombre"], fecha, g["away"].get("probable"))
        ja = (_jugo_ayer(g["liga"], g["home"]["nombre"], fecha), _jugo_ayer(g["liga"], g["away"]["nombre"], fecha))
        # calidad del titular: GSAx as-of (medido); el ajuste viejo por save% de ventana (sin medir) queda solo como dato
        gx_h, n_h = hockey.rating_portero(por_h["portero"], fecha) if por_h else (None, 0)
        gx_a, n_a = hockey.rating_portero(por_a["portero"], fecha) if por_a else (None, 0)
        for p_, gx, nn in ((por_h, gx_h, n_h), (por_a, gx_a, n_a)):
            if p_ is not None:
                p_["gsax_por_juego"] = None if gx is None else round(gx, 3); p_["aperturas_gsax"] = nn
        r = hockey.predecir(c["st"], h, a, linea_total=tot_m or 6.5, fecha=fecha, jugo_ayer=ja, gsax_home=gx_h, gsax_away=gx_a)
        if not r:
            return None, "equipo sin historial"
        d = r.get("descanso") or {}
        # NHL: ganador con los jugadores de esa noche (nucleo/nhl_jugadores.py, 30-dic-2026). El total no cambia. Sin datos frescos queda el de siempre.
        jug = None
        if g["liga"] == "nhl":
            try:
                from nucleo import nhl_jugadores as _NJ
                les = (g.get("contexto") or {}).get("lesiones") or {}
                jug = _NJ.predecir(h, a, fecha, por_h and por_h["portero"], por_a and por_a["portero"], les.get("home"), les.get("away"),
                                   (d.get("home_b2b"), d.get("away_b2b")), [getattr(c["st"]["eq"].get(x), "fecha_ult", None) for x in (h, a)])
                if jug and jug.get("aplicado"):
                    pc = mercado.prob_justa_2(q["ml_home"], q["ml_away"]) if q.get("ml_home") and q.get("ml_away") else None
                    jug.update({"p_home_anterior": r["p_home"], "p_casa": round(pc, 4) if pc else None, "p_con_casa": _NJ.con_casa(jug["p_home"], pc)})
                    r = _NJ.mover_goles(r, jug["p_home"])
            except Exception as _e:
                jug = {"aplicado": False, "motivo": "error: %s" % str(_e)[:120]}
        if sv_h is not None or sv_a is not None:
            nota = "Portero titular (Daily Faceoff / ESPN): %s." % "; ".join(
                "%s %s (%s, sv %.3f en 10 juegos%s)" % (n, p["portero"], p.get("estado"), p["sv_ventana"],
                    (", GSAx %+.2f por juego en %d aperturas" % (p["gsax_por_juego"], p["aperturas_gsax"])) if p.get("gsax_por_juego") is not None else "")
                for n, p, sv in ((g["home"]["nombre"], por_h, sv_h), (g["away"]["nombre"], por_a, sv_a)) if sv is not None and p)
        elif por_h or por_a:
            nota = "Porteros anunciados sin ventana suficiente para ajustar: %s." % "; ".join(
                "%s %s (%s)" % (n, p["portero"], p.get("estado")) for n, p in ((g["home"]["nombre"], por_h), (g["away"]["nombre"], por_a)) if p)
        else:
            nota = "Sin ajuste por portero titular (sin trabajo/porteros_<fecha>.json; corre colectores/recolectar_porteros.py)."
        if d.get("home_b2b") or d.get("away_b2b"):
            nota += " Back-to-back: %s (ofensiva x%.2f, defensa x%.2f, estimado de los datos)." % (
                " y ".join(n for n, k in ((g["home"]["nombre"], "home_b2b"), (g["away"]["nombre"], "away_b2b")) if d.get(k)),
                d.get("factor_of", 1.0), d.get("factor_df", 1.0))
        if getattr(hockey, "XG_W", 0) > 0:      # el modelo ya usa xG: la capa de tiros/PDO (medida sobre goles reales) contaria doble
            p_h, capas = r["p_home"], {"aplicado": False, "motivo": "el modelo ya usa xG por partido (MoneyPuck); la capa de tiros/PDO se midio sobre goles reales"}
        else:
            p_h, capas = _ajuste_capas_nhl(r["p_home"], h, a)
        if capas.get("aplicado"):
            nota += " Capas medidas (tiros L10 %+.1f, PDO %+.3f): %+.1f pp al local." % (capas["dif_tiros"], capas["dif_pdo"], capas["ajuste_pp"])
        # 1X2 a 60 minutos: el empate sale de la TASA de la liga (juegos que van a prorroga/shootout en los ultimos 1,500).
        # El Poisson del modelo lo subestima (~16 % contra ~22 % real) y ni el modelo ni el motor de goles le ganan a la tasa
        # (trabajo/minar/2026-10-10_motor_goles.md). Local y visita conservan la proporcion del modelo.
        p60 = dict(r["p_60"]); nota60 = None
        try:
            from nucleo import motor_goles as _MG
            e60, n60 = _MG.tasa_empate60(g["liga"])
            if e60 is not None and (p60["home"] + p60["away"]) > 0:
                s_ = p60["home"] + p60["away"]
                p60 = {"home": round(p60["home"] * (1 - e60) / s_, 4), "empate": round(e60, 4), "away": round(p60["away"] * (1 - e60) / s_, 4)}
                nota60 = "empate a 60 min = tasa de la liga (%.1f %%, %d juegos); modelo %.1f %%" % (100 * e60, n60, 100 * r["p_60"]["empate"])
        except Exception:
            pass
        r["p_60"] = p60
        if nota60:
            nota += " 1X2 60 min: %s." % nota60
        # totales por equipo (10-oct-2026): goles de cada equipo con los esperados del modelo (Poisson + prorroga);
        # linea del mercado si hay cuota de team_totals, si no la ~promedio de la liga. Publicable solo si la validacion lo dice.
        te_h = None
        try:
            from nucleo import motor_goles as _MG
            ev_ = sharp._ev_de_partido(eventos, g["liga"], g.get("fecha_utc") or g.get("fecha"), g["home"]["nombre"], g["away"]["nombre"]) if eventos else None
            cq = _MG.cuotas_equipo(ev_, g["home"]["nombre"]) if ev_ else {}
            lq = _MG.lineas_equipo(g["liga"])
            if lq:
                lq = ((cq.get("home") or {}).get("linea") or lq[0], (cq.get("away") or {}).get("linea") or lq[1])
                mq = _MG.mercados(max(r["xg_home"], 0.2), max(r["xg_away"], 0.2), 1000, hockey.OT_LOCAL, [], lq)
                te_h = {"prefijo": "Goles", "fuente": "modelo", "x_home": r["xg_home"], "x_away": r["xg_away"],
                        "linea_home": lq[0], "linea_away": lq[1], "p_over_home": round(mq["eq_h"], 4),
                        "p_over_away": round(mq["eq_a"], 4), "cuotas": cq}
        except Exception:
            te_h = None
        return {"p_home": round(p_h, 4), "p_away": round(1 - p_h, 4), "unidad": "goles", "capas_medidas": capas, "totales_equipo": te_h,
                "x_home": r["xg_home"], "x_away": r["xg_away"], "total": r["total"],
                "linea_total": r["linea_total"], "linea_es_mercado": tot_m is not None, "p_over": r["p_over"],
                "confianza": _conf(max(p_h, 1 - p_h)),
                "extra": [("Puck line local -1.5", r["p_pl_home"]), ("Puck line visita +1.5", r["p_pl_away"]),
                          ("1X2 60 min: local", r["p_60"]["home"]), ("1X2 60 min: empate", r["p_60"]["empate"]),
                          ("1X2 60 min: visita", r["p_60"]["away"])],
                "spread": _spread_mercado(q, r["p_home"], r["xg_home"], r["xg_away"], lambda k, mu: hockey._pois(mu, k)),
                "descanso": d, "jugadores_nhl": jug, "porteros": {"home": por_h, "away": por_a, "sv_home": sv_h, "sv_away": sv_a}, "nota": nota}, None

    if dep in ("americano", "nba"):
        sp = q.get("spread_home")
        r = MODS[dep].predecir(c["st"], h, a, linea_total=tot_m, linea_spread=(-sp if sp is not None else None))
        if not r:
            return None, "equipo sin historial"
        fuerza = None
        if g.get("liga") == "nfl" and os.environ.get("EDGELINE_FUERZA_NFL", "1") != "0":
            # fuerza por equipo CON quarterback (nucleo/fuerza_nfl.py, 27-dic-2026): ganador, margen y spread. El total no cambia.
            # Si falta historia o el archivo de lineas esta atrasado, queda el ELO de siempre.
            try:
                from nucleo import fuerza_nfl as _FN
                fuerza = _FN.predecir(h, a, fecha, spread=(-sp if sp is not None else None))
            except Exception as _e:
                fuerza = {"aplicado": False, "motivo": "error: %s" % str(_e)[:120]}
            if fuerza and fuerza.get("p_home") is not None:
                fuerza.update({"aplicado": True, "p_home_elo": r["p_home"], "margen_elo": r["margen_esperado"]})
                T_, M_ = r["total_esperado"], fuerza["margen"]
                r = dict(r, p_home=fuerza["p_home"], p_away=round(1 - fuerza["p_home"], 4), margen_esperado=M_,
                         pts_home=round((T_ + M_) / 2, 1), pts_away=round((T_ - M_) / 2, 1),
                         confianza="alta" if abs(fuerza["p_home"] - .5) > .15 else "media" if abs(fuerza["p_home"] - .5) > .07 else "baja")
                if fuerza.get("p_cubre_home") is not None:
                    r["p_cubre_home"] = fuerza["p_cubre_home"]
        p_h = r["p_home"]; capas = None
        if g.get("liga") == "nfl":
            p_cap, capas = _ajuste_capas_nfl(r["p_home"], h, a)
            if CAPA_NFL_ACTIVA or not capas.get("aplicado"):
                p_h = p_cap
            else:   # contexto: se calcula y se muestra lo que moveria, la p queda la del modelo validado
                capas.update({"aplicado": False, "contexto": True, "p_con_capa": round(p_cap, 4),
                              "motivo": "contexto sin peso (18-oct-2026): sobre el modelo calibrado infla la p "
                                        "(trabajo/minar/2026-10-18_capa_nfl_ganador.md)"})
        elif g.get("liga") == "nba":
            p_h, capas = _ajuste_capas_nba(r["p_home"], h, a, fecha, g["home"]["nombre"], g["away"]["nombre"])
        capa_aus = None
        if g.get("liga") == "nba":
            # K14 ausencias (tanda 3, z 3.89 sobre la base de produccion; aprobada 9-oct-2026): jugadores 'Out' en el reporte
            # de ESPN con 20+ min de promedio en 3 o mas de los ultimos 5 juegos. nucleo/angulos.py + modelos/capas_ausencias_minutos.json
            try:
                from nucleo import angulos as _ANG
                p_h, capa_aus = _ANG.aplicar_capa(p_h, "nba", "K14", _ANG.x_ausencias_nba(g, fecha))
            except Exception as _e:
                capa_aus = {"aplicado": False, "motivo": "error: %s" % _e}
        capa_espn = None
        if g.get("liga") in ("nba", "ncaamb", "ncaafb"):
            # predictor de ESPN (BPI/FPI) sobre el modelo (tanda 9, aprobada 10-oct-2026): nucleo/capa_espn.py + modelos/capa_espn.json
            try:
                from nucleo import capa_espn as _CE
                p_h, capa_espn = _CE.aplicar(p_h, g["liga"], g.get("id"))
            except Exception as _e:
                capa_espn = {"aplicado": False, "motivo": "error: %s" % str(_e)[:120]}
        pts_h, pts_a, marg = r["pts_home"], r["pts_away"], r["margen_esperado"]
        capa_pts = None
        if g.get("liga") == "nba":
            # ausencias en los puntos de cada equipo (tanda 9, aprobada 10-oct-2026): propios -1.21 y del rival +1.76 puntos por
            # 48 min de ausentes; el total no cambia (en el total no paso). modelos/capas_ausencias_minutos.json
            try:
                from nucleo import angulos as _ANG
                cpa = (_ANG.capas_aprobadas() or {}).get("nba_puntos_ausencias") or {}
                mm = _ANG.minutos_ausencias_nba(g, fecha)
                if mm and cpa.get("propia") is not None:
                    mh_, ma_ = mm
                    dh = cpa["propia"] * mh_ / 48.0 + cpa["rival"] * ma_ / 48.0
                    da = cpa["propia"] * ma_ / 48.0 + cpa["rival"] * mh_ / 48.0
                    s_ = (dh + da) / 2.0
                    pts_h, pts_a = round(pts_h + dh - s_, 1), round(pts_a + da - s_, 1)
                    marg = round(marg + dh - da, 1)
                    capa_pts = {"aplicado": True, "min_ausentes_local": round(mh_, 1), "min_ausentes_visita": round(ma_, 1),
                                "ajuste_local": round(dh - s_, 2), "ajuste_visita": round(da - s_, 2)}
            except Exception as _e:
                capa_pts = {"aplicado": False, "motivo": "error: %s" % str(_e)[:120]}
        m = {"p_home": round(p_h, 4), "p_away": round(1 - p_h, 4), "unidad": "puntos",
             "x_home": pts_h, "x_away": pts_a, "total": r["total_esperado"],
             "linea_total": tot_m, "linea_es_mercado": tot_m is not None, "p_over": r.get("p_over"),
             "confianza": _conf(max(p_h, 1 - p_h)) if (capas and capas.get("aplicado")) or (capa_espn and capa_espn.get("aplicado")) else r["confianza"],
             "margen": marg, "extra": []}
        if capa_espn is not None:
            m["capa_espn"] = capa_espn
            if capa_espn.get("aplicado"):
                m["nota"] = (m.get("nota") or "") + (" " if m.get("nota") else "") + "ESPN %.0f%% al local: %+.1f pp." % (
                    100 * capa_espn["p_espn"], capa_espn["ajuste_pp"])
        if capa_pts is not None:
            m["capa_ausencias_puntos"] = capa_pts
        if capas:
            m["capas_medidas"] = capas
            if capas.get("aplicado") and g.get("liga") == "nfl":
                m["nota"] = "Capas medidas (L5 %+.2f, %s %+.2f): %+.1f pp al local." % (capas["dif_l5"], "EPA neto x10" if capas.get("capa2") == "epa_neto" else "dif. puntos", capas["dif_diferencial"], capas["ajuste_pp"])
            elif capas.get("aplicado") and g.get("liga") == "nba":
                m["nota"] = "Capas medidas (descanso %+d dias, b2b %+d, net rating L10 %+.1f): %+.1f pp al local." % (capas["dif_descanso"], int(capas["dif_b2b"]), capas["dif_net10"], capas["ajuste_pp"])
                m["descanso"] = {"home_b2b": capas["home"]["b2b"], "away_b2b": capas["away"]["b2b"]}
        if capa_aus is not None:
            m["capa_ausencias"] = capa_aus
            if capa_aus.get("aplicado") and capa_aus.get("ajuste_pp"):
                m["nota"] = (m.get("nota") or "") + (" " if m.get("nota") else "") + "Ausencias (K14): %+.1f pp al local." % capa_aus["ajuste_pp"]
                m["confianza"] = _conf(max(p_h, 1 - p_h))
        if r.get("p_cubre_home") is not None:
            m["spread"] = {"linea_home": sp, "p_home": r["p_cubre_home"], "p_away": 1 - r["p_cubre_home"]}
        if fuerza is not None:
            m["fuerza_nfl"] = fuerza
            if fuerza.get("aplicado"):
                m["extra"] += [("Fuerza con QB: margen local", "%+.1f (ELO sin QB %+.1f)" % (fuerza["margen"], fuerza["margen_elo"])),
                               ("QB que abre", "%s / %s" % (fuerza.get("qb_home") or "sin dato", fuerza.get("qb_away") or "sin dato"))]
        if g.get("liga") == "nfl":
            # motor de puntos (nucleo/motor_puntos.py, 10-oct-2026): ataque, defensa y QB titular con Kalman. Solo CONTEXTO:
            # le gana a este modelo sin llegar a z 2 (ganador z 1.65, total 1.41) y no le gana al cierre del mercado.
            try:
                from nucleo import motor_puntos as _MP
                fz = fuerza if fuerza and fuerza.get("aplicado") else {}
                rp = _MP.predecir(h, a, fecha, spread=(-sp if sp is not None else None), total=tot_m,
                                  qb_home=fz.get("qb_home"), qb_away=fz.get("qb_away"))
                if rp:
                    m["motor_puntos"] = rp
                    m["extra"] += [("Motor: puntos local / visita", "%.1f / %.1f" % (rp["pts_home"], rp["pts_away"])),
                                   ("Motor: margen / total", "%+.1f / %.1f" % (rp["margen"], rp["total"])),
                                   ("Motor: QB titular (valor en puntos)", "%s %+.1f / %s %+.1f" % (
                                       rp.get("qb_home") or "sin dato", rp["qb_valor"]["home"], rp.get("qb_away") or "sin dato", rp["qb_valor"]["away"]))]
                    # capa QB (11-oct-2026, Alejandro: "que lo ponga como capa extra de considerar si esta el quarterback o
                    # no"): el modelo no ve al QB. Si el reporte de lesiones de ESPN trae al QB titular (el del motor) como
                    # Out/Doubtful/IR, el motor se recalcula con un QB de reemplazo (valor previo) y se muestra cuanto movería
                    # la probabilidad y el total. CONTEXTO: no cambia p del modelo; decidir_v2 lo usa en la confianza.
                    cq = _capa_qb(g, rp, lambda **kw: _MP.predecir(h, a, fecha, spread=(-sp if sp is not None else None), total=tot_m, **kw))
                    if cq:
                        m["capa_qb"] = cq
                        m["nota"] = (m.get("nota") or "") + (" " if m.get("nota") else "") + cq["texto"]
            except Exception as _e:
                m["motor_puntos"] = {"aplicado": False, "motivo": "error: %s" % str(_e)[:120]}
        return m, None

    if dep == "futbol":
        hd = q.get("spread_home")
        r = futbol.predecir(c["st"], h, a, linea_total=tot_m or 2.5, handicap=(hd if hd is not None else 0.0))
        if not r:
            return None, "equipo sin historial"
        top = max(r["p_home"], r["p_draw"], r["p_away"])
        der = r.get("derivados")
        if der:
            vf = _val_futbol().get(liga, {})
            der["_validacion"] = {k: vf[k]["estado"] for k in der if k in vf}
        spf = None
        if hd is not None and r.get("p_handicap_home") is not None:
            spf = {"linea_home": float(hd), "p_home": r["p_handicap_home"], "p_away": round(1 - r["p_handicap_home"], 4), "linea_es_mercado": True}
        return {"derivados": der, "p_home": r["p_home"], "p_draw": r["p_draw"], "p_away": r["p_away"], "unidad": "goles",
                "x_home": r["xg_home"], "x_away": r["xg_away"], "total": r["total_esperado"],
                "linea_total": r["linea_total"], "linea_es_mercado": tot_m is not None, "p_over": r["p_over"],
                "spread": spf, "confianza": _conf(top, tres=True), "extra": [], "nota": c.get("nota")}, None
    return None, "sin modelo para este deporte"


_VF = {}
def _val_futbol():
    """Estado de cada mercado de futbol por liga (salida/validacion_futbol.json, lo escribe validar_futbol_mercados.py)."""
    if not _VF:
        try:
            with open(io.ruta("salida", "validacion_futbol.json"), encoding="utf-8") as fh:
                for lg, d in json.load(fh).get("ligas", {}).items():
                    _VF[lg.lower()] = d
        except Exception:
            _VF["_vacio"] = {}
    return _VF


# ================================================================== mercado / edge
def _mercados(g, m, umbral):
    liga = g['liga']
    q, out = g.get("cuotas") or {}, []
    if q.get("ml_home") is not None and q.get("ml_away") is not None:
        lados = [("home", q["ml_home"], m["p_home"]), ("away", q["ml_away"], m["p_away"])]
        if m.get("p_draw") is not None and q.get("ml_draw") is not None:
            lados.append(("draw", q["ml_draw"], m["p_draw"]))
        fair = mercado.sin_vig_ganador([mercado.prob_implicita(cu) for _, cu, _ in lados], liga)
        for (lado, cu, p), pf in zip(lados, fair):
            out.append(_fila("Ganador", lado, cu, p, pf, umbral, liga))
    if m.get("linea_es_mercado") and m.get("p_over") is not None and \
            q.get("over_odds") is not None and q.get("under_odds") is not None:
        fair = mercado.sin_vig([mercado.prob_implicita(q["over_odds"]), mercado.prob_implicita(q["under_odds"])])
        out.append(_fila("Total %.1f" % m["linea_total"], "over", q["over_odds"], m["p_over"], fair[0], umbral, liga))
        out.append(_fila("Total %.1f" % m["linea_total"], "under", q["under_odds"], 1 - m["p_over"], fair[1], umbral, liga))
    te_ = m.get("totales_equipo") or {}
    for lado_e in ("home", "away"):
        c_ = (te_.get("cuotas") or {}).get(lado_e)
        if not c_ or c_.get("over") is None or c_.get("under") is None or te_.get("linea_" + lado_e) is None:
            continue
        L = c_["linea"]
        if abs(L - te_["linea_" + lado_e]) > 1e-9:
            continue
        po = te_["p_over_" + lado_e]
        fair = mercado.sin_vig([mercado.prob_implicita(c_["over"]), mercado.prob_implicita(c_["under"])])
        nom = "%s %s %.1f" % (te_["prefijo"], "local" if lado_e == "home" else "visita", L)
        for ld, cu, pp, pf in (("over", c_["over"], po, fair[0]), ("under", c_["under"], 1 - po, fair[1])):
            out.append(_fila(nom, ld, cu, pp, pf, umbral, liga))
    if m.get("spread") and q.get("spread_home_odds") is not None and q.get("spread_away_odds") is not None \
            and q.get("spread_home") is not None and abs(float(q["spread_home"]) - float(m["spread"]["linea_home"])) < 1e-6:
        fair = mercado.sin_vig([mercado.prob_implicita(q["spread_home_odds"]), mercado.prob_implicita(q["spread_away_odds"])])
        sp = m["spread"]["linea_home"]
        out.append(_fila("Spread %+g" % sp, "home", q["spread_home_odds"], m["spread"]["p_home"], fair[0], umbral, liga))
        out.append(_fila("Spread %+g" % -sp, "away", q["spread_away_odds"], m["spread"]["p_away"], fair[1], umbral, liga))
    return out


def _publicada(g, m, mercados):
    """La probabilidad que se PUBLICA de cada mercado y de donde sale (27-dic-2026, trabajo/minar/2026-12-27_linea_casa.md). La p
    del modelo no cambia y se sigue mostrando; esta es la que cumple lo que promete en la validacion:
      casa         en esa liga y mercado la linea de la casa predijo mejor que el modelo (validacion_linea_casa.json)
      modelo / recalibrado   le gana a la tasa de la liga (validacion_mercados.json y validacion_futbol.json)
      tasa         no le gana: tasa historica de la liga en esa linea, con el modelo recalibrado cuando suma algo
    -> [{mercado, lado, p, fuente, p_modelo, p_casa}], solo el lado mas probable."""
    from nucleo import recalibrar as RC
    liga = g["liga"]; det = m.get("recalibracion") or {}; out = []
    casa = {(x["mercado"], x["lado"]): x["p_mercado"] for x in mercados or []}
    cl = "futbol:" + FUT_VAL[liga] if liga in FUT_VAL else CLAVE_VAL.get(liga)
    def poner(nombre, tipo, lados, llave, nombres=None):
        """lados = {lado: p del modelo}; el primero es el lado al que apuntan las tasas (local / over)."""
        d = det.get(llave) or {}; r = []; claves = list(lados)
        for i, k in enumerate(claves):
            pm = lados[k]; pc = casa.get(((nombres or {}).get(k, nombre), k))
            p, f = anclaje.publicar(liga, tipo, pm, pc)
            if f == "modelo" and d.get("uso") == "mercado" and pc is not None:
                p, f = pc, "casa"
            elif f == "modelo" and d.get("uso") == "mercado":
                f = "tasa"; p = d["p_base"]; rc = (RC.info(BASE, cl, d["mercado_validacion"]) or {}).get("recal") or {}
                if rc.get("coef") and (rc.get("z") or 0) > 0: p = RC.aplicar_prob(rc["coef"], d["p_modelo"], d["p_base"])
                if i: p = 1 - p
            elif f == "modelo" and d.get("uso") == "recalibrado":
                f = "recalibrado"
            r.append({"mercado": (nombres or {}).get(k, nombre), "lado": k, "p": p, "fuente": f, "p_modelo": pm, "p_casa": pc})
        if r and None not in [x["p"] for x in r]:
            t = sum(x["p"] for x in r); x = max(r, key=lambda y: y["p"])
            out.append(dict(x, p=round(x["p"] / t, 4), p_modelo=round(x["p_modelo"], 4)))
    if m.get("p_home") is not None:
        poner("Ganador", "Ganador", {k: m["p_" + k] for k in ("home", "draw", "away") if m.get("p_" + k) is not None}, "Ganador")
    if m.get("p_over") is not None and m.get("linea_total") is not None:
        poner("Total %.1f" % m["linea_total"], "Total", {"over": m["p_over"], "under": 1 - m["p_over"]}, "Total")
    sp = m.get("spread") or {}
    if sp.get("p_home") is not None and sp.get("linea_home") is not None:
        poner("Spread", "Spread", {"home": sp["p_home"], "away": 1 - sp["p_home"]}, "Spread",
              {"home": "Spread %+g" % sp["linea_home"], "away": "Spread %+g" % -sp["linea_home"]})
    te = m.get("totales_equipo") or {}
    for k, nom in (("home", "local"), ("away", "visita")):
        if te.get("p_over_" + k) is not None and te.get("linea_" + k) is not None:
            t = "%s %s" % (te["prefijo"], nom)
            poner("%s %.1f" % (t, te["linea_" + k]), t, {"over": te["p_over_" + k], "under": 1 - te["p_over_" + k]}, t + " O/U")
    return out


def _fila(mkt, lado, cuota, p, pf, umbral, liga=None):
    e = p - pf
    est = "revisar" if e >= EDGE_SOSPECHOSO else ("valor" if e >= umbral else "")
    tipo = " ".join(mkt.split()[:2]) if mkt.startswith(("Carreras ", "Goles ")) else mkt.split()[0]
    if est in ("valor", "revisar") and ((liga, tipo) in NO_PUBLICABLE or anclaje.manda_casa(liga, tipo)):
        est = "sin_validar"      # hay diferencia con el mercado, pero este mercado no vence al baseline
    if est in ("valor", "revisar") and mercado.american_a_decimal(cuota) < CUOTA_MIN:
        est = "cuota_baja"       # edge positivo, pero la cuota paga menos que el minimo (1.70)
    return {"mercado": mkt, "lado": lado, "cuota": cuota, "p_modelo": round(p, 4), "p_mercado": round(pf, 4),
            "edge": round(e, 4), "kelly": round(mercado.kelly(p, cuota), 4) if est == "valor" else 0.0, "estado": est}


def _lado_fav(d):
    return max(d, key=d.get) if d else None


def _consenso(m, mercados, ctx):
    fuentes = {}
    fuentes["modelo"] = _lado_fav({k: m[k] for k in ("p_home", "p_draw", "p_away") if m.get(k) is not None}).replace("p_", "")
    gan = {x["lado"]: x["p_mercado"] for x in mercados if x["mercado"] == "Ganador"}
    if gan:
        fuentes["mercado"] = _lado_fav(gan)
    ph = (ctx or {}).get("espn_pred_home")
    if ph is not None:
        fuentes["espn"] = "home" if ph >= 0.5 else "away"
    n = sum(1 for v in fuentes.values() if v == fuentes["modelo"])
    return {"fuentes": fuentes, "coinciden": n, "de": len(fuentes)}


def _pre_inicio(liga):
    """Fecha de inicio de temporada regular (constante PRE_INICIO). Para la NHL la constante manda aunque tus datos
    traigan juegos de finales de septiembre con id de temporada regular: esos 5 juegos del 29-sep no se pueden confirmar y
    es mas seguro dejar los juegos dudosos fuera del track record que mezclar pretemporada con temporada."""
    return PRE_INICIO.get(liga)


# ================================================================== ficha homogenea (mismos bloques, todos los deportes)
def _fuente_forma(cache, liga, dep):
    """(Forma, Emparejador) de la liga: tus datos del deporte; si no tienen la liga, los archivos de equipos de ESPN."""
    if liga in cache.ff:
        return cache.ff[liga]
    res = (None, None)
    try:
        if dep in forma.SCORE:
            F = forma.forma(dep, liga)
            if F.activos:
                res = (F, equipos.Emparejador(list(F.eq)))
        if res[0] is None:
            F = forma.forma_espn(liga)
            if F.activos:
                res = (F, equipos.Emparejador(list(F.eq)))
    except Exception as ex:
        cache.avisos.append("forma %s: %s" % (liga, str(ex)[:80]))
    cache.ff[liga] = res
    return res


def _lado_nombre(emp, e):
    return emp.buscar(_variantes(e), e.get("abrev"))[0]


def _ficha(rec, g, cache):
    """Agrega a rec los bloques: movimiento, forma, h2h_datos, estadisticas_equipo, jugadores_clave, validacion, bloques."""
    liga, dep, m = g["liga"], DEPORTE.get(g["liga"]), rec.get("modelo")
    bl = {}

    def marca(nombre, ok, motivo=""):
        bl[nombre] = {"ok": bool(ok), "motivo": "" if ok else motivo}
    rec["forma"] = {"home": None, "away": None}
    rec["h2h_datos"] = None
    rec["estadisticas_equipo"] = None
    rec["jugadores_clave"] = None
    rec["movimiento"] = linea.movimiento(g.get("cuotas"), liga, g["id"], g.get("fecha_utc"),
                                         directorio=os.path.join(BASE, "salida"))
    mv = rec["movimiento"]
    marca("movimiento", mv["ml"] or mv["total"] or mv["spread"], "sin cuotas de apertura y actuales para este partido")

    if g["tipo"] == "tenis":
        c = cache.obtener("tenis", liga)
        j1 = j2 = None
        if c:
            j1 = c["emp"].buscar(g["home"]["nombre"])[0]
            j2 = c["emp"].buscar(g["away"]["nombre"])[0]
        ft = forma.forma_tenis()
        sup = g.get("superficie")
        fref = (rec.get("fecha") or "")[:10] or None
        mj = g.get("mejor_de") or g.get("best_of")
        try:
            mj = int(mj) if mj else None
        except (TypeError, ValueError):
            mj = None
        rec["forma"] = {"home": ft.jugador(j1, sup, fref, mj) if j1 else None,
                        "away": ft.jugador(j2, sup, fref, mj) if j2 else None}
        rec["h2h_datos"] = ft.h2h(j1, j2) if (j1 and j2) else None
        okf = bool(rec["forma"]["home"] and rec["forma"]["away"])
        mot = ("rival por definir (TBD)" if "TBD" in ((g["home"]["nombre"] or "").upper(), (g["away"]["nombre"] or "").upper())
               else "jugador sin historial en tus datos")
        marca("forma", okf, mot)
        marca("estadisticas_equipo", okf, mot)
        marca("jugadores_clave", True)
        # estadisticas detalladas: games, saque, resto y breaks por ventana (L5, L10, 12m), superficie y formato
        def _est(f):
            if not f:
                return None
            d = f.get("detalle") or {}
            return {"L5": d.get("L5"), "L10": d.get("L10"), "12m": d.get("12m"),
                    "superficie_12m": f.get("detalle_superficie_12m"), "formato_12m": f.get("detalle_formato_12m"),
                    "superficie_hoy": f.get("detalle_superficie_hoy"), "records_vs_12m": f.get("records_vs_12m"),
                    "carga": f.get("carga")}
        rec["estadisticas_equipo"] = {"fuente": "datos/tenis.csv (games, saque, resto, breaks)",
                                      "home": _est(rec["forma"]["home"]), "away": _est(rec["forma"]["away"])}
    else:
        F, emp = _fuente_forma(cache, liga, dep)
        nh = na = None
        if F:
            nh, na = _lado_nombre(emp, g["home"]), _lado_nombre(emp, g["away"])
            rec["emparejado"] = {"home": nh, "away": na}      # nombre del equipo en tus datos (para auditar el empate)
            fh = F.equipo(nh) if nh else None
            fa = F.equipo(na) if na else None
            rec["forma"] = {"home": fh, "away": fa}
            rec["h2h_datos"] = F.h2h(nh, na) if (nh and na) else None
        marca("forma", rec["forma"]["home"] and rec["forma"]["away"],
              "equipo sin historial en tus datos" if F else "tus datos no traen esta liga todavia")
        # estadisticas de equipo: archivos datos/equipos/*.csv (si hay) y, si no, las columnas del propio historial
        EE = forma.estadisticas(liga)
        est = {"fuente": None, "home": None, "away": None}
        if EE.disponible():
            emp2 = cache.ff.get(("ee", liga))
            if emp2 is None:
                emp2 = cache.ff[("ee", liga)] = equipos.Emparejador(EE.equipos)
            for lado in ("home", "away"):
                nm = _lado_nombre(emp2, g[lado])
                est[lado] = EE.de(nm) if nm else None
            est["fuente"] = os.path.basename(EE.ruta)
        for lado in ("home", "away"):
            if est[lado] is None and rec["forma"][lado] and rec["forma"][lado].get("stats"):
                est[lado] = {"temp": rec["forma"][lado]["stats"]["temp"], "L10": rec["forma"][lado]["stats"]["L10"]}
                est["fuente"] = est["fuente"] or "datos/%s.csv" % (dep or liga)
        for lado in ("home", "away"):                       # las stats ya van en estadisticas_equipo
            if rec["forma"][lado]:
                rec["forma"][lado].pop("stats", None)
        rec["estadisticas_equipo"] = est
        marca("estadisticas_equipo", est["home"] and est["away"], "sin estadisticas de equipo para esta liga")
        # jugadores clave
        jug = {}
        for lado, nm in (("home", nh), ("away", na)):
            if dep == "beisbol" or liga in ("nhl", "nfl"):
                team = nm
            else:
                team = jugadores.resolver_espn(liga, _variantes(g[lado]), g[lado].get("abrev"))
            if team is None:
                hay = bool(jugadores._filas("espn_%s_jugadores.csv" % liga)[0]) if dep != "beisbol" and liga not in ("nhl", "nfl") else True
                jug[lado] = {"disponible": False, "motivo": ("equipo sin empate en los archivos de jugadores" if hay
                                                             else "tus archivos de jugadores no traen %s todavia" % liga)}
            else:
                jug[lado] = jugadores.clave(dep, liga, team, g[lado].get("probable") if dep == "beisbol" else None)
        rec["jugadores_clave"] = jug
        marca("jugadores_clave", jug["home"].get("disponible") and jug["away"].get("disponible"),
              jug["home"].get("motivo") or jug["away"].get("motivo") or "sin datos de jugadores")
        if liga == "nhl":
            rec["xg_nhl"] = {"home": _xg_nhl(g["home"].get("abrev")), "away": _xg_nhl(g["away"].get("abrev")),
                             "fuente": "MoneyPuck (datos/equipos/nhl_xg.csv)"}

    marca("prediccion", m, rec.get("motivo") or "sin prediccion")
    marca("totales", m and m.get("total") is not None, "sin modelo de totales")
    marca("spread", m and (m.get("spread") or any("line" in str(n).lower() for n, _ in (m.get("extra") or []))),
          "sin modelo de spread / run line / puck line")
    q = g.get("cuotas") or {}
    marca("mercado", q.get("ml_home") is not None and q.get("ml_away") is not None, "ESPN aun no publica cuotas")
    marca("contexto", rec.get("contexto"), "ESPN no publico contexto (lesiones, ATS, H2H) para este partido")
    rec["bloques"] = bl
    # estado de cada mercado: sin_modelo (no hay prediccion de ese mercado), sin_validar (no vence al baseline) o publicable
    blq = {"Ganador": "prediccion", "Total": "totales", "Spread": "spread"}
    rec["validacion"] = {t: ("sin_modelo" if not bl.get(blq[t], {}).get("ok")
                             else ("sin_validar" if (liga, t) in NO_PUBLICABLE else "publicable"))
                         for t in ("Ganador", "Total", "Spread")}
    if g.get("tipo") == "tenis":
        bo = 5 if str(g.get("best_of", 3)) == "5" else 3
        rec["validacion"]["Breaks"] = ("sin_modelo" if not bl.get("prediccion", {}).get("ok")
                                       else ("publicable" if BREAKS_OK.get((liga, bo)) else "sin_validar"))


def predecir_juegos(juegos, cache, umbral=UMBRAL_EDGE, eventos=None):
    res, sin = [], []
    eventos = eventos if eventos is not None else sharp.cargar(os.path.join(BASE, "salida", "cuotas_casas.json"))[0]
    for g in juegos:
        if not (g.get("cuotas") or {}).get("ml_home") and eventos:
            # NPB, KBO, tenis: ESPN no publica cuotas; se toman de The Odds API (mejor cuota por lado, linea mas comun)
            try:
                prx = sharp.precios(eventos, g["liga"], g.get("fecha_utc"), g["home"]["nombre"], g["away"]["nombre"],
                                    tres_vias=DEPORTE.get(g["liga"]) == "futbol")
                q = sharp.cuotas_desde_sharp(prx)
                if q:
                    g["cuotas"] = q
            except Exception:
                pass
        utc = dt.datetime.fromisoformat((g["fecha_utc"] or "").replace("Z", "+00:00")).replace(tzinfo=None)
        loc = utc + dt.timedelta(hours=TZ)
        rec = {"id": g["id"], "liga": g["liga"], "liga_nombre": NOMBRE.get(g["liga"], g["liga"]),
               "deporte": DEPORTE.get(g["liga"]), "tipo": g["tipo"], "fecha": loc.strftime("%Y-%m-%d"),
               "hora": loc.strftime("%H:%M"), "estado": g.get("estado"), "nota": g.get("nota"), "neutral": g.get("neutral"),
               "serie": g.get("serie"), "estadio": g.get("estadio"), "clima": g.get("clima"),
               "home": {k: g["home"].get(k) for k in ("nombre", "abrev", "logo", "record", "probable", "probable_rol", "ranking")},
               "away": {k: g["away"].get(k) for k in ("nombre", "abrev", "logo", "record", "probable", "probable_rol", "ranking")},
               "cuotas": g.get("cuotas") or {}, "contexto": g.get("contexto") or {},
               "modelo": None, "motivo": None, "mercados": [], "valor": None, "alerta": None, "pick": None, "ganador": None,
               "consenso": None}
        for k in ("torneo", "ronda", "cancha", "superficie", "best_of", "superficie_estimada"):
            if k in g:
                rec[k] = g[k]
        dep = DEPORTE.get(g["liga"])
        if not dep:
            rec["motivo"] = "sin modelo para esta liga"
        else:
            c = cache.obtener(dep, g["liga"])
            if not c:
                rec["motivo"] = "modelo no disponible (faltan datos historicos)"
            else:
                m, motivo = _pred(g, c, rec["fecha"], eventos)
                if not m:
                    rec["motivo"] = motivo
                    if dep == "beisbol" and "muestra insuficiente" in (motivo or ""):
                        # inicio de temporada: el modelo espera 5 juegos por equipo. El motor de carreras arranca con la
                        # temporada pasada encogida y se muestra como CONTEXTO (no hace picks: su ganador en los primeros
                        # 5 juegos no le gana a la tasa historica, LMP z -0.26 n 150).
                        try:
                            rec["motor_carreras"] = _motor_respaldo(g, c, rec["fecha"], eventos)
                        except Exception as e:
                            rec["motor_carreras"] = {"aplicado": False, "motivo": "error: %s" % str(e)[:120]}
                else:
                    rec["modelo"] = m
                    rec["mercados"] = _mercados(g, m, umbral)
                    try:
                        rec["publicada"] = _publicada(g, m, rec["mercados"])
                    except Exception as _e:
                        rec["publicada"] = {"error": str(_e)[:120]}
                    valores = [x for x in rec["mercados"] if x["estado"] == "valor"]
                    if valores:
                        rec["valor"] = max(valores, key=lambda x: x["edge"])
                    if any(x["estado"] == "revisar" for x in rec["mercados"]):
                        rec["alerta"] = ("El modelo difiere mucho del mercado (edge > %d%%). Casi siempre falta informacion "
                                         "que el mercado ya conoce (lesion, alineacion, abridor). Revisa antes de confiar." % int(EDGE_SOSPECHOSO * 100))
                    pre_ini = _pre_inicio(g["liga"])
                    nota_pre = ((g.get("nota") or "") + " " + (g.get("serie") or "")).lower()
                    if g.get("pretemporada") or "pretemporada" in nota_pre or "preseason" in nota_pre \
                            or (pre_ini and rec["fecha"] < pre_ini):
                        rec["pretemporada"] = True
                        rec["valor"] = None
                        for x in rec["mercados"]:
                            if x["estado"] in ("valor", "sin_validar"):
                                x["estado"] = ""; x["kelly"] = 0.0
                        rec["nota"] = ("Pretemporada. " + (rec["nota"] or "")).strip()
                        rec["alerta"] = ("Pretemporada: alineaciones experimentales y el modelo llega con datos de la "
                                         "temporada pasada. No se marca VALOR ni se registra en el historial.")
                    rec["consenso"] = _consenso(m, rec["mercados"], rec["contexto"])
                    lados = {k[2:]: m[k] for k in ("p_home", "p_draw", "p_away") if m.get(k) is not None}
                    top = _lado_fav(lados)
                    texto = {"home": rec["home"]["nombre"], "away": rec["away"]["nombre"], "draw": "Empate"}[top]
                    rec["pick"] = {"lado": top, "texto": texto, "prob": round(lados[top], 4), "confianza": m["confianza"]}
                    # lo que se muestra en la prediccion general: solo quien gana segun el modelo (el pick va en Picks IA)
                    rec["ganador"] = {"lado": top, "nombre": texto, "prob": round(lados[top], 4)}
        try:
            _ficha(rec, g, cache)
        except Exception as ex:                     # un bloque roto no tumba el partido
            rec.setdefault("bloques", {})["error"] = {"ok": False, "motivo": "ficha: %s" % str(ex)[:100]}
            cache.avisos.append("ficha %s %s: %s" % (g["liga"], g["id"], str(ex)[:80]))
        try:
            decidir_picks(rec, g, eventos)
        except Exception as ex:
            rec["picks"] = []; rec["pick_top"] = None
            cache.avisos.append("picks %s %s: %s" % (g["liga"], g["id"], str(ex)[:80]))
        if not rec["modelo"]:
            sin.append("%s: %s @ %s -> %s" % (g["liga"].upper(), g["away"]["nombre"], g["home"]["nombre"], rec["motivo"]))
        res.append(rec)
    res.sort(key=lambda r: (r["fecha"], r["hora"], r["liga"]))
    return res, sin


# ================================================================== capas de decision de pick
_NIVEL = {"premium": 4, "pick": 3, "lean": 2, "revisar": 1, "pasar": 0}
_LIGAS_SESGO = ("nfl", "ncaafb")
# PICK PREMIUM: puntaje 0-100 que junta las capas. Pesos iniciales (se recalibran con el historial: cada pick guarda sus senales).
PESOS = {"precio": 30, "modelo": 20, "forma": 20, "movimiento": 10, "consenso": 10, "h2h": 5, "contexto": 5,
         # capas agregadas (2026-10-02): todo lo que trae la ficha. Pesos iniciales, sin validar: se miden con /minar
         # usando las senales que guarda historial_picks.csv. El puntaje se normaliza por el peso disponible.
         "osciladores": 10, "fuerza": 10, "abridor": 10, "bullpen": 5, "racha": 5}
CORTE = {"premium": 75, "pick": 60, "lean": 45}
# Con menos juegos que esto en la temporada actual, forma/osciladores/racha se apagan y fuerza usa solo el ELO.
# NFL/NCAAFB juegan 12-17 partidos: 3 ya son forma. Tenis no aplica (la ficha es por jugador y por torneo).
MIN_JUEGOS_TEMP = {"americano": 3, "tenis": 0, "default": 5}
_STATUS = {"Burning Hot": 1.0, "Hot": 0.6, "Average Up": 0.3, "Average": 0.0, "New": 0.0, "Average Down": -0.3, "Cold": -0.6, "Dead": -1.0}
_TEND = {"Subiendo": 1.0, "Estable": 0.0, "Bajando": -1.0}


def _bajar(nivel):
    return {"premium": "pick", "pick": "lean", "lean": "pasar"}.get(nivel, nivel)


def _lin(x, x0, x1, tope):
    """x0 -> 0, x1 -> tope, lineal y acotado."""
    if x is None:
        return tope / 2.0
    return max(0.0, min(tope, tope * (x - x0) / float(x1 - x0)))


DIAS_NUEVA_TEMP = 60   # si el ultimo juego del equipo es de hace mas de 60 dias respecto al partido, su "temporada" es la anterior


def _juegos_temp(t, fecha=None):
    """juegos del equipo en la temporada actual (ventana temp). Si su ultimo juego es de hace mas de DIAS_NUEVA_TEMP
    dias respecto al partido (NBA en octubre con 82 juegos de abril), la temporada vigente aun no empieza: 0."""
    if not t:
        return None
    n = ((t.get("ventanas") or {}).get("temp") or {}).get("n")
    n = int(n) if n is not None else 0
    u = (t.get("ultimo_juego") or "")[:10]
    if fecha and u:
        try:
            import datetime as _dt
            if (_dt.date.fromisoformat(fecha[:10]) - _dt.date.fromisoformat(u)).days > DIAS_NUEVA_TEMP:
                return 0
        except ValueError:
            pass
    return n


def temporada_corta(rec):
    """True si alguno de los dos equipos tiene menos de MIN_JUEGOS_TEMP juegos en la temporada actual: la forma reciente,
    los osciladores y la racha serian de la temporada pasada (otro plantel) y no deben puntuar."""
    f = rec.get("forma") or {}
    H, A = f.get("home") or {}, f.get("away") or {}
    if not H or not A:
        return False
    minimo = MIN_JUEGOS_TEMP.get(rec.get("deporte"), MIN_JUEGOS_TEMP["default"])
    if not minimo:
        return False
    nh, na = _juegos_temp(H, rec.get("fecha")), _juegos_temp(A, rec.get("fecha"))
    return min(nh, na) < minimo


def _senal_forma(rec, tipo, lado):
    """-1..1: que tan a favor del lado estan la forma reciente, los osciladores, la tendencia y el status."""
    import math
    f = rec.get("forma") or {}
    H, A = f.get("home") or {}, f.get("away") or {}
    if not H or not A or temporada_corta(rec):
        return None
    def osc(t, k):
        return float(((t.get("osciladores") or {}).get(k)) or 0.0)
    def l10(t, k):
        v = ((t.get("ventanas") or {}).get("L10") or {})
        return v.get(k)
    if tipo == "Total":
        # over: los dos equipos anotan/reciben mas en los ultimos 10 que en la temporada
        def ritmo(t):
            v = t.get("ventanas") or {}; a, b = v.get("L10") or {}, v.get("temp") or {}
            if not a or not b or not (b.get("gf") or 0) + (b.get("ga") or 0):
                return 0.0
            return ((a.get("gf") or 0) + (a.get("ga") or 0)) / float((b.get("gf") or 0) + (b.get("ga") or 0)) - 1.0
        r = (ritmo(H) + ritmo(A)) / 2.0 + 0.3 * (osc(H, "ataque") + osc(A, "ataque")) / 2.0
        x = math.tanh(3.0 * r)
        return x if lado == "over" else -x
    if lado == "draw":
        return None
    me, op = (H, A) if lado == "home" else (A, H)
    d = (osc(me, "forma") - osc(op, "forma"))
    pm, po = l10(me, "pts"), l10(op, "pts")
    if pm is not None and po is not None:
        d += 0.5 * (pm - po)
    d += 0.25 * (_TEND.get((me.get("osciladores") or {}).get("tendencia"), 0) - _TEND.get((op.get("osciladores") or {}).get("tendencia"), 0))
    d += 0.15 * (_STATUS.get(me.get("status"), 0) - _STATUS.get(op.get("status"), 0))
    return math.tanh(1.5 * d)


def _senal_h2h(rec, tipo, lado):
    h = rec.get("h2h_datos") or {}
    ult = h.get("ultimos") or []
    if tipo != "Ganador" or lado == "draw" or not ult:
        return None
    w = 0
    for u in ult[:5]:
        ma, mb = u.get("marcador_a"), u.get("marcador_b")
        if ma is None or mb is None:
            continue
        gana_home = ma > mb
        w += 1 if (gana_home == (lado == "home")) else 0
    n = len([u for u in ult[:5] if u.get("marcador_a") is not None])
    return (2.0 * w / n - 1.0) if n else None


def _senal_mov(rec, tipo, lado):
    mv = rec.get("movimiento") or {}
    if tipo == "Ganador":
        ml = mv.get("ml") or {}
        pts = ml.get("desplaza_pts")
        if pts is None or lado == "draw":
            return None
        hacia = ml.get("hacia")
        x = min(1.0, abs(pts) / 3.0)
        return x if hacia == lado else (-x if hacia in ("home", "away") else 0.0)
    if tipo == "Total":
        t = mv.get("total") or {}
        c = t.get("cambio")
        if c is None:
            return None
        x = min(1.0, abs(c) / 2.0)          # la linea sube = el mercado espera mas puntos (a favor del over)
        return (x if c > 0 else -x) if lado == "over" else (-x if c > 0 else x) if c else 0.0
    sp = mv.get("spread") or {}
    c = sp.get("cambio")
    if c is None:
        return None
    x = min(1.0, abs(c) / 2.0)              # spread del local baja (mas negativo) = mercado cree mas en el local
    return (x if c < 0 else -x) if lado == "home" else (-x if c < 0 else x) if c else 0.0


def _senal_consenso(rec, tipo, lado):
    c = rec.get("consenso") or {}
    f = c.get("fuentes") or {}
    if tipo != "Ganador" or len(f) < 2:        # con el modelo solo no hay consenso que medir
        return None
    return 2.0 * sum(1 for v in f.values() if v == lado) / len(f) - 1.0


def _senal_contexto(rec, tipo, lado):
    les = (rec.get("contexto") or {}).get("lesiones") or {}
    if tipo != "Ganador" or lado == "draw":
        return None
    me, op = ("home", "away") if lado == "home" else ("away", "home")
    d = len(les.get(op) or []) - len(les.get(me) or [])
    x = max(-1.0, min(1.0, d / 4.0))
    if rec.get("deporte") == "beisbol" and not rec[me].get("probable"):
        x -= 0.5
    return max(-1.0, x)


# ------------------------------------------------------------------ capas agregadas: todo lo disponible en la ficha
def _num(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def _lados_forma(rec):
    f = rec.get("forma") or {}
    H, A = f.get("home") or {}, f.get("away") or {}
    return (H, A) if H and A else (None, None)


def _escala(t):
    """carreras/goles/puntos por juego del equipo en la temporada (para normalizar diferenciales entre deportes)."""
    v = ((t.get("ventanas") or {}).get("temp") or {})
    s = (_num(v.get("gf")) or 0.0) + (_num(v.get("ga")) or 0.0)
    return max(1.0, s / 2.0)


def _senal_osciladores(rec, tipo, lado):
    """-1..1 con los osciladores que la senal de forma no usa: ataque, defensa (negativo = permite menos), dif5 y O/U."""
    import math
    H, A = _lados_forma(rec)
    if H is None or temporada_corta(rec):
        return None
    def o(t, k):
        return _num((t.get("osciladores") or {}).get(k)) or 0.0
    if tipo == "Total":
        if lado not in ("over", "under"):
            return None
        r = (o(H, "ataque") + o(A, "ataque") + o(H, "defensa") + o(A, "defensa")) / 4.0
        ou = [x for t in (H, A) for x in (t.get("ou4") or "").split("-") if x in ("O", "U")]
        po = (sum(1 for x in ou if x == "O") / float(len(ou)) - 0.5) * 2.0 if ou else 0.0
        x = 0.6 * math.tanh(3.0 * r) + 0.4 * po
        return x if lado == "over" else -x
    if lado not in ("home", "away"):
        return None
    me, op = (H, A) if lado == "home" else (A, H)
    d = (o(me, "ataque") - o(op, "ataque")) - (o(me, "defensa") - o(op, "defensa"))
    d += 0.5 * (o(me, "dif5") / _escala(me) - o(op, "dif5") / _escala(op))
    return math.tanh(1.5 * d)


def _senal_fuerza(rec, tipo, lado):
    """-1..1: ELO descriptivo, diferencial de temporada y el split que aplica (local del local, visita del visitante)."""
    import math
    H, A = _lados_forma(rec)
    if H is None or tipo == "Total" or lado not in ("home", "away"):
        return None
    me, op = (H, A) if lado == "home" else (A, H)
    sme, sop = ("local", "visita") if lado == "home" else ("visita", "local")
    def v(t, w, k):
        return _num(((t.get("ventanas") or {}).get(w) or {}).get(k))
    d = ((_num(me.get("elo")) or 1500.0) - (_num(op.get("elo")) or 1500.0)) / 200.0
    if temporada_corta(rec):
        return math.tanh(1.2 * d)          # temporada recien iniciada: solo el ELO (arrastra la fuerza del cierre anterior)
    dm, do = v(me, "temp", "dif"), v(op, "temp", "dif")
    if dm is not None and do is not None:
        d += 0.5 * (dm / _escala(me) - do / _escala(op))
    pm, po = v(me, sme, "pts"), v(op, sop, "pts")
    if pm is not None and po is not None:
        d += (pm - po)
    return math.tanh(1.2 * d)


def _senal_racha(rec, tipo, lado):
    """-1..1: racha actual y % de puntos en los ultimos 5."""
    import math
    H, A = _lados_forma(rec)
    if H is None or tipo == "Total" or lado not in ("home", "away") or temporada_corta(rec):
        return None
    me, op = (H, A) if lado == "home" else (A, H)
    def r(t):
        s = t.get("racha") or ""
        n = int(s[1:]) if len(s) > 1 and s[1:].isdigit() else 0
        return n if s[:1] == "W" else (-n if s[:1] == "L" else 0)
    def p5(t):
        return _num(((t.get("ventanas") or {}).get("L5") or {}).get("pts"))
    d = (r(me) - r(op)) / 6.0
    if p5(me) is not None and p5(op) is not None:
        d += p5(me) - p5(op)
    return math.tanh(1.2 * d)


def _abridor(rec, side):
    j = ((rec.get("jugadores_clave") or {}).get(side) or {})
    r5 = ((j.get("probable") or {}).get("resumen_ultimas5") or {})
    era, whip = _num(r5.get("era")), _num(r5.get("whip"))
    return (era, whip) if era is not None and whip is not None else (None, None)


ERA_REF, WHIP_REF = 4.00, 1.30     # abridor promedio de referencia cuando falta el del rival


def _senal_abridor(rec, tipo, lado):
    """beisbol: -1..1 con ERA y WHIP de las ultimas 5 salidas del abridor anunciado. Sin datos de un abridor se compara
    contra un abridor promedio; sin datos de ninguno no hay senal (KBO hoy)."""
    import math
    if rec.get("deporte") != "beisbol":
        return None
    eh, wh = _abridor(rec, "home")
    ea, wa = _abridor(rec, "away")
    if eh is None and ea is None:
        return None
    eh, wh = (eh, wh) if eh is not None else (ERA_REF, WHIP_REF)
    ea, wa = (ea, wa) if ea is not None else (ERA_REF, WHIP_REF)
    calidad = lambda e, w: (ERA_REF - e) / 2.0 + (WHIP_REF - w) / 0.30      # positivo = mejor que el promedio
    qh, qa = calidad(eh, wh), calidad(ea, wa)
    if tipo == "Total":
        if lado not in ("over", "under"):
            return None
        x = math.tanh(-0.5 * (qh + qa))       # abridores buenos = under
        return x if lado == "over" else -x
    if lado not in ("home", "away"):
        return None
    d = (qh - qa) if lado == "home" else (qa - qh)
    return math.tanh(0.6 * d)


def _senal_bullpen(rec, tipo, lado):
    """beisbol: -1..1 con los pitcheos del bullpen en los ultimos 3 juegos (mas pitcheos = mas cansado)."""
    import math
    if rec.get("deporte") != "beisbol":
        return None
    def bp(side):
        b = (((rec.get("jugadores_clave") or {}).get(side) or {}).get("bullpen") or {})
        return _num(b.get("pitches_total")) or None
    bh, ba = bp("home"), bp("away")
    if bh is None or ba is None:
        return None
    if tipo == "Total":
        if lado not in ("over", "under"):
            return None
        x = math.tanh((bh + ba - 300.0) / 150.0)     # bullpens cargados = mas carreras tarde
        return x if lado == "over" else -x
    if lado not in ("home", "away"):
        return None
    d = (ba - bh) if lado == "home" else (bh - ba)
    return math.tanh(d / 100.0)


def _razonar(rec, k):
    """Texto corto con el debate modelo vs forma vs mercado que lleva a la decision."""
    tipo, lado = k["mercado"].split()[0], k["lado"]
    f = rec.get("forma") or {}
    H, A = f.get("home") or {}, f.get("away") or {}
    me, op = (H, A) if lado == "home" else (A, H)
    def desc(t):
        if not t:
            return ""
        o = t.get("osciladores") or {}; l10 = (t.get("ventanas") or {}).get("L10") or {}
        partes = [x for x in (t.get("racha"), ("L10 %d-%d" % (l10.get("w", 0), l10.get("l", 0))) if l10 else None,
                              o.get("tendencia"), t.get("status")) if x and x not in ("Estable", "Average", "New")]
        return ", ".join(partes)
    fr = []
    fr.append("Modelo %.0f%% a %s%s." % (100 * k["p_modelo"], k["texto"], "" if k["validado"] else " (en este mercado el modelo pesa la mitad)"))
    if tipo == "Ganador" and lado in ("home", "away") and (me or op):
        a, b = desc(me), desc(op)
        if a or b:
            fr.append("Forma: %s (%s) contra %s (%s)." % (rec["home" if lado == "home" else "away"]["nombre"], a or "sin senal",
                                                        rec["away" if lado == "home" else "home"]["nombre"], b or "sin senal"))
    s_ = k["senales"]
    if rec.get("clima") and not rec["clima"].get("techado"):
        fr.append(CLIMA.texto(rec["clima"]))
    if temporada_corta(rec):
        fr.append("Temporada recien iniciada: la forma reciente seria de la temporada pasada y no puntua; cuenta el precio, el modelo, el ELO y el contexto.")
    if s_.get("forma") is not None:
        fr.append("La forma %s." % ("apoya" if s_["forma"] >= 0.6 * PESOS["forma"] else ("va en contra" if s_["forma"] <= 0.3 * PESOS["forma"] else "no inclina")))
    extra = []
    for cap, nom in (("osciladores", "osciladores"), ("fuerza", "fuerza"), ("abridor", "abridor"), ("bullpen", "bullpen"), ("racha", "racha")):
        v = s_.get(cap)
        if v is not None:
            extra.append("%s %s" % (nom, "a favor" if v >= 0.6 * PESOS[cap] else ("en contra" if v <= 0.4 * PESOS[cap] else "neutro")))
    if extra:
        fr.append("Capas: %s." % ", ".join(extra))
    if s_.get("precio") is not None and k.get("ev") is not None:
        fr.append("Precio %s a %s: EV %+.1f%%." % (k["cuota"], k["casa"] or "la casa", 100 * k["ev"]))
    elif k.get("cuota_min"):
        fr.append("Sin cuota: vale desde %.2f." % k["cuota_min"])
    if s_.get("movimiento") is not None:
        fr.append("Linea %s." % ("a favor" if s_["movimiento"] > 0.6 * PESOS["movimiento"] else ("en contra" if s_["movimiento"] < 0.4 * PESOS["movimiento"] else "quieta")))
    if s_.get("consenso") is not None:
        fr.append("Consenso %s." % ("a favor" if s_["consenso"] >= 0.75 * PESOS["consenso"] else ("dividido" if s_["consenso"] > 0.25 * PESOS["consenso"] else "en contra")))
    fr.append("Decision: %s (%.0f pts)%s." % (k["nivel"].upper(), k["puntaje"], (": " + "; ".join(k["razones"])) if k["razones"] else ""))
    return " ".join(fr)


def puntuar_premium(rec, tipo, lado, ev_sharp, fuente, p_mod, p_sharp, validado):
    """Puntaje PICK PREMIUM 0-100 y sus senales. Devuelve (puntaje, senales, condicion)."""
    sen = {}
    # precio: con varias casas = EV sharp; con una casa = edge del modelo validado contra esa casa; sin cuota = no aplica
    if fuente == "sin_cuota":
        sen["precio"] = None
    elif fuente == "una_casa":
        sen["precio"] = _lin(p_mod - p_sharp, 0.0, 0.08, PESOS["precio"]) if validado else 0.0
    else:
        sen["precio"] = _lin(ev_sharp, -0.05, 0.05, PESOS["precio"])      # EV -5% = 0 pts, cuota justa = 15, +5% = 30
    # modelo
    tope_p = 0.65 if rec.get("deporte") in ("beisbol", "hockey") else 0.72     # en beisbol/hockey 60% ya es un favorito fuerte
    if validado:
        sen["modelo"] = _lin(p_mod - p_sharp, -0.05, 0.08, PESOS["modelo"]) if p_sharp is not None else _lin(p_mod, 0.45, tope_p, PESOS["modelo"])
    else:
        sen["modelo"] = _lin(p_mod, 0.45, tope_p, PESOS["modelo"] / 2.0)
    for k, fn in (("forma", _senal_forma), ("movimiento", _senal_mov), ("consenso", _senal_consenso), ("h2h", _senal_h2h), ("contexto", _senal_contexto),
                  ("osciladores", _senal_osciladores), ("fuerza", _senal_fuerza), ("abridor", _senal_abridor),
                  ("bullpen", _senal_bullpen), ("racha", _senal_racha)):
        x = fn(rec, tipo, lado)
        sen[k] = None if x is None else _lin(x, -1.0, 1.0, PESOS[k])
    disponibles = {k: v for k, v in sen.items() if v is not None}
    peso_disp = sum(PESOS[k] for k in disponibles)
    bruto = sum(disponibles.values())
    puntaje = 100.0 * bruto / peso_disp if peso_disp else 0.0
    # exigencia minima para premium: precio favorable (si hay cuota), forma a favor, y nada fuertemente en contra
    cond = []
    if sen.get("precio") is not None and sen["precio"] < 0.5 * PESOS["precio"]:
        cond.append("precio")
    if sen.get("forma") is not None and sen["forma"] < 0.6 * PESOS["forma"]:
        cond.append("forma")
    if sen.get("movimiento") is not None and sen["movimiento"] < 0.25 * PESOS["movimiento"]:
        cond.append("linea en contra")
    if temporada_corta(rec):
        f = rec.get("forma") or {}
        cond.append("temporada recien iniciada (%s %s j, %s %s j): forma, osciladores y racha apagados" % (
            rec["home"]["nombre"], _juegos_temp(f.get("home"), rec.get("fecha")), rec["away"]["nombre"], _juegos_temp(f.get("away"), rec.get("fecha"))))
    return round(puntaje, 1), {k: (None if v is None else round(v, 1)) for k, v in sen.items()}, cond


def decidir_picks(rec, g, eventos):
    """PICK PREMIUM por mercado y lado: puntaje 0-100 que junta precio (sharp vs mejor cuota), modelo, forma/osciladores,
    movimiento de linea, consenso, H2H y contexto. Vetos duros: pretemporada, empate, cuota menor a 1.70,
    modelo >15 pts arriba del mercado (revisar), linea movida >=2 pts en contra. Sin cuota (NPB, KBO, tenis) se
    puntua sin la senal de precio y se entrega la CUOTA MINIMA para que el pick valga."""
    m = rec.get("modelo") or {}
    out = []
    liga = rec["liga"]
    tres = m.get("p_draw") is not None
    pr = sharp.precios(eventos, liga, g.get("fecha_utc"), rec["home"]["nombre"], rec["away"]["nombre"], tres,
                       total=m.get("linea_total") if m.get("linea_es_mercado") else None,
                       spread_home=(m.get("spread") or {}).get("linea_home")) if eventos else {}
    mv = rec.get("movimiento") or {}
    # candidatos: con cuota, cada lado de cada mercado; sin cuota, el ganador segun el modelo
    cand = [(x["mercado"], x["lado"], x) for x in rec.get("mercados") or []]
    if not cand and m.get("p_home") is not None:
        # sin cuota se puntuan LOS DOS lados: la forma puede voltear al favorito del modelo (se queda el que puntue mas)
        lados = {k[2:]: m[k] for k in ("p_home", "p_draw", "p_away") if m.get(k) is not None}
        cand = [("Ganador", l, {"mercado": "Ganador", "lado": l, "cuota": None, "p_modelo": pv, "p_mercado": None, "edge": 0.0, "estado": ""})
                for l, pv in lados.items() if l != "draw"]
    for mkt, lado, x in cand:
        tipo = mkt.split()[0]
        razones = []
        validado = (liga, tipo) not in NO_PUBLICABLE
        p_mod = x["p_modelo"]
        sp = (pr.get(tipo) or {}).get(lado)
        if sp:
            p_sharp, dec, cuota, casa, fuente, n_casas, ev_sharp = sp["p_sharp"], sp["mejor_decimal"], sp["mejor_cuota"], sp["casa"], sp["fuente"], sp["n_casas"], sp["ev"]
        elif x.get("cuota") is not None:
            p_sharp, cuota, casa, fuente, n_casas = x["p_mercado"], x["cuota"], (rec.get("cuotas") or {}).get("casa") or "espn", "una_casa", 1
            dec = mercado.american_a_decimal(cuota); ev_sharp = round(p_sharp * dec - 1, 4)
        else:
            p_sharp, cuota, casa, fuente, n_casas, dec, ev_sharp = None, None, "", "sin_cuota", 0, None, None
        w_sharp = PESO_SHARP if validado and not anclaje.manda_casa(liga, tipo) else 1.0
        p_fin = w_sharp * p_sharp + (1 - w_sharp) * p_mod if p_sharp is not None else p_mod
        ev = (p_fin * dec - 1) if dec else None
        puntaje, sen, cond = puntuar_premium(rec, tipo, lado, ev_sharp, fuente, p_mod, p_sharp, validado)
        nivel = "premium" if puntaje >= CORTE["premium"] else ("pick" if puntaje >= CORTE["pick"] else ("lean" if puntaje >= CORTE["lean"] else "pasar"))
        if nivel == "premium" and cond:
            nivel = "pick"; razones.append("sin premium: " + ", ".join(cond))
        elif cond and any(c.startswith("temporada recien iniciada") for c in cond):
            razones.append([c for c in cond if c.startswith("temporada recien iniciada")][0])
        # ---- vetos duros
        if rec.get("pretemporada"):
            nivel = "pasar"; razones.append("pretemporada")
        if lado == "draw":
            nivel = "pasar"; razones.append("empate: -9% ROI en el backtest")
        if dec is not None and (dec < CUOTA_MIN or dec > CUOTA_MAX):
            if nivel != "pasar": razones.append("cuota %.2f menor a %.2f" % (dec, CUOTA_MIN))
            nivel = "pasar"
        if liga in _LIGAS_SESGO and nivel in ("pick", "premium") and ((tipo in ("Ganador", "Spread") and lado == "home") or (tipo == "Total" and lado == "over")):
            if puntaje < CORTE[nivel] + 5:
                nivel = _bajar(nivel); razones.append("local/over sobreapostado en %s: pide 5 pts mas" % liga.upper())
        if not validado and nivel != "pasar":
            razones.append("en este mercado el modelo pesa la mitad (todavia no le gana a la tasa historica)")
        if validado and p_sharp is not None and (p_mod - p_sharp) >= EDGE_SOSPECHOSO and nivel != "pasar":
            nivel = "revisar"; razones.append("modelo %.0f pts arriba del mercado: revisar (lesion, abridor, portero)" % (100 * (p_mod - p_sharp)))
        if nivel in ("pick", "premium") and tipo == "Ganador" and lado in ("home", "away"):
            ml = mv.get("ml") or {}
            if abs(ml.get("desplaza_pts") or 0) >= 2 and ml.get("hacia") not in (lado, "sin_cambio", None):
                nivel = "pasar"; razones.append("la linea se movio %.1f pts en contra desde la apertura" % abs(ml["desplaza_pts"]))
        if fuente == "una_casa" and nivel == "premium":
            razones.append("una sola casa: el precio es contra DraftKings, no contra el mercado completo")
        if ev is not None and ev < 0.01 and nivel in ("pick", "premium"):
            nivel = "lean"; razones.append("EV %+.1f%%: sin margen contra la mejor cuota" % (100 * ev))
        # sin cuota: el pick queda condicionado a la cuota minima
        cuota_min = None
        if fuente == "sin_cuota":
            cuota_min = round(max(CUOTA_MIN, 1.05 / p_mod), 2)
            if 1.0 / p_mod < CUOTA_MIN and nivel in ("pick", "premium"):
                nivel = "lean"; razones.append("favorito claro: la cuota justa es %.2f y no llegara a %.2f" % (1.0 / p_mod, CUOTA_MIN))
            elif nivel in ("pick", "premium"):
                razones.append("sin cuota: vale solo si pagan %.2f o mas" % cuota_min)
        # stake plano: 1 unidad por pick (premium y pick); lean/revisar/pasar no llevan stake.
        stake = STAKE_PLANO if nivel in ("pick", "premium") else 0.0
        texto = {"home": rec["home"]["nombre"], "away": rec["away"]["nombre"], "draw": "Empate", "over": "Over", "under": "Under"}[lado]
        if tipo != "Ganador" and " " in mkt:
            texto = "%s %s" % (texto, mkt.split(" ", 1)[1])
        out.append({"mercado": mkt, "lado": lado, "texto": texto.strip(), "nivel": nivel, "puntaje": puntaje, "senales": sen,
                    "cuota": cuota, "decimal": round(dec, 3) if dec else None, "cuota_min": cuota_min, "casa": casa, "fuente": fuente, "n_casas": n_casas,
                    "p_sharp": None if p_sharp is None else round(p_sharp, 4), "p_modelo": round(p_mod, 4), "p_final": round(p_fin, 4),
                    "ev_sharp": None if ev_sharp is None else round(ev_sharp, 4), "ev": None if ev is None else round(ev, 4),
                    "validado": validado, "stake": round(stake, 4), "razones": razones})
    # un solo lado por mercado: se queda el de mayor puntaje
    mejor = {}
    for k in out:
        if k["nivel"] in ("pick", "premium") and (k["mercado"] not in mejor or k["puntaje"] > mejor[k["mercado"]]["puntaje"]):
            mejor[k["mercado"]] = k
    for k in out:
        if k["nivel"] in ("pick", "premium") and mejor[k["mercado"]] is not k:
            k["nivel"] = "lean"; k["stake"] = 0.0; k["razones"].append("el otro lado puntua mas")
    for k in out:
        try:
            k["razonamiento"] = _razonar(rec, k)
        except Exception:
            k["razonamiento"] = ""
    rec["picks"] = out
    top = max(out, key=lambda z: (_NIVEL[z["nivel"]], z["puntaje"])) if out else None
    rec["pick_top"] = top if top and top["nivel"] in ("premium", "pick", "lean") else None


# ================================================================== historial (base del track record)
HORAS_REGISTRO = 36       # el pick entra al historial cuando faltan <= 36 h para el partido (con mas info: abridores, lesiones, cuotas)


def _cerca(p):
    """True si el partido empieza dentro de HORAS_REGISTRO horas (hora de CDMX). Sin hora, se toma el final del dia."""
    try:
        ini = dt.datetime.strptime("%s %s" % (p["fecha"], p.get("hora") or "23:59"), "%Y-%m-%d %H:%M")
        ahora = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=TZ)      # hora de CDMX
        return ini <= ahora + dt.timedelta(hours=HORAS_REGISTRO)
    except Exception:
        return True


MARGEN_INICIO_MIN = 5     # no se registra nada a menos de 5 min del inicio (ni despues)
_EN_JUEGO = ("final", "en juego", "in progress", "en curso", "terminado", "suspendido", "pospuesto", "postponed", "canceled", "cancelado")


def _inicio_utc(p):
    """Hora de inicio en UTC a partir de fecha + hora de CDMX del partido. None si no hay hora."""
    try:
        if not p.get("hora"):
            return None
        ini = dt.datetime.strptime("%s %s" % (p["fecha"], p["hora"]), "%Y-%m-%d %H:%M")
        return (ini - dt.timedelta(hours=TZ)).replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def _ya_empezo(p):
    """True si el partido ya empezo (o empieza en menos de MARGEN_INICIO_MIN) o su estado dice que ya se juega/termino.
    Un pick registrado despues del inicio no cuenta: la cuota ya es en vivo."""
    est = (p.get("estado") or "").lower()
    if any(x in est for x in _EN_JUEGO):
        return True
    ini = _inicio_utc(p)
    if ini is None:
        return False
    return dt.datetime.now(dt.timezone.utc) >= ini - dt.timedelta(minutes=MARGEN_INICIO_MIN)


def _ahora_utc():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def registrar(partidos, ruta):
    cols = ["registrado", "liga", "id", "fecha", "home", "away", "pick", "prob", "confianza",
            "valor_mercado", "valor_lado", "valor_cuota", "valor_edge", "con_precio",
            "nivel", "p_sharp", "p_modelo", "ev", "casa", "fuente", "stake", "razones", "puntaje", "senales", "cuota_min", "razonamiento",
            "inicio_utc", "anulado"]
    existentes = set()
    if os.path.exists(ruta):
        with _io.open(ruta, encoding="utf-8-sig", newline="") as f:
            previas = list(csv.DictReader(f))
        existentes = {(r["liga"], r["id"], r.get("valor_mercado") or "", r.get("valor_lado") or "") for r in previas}
        existentes |= {(r["liga"], r["id"]) for r in previas if not r.get("nivel")}     # formato viejo: un pick por partido
        if previas and any(k not in previas[0] for k in cols):     # archivo con un formato anterior: se agregan columnas
            for r in previas:
                r.setdefault("con_precio", "si" if r.get("valor_cuota") else "")
                for k in cols:
                    r.setdefault(k, "")
            with _io.open(ruta, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(previas)
    nuevos = []
    for p in partidos:
        if p.get("pretemporada") or not _cerca(p) or _ya_empezo(p):
            continue                        # ya empezo (cuota en vivo: no cuenta) o aun falta mucho: se registra en una corrida posterior (mas info: abridores, cuotas)
        if "if necessary" in ((p.get("nota") or "") + " " + (p.get("serie") or "")).lower():
            continue                        # juego condicional: puede no jugarse; se registra cuando deja de decir "If Necessary"
        # picks por mercado (fuerte y pick: los que llevan stake). Lean y revisar no entran al track record.
        for k in p.get("picks") or []:
            if k["nivel"] not in ("premium", "pick") or (p["liga"], p["id"], k["mercado"], k["lado"]) in existentes:
                continue
            nuevos.append({"registrado": _ahora_utc(), "inicio_utc": (_inicio_utc(p).strftime("%Y-%m-%dT%H:%MZ") if _inicio_utc(p) else ""), "liga": p["liga"], "id": p["id"],
                           "fecha": p["fecha"], "home": p["home"]["nombre"], "away": p["away"]["nombre"],
                           "pick": k["texto"], "prob": k["p_final"], "confianza": k["nivel"],
                           "valor_mercado": k["mercado"], "valor_lado": k["lado"], "valor_cuota": k["cuota"], "valor_edge": k["ev"],
                           "con_precio": "si" if k["cuota"] is not None else "no", "nivel": k["nivel"], "p_sharp": k["p_sharp"], "p_modelo": k["p_modelo"],
                           "ev": k["ev"], "casa": k["casa"], "fuente": k["fuente"], "stake": k["stake"], "razones": "; ".join(k["razones"]),
                           "puntaje": k["puntaje"], "senales": json.dumps(k["senales"], ensure_ascii=False), "cuota_min": k["cuota_min"] or "",
                           "razonamiento": k.get("razonamiento", "")})
        # LECTURA del modelo: TODOS los partidos de TODOS los deportes, con o sin cuota, validado o no (decision 2026-10-02).
        # Sin stake: solo mide el acierto del ganador del modelo. VALOR / PICK / PREMIUM siguen con sus propias reglas.
        if p.get("pick") and (p["liga"], p["id"], "", "") not in existentes:
            c = p.get("cuotas") or {}
            lado = p["pick"].get("lado")
            ml = c.get("ml_home") if lado == "home" else (c.get("ml_away") if lado == "away" else None)
            notas = []
            if (p["liga"], "Ganador") in NO_PUBLICABLE:
                notas.append("ganador: el modelo pesa la mitad")
            notas.append(("cuota ML %+d (%s)" % (ml, c.get("casa", ""))) if ml is not None else "sin cuotas")
            nuevos.append({"registrado": _ahora_utc(), "inicio_utc": (_inicio_utc(p).strftime("%Y-%m-%dT%H:%MZ") if _inicio_utc(p) else ""), "liga": p["liga"], "id": p["id"],
                           "fecha": p["fecha"], "home": p["home"]["nombre"], "away": p["away"]["nombre"],
                           "pick": p["pick"]["texto"], "prob": p["pick"]["prob"], "confianza": p["pick"]["confianza"],
                           "valor_mercado": "", "valor_lado": "", "valor_cuota": "", "valor_edge": "",
                           "con_precio": "si" if ml is not None else "no", "nivel": "lectura", "p_sharp": "", "p_modelo": p["pick"]["prob"], "ev": "",
                           "casa": "", "fuente": "", "stake": 0, "razones": "; ".join(notas), "puntaje": "", "senales": "", "cuota_min": "", "razonamiento": ""})
    if nuevos:
        nuevo_archivo = not os.path.exists(ruta)
        with _io.open(ruta, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            if nuevo_archivo:
                w.writeheader()
            w.writerows(nuevos)
    return len(nuevos)


def registrar_predicciones(partidos, ruta):
    """Una fila por partido y mercado del MODELO (Ganador, Total/Games, Spread, Breaks), registrada antes del juego
    (ventana de HORAS_REGISTRO). Mide al modelo contra la realidad aunque no haya cuota ni pick."""
    cols = ["registrado", "liga", "id", "fecha", "home", "away", "mercado", "lado", "p_modelo", "valor_modelo", "linea",
            "p_mercado", "cuota", "validacion"]
    existentes = set()
    if os.path.exists(ruta):
        with _io.open(ruta, encoding="utf-8-sig", newline="") as f:
            existentes = {(r["liga"], r["id"], r["mercado"].split()[0]) for r in csv.DictReader(f)}
    ahora = _ahora_utc(); nuevos = []
    for p in partidos:
        m = p.get("modelo")
        if not m or p.get("pretemporada") or not _cerca(p) or _ya_empezo(p):
            continue
        if "if necessary" in ((p.get("nota") or "") + " " + (p.get("serie") or "")).lower():
            continue
        q = p.get("cuotas") or {}; val = p.get("validacion") or {}
        mk = {x["mercado"].split()[0] + "|" + x["lado"]: x for x in p.get("mercados") or []}
        mk_nombre = {x["mercado"] + "|" + x["lado"]: x for x in p.get("mercados") or []}
        def fila(mercado, lado, pm, vm=None, linea=None):
            base = mercado.split()[0]
            x = (mk_nombre.get(mercado + "|" + lado) or {}) if base in ("Carreras", "Goles") else (mk.get(base + "|" + lado) or {})
            nuevos.append({"registrado": ahora, "liga": p["liga"], "id": p["id"], "fecha": p["fecha"], "home": p["home"]["nombre"],
                           "away": p["away"]["nombre"], "mercado": mercado, "lado": lado, "p_modelo": "" if pm is None else round(pm, 4),
                           "valor_modelo": "" if vm is None else round(vm, 3), "linea": "" if linea is None else linea,
                           "p_mercado": x.get("p_mercado", ""), "cuota": x.get("cuota", ""), "validacion": val.get(base if base != "Games" else "Total", "")})
        if (p["liga"], p["id"], "Ganador") not in existentes and m.get("p_home") is not None:
            lados = {k[2:]: m[k] for k in ("p_home", "p_draw", "p_away") if m.get(k) is not None}
            top = _lado_fav(lados); fila("Ganador", top, lados[top])
        if m.get("p_over") is not None and m.get("linea_total") is not None:
            nom = "Games" if p["tipo"] == "tenis" else "Total"
            if (p["liga"], p["id"], nom) not in existentes:
                fila("%s %s" % (nom, m["linea_total"]), "over" if m["p_over"] >= 0.5 else "under",
                     m["p_over"] if m["p_over"] >= 0.5 else 1 - m["p_over"], vm=m.get("total"), linea=m["linea_total"])   # vm = total esperado del modelo
        sp = m.get("spread")
        if sp and sp.get("linea_home") is not None and (p["liga"], p["id"], "Spread") not in existentes:
            fila("Spread %+g" % sp["linea_home"], "home" if sp["p_home"] >= 0.5 else "away",
                 sp["p_home"] if sp["p_home"] >= 0.5 else sp["p_away"], linea=sp["linea_home"] if sp["p_home"] >= 0.5 else -sp["linea_home"])
        te_ = m.get("totales_equipo") or {}
        if te_.get("linea_home") is not None and (p["liga"], p["id"], te_["prefijo"]) not in existentes:
            for ld_e, nom_e in (("home", "local"), ("away", "visita")):
                po = te_.get("p_over_" + ld_e); L = te_.get("linea_" + ld_e)
                if po is None or L is None:
                    continue
                fila("%s %s %s" % (te_["prefijo"], nom_e, L), "over" if po >= 0.5 else "under", po if po >= 0.5 else 1 - po,
                     vm=te_.get("x_" + ld_e), linea=L)
        if p["tipo"] == "tenis" and (p["liga"], p["id"], "Breaks") not in existentes:
            for nom, v in m.get("extra") or []:
                if nom == "Breaks esperados" and isinstance(v, (int, float)):
                    fila("Breaks", "total", None, vm=float(v))
    if nuevos:
        nuevo = not os.path.exists(ruta)
        with _io.open(ruta, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            if nuevo: w.writeheader()
            w.writerows(nuevos)
    return len(nuevos)


# ================================================================== main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=3)
    ap.add_argument("--ligas", help="lista separada por comas (default: todas)")
    ap.add_argument("--sin-contexto", action="store_true")
    ap.add_argument("--entrada", help="usa un proximos_espn.json ya bajado (no llama a ESPN)")
    ap.add_argument("--salida", default=os.path.join(BASE, "salida"))
    ap.add_argument("--umbral", type=float, default=UMBRAL_EDGE)
    a = ap.parse_args()

    if a.entrada:
        with _io.open(a.entrada, encoding="utf-8") as f:
            crudo = json.load(f)
        juegos = crudo["partidos"]
        cargar_calendario(crudo.get("calendario"))
        print("Usando %d partidos de %s (generado %s)" % (len(juegos), a.entrada, crudo.get("generado")))
    else:
        ligas = [x.strip() for x in a.ligas.split(",")] if a.ligas else RP.DEFAULT + PB.DEFAULT + PH.DEFAULT
        print("1/3  Partidos por jugar (ESPN), proximos %d dia(s):" % a.dias)
        juegos = RP.recolectar([x for x in ligas if x not in PB.DEFAULT and x not in PH.DEFAULT], a.dias, not a.sin_contexto)
        extra = [x for x in ligas if x in PB.DEFAULT]
        if extra:
            print("     NPB, KBO y ligas de invierno (MLB Stats API / koreabaseball.com, sin cuotas):")
            juegos += PB.recolectar(extra, a.dias)
        extra_h = [x for x in ligas if x in PH.DEFAULT]
        if extra_h:
            print("     SHL, Liiga, AHL y DEL (calendarios oficiales de cada liga):")
            juegos += PH.recolectar(extra_h, a.dias)
        cargar_calendario(RP.CALENDARIO)
        print("     calendario (ayer en adelante, para descanso): %d partidos" % len(RP.CALENDARIO))
        try:
            CLIMA.agregar(juegos, DEPORTE)
            CLIMA.agregar_mlb(juegos)
        except Exception as e:
            print("     clima: omitido (%s)" % str(e)[:80])
        RP.guardar(juegos)
    if not juegos:
        print("::warning::No hay partidos por jugar en ese rango (o ESPN no respondio). Se conserva el proximos.json anterior.")
        print("No hay partidos por jugar en ese rango."); return

    print("\n2/3  Prediciendo con tus modelos ...")
    cache = Cache()
    partidos, sin = predecir_juegos(juegos, cache, a.umbral)

    print("3/3  Escribiendo salida ...")
    os.makedirs(a.salida, exist_ok=True)
    data = {"generado": dt.datetime.now().isoformat(timespec="seconds"), "tz": TZ, "umbral_edge": a.umbral,
            "ficha": 2,
            "partidos": partidos, "sin_modelo": sin, "avisos": cache.avisos}
    rj = os.path.join(a.salida, "proximos.json")
    with _io.open(rj, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    rh = os.path.join(a.salida, "plataforma_draft.html")
    with _io.open(rh, "w", encoding="utf-8") as f:
        f.write(PAG.render(data))
    nuevos = registrar(partidos, os.path.join(a.salida, "historial_picks.csv"))
    npred = registrar_predicciones(partidos, os.path.join(a.salida, "historial_predicciones.csv"))

    con = [p for p in partidos if p["modelo"]]
    val = [p for p in partidos if p["valor"]]
    niv = {}
    for p in partidos:
        for k in p.get("picks") or []:
            niv[k["nivel"]] = niv.get(k["nivel"], 0) + 1
    ev_src, gen = sharp.cargar(os.path.join(BASE, "salida", "cuotas_casas.json"))
    print("\nPICKS por capas: %s | precios multi-casa: %s" % (
        ", ".join("%s %d" % (k, niv.get(k, 0)) for k in ("premium", "pick", "lean", "revisar", "pasar")),
        ("%d eventos (foto %s)" % (len(ev_src), gen)) if ev_src else "NO (solo ESPN: el nivel maximo es lean hasta que corra recolectar_cuotas.py)"))
    for p in partidos:
        for k in p.get("picks") or []:
            if k["nivel"] in ("premium", "pick"):
                print("  %-7s %5.1f pts %s %s | %s @ %s | %s %s a %s (%s) modelo %.1f%% %s stake %gu  senales %s%s" % (
                    k["nivel"].upper(), k["puntaje"], p["fecha"], p["hora"], p["away"]["nombre"], p["home"]["nombre"], k["mercado"], k["texto"],
                    k["cuota"] if k["cuota"] is not None else ("min %.2f" % k["cuota_min"]), k["casa"] or "-", 100 * k["p_modelo"],
                    ("EV %+.1f%%" % (100 * k["ev"])) if k["ev"] is not None else "", k["stake"],
                    " ".join("%s=%s" % (a, b) for a, b in k["senales"].items() if b is not None),
                    ("  [" + "; ".join(k["razones"]) + "]") if k["razones"] else ""))
    print("\n%d partidos: %d con prediccion, %d sin modelo, %d con VALOR (edge >= %d%%)."
          % (len(partidos), len(con), len(partidos) - len(con), len(val), int(a.umbral * 100)))
    if val:
        print("  (el detalle de VALOR esta en su apartado: python utilidades\\ver_predicciones.py --valor)")
    if cache.avisos:
        print("\nAvisos:"); [print("  -", x) for x in cache.avisos]
    if sin:
        print("\nSin prediccion (%d):" % len(sin)); [print("  -", x) for x in sin[:25]]
        if len(sin) > 25: print("  ... y %d mas" % (len(sin) - 25))
    print("\nPicks nuevos registrados en historial_picks.csv: %d | predicciones del modelo registradas: %d" % (nuevos, npred))
    print("Abre:  %s" % rh)


if __name__ == "__main__":
    main()
