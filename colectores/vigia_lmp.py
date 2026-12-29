# -*- coding: utf-8 -*-
"""
colectores/vigia_lmp.py - VIGIA DE LA LMP (28-dic-2026, Alejandro: "si, arma todo"): guarda la alineacion de cada juego antes de que
empiece y el recorrido de la cuota de Pinnacle desde que abre hasta que cierra. Solo guarda: no cambia probabilidades ni picks.

GitHub se salta casi todas las corridas de cada 30 min (3 al dia en diciembre), asi que una sola corrida se queda viva y revisa cada
10 minutos hasta que empieza el ultimo juego (.github/workflows/vigia_lmp.yml).

    python colectores/vigia_lmp.py --una                    una revision y termina (no sube nada)
    python colectores/vigia_lmp.py --minutos 330 --subir    vigila y sube a main lo que cambie
    python colectores/vigia_lmp.py --historia 2014          bateadores y orden al bat de los juegos ya jugados (lo guardado se salta)

Escribe (<T> = ano en que empieza la temporada):
  salida/lmp_lineas_<T>.csv        una fila cada vez que cambia un momio, y la foto completa en los ultimos 15 min (el cierre)
  salida/lmp_alineaciones_<T>.csv  alineacion y abridor como se vieron, con la hora; si cambian se agrega otra version
  semillas/lmp_bateadores.csv      por juego y bateador: orden, titular y su linea de bateo
  salida/lmp_apertura_cierre.csv   un renglon por juego (utilidades/apertura_cierre_lmp.py)
Llave: EDGELINE_PINNACLE_KEY; sin ella solo guarda alineaciones. Solo stdlib.
"""
import argparse, concurrent.futures as cf, csv, datetime as dt, json, os, subprocess, sys, time, urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or REPO)
sys.path.insert(0, REPO); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recolectar_cuotas_pinnacle as PIN  # noqa: E402

API = "https://statsapi.mlb.com/api/v1"
C_LIN = ["ts_utc", "matchup_id", "inicio_utc", "local", "visita", "mercado", "lado", "equipo", "linea", "momio", "limite"]
C_ALI = ["visto_utc", "version", "game_id", "inicio_utc", "estado", "previa", "equipo", "es_local", "orden", "player_id", "jugador", "posicion"]
C_BAT = ["game_id", "fecha", "temporada", "equipo", "es_local", "orden", "titular", "player_id", "jugador", "posicion",
         "pa", "ab", "h", "d2", "d3", "hr", "bb", "k", "hbp", "sf", "tb"]
STATS = ("plateAppearances", "atBats", "hits", "doubles", "triples", "homeRuns", "baseOnBalls", "strikeOuts", "hitByPitch", "sacFlies", "totalBases")
MUERTOS = ("Postponed", "Cancelled", "Suspended")


def previo(g):
    """aun no empieza. La API ya marca "Live" durante el calentamiento (Warmup), unos 10 min antes del primer lanzamiento."""
    s = g.get("status") or {}
    return s.get("detailedState") not in MUERTOS and (s.get("abstractGameState") == "Preview" or s.get("detailedState") == "Warmup")


def ahora():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, microsecond=0)


def fecha(s):
    return dt.datetime.fromisoformat(s.replace("Z", ""))


def temporada(d):
    return d.year - (d.month < 7)


def bajar(ruta):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + ruta, headers={"User-Agent": "Mozilla/5.0 (Edgeline)"}), timeout=40) as r:
                return json.load(r)
        except Exception as e:
            err = e; time.sleep(2 * (i + 1))
    raise RuntimeError("%s: %s" % (ruta, err))


def leer(ruta):
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def agregar(ruta, cols, filas):
    if not filas:
        return
    os.makedirs(os.path.dirname(ruta), exist_ok=True); nuevo = not os.path.exists(ruta)
    with open(ruta, "a", encoding="utf-8-sig" if nuevo else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        if nuevo:
            w.writeheader()
        w.writerows(filas)


def calendario(d1, d2, extra=""):
    d = bajar("/schedule?sportId=17&leagueId=132&startDate=%s&endDate=%s&gameType=R,F,D,L,W,C,P%s" % (d1, d2, extra))
    return [g for x in d.get("dates", []) for g in x.get("games", [])]


# ------------------------------------------------------------------ cuotas
def cambios(filas, previas, t):
    """de una foto, las filas que cambiaron contra lo ultimo guardado, o todas si faltan 15 minutos o menos."""
    clave = lambda r: (str(r["matchup_id"]), r["mercado"], r["lado"], r["equipo"])
    valor = lambda r: (float(r["linea"]) if r["linea"] not in ("", None) else None, float(r["momio"]))
    ult = {clave(r): valor(r) for r in previas}
    return [r for r in filas if ult.get(clave(r)) != valor(r) or fecha(r["inicio_utc"]) - t <= dt.timedelta(minutes=15)]


def revisar_lineas(t):
    key = os.environ.get("EDGELINE_PINNACLE_KEY")
    if not key:
        print("Sin EDGELINE_PINNACLE_KEY: no se guardan cuotas"); return 0
    _, filas = PIN.capturar("LMP", key, t, 48)
    ruta = os.path.join(BASE, "salida", "lmp_lineas_%d.csv" % temporada(t))
    n = cambios([{c: r[c] for c in C_LIN} for r in filas], leer(ruta), t); agregar(ruta, C_LIN, n)
    print("  cuotas: %d renglones vistos, %d nuevos" % (len(filas), len(n))); return len(n)


# ------------------------------------------------------------------ alineaciones
def abridor(gp, es_local):
    """el lanzador que sale en la pizarra antes del primer lanzamiento (el local lanza primero; el de la visita sale como offense.pitcher)."""
    ls = bajar("/game/%s/linescore" % gp); p = ((ls.get("defense" if es_local else "offense") or {}).get("pitcher")) or {}
    return p if (ls.get("currentInning") or 1) == 1 else {}


def filas_alineacion(g, t, buscar_abridor=abridor):
    """juego de /schedule con hydrate=lineups,probablePitcher -> {es_local: filas}. Orden 0 = abridor."""
    ini = fecha(g["gameDate"]); est = (g.get("status") or {}).get("detailedState") or ""; vivo = (g.get("status") or {}).get("abstractGameState")
    L = g.get("lineups") or {}; out = {}
    for es_local, lado in ((1, "home"), (0, "away")):
        eq = g["teams"][lado]; nueve = L.get(lado + "Players") or []
        p = eq.get("probablePitcher") or {}
        if not p and vivo != "Final" and dt.timedelta(minutes=-20) <= ini - t <= dt.timedelta(minutes=75):
            try:
                p = buscar_abridor(g["gamePk"], es_local)
            except RuntimeError as e:
                print("  abridor sin leer:", e)
        base = {"visto_utc": t.isoformat() + "Z", "game_id": g["gamePk"], "inicio_utc": ini.isoformat() + "Z", "estado": est,
                "previa": int(previo(g)), "equipo": eq["team"]["name"], "es_local": es_local}
        x = [dict(base, orden=0, player_id=p["id"], jugador=p.get("fullName", ""), posicion="P")] if p.get("id") else []
        x += [dict(base, orden=i + 1, player_id=j["id"], jugador=j.get("fullName", ""), posicion=(j.get("primaryPosition") or {}).get("abbreviation", ""))
              for i, j in enumerate(nueve[:9])]
        out[es_local] = x
    return out


def novedades(por_lado, previas):
    """lo que no estaba guardado. El abridor y los nueve se comparan por separado: suelen salir a distinta hora."""
    out = []
    for es_local, x in por_lado.items():
        for parte in ([r for r in x if r["orden"] == 0], [r for r in x if r["orden"] > 0]):
            if not parte:
                continue
            ab = parte[0]["orden"] == 0; ver = {}
            for r in previas:
                if str(r["game_id"]) == str(parte[0]["game_id"]) and int(r["es_local"]) == es_local and (int(r["orden"]) == 0) == ab:
                    ver.setdefault(int(r["version"]), []).append((int(r["orden"]), str(r["player_id"])))
            u = max(ver) if ver else 0
            if u and (sorted(ver[u]) == sorted((r["orden"], str(r["player_id"])) for r in parte) or not parte[0]["previa"]):
                continue                       # igual, o el juego ya empezo: los cambios de adentro no son alineacion
            out += [dict(r, version=u + 1) for r in parte]
    return out


def completos(filas, t):
    """juegos sin empezar con los dos abridores ya vistos en la pizarra."""
    v = {}
    for r in filas:
        if int(r["orden"]) == 0 and fecha(r["inicio_utc"]) > t:
            v.setdefault(str(r["game_id"]), {})[int(r["es_local"])] = str(r["player_id"])
    return {(g, x[1], x[0]) for g, x in v.items() if len(x) == 2}


def lanzar_selectos():
    """corre pinnacle.yml: momio fresco y modelo de totales con los abridores confirmados."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not (os.environ.get("GH_TOKEN") and repo):
        return False
    ok = subprocess.call(["gh", "api", "-X", "POST", "repos/%s/actions/workflows/pinnacle.yml/dispatches" % repo, "-f", "ref=main"]) == 0
    print("  abridores completos: corrida lanzada" if ok else "::warning::no se pudo lanzar pinnacle.yml"); return ok


def pausa(t, juegos, listos, cada):
    """minutos hasta la siguiente revision: 4 si un juego empieza en 75 min o menos y le falta un abridor."""
    ya = {x[0] for x in listos}
    return min(cada, 4) if any(dt.timedelta(0) < fecha(g["gameDate"]) - t <= dt.timedelta(minutes=75) and str(g["gamePk"]) not in ya for g in juegos or []) else cada


def revisar_alineaciones(t, juegos):
    ruta = os.path.join(BASE, "salida", "lmp_alineaciones_%d.csv" % temporada(t)); prev = leer(ruta); n = []
    for g in juegos:
        if (g.get("status") or {}).get("detailedState") not in MUERTOS:
            n += novedades(filas_alineacion(g, t), prev)
    agregar(ruta, C_ALI, n)
    print("  alineaciones: %d renglones nuevos (%s)" % (len(n), ", ".join(sorted({r["equipo"] for r in n})) or "sin cambios")); return len(n)


# ------------------------------------------------------------------ historia
def bateadores(box, g):
    out = []; f = g.get("officialDate") or g["gameDate"][:10]
    for es_local, lado in ((1, "home"), (0, "away")):
        e = (box.get("teams") or {}).get(lado) or {}
        for p in (e.get("players") or {}).values():
            bo = str(p.get("battingOrder") or ""); s = (p.get("stats") or {}).get("batting") or {}
            if not bo:
                continue
            out.append(dict(zip(C_BAT, [g["gamePk"], f, temporada(dt.date.fromisoformat(f)), (e.get("team") or {}).get("name", ""), es_local, int(bo[0]),
                                        int(bo.endswith("00")), p["person"]["id"], p["person"].get("fullName", ""), (p.get("position") or {}).get("abbreviation", "")]
                                       + [s.get(k, 0) for k in STATS])))
    return sorted(out, key=lambda r: (-r["es_local"], r["orden"], -r["titular"]))


def historia(desde, hasta):
    ruta = os.path.join(BASE, "semillas", "lmp_bateadores.csv"); hay = {r["game_id"] for r in leer(ruta)}; J = {}
    for y in range(temporada(desde), temporada(hasta) + 1):
        a, b = max(desde, dt.date(y, 10, 1)), min(hasta, dt.date(y + 1, 2, 28))
        if a <= b:
            for g in calendario(a, b):
                if (g.get("status") or {}).get("abstractGameState") == "Final" and g["status"].get("detailedState") not in MUERTOS and str(g["gamePk"]) not in hay:
                    J[g["gamePk"]] = g
    filas, fallas = [], 0
    with cf.ThreadPoolExecutor(6) as ex:
        T = {ex.submit(bajar, "/game/%s/boxscore" % k): g for k, g in J.items()}
        for x in cf.as_completed(T):
            try:
                filas += bateadores(x.result(), T[x])
            except Exception as e:
                fallas += 1; print("  sin box:", T[x]["gamePk"], e)
    filas.sort(key=lambda r: (r["fecha"], r["game_id"])); agregar(ruta, C_BAT, filas)
    print("historia: %d juegos pedidos, %d renglones, %d sin box" % (len(J), len(filas), fallas)); return len(filas)


# ------------------------------------------------------------------ vigilancia
def pendientes(juegos, t):
    """juegos que faltan por empezar en las proximas 16 horas."""
    return [g for g in juegos if previo(g) and dt.timedelta(minutes=-90) <= fecha(g["gameDate"]) - t <= dt.timedelta(hours=16)]


def espera(falta, t, cada):
    """minutos hasta la siguiente vuelta: 30 mientras falten mas de 4 horas para el primer juego."""
    return max(cada, 30) if falta and min(fecha(g["gameDate"]) for g in falta) - t > dt.timedelta(hours=4) else cada


def relevo():
    """la corrida llego a su limite de tiempo con juegos por empezar: deja otra en su lugar."""
    if os.environ.get("GH_TOKEN") and os.environ.get("GITHUB_REPOSITORY"):
        subprocess.call(["gh", "api", "-X", "POST", "repos/%s/actions/workflows/vigia_lmp.yml/dispatches" % os.environ["GITHUB_REPOSITORY"], "-f", "ref=main"])
        print("Quedan juegos: se lanzo el relevo.")


def revision():
    """-> (cosas nuevas, juegos que faltan). Un fallo de una fuente no frena a la otra."""
    t = ahora(); d = (t - dt.timedelta(hours=6)).date(); print(t.isoformat() + "Z", flush=True); n, falta = 0, None
    try:
        n += revisar_lineas(t)
    except Exception as e:
        print("  Pinnacle: %s (403 sale tambien cuando la liga no tiene juegos abiertos)" % e)
    try:
        J = calendario(d, d + dt.timedelta(days=1), "&hydrate=lineups,probablePitcher"); falta = pendientes(J, t); n += revisar_alineaciones(t, J)
    except Exception as e:
        print("::warning::MLB Stats API: %s" % e)
    if n:
        subprocess.call([sys.executable, os.path.join(REPO, "utilidades", "apertura_cierre_lmp.py")])
    return n, falta


def subir(t):
    y = temporada(t)
    return subprocess.call(["bash", os.path.join(REPO, "utilidades", "subir_a_main.sh"), "vigia lmp", "salida/lmp_lineas_%d.csv" % y,
                            "salida/lmp_alineaciones_%d.csv" % y, "salida/lmp_apertura_cierre.csv", "semillas/lmp_bateadores.csv"])


def intradia():
    """si GitHub se salto las corridas de cada hora, lanza una (utilidades/lanzar_intradia.sh decide si hace falta)."""
    x = os.path.join(REPO, "utilidades", "lanzar_intradia.sh")
    if os.environ.get("GH_TOKEN") and os.path.exists(x):
        subprocess.call(["bash", x, "75"])


def main():
    a = argparse.ArgumentParser(); a.add_argument("--una", action="store_true"); a.add_argument("--minutos", type=int, default=330); a.add_argument("--cada", type=int, default=10)
    a.add_argument("--subir", action="store_true"); a.add_argument("--historia", type=int, default=0); a = a.parse_args(); hoy = ahora().date()
    if a.historia:
        historia(dt.date(a.historia, 10, 1), hoy); return
    if a.una:
        revision(); return
    fin = time.time() + 60 * a.minutos; sucio = 0
    try:
        sucio += historia(hoy - dt.timedelta(days=5), hoy)
    except Exception as e:
        print("::warning::historia: %s" % e)
    ruta = os.path.join(BASE, "salida", "lmp_alineaciones_%d.csv" % temporada(ahora())); lanzados = completos(leer(ruta), ahora()); primera = True
    while True:
        n, falta = revision(); sucio += n
        if sucio and a.subir and subir(ahora()) == 0:
            sucio = 0
        faltan = {str(g["gamePk"]) for g in falta or []}      # sin esto un pospuesto relanzaria pinnacle.yml, que relanza al vigia, sin fin
        listos = {x for x in completos(leer(ruta), ahora()) if x[0] in faltan}
        if a.subir and not sucio and listos and (primera or listos - lanzados) and lanzar_selectos():      # ya subidos: la corrida los lee de main
            lanzados = listos
        primera = False
        intradia()
        if falta == []:
            print("No faltan juegos por empezar."); break
        m = pausa(ahora(), falta, listos, espera(falta, ahora(), a.cada))
        if time.time() + 60 * m > fin:
            if falta and a.subir:
                relevo()
            break
        time.sleep(60 * m)
    if sucio and a.subir:
        sys.exit(subir(ahora()))


if __name__ == "__main__":
    main()
