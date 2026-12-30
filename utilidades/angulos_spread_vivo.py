# -*- coding: utf-8 -*-
"""
utilidades/angulos_spread_vivo.py - SEGUIMIENTO SIN DINERO de tres angulos de NBA, NCAAB y NFL (30-dic-2026, Alejandro eligio "Seguirlos sin dinero").

Reglas congeladas (trabajo/minar/2026-12-30_angulos_otros_deportes.md):
  nba_revancha     linea de 10 o mas: el equipo que NO cubrio el enfrentamiento anterior de la temporada      1,140 de 2,075 (54.9 %)
  ncaab_exagerada  perro de 10 o mas al que la linea le da 4+ puntos mas de lo que dicen las lineas pasadas     600 de 1,068 (56.2 %)
  nfl_teaser       perro de +1.5 a +2.5 subido 6 puntos (pata de teaser)                                        420 de 539 (77.9 %) desde 2015
No es pick: no entra a la lectura ni cambia ninguna probabilidad.

Cada juego usa la ULTIMA linea de DraftKings (ESPN) vista antes del inicio, con su hora; ya empezado no se toca. Si no se vio a tiempo, la linea del
resumen de ESPN solo alimenta a los siguientes juegos (fuente "despues") y ese juego no cuenta. Con 100 juegos por angulo se le lleva a Alejandro.
Semilla: modelos/angulos_spread_semilla.json (como iba cada equipo hasta "corte"); los renglones de antes del corte ya estan dentro de ella.
Salidas: salida/historial_angulos_spread.csv y salida/angulos_spread.json. Solo biblioteca estandar.

    python utilidades/angulos_spread_vivo.py [--ver]
"""
import argparse, csv, datetime as dt, json, math, os, sys, urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = lambda *x: os.path.join(REPO, *x)
SEMILLA, HIST, RES = S("modelos", "angulos_spread_semilla.json"), S("salida", "historial_angulos_spread.csv"), S("salida", "angulos_spread.json")
ESPN = "https://site.api.espn.com/apis/site/v2/sports/%s/"
RUTA = {"nba": ("basketball/nba", ""), "ncaamb": ("basketball/mens-college-basketball", "&groups=50"), "nfl": ("football/nfl", "")}
ANGULO = {"nba": "nba_revancha", "ncaamb": "ncaab_exagerada", "nfl": "nfl_teaser"}
K, HF0, MINJ, DESVIO, LARGA, N_DECIDE, INICIO = .2, 3.2, 6, 4.0, 10.0, 100, "2026-12-30T16:00Z"
COLS = ["liga", "game_id", "inicio_utc", "id_local", "id_visita", "local", "visita", "foto_utc", "horas_antes", "fuente", "linea_local", "momio_local",
        "momio_visita", "desvio", "lado", "pts_local", "pts_visita", "resultado"]
HISTORICO = {"nba_revancha": {"n": 2075, "ganados": 1140, "confirmacion": "614 de 1129"},
             "ncaab_exagerada": {"n": 1068, "ganados": 600, "confirmacion": "341 de 607", "perro_local": "163 de 250 (corte visto despues de medir)"},
             "nfl_teaser": {"n": 539, "ganados": 420, "confirmacion": "299 de 409 en 1999-2014"}}
_t = lambda s: dt.datetime.strptime(s.replace("Z", "")[:16], "%Y-%m-%dT%H:%M")
temporada = lambda ini: int(ini[:4]) + (int(ini[5:7]) >= 9)


def _f(x):
    try:
        v = float(x); return None if v != v else v
    except (TypeError, ValueError):
        return 0.0 if str(x).upper() in ("PK", "EVEN") else None


def _dec(a):
    a = _f(a); return "" if a is None or abs(a) < 100 else round(1 + (a / 100 if a > 0 else 100 / -a), 3)


def bajar(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        return json.load(r)


def linea(o):
    """(linea del local, momio local, momio visita) de un bloque de momios de ESPN; None si no trae spread."""
    ps = o.get("pointSpread") or {}; g = lambda l, q: ((ps.get(l) or {}).get("close") or {}).get(q)
    ln = _f(g("home", "line")); ln = _f(o.get("spread")) if ln is None else ln
    return None if ln is None else (ln, _dec(g("home", "odds")), _dec(g("away", "odds")))


def de_casa(L):
    return next((x for x in map(linea, (o for o in L or [] if o and "live" not in ((o.get("provider") or {}).get("name") or "").lower())) if x), None)


def capturar(liga, H, ahora):
    """guarda la linea de lo que no ha empezado y el marcador de lo que ya termino."""
    ruta, extra = RUTA[liga]; hoy = (ahora - dt.timedelta(hours=5)).date(); dias = {hoy + dt.timedelta(days=k) for k in (-1, 0, 1)}
    dias |= {(_t(r["inicio_utc"]) - dt.timedelta(hours=5)).date() for r in H.values() if r["liga"] == liga and r["resultado"] == "" and r["linea_local"] != "" and
             _t(r["inicio_utc"]) > ahora - dt.timedelta(days=10)}
    for d in sorted(dias):
        for e in bajar(ESPN % ruta + "scoreboard?dates=%s&limit=400%s" % (d.strftime("%Y%m%d"), extra)).get("events") or []:
            c = e["competitions"][0]; eq = {x["homeAway"]: x for x in c["competitors"]}; k = (liga, str(e["id"])); st = e["status"]["type"]; r = H.get(k)
            if len(eq) != 2 or (e.get("season") or {}).get("type") not in (2, 3, 5) or _f(eq["home"]["team"].get("id")) is None or float(eq["home"]["team"]["id"]) < 0:
                continue
            if st.get("name") in ("STATUS_POSTPONED", "STATUS_CANCELED"):
                if r and not r["resultado"]: del H[k]                    # si se reprograma vuelve a entrar con su linea nueva
                continue
            base = dict(dict.fromkeys(COLS, ""), liga=liga, game_id=k[1], inicio_utc=e["date"], id_local=str(eq["home"]["team"]["id"]),
                        id_visita=str(eq["away"]["team"]["id"]), local=eq["home"]["team"]["displayName"], visita=eq["away"]["team"]["displayName"])
            if st.get("state") == "pre" and _t(e["date"]) > ahora:
                x = de_casa(c.get("odds"))
                if x:
                    H[k] = dict(base, foto_utc=ahora.strftime("%Y-%m-%dT%H:%MZ"), horas_antes=round((_t(e["date"]) - ahora).total_seconds() / 3600, 1),
                                fuente="antes", linea_local=x[0], momio_local=x[1], momio_visita=x[2])
                elif r: r["inicio_utc"] = e["date"]                      # sin linea ahora: se queda la ultima vista
            elif st.get("completed") and not (r and r["resultado"]):
                if not r:
                    if liga == "nfl": continue
                    x = de_casa(bajar(ESPN % ruta + "summary?event=" + k[1]).get("pickcenter")); r = H[k] = dict(base, fuente="despues", linea_local=x[0] if x else "")
                y = (_f(eq["home"].get("score")), _f(eq["away"].get("score")))
                if None not in y and sum(y):
                    r.update(pts_local=int(y[0]), pts_visita=int(y[1]), resultado="final")


def senales(H, sem, ahora=None):
    """pone desvio y lado en lo que no ha empezado (ahora=None: en todo, para probar contra la historia) y el resultado en lo terminado."""
    R = {k: dict(v) for k, v in sem["ncaamb"].items() if k in ("r", "n")}; hf, temp = sem["ncaamb"]["hf"], sem["temporada"]; previo = dict(sem["nba"])
    for r in sorted(H.values(), key=lambda r: (r["inicio_utc"], r["game_id"])):
        ln = _f(r["linea_local"]) if r["linea_local"] != "" else None; h, a, liga = r["id_local"], r["id_visita"], r["liga"]
        s = temporada(r["inicio_utc"]); dentro = r["inicio_utc"] < sem["corte"]; pone = not dentro and (ahora is None or _t(r["inicio_utc"]) > ahora)
        if s > temp and not dentro:
            temp = s; previo = {}; R = {"r": {t: .6 * v for t, v in R["r"].items()}, "n": {}}
        lado = ""
        if liga == "ncaamb" and ln is not None and not dentro:
            e = -ln - (R["r"].get(h, 0) - R["r"].get(a, 0) + hf)
            if min(R["n"].get(h, 0), R["n"].get(a, 0)) >= MINJ:
                if pone: r["desvio"] = round(e, 2)
                lado = "visita" if e >= DESVIO and ln <= -LARGA else "local" if e <= -DESVIO and ln >= LARGA else ""
            if ahora is None or _t(r["inicio_utc"]) <= ahora:
                for t, sg in ((h, 1), (a, -1)):
                    R["r"][t] = R["r"].get(t, 0) + sg * K * e; R["n"][t] = R["n"].get(t, 0) + 1
                hf += .002 * e
        elif liga == "nba" and not dentro:
            par = "-".join(sorted((h, a))); q = previo.get(par, "")
            if ln is not None and abs(ln) >= LARGA and q: lado = "local" if q == h else "visita"
            if r["resultado"]:
                d = None if ln is None else float(r["pts_local"]) - float(r["pts_visita"]) + ln
                previo[par] = "" if not d else a if d > 0 else h
        elif liga == "nfl" and ln is not None:
            lado = "local" if 1.5 <= ln <= 2.5 else "visita" if -2.5 <= ln <= -1.5 else ""
        if pone: r["lado"] = lado if r["fuente"] == "antes" else ""
        if r["resultado"] == "final" and ln is not None and r["lado"]:
            d = (float(r["pts_local"]) - float(r["pts_visita"]) + ln) * (1 if r["lado"] == "local" else -1) + (6 if liga == "nfl" else 0)
            r["resultado"] = "gana" if d > 0 else "pierde" if d < 0 else "empate"


def marca(L, liga):
    L = [r for r in L if r["resultado"] in ("gana", "pierde")]; n = len(L)
    if not n: return {"n": 0}
    g = sum(r["resultado"] == "gana" for r in L); m = [_f(r["momio_" + r["lado"]]) or 1.909 for r in L]
    eq = .7385 if liga == "nfl" else sum(1 / x for x in m) / n           # teaser de dos patas a 1.833: 73.9 % por pata
    o = {"n": n, "ganados": g, "acierto": round(g / n, 4), "equilibrio": round(eq, 4), "z": round((g / n - eq) / math.sqrt(eq * (1 - eq) / n), 2)}
    if liga != "nfl": o["roi"] = round(sum(x - 1 if r["resultado"] == "gana" else -1 for r, x in zip(L, m)) / n, 4)
    return o


def resumen(H, ahora):
    D = {"que_es": "Seguimiento sin dinero de tres angulos de NBA, NCAAB y NFL. No es pick.", "generado": ahora.strftime("%Y-%m-%dT%H:%MZ"), "angulos": {}}
    for liga, a in ANGULO.items():
        L = [r for r in H.values() if r["liga"] == liga and r["lado"]]; m = marca(L, liga)
        d = {"en_vivo": m, "desde_30_dic_2026": marca([r for r in L if r["inicio_utc"] >= INICIO], liga), "historia": HISTORICO[a],
             "faltan_para_decidir": max(0, N_DECIDE - m["n"]), "aviso": "Llevarle el resultado a Alejandro" if m["n"] >= N_DECIDE else ""}
        if liga == "ncaamb": d["perro_local"] = marca([r for r in L if r["lado"] == "local"], liga)
        d["por_jugar"] = [{"inicio_utc": r["inicio_utc"], "local": r["local"], "visita": r["visita"], "linea_local": r["linea_local"], "equipo": r[r["lado"]]}
                          for r in L if r["resultado"] == "" and _t(r["inicio_utc"]) > ahora]
        D["angulos"][a] = d
    return D


def main():
    a = argparse.ArgumentParser(); a.add_argument("--ver", action="store_true"); a = a.parse_args()
    ahora = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, second=0, microsecond=0); H, mal = {}, []
    with open(SEMILLA, encoding="utf-8") as f: sem = json.load(f)
    if os.path.exists(HIST):
        with open(HIST, encoding="utf-8-sig", newline="") as f: H = {(r["liga"], r["game_id"]): r for r in csv.DictReader(f)}
    for liga in RUTA:
        try: capturar(liga, H, ahora)
        except Exception as e: mal.append("%s: %s" % (liga, e))          # una liga caida no detiene a las otras
    senales(H, sem, ahora)
    with open(HIST, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS); w.writeheader(); w.writerows(sorted(H.values(), key=lambda r: (r["inicio_utc"], r["liga"], r["game_id"])))
    D = resumen(H, ahora)
    with open(RES, "w", encoding="utf-8") as f: json.dump(D, f, ensure_ascii=False, indent=1)
    for k, v in D["angulos"].items():
        print("%s (sin dinero): en vivo %s | por jugar %d" % (k, v["en_vivo"], len(v["por_jugar"])))
        if a.ver:
            for x in v["por_jugar"]: print("   ", x)
    if mal: sys.exit("ligas con error: " + " | ".join(mal))


if __name__ == "__main__":
    main()
