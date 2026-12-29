# -*- coding: utf-8 -*-
"""
utilidades/spread_ncaamb.py - SEGUIMIENTO SIN DINERO del spread de NCAAB (29-dic-2026, Alejandro eligio "Seguirlo sin dinero").

Modelo congelado (modelos/spread_ncaamb.json, temporadas 2012-13 a 2025-26): parte de 50 % en la linea de la casa y corrige con lo que traian los dos equipos
en sus juegos anteriores (calidad y suerte de tiro, ritmo, puntos por posesion sin minutos basura, rebote, perdidas, descanso).
Prueba historica: con p >= 54 %, 3,090 de 5,685 (54.4 %). Con las lineas guardadas antes del juego en nov-dic 2026: 68 de 132 (51.5 %).
No es pick: no entra a la lectura ni cambia ninguna probabilidad. Medicion: utilidades/externos/ y trabajo/minar/2026-12-29_datos_externos_todas_ligas.md
(rama datos-externos).

Cada juego usa la ULTIMA foto antes del inicio (spread y momio de DraftKings en ESPN, toda la Division I, con su hora). Se guardan todos; "cuenta" = 1 si p >= 54 % y el
lado paga 1.75 o mas. Con 300 que cuentan se le lleva a Alejandro.
Datos: sportsdataverse (box y jugada por jugada, se publican una vez al dia); solo se bajan cuando cambian. No se guardan crudos en el repo.
Salidas: salida/spread_ncaamb_equipos.json (como llega cada equipo), salida/historial_spread_ncaamb.csv y salida/spread_ncaamb.json.

    python utilidades/spread_ncaamb.py [--ver] [--carpeta DIR]     # DIR: usa los parquet ya bajados
Necesita numpy, pandas y pyarrow.
"""
import argparse, csv, datetime as dt, json, math, os, sys, tempfile, urllib.error, urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = lambda *x: os.path.join(REPO, *x)
URL = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_%s_%d.parquet"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates=%s&groups=50&limit=400"
ARCH = {"box": "team_boxscores/team_box", "pbp": "pbp/play_by_play"}
MODELO, ESTADO = S("modelos", "spread_ncaamb.json"), S("salida", "spread_ncaamb_equipos.json")
HIST, RES = S("salida", "historial_spread_ncaamb.csv"), S("salida", "spread_ncaamb.json")
P_MIN, CUOTA_MIN, JUEGOS_MIN, N_DECIDE = 0.54, 1.75, 6, 300
V = ["pos", "ort", "tpp", "tpa", "ftr", "ftp", "tov", "orb", "xefg", "suerte", "aro", "ast", "lim", "tr"]
W = V + ["r_" + v for v in V]
COLS = ["game_id", "inicio_utc", "local", "visita", "foto_utc", "horas_antes", "casa", "linea_apertura", "linea_local", "p_local", "lado", "p", "momio", "cuenta",
        "datos_local", "datos_visita", "atrasado", "pts_local", "pts_visita", "resultado"]
_t = lambda s: dt.datetime.strptime(s.replace("Z", "")[:16], "%Y-%m-%dT%H:%M")


def temporada(hoy=None):
    hoy = hoy or dt.datetime.utcnow()
    return hoy.year + (hoy.month >= 9)


def tiros(p):
    """tiros de campo con su tipo ("bin": triple o no + familia), puntos, si fueron al aro y si hubo asistencia."""
    import numpy as np
    s = p[p.is_field_goal.fillna(False).astype(bool) & p.team_id.notna()].copy()
    hecho = s.is_made_shot.fillna(False).astype(bool)
    s["tres"] = s.text.astype(str).str.contains("three point|3-pt|3 point", case=False, regex=True) | ((s.score_value == 3) & hecho)
    s["bin"] = s.tres.astype(int).astype(str) + "_" + s.shot_family.astype(str)
    s["pts"] = hecho * np.where(s.tres, 3.0, 2.0)
    s["aro"] = s.shot_family.isin(["layup", "dunk", "tip"]).astype(float); s["ast"] = s.is_assisted.fillna(False).astype(float)
    return s


def por_juego(E, p, bins):
    """una fila por equipo y juego con las 14 medidas propias y las 14 del rival."""
    import numpy as np, pandas as pd
    s = tiros(p); media = bins["_media"]; s["x"] = s.bin.map({k: v for k, v in bins.items() if k != "_media"}).astype(float).fillna(media)
    a = s.groupby(["game_id", "team_id"]).agg(k=("pts", "size"), pts=("pts", "sum"), x=("x", "sum"), aro=("aro", "mean"), ast=("ast", "mean"))
    a["xefg"] = a.x / a.k; a["suerte"] = (a.pts - a.x) / a.k
    g = p[~p.is_garbage_time.fillna(False).astype(bool) & p.offense_team_id.notna()]
    q = g.groupby(["game_id", "offense_team_id"]).agg(pt=("sc_play_pts", "sum"), po=("possession_number", "nunique"), tr=("is_transition", "mean"))
    q["lim"] = 100 * q.pt / q.po.clip(lower=20); q.index = q.index.set_names(["game_id", "team_id"])
    E = E.drop_duplicates(["game_id", "team_id"]).copy(); E["fecha"] = pd.to_datetime(E.game_date)
    E = E.merge(a[["xefg", "suerte", "aro", "ast"]].join(q[["lim", "tr"]], how="left").reset_index(), on=["game_id", "team_id"], how="left")
    n = lambda c: pd.to_numeric(E[c], errors="coerce").astype(float)
    fga, fta, tor, orb = n("field_goals_attempted"), n("free_throws_attempted"), n("turnovers"), n("offensive_rebounds")
    E["pos"] = n("sc_poss").where(n("sc_poss") > 40, fga + .44 * fta - orb + tor); E["ort"] = 100 * n("team_score") / E.pos
    t3 = n("three_point_field_goals_attempted"); E["tpp"] = n("three_point_field_goals_made") / t3.clip(lower=1); E["tpa"] = t3 / fga
    E["ftr"] = fta / fga; E["ftp"] = n("free_throws_made") / fta.clip(lower=1); E["tov"] = tor / E.pos; E["orb"] = orb / fga
    E[V] = E[V].astype(float).replace([np.inf, -np.inf], np.nan)
    O = E[["game_id", "team_id"] + V].rename(columns=dict({"team_id": "opponent_team_id"}, **{v: "r_" + v for v in V}))
    return E.merge(O, on=["game_id", "opponent_team_id"], how="left").sort_values(["fecha", "game_id"]).reset_index(drop=True)


def como_llegan(E):
    """{team_id: medias con olvido (4 y 20 juegos) de todos sus juegos, fecha del ultimo y cuantos}."""
    out = {}
    for t, x in E.groupby("team_id"):
        d = {"n": len(x), "ultimo": str(x.fecha.iloc[-1].date()), "nombre": x.team_display_name.iloc[-1]}
        for pre, hl in (("c_", 4), ("l_", 20)):
            m = x[W].ewm(halflife=hl, min_periods=3).mean().iloc[-1]
            d.update({pre + k: None if v != v else round(float(v), 5) for k, v in m.items()})
        if len(x) >= 3:
            out[str(t)] = d
    return out


def p_cubre(M, h, a, dh, da):
    """probabilidad de que el local cubra. h, a: como_llegan de cada equipo; dh, da: dias de descanso."""
    z = M["const"]
    for f, mu, sd, b in zip(M["vars"], M["media"], M["desv"], M["coef"]):
        x, y = (dh, da) if f == "desc" else (h.get(f), a.get(f))
        if x is not None and y is not None:
            z += b * max(-4.0, min(4.0, (x - y - mu) / sd))
    return 1 / (1 + math.exp(-z))


COL_PBP = ["game_id", "team_id", "text", "score_value", "is_field_goal", "is_made_shot", "shot_family", "is_garbage_time", "is_transition", "sc_play_pts",
           "offense_team_id", "possession_number", "is_assisted"]


def refrescar(M, carpeta):
    """baja box y jugadas solo si la fuente cambio; devuelve (estado, marcadores o None si no hubo nada nuevo)."""
    import pandas as pd
    a = temporada(); viejo = json.load(open(ESTADO, encoding="utf-8")) if os.path.exists(ESTADO) else {}
    if carpeta:
        rutas = {k: os.path.join(carpeta, d, "%d.parquet" % a) for k, d in (("box", "equipos"), ("pbp", "pbp"))}; sello = "carpeta"
    else:
        sello = []
        # sept-oct la temporada nueva aun no tiene archivo: 404 y se queda lo anterior (registrar() no usa datos de otra temporada)
        for k in ("box", "pbp"):
            with urllib.request.urlopen(urllib.request.Request(URL % (ARCH[k], a), method="HEAD"), timeout=60) as r:
                sello.append(r.headers.get("Last-Modified") or "")
        sello = " | ".join(sello)
        if viejo.get("fuente") == sello and viejo.get("temporada") == a:
            return viejo, None
        tmp = tempfile.mkdtemp(); rutas = {}
        for k in ("box", "pbp"):
            rutas[k] = os.path.join(tmp, k + ".parquet"); urllib.request.urlretrieve(URL % (ARCH[k], a), rutas[k])
    box = pd.read_parquet(rutas["box"]); pbp = pd.read_parquet(rutas["pbp"], columns=COL_PBP); E = por_juego(box, pbp, M["bins"])
    est = {"temporada": a, "fuente": sello, "generado": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "juegos": int(E.game_id.nunique()), "equipos": como_llegan(E)}
    if est["juegos"] < 0.9 * viejo.get("juegos", 0) and viejo.get("temporada") == a:
        raise SystemExit("la fuente trae %d juegos y antes traia %d: no se actualiza" % (est["juegos"], viejo["juegos"]))
    m = {str(g): dict(zip(x.team_home_away, x.team_score)) for g, x in E.groupby("game_id")}
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump(est, f, ensure_ascii=False, separators=(",", ":"))
    return est, m


def _nada(e):
    print("::notice::NCAAB sin datos de la temporada todavia (%s)" % e); raise SystemExit(0)


def _f(x):
    try:
        v = float(x); return None if v != v else v
    except (TypeError, ValueError):
        return None


def _dec(a):
    a = _f(a); return None if a is None or abs(a) < 100 else round(1 + (a / 100 if a > 0 else 100 / -a), 3)


def fotos(ahora):
    """(juegos por empezar con spread de ESPN / DraftKings, dias en que juega cada equipo). groups=50 = toda la Division I: sin eso ESPN solo da los
    juegos destacados (13 de 77 el 29-dic-2026)."""
    U, juega, hoy = {}, {}, (ahora - dt.timedelta(hours=5)).date()
    for k in (-1, 0, 1):
        u = ESPN % (hoy + dt.timedelta(days=k)).strftime("%Y%m%d")
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            eventos = json.load(r).get("events") or []
        for e in eventos:
            c = e["competitions"][0]; eq = {x["homeAway"]: x["team"] for x in c["competitors"]}
            if len(eq) != 2 or "TBD" in (eq["home"].get("abbreviation"), eq["away"].get("abbreviation")):
                continue
            st = e["status"]["type"]
            if st.get("name") not in ("STATUS_POSTPONED", "STATUS_CANCELED"):
                for x in eq.values():
                    juega.setdefault(str(x["id"]), set()).add((_t(e["date"]) - dt.timedelta(hours=5)).date())
            o = next((x for x in c.get("odds") or [] if x and "live" not in ((x.get("provider") or {}).get("name") or "").lower()), None)
            if st.get("state") != "pre" or not o or _t(e["date"]) <= ahora:
                continue
            ps = o.get("pointSpread") or {}; g = lambda l, f, q: ((ps.get(l) or {}).get(f) or {}).get(q)
            ln = _f(g("home", "close", "line")); ln = _f(o.get("spread")) if ln is None else ln
            if ln is not None:
                U[str(e["id"])] = dict(ts_utc=ahora.strftime("%Y-%m-%dT%H:%M:%SZ"), fecha_utc=e["date"], home=eq["home"]["displayName"], away=eq["away"]["displayName"],
                                       id_home=str(eq["home"]["id"]), id_away=str(eq["away"]["id"]), casa=(o.get("provider") or {}).get("name", ""), spread_home=ln,
                                       spread_home_open=_f(g("home", "open", "line")), spread_home_odds=g("home", "close", "odds"), spread_away_odds=g("away", "close", "odds"))
    return U, juega


def registrar(M, est, H, ahora):
    """guarda o actualiza los juegos que no han empezado; lo que ya empezo no se toca."""
    U, juega = fotos(ahora); nuevos = 0
    if est.get("temporada") != temporada(ahora):
        return 0
    dia = lambda r: (_t(r["fecha_utc"]) - dt.timedelta(hours=5)).date()
    for g, r in U.items():
        h, a = est["equipos"].get(r["id_home"]), est["equipos"].get(r["id_away"])
        if not h or not a or min(h["n"], a["n"]) < JUEGOS_MIN:
            continue
        d, tarde, desc = dia(r), 0, []
        for e, k in ((h, "id_home"), (a, "id_away")):
            u = dt.date.fromisoformat(e["ultimo"]); falta = [x for x in juega.get(r[k], ()) if u < x < d]     # jugo y la fuente aun no lo trae
            tarde |= bool(falta); desc.append(max(1, min(8, (d - max(falta + [u])).days)))
        p = p_cubre(M, h, a, *desc); lado = "local" if p > .5 else "visita"; q = max(p, 1 - p)
        m = _dec(r["spread_home_odds" if lado == "local" else "spread_away_odds"]); nuevos += g not in H
        H[g] = dict(game_id=g, inicio_utc=r["fecha_utc"], local=r["home"], visita=r["away"], foto_utc=r["ts_utc"],
                    horas_antes=round((_t(r["fecha_utc"]) - _t(r["ts_utc"])).total_seconds() / 3600, 1), casa=r["casa"], linea_apertura="" if r["spread_home_open"] is None else r["spread_home_open"],
                    linea_local=r["spread_home"], p_local=round(p, 4), lado=lado, p=round(q, 4), momio=m or "", cuenta=int(q >= P_MIN and (m or 0) >= CUOTA_MIN),
                    datos_local=h["ultimo"], datos_visita=a["ultimo"], atrasado=int(tarde), pts_local="", pts_visita="", resultado="")
    return nuevos


def calificar(H, marc, ahora):
    for g, r in H.items():
        x = marc.get(g, {}); y = (_f(x.get("home")), _f(x.get("away")))
        if r["resultado"] or None in y or _t(r["inicio_utc"]) + dt.timedelta(hours=3) > ahora or not sum(y):
            continue
        d = (y[0] - y[1] + float(r["linea_local"])) * (1 if r["lado"] == "local" else -1)
        r.update(pts_local=int(y[0]), pts_visita=int(y[1]), resultado="gana" if d > 0 else "pierde" if d < 0 else "empate")


def resumen(H):
    def r(L):
        L = [x for x in L if x["resultado"] in ("gana", "pierde")]; n = len(L)
        if not n:
            return {"n": 0}
        g = sum(x["resultado"] == "gana" for x in L); m = [float(x["momio"] or 1.909) for x in L]; eq = sum(1 / k for k in m) / n
        mv = [(float(x["linea_apertura"]) - float(x["linea_local"])) * (1 if x["lado"] == "local" else -1) for x in L if _f(x["linea_apertura"]) is not None]
        return {"n": n, "ganados": g, "acierto": round(g / n, 4), "equilibrio": round(eq, 4), "z": round((g / n - eq) / math.sqrt(eq * (1 - eq) / n), 2),
                "roi": round(sum((k - 1) if x["resultado"] == "gana" else -1 for x, k in zip(L, m)) / n, 4), "linea_a_favor_pts": round(sum(mv) / len(mv), 2) if mv else None}
    L = list(H.values()); C = [x for x in L if int(x["cuenta"])]; R = r(C)
    return {"que_es": "Seguimiento sin dinero del spread de NCAAB. No es pick.", "generado": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
            "en_vivo": {"p_54": R, "p_56": r([x for x in C if float(x["p"]) >= .56]), "todos_los_juegos": r(L)}, "registrados": len(L),
            "por_jugar_o_calificar": sum(not x["resultado"] for x in L),
            "historia": {"p_54": {"n": 5685, "ganados": 3090}, "p_56": {"n": 1109, "ganados": 637}, "antes_del_juego_nov_dic_2026": {"n": 132, "ganados": 68}},
            "faltan_para_decidir": max(0, N_DECIDE - R["n"]), "aviso": "Llevarle el resultado a Alejandro" if R["n"] >= N_DECIDE else ""}


def main():
    a = argparse.ArgumentParser(); a.add_argument("--ver", action="store_true"); a.add_argument("--carpeta"); a = a.parse_args()
    M = json.load(open(MODELO, encoding="utf-8")); ahora = dt.datetime.utcnow().replace(microsecond=0); H = {}
    if os.path.exists(HIST):
        with open(HIST, encoding="utf-8-sig", newline="") as f:
            H = {r["game_id"]: r for r in csv.DictReader(f)}
    
    try:
        est, marc = refrescar(M, a.carpeta)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            _nada(e)
        raise
    nuevos = registrar(M, est, H, ahora)
    if marc:
        calificar(H, marc, ahora)
    with open(HIST, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS); w.writeheader(); w.writerows(sorted(H.values(), key=lambda r: (r["inicio_utc"], r["game_id"])))
    R = resumen(H)
    with open(RES, "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=1)
    print("spread NCAAB: %d juegos registrados (%d nuevos), datos %s, en vivo p54 %s" % (len(H), nuevos, est["generado"], R["en_vivo"]["p_54"]))
    if a.ver:
        for r in H.values():
            if not r["resultado"]:
                print(r["inicio_utc"], r["local"], "vs", r["visita"], r["linea_local"], r["lado"], r["p"], r["momio"], "cuenta" if int(r["cuenta"]) else "")


if __name__ == "__main__":
    main()
