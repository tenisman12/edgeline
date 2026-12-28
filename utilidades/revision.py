# -*- coding: utf-8 -*-
"""
utilidades/revision.py - CHEQUEO DE INTEGRIDAD. Falla fuerte cuando algo no cuadra.

Por que existe: el 6-oct-2026 aparecieron siete defectos en una sola noche y NINGUNO aviso. Cada uno estuvo
dando cifras equivocadas durante dias con cara de correctas:
  1. nfl y nba se validaban mezcladas con NCAAF y NCAA basquet (faltaba la clave de liga en el validador):
     el total de NBA aparecia con +50.4% de skill y vale +0.4%.
  2. La copia local de datos tenia 689 juegos de KBO de los 4,377 reales: una medicion entera invalida.
  3. Sin "semillas.py mezclar" falta kbo_lanzadores.csv y el ganador de KBO cae de z 3.68 a 1.82.
  4. La subida a main fallaba callada y las predicciones no llegaban al repo.
  5. Los mercados mas fuertes (breaks de ATP) no tenian cuotas y por eso no generaban picks.
  6. El futbol europeo quedo atascado 16 dias sin que nada lo reportara.
  7. Un parche borro 124 lineas de otra sesion, entre ellas el bloqueo por descalibracion.
Este script existe para que eso no vuelva a pasar en silencio.

Codigos de salida: 0 todo bien o solo avisos; 1 hay ERRORES. En el workflow va SIN continue-on-error, para que
la corrida se ponga roja.

    python utilidades\\revision.py
    python utilidades\\revision.py --solo datos        (solo el bloque de datos)
    python utilidades\\revision.py --avisos-como-error (los WARN tambien fallan)
Solo stdlib.
"""
import argparse, csv, io, json, math, os, re, sys, datetime as dt
from collections import Counter, defaultdict

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Meses (inicio, fin) en que cada liga juega. Fuera de su temporada no se revisa el atraso.
# fin < inicio significa que cruza el anio (la NBA va de octubre a junio).
TEMPORADA = {
    "mlb": (3, 11), "npb": (3, 11), "kbo": (3, 11),
    "lmp": (10, 2), "lvbp": (10, 2), "lidom": (10, 2), "abl": (11, 2),
    "nhl": (10, 6), "nba": (10, 6), "ncaamb": (11, 4),
    "shl": (9, 4), "liiga": (9, 4), "ahl": (10, 6), "del": (9, 4),
    "nfl": (9, 2), "ncaafb": (8, 1),
    "premier": (8, 5), "laliga": (8, 5), "seriea": (8, 5), "bundesliga": (8, 5),
    "ligue1": (8, 5), "ligamx": (7, 5), "mls": (2, 12), "champions": (9, 5),
}
# Ultimo juego verificado de una temporada que ya termino antes de cerrar su ventana de TEMPORADA. Si el ultimo juego en
# los datos llega a esa fecha, el atraso no se revisa hasta que abra la ventana siguiente (la fecha queda atras sola).
# La ventana de MLB/NPB cierra en noviembre porque el Juego 7 puede caer el 31-oct o el 1-nov; el 1-nov-2026 el chequeo
# se puso en rojo con 4 dias "de atraso" cuando las dos series ya habian terminado.
FIN_VERIFICADO = {
    "mlb": "2026-10-28",     # Serie Mundial: Brewers 4-1 a los Rays en el Juego 5 (SI / AP, 28-oct-2026)
    "npb": "2026-10-28",     # Serie de Japon: SoftBank barre 4-0 a DeNA (CubaHeadlines, 28-oct-2026)
    "kbo": "2026-11-08",     # Serie de Corea: Samsung 12-1 a KT en el Juego 5, serie 4-1 (Korea Times / Yonhap, 8-nov-2026)
}
# Dias de atraso tolerados dentro de temporada. Las ligas que juegan a diario toleran menos.
ATRASO = defaultdict(lambda: 10, {
    "mlb": 3, "npb": 3, "kbo": 3, "nhl": 3, "nba": 3, "ncaamb": 5,
    "shl": 7, "liiga": 7, "ahl": 5, "del": 7,       # pausas por selecciones en Europa; la AHL juega sobre todo en fin de semana
    "nfl": 9, "ncaafb": 9,            # juegan una vez por semana
    # Ligas europeas: 25 dias. El paron internacional de septiembre de 2026 duro TRES SEMANAS (21-sep a 9-oct:
    # ultima jornada 19-20 de septiembre, vuelven el 10-11 de octubre) porque la final del Mundial fue el 19 de
    # julio y la FIFA paso de cinco ventanas a cuatro, con cuatro partidos por ventana. Con el tope de 9 dias,
    # el chequeo marcaba las cinco ligas como atrasadas el 6-oct-2026 cuando simplemente no habia partidos.
    # 25 = 19 dias de paron + unos dias de retraso de publicacion de football-data.co.uk.
    "premier": 25, "laliga": 25, "seriea": 25, "bundesliga": 25, "ligue1": 25,
    # Liga MX tambien para en fecha FIFA: ultimo juego 28-sep-2026, vuelve el 9-oct (ESPN: Puebla-Leon), 11 dias sin
    # partidos; mas 2-4 dias que tarda football-data.co.uk en subir /new/MEX.csv. Con 12 el chequeo se puso en rojo el
    # 11-oct-2026 sin que faltara nada. 16 = paron de 11 dias + retraso de publicacion.
    "ligamx": 16, "mls": 12,
    # Champions 2026-27: jornada 1 el 8-10 de septiembre y jornada 2 hasta el 13-15 de octubre (33 dias, por el paron
    # de tres semanas de septiembre). Con 25 el chequeo se pondria en rojo entre jornadas sin que faltara nada.
    "champions": 40,
})
ARCHIVOS = {"beisbol.csv": ("mlb", "npb", "kbo", "lmp", "lvbp", "lidom", "abl"),
            "nba.csv": ("nba", "ncaamb"), "americano.csv": ("nfl", "ncaafb"),
            "hockey.csv": ("nhl", "shl", "liiga", "ahl", "del"),
            "futbol.csv": ("premier", "laliga", "seriea", "bundesliga", "ligue1", "ligamx", "mls", "champions")}
# Rango plausible del MAE de la linea base del total, por liga. Fuera de esto la base esta mezclada o rota.
# (el defecto 1 se delataba con un MAE base de 29.3 en NBA, imposible para una liga sola)
MAE_BASE = {"beisbol_mlb": (3.0, 5.0), "beisbol_npb": (2.5, 4.5), "beisbol_kbo": (3.0, 5.5),
            "beisbol_lmp": (2.5, 4.5), "nba": (14.0, 22.0), "ncaamb": (12.0, 20.0),
            "nfl": (9.0, 15.0), "ncaafb": (11.0, 18.0), "hockey": (1.5, 3.0),
            "hockey_shl": (1.5, 3.0), "hockey_liiga": (1.5, 3.0), "hockey_ahl": (1.5, 3.0), "hockey_del": (1.5, 3.0)}
# Juegos que debe tener cada liga como piso (defecto 2: la copia local tenia 689 de KBO de 4,377).
PISO_JUEGOS = {"mlb": 9000, "npb": 4000, "kbo": 4000, "nhl": 4000, "nba": 5000, "ncaamb": 18000,
               "nfl": 1400, "ncaafb": 4000, "lmp": 1700, "lvbp": 1200, "lidom": 800, "abl": 600,
               "premier": 1900, "laliga": 1900, "seriea": 1900, "bundesliga": 1500, "ligue1": 1700,
               "ligamx": 1900, "mls": 2900}
INVENTARIO = os.path.join(REPO, "salida", "inventario_datos.json")

# CONDICIONES CONOCIDAS. Un chequeo que SIEMPRE sale en rojo ensena a ignorarlo: a los tres dias nadie
# distingue "lo de siempre" de "se rompio algo nuevo". Lo que ya esta diagnosticado y ya tiene su manejo baja
# a aviso y NO pone la corrida en rojo, pero se sigue imprimiendo en su propia seccion para que no se olvide.
# Cada entrada caduca: pasada la fecha vuelve a ser ERROR, asi nada queda silenciado para siempre.
#   (bloque, fragmento que debe aparecer en el mensaje, motivo, revisar a partir de)
# Las de totales pasaron del 31-dic-2026 al 31-ene-2027 (28-dic-2026): siguen bloqueadas por descalibrados() y desde el 27-dic la
# probabilidad publicada de esos totales sale de la casa. Falta decidir si se retiran o se les corrige el sesgo.
CONOCIDOS = [
    ("cuotas", "NPB",
     "The Odds API dejo de listar beisbol NPB al terminar la temporada regular (en salida/cuotas_sharp_2026.csv hay NPB "
     "del 2 al 8-oct y ninguna fila desde el 9-oct, cuando empezo la Climax Series) y ESPN no publica cuotas de NPB. "
     "No es defecto del codigo: en postemporada de NPB no hay precio; hace falta otra fuente.",
     "2026-11-10"),
    ("cuotas", "AHL",
     "The Odds API cubre poco la AHL: la foto del 10-oct-2026 04:33Z trajo 3 eventos AHL (de 13 partidos del dia) y solo de "
     "casas europeas sin Pinnacle. No es defecto del codigo; hace falta otra fuente de precio para la AHL.",
     "2026-11-15"),
    ("cuotas", "DEL",
     "La DEL no esta en The Odds API (lista de deportes verificada el 9-oct-2026). Hace falta otra fuente de precio. "
     "Renovado el 11-dic-2026: seguia igual (0 de 6 con cuota) y el rojo diario solo llenaba el correo; sin precio no hay pick.",
     "2027-01-31"),
    ("calibracion", "NCAAFB Total",
     "Ya esta bloqueado en vivo por descalibrados() en picks_del_dia.py, asi que no puede generar pick. "
     "Decidir antes de esa fecha: retirar el mercado o corregirle el sesgo. (Paso del 15 al 31-dic el 11-dic-2026 "
     "para no volver a llenar el correo a media semana; la decision sigue pendiente.)",
     "2027-01-31"),
    ("calibracion", "NBA Total",
     "Salio el 23-nov-2026 (prometio 60.5 %, acerto 48.4 %, n 248, z -3.90). Causa probable: del 20-oct al 23-nov el modelo de "
     "NBA predijo con datos hasta el 13-jun-2026 (stats.nba no responde desde Actions; ningun juego 2026-27 en datos/nba.csv), "
     "asi que sus totales usaban el ritmo y la ofensiva de la temporada pasada. Desde el 23-nov ESPN llena la temporada. "
     "descalibrados() lo bloquea mientras el historial no mejore. Revisar en esa fecha con filas nuevas.",
     "2027-01-31"),
    ("calibracion", "NCAAMB Total",
     "Detectado el 23-nov-2026 en vivo: prometio 58.8 % y acerto 46.3 % (n 136, z -2.97). Ya esta bloqueado por "
     "descalibrados() en picks_del_dia.py (mismo criterio: n >= 30, brecha >= 10 % y z >= 2), asi que no genera pick; "
     "la lectura del modelo se sigue mostrando. Decidir antes de esa fecha: medirlo contra la linea de cierre o corregirle el sesgo.",
     "2027-01-31"),
    ("calibracion", "NFL Total",
     "Medido contra la linea de cierre el 18-oct-2026 (utilidades/medir_total_nfl_cierre.py, 2018-2026, n 2,281): elige el "
     "lado correcto 49.8 % (z -0.19) y promete 58.9 %. Quedo sin_validar en plataforma.CONTRA_CIERRE_NO: no genera pick "
     "(decidir_v2 le da peso 0 al modelo) y ademas lo bloquea descalibrados(). La lectura del modelo se sigue mostrando. "
     "Decidir antes de esa fecha: dejarlo solo como lectura o rehacer el modelo del total.",
     "2027-01-31"),
    ("calibracion", "SERIEA Total",
     "Salio el 11-dic-2026: prometio 59.0 % y acerto 46.7 % (n 90, z -2.38). descalibrados() en picks_del_dia.py ya lo "
     "bloquea con el mismo criterio, asi que no genera pick; la lectura del modelo se sigue mostrando. Revisar en esa fecha "
     "con filas nuevas: si sigue, medirlo contra la linea de cierre o corregirle el sesgo.",
     "2027-01-31"),
    ("calibracion", "NFL Ganador",
     "Causa medida el 18-oct-2026 (utilidades/medir_capa_nfl_ganador.py, walk-forward 2019-2026, n 2,039): la capa L5 + EPA "
     "sobre la p ya calibrada la inflaba (promete 70.6 %, acierta 64.8 %, z -6.00); sin capa promete 64.3 % y acierta 63.6 % "
     "(z -0.66). Desde el 18-oct la capa es contexto (plataforma.CAPA_NFL_ACTIVA = False). Las 40 filas en vivo se registraron "
     "con la capa; descalibrados() bloquea el pick mientras el historial no se corrija. Si despues de esa fecha sigue en rojo con "
     "filas nuevas, el problema es otro.",
     "2026-11-30"),
]

VENTANA_CUOTAS = 24     # horas hacia adelante en las que se exige precio
# Ligas cuyas casas publican la linea mas tarde. Liiga (16-oct-2026, salida/cuotas_sharp_2026.csv, n 19 eventos): la
# primera foto con precio llega con mediana 29.1 h antes del inicio, 32 % llega a menos de 21 h y la mas tardia a 9.4 h.
# Con 24 h la corrida de las 17:09Z marco 1 de 7 a las 21 h del inicio; a 9 h todas tenian precio.
VENTANA_LIGA = {"liiga": 9}
# Tenis: las rondas de clasificacion no las cotiza The Odds API. En 6 fotos de proximos.json del 6 al 16-oct-2026 hubo
# 104 partidos de qualy y 0 con cuota. No generan pick (sin precio no hay pick); se cuentan aparte para no tapar un
# fallo real del cuadro principal.
RONDAS_SIN_PRECIO = ("qualif",)

ERR, WARN, CONOC = [], [], []


def _conocido(bloque, msg):
    """(motivo, revisar) si la condicion esta reconocida y aun no caduca."""
    hoy = _hoy().isoformat()
    for b, frag, motivo, revisar in CONOCIDOS:
        if b == bloque and frag in msg and hoy < revisar:
            return motivo, revisar
    return None


def err(bloque, msg):
    c = _conocido(bloque, msg)
    if c:
        CONOC.append((bloque, msg, c[0], c[1])); print("  CONOCIDO [%s] %s" % (bloque, msg))
        return
    ERR.append((bloque, msg)); print("  ERROR  [%s] %s" % (bloque, msg))


def warn(bloque, msg):
    WARN.append((bloque, msg)); print("  aviso  [%s] %s" % (bloque, msg))


def ok(bloque, msg):
    print("  ok     [%s] %s" % (bloque, msg))


def _hoy():
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=-6)).date()


def _en_temporada(liga, hoy):
    r = TEMPORADA.get(liga)
    if not r:
        return True
    ini, fin = r
    m = hoy.month
    return (ini <= m <= fin) if ini <= fin else (m >= ini or m <= fin)


def _inicio_temporada(liga, hoy):
    """Fecha en que se abrio la ventana de temporada vigente. None si la liga no tiene ventana."""
    r = TEMPORADA.get(liga)
    if not r:
        return None
    ini = r[0]
    return dt.date(hoy.year if hoy.month >= ini else hoy.year - 1, ini, 1)


DIAS_ARRANQUE = 45   # margen desde que abre la ventana: muchas ligas empiezan a jugar semanas despues


def _cargar(nombre):
    try:
        with io.open(os.path.join(BASE, "salida", nombre), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


# ----------------------------------------------------------------------------- 1. DATOS
ACTUAL = {}            # liga -> {"juegos", "ultimo"}; lo llena revisar_datos y lo lee utilidades/diagnostico_lectura.py
POR_PARTIDO = defaultdict(list)      # (liga, id) -> fallas de integridad de sus equipos; lo llena revisar_integridad


def revisar_datos(guardar=True):
    print("\n1. DATOS: conteo por liga, atraso dentro de temporada y caidas respecto a la corrida anterior")
    hoy = _hoy()
    prev = {}
    if os.path.exists(INVENTARIO):
        try:
            with io.open(INVENTARIO, encoding="utf-8") as f:
                prev = (json.load(f) or {}).get("ligas") or {}
        except Exception:
            prev = {}
    actual = {}
    for arch, ligas in ARCHIVOS.items():
        ruta = os.path.join(BASE, "datos", arch)
        if not os.path.exists(ruta):
            err("datos", "falta %s" % arch); continue
        n = Counter(); ult = defaultdict(str); vistos = set()
        with io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f):
                lg = (r.get("league") or "").lower()
                pk = str(r.get("gamePk") or r.get("game_id") or r.get("id") or "")
                k = (lg, pk)
                if k in vistos:
                    continue
                vistos.add(k); n[lg] += 1
                d = (r.get("game_date") or "")[:10]
                if d > ult[lg]:
                    ult[lg] = d
        for lg in ligas:
            if lg in FUENTE_EXTRA:
                ex = _filas_extra(lg)
                n[lg] = len({x[3] for x in ex}); ult[lg] = max((x[1] for x in ex), default="")
            c = n.get(lg, 0)
            actual[lg] = {"juegos": c, "ultimo": ult.get(lg, "")}
            if c == 0:
                warn("datos", "%s: sin ningun juego en %s" % (lg.upper(), FUENTE_EXTRA.get(lg, arch))); continue
            piso = PISO_JUEGOS.get(lg)
            if piso and c < piso:
                err("datos", "%s: %d juegos, por debajo del piso de %d (datos incompletos)" % (lg.upper(), c, piso))
            antes = (prev.get(lg) or {}).get("juegos")
            if antes and c < antes * 0.98:
                err("datos", "%s: bajo de %d a %d juegos respecto a la corrida anterior" % (lg.upper(), antes, c))
            u = ult.get(lg) or ""
            if u and _en_temporada(lg, hoy):
                try:
                    fu = dt.date.fromisoformat(u)
                except ValueError:
                    fu = None
                ini = _inicio_temporada(lg, hoy)
                if fu is not None:
                    if ini and fu < ini:
                        # no hay NINGUN juego de la temporada vigente: normal si acaba de abrir la ventana
                        # (la NBA abre en octubre y arranca el 21; las invernales abren en octubre y empiezan
                        # a mediados de mes), y problema si ya paso mas de mes y medio.
                        d_ini = (hoy - ini).days
                        if d_ini > DIAS_ARRANQUE:
                            err("datos", "%s: ningun juego de la temporada que abrio el %s (hace %d dias); "
                                         "el ultimo es del %s. El colector de esa liga no esta trayendo nada." % (
                                             lg.upper(), ini.isoformat(), d_ini, u))
                        else:
                            ok("datos", "%s: temporada recien abierta (%s), aun sin juegos. Normal." % (lg.upper(), ini.isoformat()))
                    elif lg in FIN_VERIFICADO and ini and ini <= dt.date.fromisoformat(FIN_VERIFICADO[lg]) <= fu:
                        ok("datos", "%s: temporada terminada el %s (verificado); ultimo juego en tus datos %s. Normal." % (
                            lg.upper(), FIN_VERIFICADO[lg], u))
                    else:
                        dias = (hoy - fu).days
                        if dias > ATRASO[lg]:
                            err("datos", "%s esta jugando y su ultimo juego es del %s (%d dias de atraso, tope %d)" % (
                                lg.upper(), u, dias, ATRASO[lg]))
    ACTUAL.update(actual)
    if not ERR:
        ok("datos", "%d ligas con conteo y frescura dentro de lo esperado" % len(actual))
    else:
        print("         Para refrescar datos/ desde la rama 'datos':")
        print("           Windows:  git fetch origin datos")
        print("                     git archive --format=zip --output=\"$env:TEMP\\datos.zip\" FETCH_HEAD datos")
        print("                     Expand-Archive -Path \"$env:TEMP\\datos.zip\" -DestinationPath . -Force")
        print("                     python utilidades\\semillas.py mezclar")
        print("           Linux:    git fetch origin datos && git archive FETCH_HEAD datos | tar -x && "
              "python utilidades/semillas.py mezclar")
        print("         (el tar.exe de Windows no lee bien la tuberia de git archive: usa el zip)")
    if not guardar:        # el diagnostico corre antes: si guardara, la revision final ya no veria una caida
        return
    try:
        os.makedirs(os.path.dirname(INVENTARIO), exist_ok=True)
        with io.open(INVENTARIO, "w", encoding="utf-8") as f:
            json.dump({"generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "ligas": actual}, f, ensure_ascii=False, indent=1)
    except Exception as e:
        warn("datos", "no se pudo escribir el inventario (%s)" % str(e)[:60])


# ----------------------------------------------------------------------------- 2. CAPAS CON ARCHIVO PROPIO
def revisar_capas():
    print("\n2. CAPAS: que las ligas con capa de abridores tengan su archivo de lanzadores")
    sys.path.insert(0, REPO)
    try:
        from nucleo import abridores as AB
    except Exception as e:
        warn("capas", "no se pudo importar nucleo.abridores (%s)" % str(e)[:60]); return
    for lg in ("kbo", "npb", "lmp"):
        try:
            aplica = AB.aplica(lg)
        except Exception:
            aplica = False
        if not aplica:
            continue
        filas = len(AB._filas(BASE, lg))
        if filas == 0:
            err("capas", "%s aplica la capa de abridores y su archivo esta vacio o no existe (%s). "
                         "Falta correr: python utilidades/semillas.py mezclar" % (lg.upper(), AB._ruta(BASE, lg)))
        else:
            ok("capas", "%s: %d filas de lanzadores" % (lg.upper(), filas))


# ----------------------------------------------------------------------------- 3. VALIDACION COHERENTE
def revisar_validacion():
    print("\n3. VALIDACION: que el n no supere los partidos de la liga y que el MAE base sea plausible")
    vm = _cargar("validacion_mercados.json")
    if not vm:
        warn("validacion", "no existe salida/validacion_mercados.json"); return
    inv = {}
    if os.path.exists(INVENTARIO):
        try:
            with io.open(INVENTARIO, encoding="utf-8") as f:
                inv = (json.load(f) or {}).get("ligas") or {}
        except Exception:
            inv = {}
    liga_de = {"beisbol_mlb": "mlb", "beisbol_npb": "npb", "beisbol_kbo": "kbo", "beisbol_lmp": "lmp",
               "hockey": "nhl", "hockey_shl": "shl", "hockey_liiga": "liiga", "hockey_ahl": "ahl", "hockey_del": "del", "nba": "nba", "ncaamb": "ncaamb", "nfl": "nfl", "ncaafb": "ncaafb"}
    for dep, mk in (vm.get("deportes") or {}).items():
        lg = liga_de.get(dep)
        tot = (inv.get(lg) or {}).get("juegos") if lg else None
        g = mk.get("Ganador") or {}
        n = g.get("n")
        if tot and n and n > tot:
            err("validacion", "%s: el Ganador se midio con n=%d y la liga solo tiene %d juegos. Dos causas posibles: "
                              "(a) el validador esta mezclando dos ligas del mismo archivo porque le falta la clave "
                              "'liga' en CFG, o (b) datos/ esta incompleto y la validacion es de otra corrida con mas "
                              "datos. Revisa primero los errores del bloque 1." % (dep, n, tot))
        elif tot and n:
            ok("validacion", "%s: n=%d de %d juegos de la liga" % (dep, n, tot))
        rango = MAE_BASE.get(dep)
        te = mk.get("Total esperado") or {}
        base = te.get("base")
        if rango and base is not None and not (rango[0] <= base <= rango[1]):
            err("validacion", "%s: el MAE base del total es %.2f, fuera del rango plausible %.1f-%.1f. "
                              "Base mezclada o rota: el skill de ese mercado no es comparable." % (dep, base, rango[0], rango[1]))


# ----------------------------------------------------------------------------- 4. COBERTURA DE CUOTAS
def _apellido(nombre):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(nombre or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z ]", " ", s).split()
    return s[-1] if s else ""


def _apellidos(p):
    out = set()
    for lado in ("home", "away"):
        v = p.get(lado)
        a = _apellido(v.get("nombre") if isinstance(v, dict) else v)
        if a:
            out.add(a)
    return out


def _apellidos_api():
    """liga (atp/wta) -> apellidos de los jugadores con evento en la foto mas reciente de The Odds API."""
    out = defaultdict(set)
    foto = _cargar("cuotas_casas.json") or {}
    for e in foto.get("eventos") or []:
        s = str(e.get("sport") or "")
        lg = "atp" if s.startswith("tennis_atp") else "wta" if s.startswith("tennis_wta") else None
        if lg:
            for k in ("home_team", "away_team"):
                a = _apellido(e.get(k))
                if a:
                    out[lg].add(a)
    return out


def _foto_vieja(horas=24):
    """True si The Odds API lleva mas de 'horas' sin dar una foto. Del 19 al 28-dic-2026 respondio 401 y nadie se entero: ESPN
    tapaba el hueco en NFL, NBA y NHL, y AHL, SHL, Liiga y casi todo NCAAMB se quedaron sin precio."""
    gen = (_cargar("cuotas_casas.json") or {}).get("generado") or ""
    try:
        edad = (dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.datetime.fromisoformat(gen[:19])).total_seconds() / 3600.0
    except ValueError:
        return False
    if edad <= horas:
        ok("cuotas", "The Odds API: foto de hace %.1f h" % edad); return False
    # 28-dic-2026 (Alejandro ya no la paga): nota, sin poner la corrida en rojo ni pedir la llave.
    ok("cuotas", "The Odds API sin fotos desde %s (servicio dado de baja): AHL, SHL y Liiga sin momio automatico" % gen[:10])
    return True


def revisar_cuotas():
    print("\n4. CUOTAS: que los mercados publicables tengan precio en los partidos del dia")
    prx = _cargar("proximos.json")
    if not prx:
        warn("cuotas", "no existe salida/proximos.json"); return
    foto_vieja = _foto_vieja()
    # Solo cuentan los partidos que empiezan en las proximas VENTANA_CUOTAS horas: las casas publican la linea de muchos
    # partidos (NHL, KBO) apenas la vispera, asi que exigir precio a todo lo de manana marcaba error a una hora en que
    # nadie tiene linea todavia (9-oct-2026: 14 de 18 de NHL eran del dia siguiente y ninguna casa los listaba).
    # Pretemporada fuera (no genera picks, regla 6). Hay precio si lo trae ESPN o cualquier casa de The Odds API
    # (picks[].cuota), que es la que usan NPB, KBO y tenis.
    ahora = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(hours=-6)
    por = defaultdict(lambda: [0, 0])
    qualy = defaultdict(int)
    torneos = defaultdict(lambda: [0, 0, set()])     # (liga, torneo) -> [partidos, con cuota, apellidos]
    for p in prx.get("partidos") or []:
        if p.get("pretemporada"):
            continue
        try:
            ini = dt.datetime.fromisoformat("%s %s" % (p.get("fecha"), (p.get("hora") or "12:00")[:5]))
        except ValueError:
            continue
        if not (ahora <= ini <= ahora + dt.timedelta(hours=VENTANA_LIGA.get(p.get("liga"), VENTANA_CUOTAS))):
            continue
        if any(r in str(p.get("ronda") or "").lower() for r in RONDAS_SIN_PRECIO):
            qualy[p.get("liga")] += 1
            continue
        val = p.get("validacion") or {}
        if val.get("Ganador") != "publicable":
            continue
        q = p.get("cuotas") or {}
        a = por[p.get("liga")]
        a[0] += 1
        casas = any(k.get("cuota") is not None for k in (p.get("picks") or []) if k.get("mercado") == "Ganador")
        con = (q.get("ml_home") is not None and q.get("ml_away") is not None) or casas
        if con:
            a[1] += 1
        if p.get("liga") in ("atp", "wta"):
            t = torneos[(p.get("liga"), p.get("torneo") or "sin torneo")]
            t[0] += 1; t[1] += 1 if con else 0
            t[2].update(_apellidos(p))
    for lg, n in sorted(qualy.items()):
        ok("cuotas", "%s: %d partidos de clasificacion sin contar (The Odds API no cotiza qualy)" % (lg.upper(), n))
    # Tenis: torneo sin ninguna cuota. Si ninguno de sus jugadores aparece en la foto de The Odds API, la API no lista ese
    # torneo (18-oct-2026: Bruselas, Almaty y Lyon, ATP 250; en salida/cuotas_sharp_2026.csv del 2 al 18-oct solo hay
    # China Open, Japan Open, Shanghai y Wuhan). Va aparte como aviso y no cuenta en el porcentaje de la liga. Si alguno de
    # sus jugadores SI esta en la foto, el precio existe y no se caso: eso sigue contando y marca ERROR.
    en_api = _apellidos_api()
    for (lg, tor), (n, con, ap) in sorted(torneos.items()):
        if con == 0 and not (ap & en_api.get(lg, set())):
            por[lg][0] -= n
            warn("cuotas", "%s %s: %d partidos sin cuota; The Odds API no lista este torneo (ninguno de sus jugadores esta "
                           "en la foto). Sin precio no hay pick." % (lg.upper(), tor, n))
    # LMP (18-oct-2026, Alejandro: "busca cuotas para lmp"): The Odds API no la cubre. Se revisa aunque el ganador no sea
    # publicable: sin precio no hay pick ni de total.
    lmp = [p for p in prx.get("partidos") or [] if p.get("liga") == "lmp"]
    lmp_24 = []
    for p in lmp:
        try:
            ini = dt.datetime.fromisoformat("%s %s" % (p.get("fecha"), (p.get("hora") or "12:00")[:5]))
        except ValueError:
            continue
        if ahora <= ini <= ahora + dt.timedelta(hours=VENTANA_CUOTAS):
            lmp_24.append(p)
    if lmp_24:
        con_lmp = sum(1 for p in lmp_24 if p.get("mercados") or (p.get("cuotas") or {}).get("ml_home") is not None)
        # 11-dic-2026 (Alejandro: "quita esos secretos, ya no quiero ver nada"): SportsGameOdds salio de Actions y Pinnacle
        # responde 403 a las IP de GitHub, asi que en Actions la LMP casi nunca trae precio. Solo aviso: no pone la corrida
        # en rojo. Los momios de LMP se buscan a mano o con la foto de Pinnacle desde la PC.
        if con_lmp < len(lmp_24):
            warn("cuotas", "LMP: %d de %d partidos con cuota (en Actions no hay fuente; Pinnacle solo desde la PC)"
                 % (con_lmp, len(lmp_24)))
        else:
            ok("cuotas", "LMP: %d de %d con cuota" % (con_lmp, len(lmp_24)))
    por.pop("lmp", None)      # la LMP ya se reviso arriba; no repetirla como error generico
    for lg in [k for k, v in por.items() if v[0] <= 0]:
        del por[lg]
    if not por:
        ok("cuotas", "ningun partido con ganador publicable empieza en las proximas %d h" % VENTANA_CUOTAS); return
    for lg, (n, con) in sorted(por.items()):
        pct = 100.0 * con / n
        if n >= 4 and pct < 50.0 and foto_vieja:
            warn("cuotas", "%s: %d de %d partidos con cuota (%.0f%%); causa: la foto de The Odds API esta vieja" % (lg.upper(), con, n, pct))
        elif n >= 4 and pct < 50.0:
            err("cuotas", "%s: el ganador es publicable y solo %d de %d partidos (%.0f%%) tienen cuota. "
                          "Sin precio no hay pick." % (lg.upper(), con, n, pct))
        elif pct < 80.0:
            warn("cuotas", "%s: %d de %d partidos con cuota (%.0f%%)" % (lg.upper(), con, n, pct))
        else:
            ok("cuotas", "%s: %d de %d con cuota" % (lg.upper(), con, n))


# ----------------------------------------------------------------------------- 5. FRESCURA DE LA SALIDA
def revisar_frescura(horas=14):
    print("\n5. SALIDA: que las predicciones publicadas no esten viejas")
    prx = _cargar("proximos.json")
    if not prx:
        warn("salida", "no existe salida/proximos.json"); return
    gen = (prx.get("generado") or "")[:19]
    try:
        t = dt.datetime.fromisoformat(gen)
    except ValueError:
        warn("salida", "no se pudo leer 'generado' de proximos.json (%r)" % gen); return
    # 'generado' se escribe con la hora local de quien corre: UTC en el runner de Actions, UTC-6 en tu PC.
    # Se prueban las dos lecturas y se toma la que de una edad no negativa.
    utc = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    cand = [(utc - t).total_seconds() / 3600.0, (utc + dt.timedelta(hours=-6) - t).total_seconds() / 3600.0]
    pos = [x for x in cand if x >= -0.5]
    if not pos:
        warn("salida", "proximos.json dice que se genero en el futuro bajo cualquier zona horaria (%s)" % gen); return
    edad = min(pos)
    if edad > horas:
        err("salida", "proximos.json se genero hace %.1f h (tope %d h). La subida a main pudo estar fallando." % (edad, horas))
    else:
        ok("salida", "proximos.json tiene %.1f h" % edad)


# ----------------------------------------------------------------------------- 6. CALIBRACION EN VIVO
def revisar_calibracion(min_n=30, brecha=0.10):
    print("\n6. CALIBRACION EN VIVO: mercados que prometen mas de lo que aciertan")
    ruta = os.path.join(BASE, "salida", "historial_predicciones_calificado.csv")
    if not os.path.exists(ruta):
        warn("calibracion", "no existe historial_predicciones_calificado.csv"); return
    acum = defaultdict(lambda: [0, 0, 0.0])
    with io.open(ruta, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("estado") != "calificado":
                continue
            m = (r.get("mercado") or "").split()[0]
            if m not in ("Ganador", "Total", "Games"):
                continue
            try:
                p = float(r["p_modelo"])
            except (TypeError, ValueError, KeyError):
                continue
            a = acum[(r.get("liga"), "Total" if m in ("Total", "Games") else "Ganador")]
            a[0] += 1
            a[1] += 1 if r.get("acierto") in ("1", "True", "si", "sí") else 0
            a[2] += p
    malos = 0
    for (lg, mk), (n, ac, sp) in sorted(acum.items()):
        if n < min_n:
            continue
        pm = sp / n; tasa = ac / n
        se = math.sqrt(max(pm * (1 - pm), 1e-9) / n)
        z = (tasa - pm) / se
        if (pm - tasa) >= brecha and z <= -2.0:
            err("calibracion", "%s %s: prometio %.1f%% y acerto %.1f%% en %d casos (z %.2f). "
                               "Ese mercado no se debe apostar hasta corregirlo." % (lg.upper(), mk, 100 * pm, 100 * tasa, n, z))
            malos += 1
    if not malos:
        ok("calibracion", "%d combinaciones liga-mercado revisadas, ninguna descalibrada con n>=%d" % (len(acum), min_n))


# ----------------------------------------------------------------------------- 7. ARCHIVOS SIN PUBLICAR
def revisar_git():
    print("\n7. GIT: archivos rastreados modificados que no se van a publicar")
    import subprocess
    try:
        r = subprocess.run(["git", "-C", REPO, "status", "--porcelain"], capture_output=True, text=True, timeout=60)
    except Exception as e:
        warn("git", "no se pudo correr git status (%s)" % str(e)[:60]); return
    mod = [l[3:].strip() for l in (r.stdout or "").splitlines() if l[:2].strip() in ("M", "MM", "AM")]
    sal = [m for m in mod if m.startswith("salida/")]
    if sal:
        warn("git", "%d archivos de salida/ modificados: %s. Verifica que esten en la lista de "
                    "publicacion de los workflows." % (len(sal), ", ".join(sal[:6])))
    else:
        ok("git", "sin archivos de salida/ modificados fuera de lo publicado")



# ----------------------------------------------------------------------------- 8. INTEGRIDAD DE LO QUE LEE EL MODELO
# 11-oct-2026 (Alejandro: "no quiero esos errores para los demas modelos"). Tres errores que dieron picks malos sin
# que nada se pusiera en rojo: a la DEL le faltaban las jornadas 1-4 (el colector solo leia el mes en curso), ESPN
# "Deportivo" se caso con Alaves y "FC Cologne" con nadie, y el tenis tenia jugadores partidos en dos nombres.
# Fechas de inicio verificadas (fuente en el comentario). Solo ligas sin record de ESPN en proximos.json.
INICIO_VERIFICADO = {
    "del": "2026-09-18",     # hessenschau.de, calendario DEL 2026/27 (jornada 1: 18-sep-2026)
}
ARCHIVO_LIGA = {lg: arch for arch, ligas in ARCHIVOS.items() for lg in ligas}
# Ligas que NO viven en datos/<deporte>.csv: la Champions no entra a futbol.csv (el modelo la predice con la fuerza de
# liga local de cada equipo); sus partidos se guardan en datos/equipos/espn_champions_equipos.csv (recolectar_jugadores
# espn --liga champions), con columnas game_id, game_date, liga, season, team. Antes del 14-oct-2026 el chequeo contaba
# la Champions en futbol.csv, siempre 0, y se puso en rojo en cuanto los equipos llegaron a 2 partidos jugados.
FUENTE_EXTRA = {"champions": os.path.join("equipos", "espn_champions_equipos.csv")}


def _filas_extra(lg):
    """filas (team, game_date, season, game_id) de una liga en FUENTE_EXTRA; [] si no hay archivo."""
    ruta = os.path.join(BASE, "datos", FUENTE_EXTRA[lg])
    if not os.path.exists(ruta):
        return []
    out = []
    with io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            if (r.get("liga") or lg).lower() == lg:
                out.append((r.get("team"), (r.get("game_date") or "")[:10], str(r.get("season") or ""), str(r.get("game_id") or "")))
    return out


def _juegos_por_equipo(desde):
    """{(liga, equipo): partidos de la temporada EN CURSO (columna season del ultimo juego de la liga; en las ligas con
    inicio verificado, desde esa fecha)} y {(liga, equipo): partidos totales}."""
    filas = defaultdict(list)
    for arch in set(ARCHIVO_LIGA.values()):
        ruta = os.path.join(BASE, "datos", arch)
        if not os.path.exists(ruta):
            continue
        vistos = set()
        with io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f):
                lg = (r.get("league") or "").lower().replace(" ", "")
                pk = str(r.get("gamePk") or r.get("game_id") or "")
                if (lg, r.get("team"), pk) in vistos:
                    continue
                vistos.add((lg, r.get("team"), pk))
                filas[lg].append((r.get("team"), (r.get("game_date") or "")[:10], str(r.get("season") or "")))
    for lg in FUENTE_EXTRA:
        filas[lg] = [(t, d, se) for t, d, se, _ in {x[3] + "|" + str(x[0]): x for x in _filas_extra(lg)}.values()]
    temp, total = Counter(), Counter()
    for lg, L in filas.items():
        actual = max(L, key=lambda x: x[1])[2] if L else ""
        d0 = INICIO_VERIFICADO.get(lg)
        for t, d, se in L:
            total[(lg, t)] += 1
            if (d0 and d >= d0) or (not d0 and actual and se == actual):
                temp[(lg, t)] += 1
    return temp, total


def revisar_integridad():
    print("\n8. INTEGRIDAD: equipos bien casados, partidos de la temporada completos, jugadores con un solo nombre")
    sys.path.insert(0, REPO)
    try:
        from nucleo import equipos as EQ
    except Exception as e:
        warn("integridad", "no se pudo cargar nucleo/equipos (%s)" % e); return
    pr = _cargar("proximos.json") or {}
    hoy = _hoy().isoformat()
    partidos = [p for p in pr.get("partidos") or [] if (p.get("fecha") or "") >= hoy and p.get("tipo") != "tenis"]
    # NFL: nfl_lineas.csv (lineas y QB) contra los resultados. 27-dic-2026: llevaba tres meses congelado sin avisar.
    try:
        def _ultima(ruta, ok):
            with io.open(os.path.join(BASE, "datos", *ruta), encoding="utf-8-sig", newline="") as f:
                return max((r["game_date"][:10] for r in csv.DictReader(f) if ok(r)), default=None)
        jug = _ultima(("americano.csv",), lambda r: r.get("league") == "NFL" and r.get("points") not in (None, ""))
        lin = _ultima(("mercado", "nfl_lineas.csv"), lambda r: r.get("home_score") not in (None, ""))
        if jug and lin and (dt.date.fromisoformat(jug) - dt.date.fromisoformat(lin)).days > 4:
            err("integridad", "nfl_lineas.csv llega al %s y los resultados al %s: el modelo NFL predice sin quarterback" % (lin, jug))
    except Exception as e:
        warn("integridad", "no se pudo comparar nfl_lineas.csv (%s)" % e)
    # inicio de la temporada por liga: el de la tabla verificada o el primer juego de la temporada en curso segun ESPN
    desde = dict(INICIO_VERIFICADO)
    for lg in set(p["liga"] for p in partidos):
        if lg not in desde and _inicio_temporada(lg, _hoy()):
            desde[lg] = _inicio_temporada(lg, _hoy()).isoformat()
    temp, total = _juegos_por_equipo(desde)
    # (a) nombres de ESPN casados con un equipo de los datos que no se parece (ni por nombre ni por abreviatura)
    malos, sin_casar, poca_hist, faltan = [], [], set(), []
    for p in partidos:
        emp = p.get("emparejado") or {}
        for lado in ("home", "away"):
            e = p.get(lado) or {}
            nombre, clave = e.get("nombre") or "", emp.get(lado)
            if not emp:
                continue
            if not clave:
                if p.get("modelo") is None and "TBD" not in nombre.upper():
                    sin_casar.append("%s %s" % (p["liga"].upper(), nombre))
                continue
            es_abrev = clave.isupper() and len(clave) <= 4
            variantes = [x for x in (nombre, e.get("corto"), e.get("loc"),
                                     ("%s %s" % (e.get("loc"), e.get("corto"))) if e.get("loc") and e.get("corto") else None) if x]
            if not es_abrev and EQ.Emparejador([clave]).buscar(variantes, e.get("abrev"))[0] != clave:
                malos.append("%s: ESPN '%s' -> datos '%s'" % (p["liga"].upper(), nombre, clave))
                POR_PARTIDO[(p["liga"], str(p.get("id")))].append("%s quedo casado con otro equipo (%s)" % (nombre, clave))
            n_tot = total.get((p["liga"].replace(" ", ""), clave), 0)
            if 0 < n_tot < 15:
                poca_hist.add("%s %s (%d partidos en tus datos%s)" % (
                    p["liga"].upper(), clave, n_tot, "; FCS: solo sus juegos contra FBS" if p["liga"] == "ncaafb" else ""))
            # (b) partidos de la temporada: los que dice el record de ESPN contra los que hay en tus datos
            rec = str(e.get("record") or "")
            # NCAAFB: los equipos FCS (Elon, The Citadel...) solo aparecen en tus datos cuando juegan contra un FBS; su
            # record de ESPN cuenta los juegos FCS contra FCS, que la fuente no trae. Con menos de 15 partidos ya salen
            # en el aviso de poca historia y no pueden ser pick (MIN_HISTORIA): no es un faltante del colector.
            fcs = p["liga"] == "ncaafb" and 0 < n_tot < 15
            if re.fullmatch(r"\d+(-\d+){1,2}", rec) and not p.get("pretemporada") and not fcs:
                jugados = sum(int(x) for x in rec.split("-"))
                hay = temp.get((p["liga"].replace(" ", ""), clave), 0)
                if jugados - hay >= 2:
                    faltan.append("%s %s: ESPN %d jugados (%s), en tus datos %d de la temporada en curso" % (
                        p["liga"].upper(), clave, jugados, rec, hay))
                    POR_PARTIDO[(p["liga"], str(p.get("id")))].append("a %s le faltan %d juegos de la temporada en los datos" % (nombre, jugados - hay))
    for m in sorted(set(malos)):
        err("integridad", "nombre mal casado (el modelo leeria a OTRO equipo): " + m)
    for m in sorted(set(sin_casar)):
        warn("integridad", "equipo sin casar, el partido sale sin modelo: " + m)
    for m in sorted(set(faltan)):
        err("integridad", "faltan partidos de la temporada: " + m)
    for m in sorted(poca_hist):
        warn("integridad", "equipo con poca historia (ascendido o nuevo): el modelo lo lee con casi nada; no es pick: " + m)
    # (c) ligas con inicio verificado: que el primer partido de la temporada este en los datos
    for lg, d0 in INICIO_VERIFICADO.items():
        n = [c for (l, t), c in temp.items() if l == lg]
        if n:
            fechas = []
            ruta = os.path.join(BASE, "datos", ARCHIVO_LIGA.get(lg, ""))
            if os.path.exists(ruta):
                with io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
                    fechas = [(r.get("game_date") or "")[:10] for r in csv.DictReader(f)
                              if (r.get("league") or "").lower() == lg and (r.get("game_date") or "")[:10] >= d0]
            primero = min(fechas) if fechas else ""
            if primero and (dt.date.fromisoformat(primero) - dt.date.fromisoformat(d0)).days > 3:
                err("integridad", "%s: la temporada empezo el %s y el primer partido en tus datos es del %s (faltan jornadas)" % (
                    lg.upper(), d0, primero))
            else:
                ok("integridad", "%s: temporada completa desde %s" % (lg.upper(), d0))
    # (d) tenis: un jugador con dos grafias parte su historial (forma, H2H, carga)
    ruta = os.path.join(BASE, "datos", "tenis.csv")
    if os.path.exists(ruta):
        llaves = defaultdict(set)
        with io.open(ruta, encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f):
                for c in ("winner_name", "loser_name"):
                    n = r.get(c) or ""
                    if n.strip():
                        k = " ".join(re.sub(r"[^a-z0-9]+", " ", EQ._norm(n)).split())
                        llaves[k].add(n)
        dobles = {k: v for k, v in llaves.items() if len(v) > 1}
        if dobles:
            err("integridad", "tenis: %d jugadores con varias grafias (historial partido), p. ej. %s. Correr "
                              "python utilidades/completar_datos.py --solo tenis --aplicar" % (
                len(dobles), "; ".join(" / ".join(sorted(v)) for v in list(dobles.values())[:3])))
        else:
            ok("integridad", "tenis: cada jugador con un solo nombre")
    if not malos and not faltan:
        ok("integridad", "%d partidos revisados: nombres casados y temporadas completas" % len(partidos))



# ----------------------------------------------------------------------------- 9. MARCADORES
def revisar_marcadores(dias=2, desde=21):
    """Partidos predichos que ya se jugaron (hace 'dias' a 'desde' dias) y siguen sin marcador. Es la prueba directa de que cada
    liga se actualiza: el atraso del bloque 1 tolera 25 dias en futbol y no vio que a la Premier le faltaba una jornada."""
    print("\n9. MARCADORES: que los partidos ya jugados tengan resultado")
    ruta = os.path.join(BASE, "salida", "historial_predicciones_calificado.csv")
    if not os.path.exists(ruta):
        warn("marcadores", "no existe historial_predicciones_calificado.csv"); return
    hoy = _hoy(); a, b = (hoy - dt.timedelta(days=desde)).isoformat(), (hoy - dt.timedelta(days=dias)).isoformat()
    tot, sin = defaultdict(set), defaultdict(dict)
    with io.open(ruta, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if a <= (r.get("fecha") or "") <= b:
                tot[r["liga"]].add(r["id"])
                if r.get("estado") in ("pendiente", "sin_resultado"):
                    sin[r["liga"]][r["id"]] = "%s %s @ %s" % (r["fecha"], r.get("away"), r.get("home"))
    for lg in sorted(tot):
        n, falta = len(tot[lg]), sin.get(lg) or {}
        if not falta:
            ok("marcadores", "%s: %d de %d con resultado" % (lg.upper(), n, n)); continue
        msg = "%s: %d de %d partidos ya jugados sin resultado (%s)" % (lg.upper(), len(falta), n, "; ".join(sorted(falta.values())[-3:]))
        (err if len(falta) >= 3 and len(falta) > 0.1 * n else warn)("marcadores", msg)


# ----------------------------------------------------------------------------- 10. DIAGNOSTICO
def revisar_diagnostico(horas=3):
    """El diagnostico previo a la lectura tiene que haber corrido en esta corrida: sin el, un pick malo no se frena."""
    print("\n10. DIAGNOSTICO: que la lectura se haya escrito con el diagnostico de hoy")
    d = _cargar("diagnostico_lectura.json") or {}
    try:
        edad = ((dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).replace(tzinfo=None) - dt.datetime.fromisoformat(d["generado"])).total_seconds() / 3600.0
    except (KeyError, ValueError):
        edad = None
    if edad is None or edad > horas:
        err("diagnostico", "utilidades/diagnostico_lectura.py no corrio en esta corrida: la lectura salio sin revisar"); return
    ok("diagnostico", "%d ligas revisadas, %d partidos con algo por revisar" % (len(d["ligas"]), len(d["partidos"])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", default="", help="datos,capas,validacion,cuotas,salida,calibracion,git,integridad,marcadores,diagnostico")
    ap.add_argument("--avisos-como-error", action="store_true")
    a = ap.parse_args()
    pedidos = {x.strip() for x in a.solo.split(",") if x.strip()}
    print("REVISION DE INTEGRIDAD  %s  (base %s)" % (dt.datetime.now().strftime("%Y-%m-%d %H:%M"), BASE))
    bloques = [("datos", revisar_datos), ("capas", revisar_capas), ("validacion", revisar_validacion),
               ("cuotas", revisar_cuotas), ("salida", revisar_frescura), ("calibracion", revisar_calibracion),
               ("git", revisar_git), ("integridad", revisar_integridad), ("marcadores", revisar_marcadores),
               ("diagnostico", revisar_diagnostico)]
    for nombre, fn in bloques:
        if pedidos and nombre not in pedidos:
            continue
        try:
            fn()
        except Exception as e:
            warn(nombre, "el bloque fallo (%s: %s)" % (type(e).__name__, str(e)[:80]))
    print("\n" + "=" * 70)
    print("RESULTADO: %d errores, %d avisos, %d condiciones conocidas" % (len(ERR), len(WARN), len(CONOC)))
    for b, m in ERR:
        print("  ERROR  [%s] %s" % (b, m))
    if CONOC:
        print("\nCONOCIDAS (no ponen la corrida en rojo; cada una caduca y vuelve a ser error):")
        for b, m, motivo, revisar in CONOC:
            print("  [%s] %s" % (b, m))
            print("      por que se acepta: %s" % motivo)
            print("      vuelve a ser error el: %s" % revisar)
    if ERR:
        print("\nLa corrida se marca en rojo a proposito: hay algo NUEVO que esta dando numeros equivocados.")
    else:
        print("\nSin errores nuevos. Lo que queda son condiciones ya diagnosticadas y ya manejadas.")
    return 1 if (ERR or (a.avisos_como_error and WARN)) else 0


if __name__ == "__main__":
    sys.exit(main())
