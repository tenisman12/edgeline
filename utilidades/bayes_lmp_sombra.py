# -*- coding: utf-8 -*-
"""
utilidades/bayes_lmp_sombra.py - modelo bayesiano jerarquico de LMP EN SOMBRA (25-dic-2026, aprobado por Alejandro).

Predice ganador y total de los proximos juegos con el modelo de utilidades/minar_bayes_lmp.py y lo registra ANTES de cada juego.
Sin dinero: no toca proximos.json, picks_del_dia.json ni ninguna probabilidad de produccion.
  - Parametros: modelos/bayes_lmp.json (se regenera con: python utilidades/minar_bayes_lmp.py --guardar).
  - Ganador: 35 % modelo + 65 % Pinnacle sin margen. Total: mezcla medida con el mercado. Sin linea se guarda solo el modelo.
  - Abridor: el de la pizarra oficial (salida/lmp_alineaciones_<T>.csv, unos 40 min antes); si no, el probable de proximos.json o
    semillas/lmp_abridores_2026.csv (fecha,equipo,abridor,fuente). Sin abridor = promedio de liga.
  - Temperatura: pronostico Open-Meteo; si no responde, el ultimo guardado de ese juego y luego el promedio del parque en la temporada.
Salidas: salida/bayes_lmp.json, salida/historial_bayes_lmp.csv (ultima foto antes del inicio + resultado) y salida/bayes_lmp_resumen.json.

    python utilidades/bayes_lmp_sombra.py --dias 2 --ver
Necesita numpy, pandas, scipy y numba.
"""
import argparse, collections, csv, datetime as dt, glob, json, math, os, sys, time
import numpy as np, pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from utilidades import minar_bayes_lmp as M
from nucleo.abridores import _sin_acentos

S = lambda *x: os.path.join(REPO, *x)
HIST = S("salida", "historial_bayes_lmp.csv")
COLS = ["id", "fecha", "hora", "local", "visita", "registrado", "abridor_local", "abridor_visita", "temp_f", "temp_fuente", "entradas",
        "carreras_local", "carreras_visita", "total", "p_local", "ml_local", "ml_visita", "p_local_mezcla", "linea", "over", "under",
        "p_over", "p_over_mezcla", "pick_ganador", "ev_ganador", "pick_total", "ev_total", "real_local", "real_visita"]
# lat, lon y horas respecto a CDMX (el box guarda la hora local del parque)
PARQUES = {"cul": (24.80, -107.40, -1), "hmo": (29.02, -111.03, -1), "obr": (27.49, -109.95, -1), "maz": (23.24, -106.42, -1),
           "gsv": (25.57, -108.47, -1), "moc": (25.79, -109.00, -1), "nav": (27.08, -109.44, -1), "mxc": (32.63, -115.45, -2),
           "jal": (20.70, -103.43, 0), "nay": (21.50, -104.87, -1)}
EV_MIN = 0.04


def num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def proximos(dias, ahora):
    d = json.load(open(S("salida", "proximos.json"), encoding="utf-8")); out = []
    for x in d["partidos"]:
        if x.get("liga") != "lmp" or not x.get("hora"): continue
        ini = dt.datetime.fromisoformat(x["fecha"] + "T" + x["hora"]) + dt.timedelta(hours=6)      # CDMX -> UTC
        if not ahora < ini <= ahora + dt.timedelta(days=dias): continue
        h, a = M.ap(x["home"]["nombre"]), M.ap(x["away"]["nombre"])
        if h in M.EQUIPOS and a in M.EQUIPOS:
            out.append(dict(gp=int(str(x["id"]).split("-")[-1]), x=x, ini=ini, h=h, a=a, park=M.parque(x.get("estadio"))))
    return out


def lanzadores(datos):
    L = pd.read_csv(os.path.join(datos, "abridores", "lmp_lanzadores.csv"), encoding="utf-8-sig", low_memory=False,
                    usecols=["player_id", "jugador", "team", "season", "bf"])
    L["n"] = L.jugador.map(_sin_acentos); L["e"] = L.team.map(M.ap)
    return L


def buscar(L, nombre, eq, temp):
    """player_id por nombre completo; si no, apellido unico en el equipo esta temporada."""
    n = _sin_acentos(nombre)
    if not n: return None
    c = L[L.n == n]
    if c.player_id.nunique() > 1: c = c[(c.e == eq) & (c.season == temp)]        # homonimos: el de este equipo
    if c.empty: c = L[(L.e == eq) & (L.season == temp) & (L.n.str.split().str[-1] == n.split()[-1])]
    ids = c.player_id.unique()
    return int(ids[0]) if len(ids) == 1 else None


def pizarra(temp):
    """{(game_id, es_local): (player_id, nombre)}: el abridor que vio colectores/vigia_lmp.py en la pizarra oficial, ultima version."""
    f = S("salida", "lmp_alineaciones_%d.csv" % temp); out = {}
    if os.path.exists(f):
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in sorted((r for r in csv.DictReader(fh) if r["orden"] == "0"), key=lambda r: int(r["version"])):
                if r["visto_utc"] <= r["inicio_utc"]:
                    out[(int(r["game_id"]), int(r["es_local"]))] = (int(r["player_id"]), r["jugador"])
    return out


def temperatura(park, ini, g, temp, gp=None, espera=3):
    """pronostico (3 intentos: Open-Meteo rechaza a ratos con 429); si no, el ultimo que se guardo de ese juego; si no, el promedio del parque.
    Sin esto la probabilidad de un mismo juego saltaba 2 o 3 puntos entre corridas."""
    if park in PARQUES:
        from colectores.clima import FC, _get
        for n in range(3):
            try:
                h = _get(FC % PARQUES[park][:2], timeout=15)["hourly"]; i = h["time"].index(ini.strftime("%Y-%m-%dT%H:00"))
                return round(h["temperature_2m"][i] * 9 / 5 + 32), "pronostico"
            except Exception:
                time.sleep(espera * (n + 1) if n < 2 else 0)
        if os.path.exists(HIST):
            with open(HIST, encoding="utf-8-sig", newline="") as fh:
                for r in csv.DictReader(fh):
                    if r["id"] == str(gp) and r["temp_fuente"].startswith("pronostico") and num(r["temp_f"]) is not None:
                        return round(float(r["temp_f"])), "pronostico anterior"
    t = g[(g.park == park) & (g.temp_ == temp)].clima.astype(str).str.extract(r"(-?\d+) deg")[0].astype(float)
    return (round(t.mean()), "promedio del parque") if t.notna().any() else (75, "neutral")


def pinnacle(j):
    r = {}; archivos = sorted(glob.glob(S("salida", "pinnacle_beisbol_*.csv")))       # uno por ano: la temporada cruza enero
    if not archivos: return r
    z = pd.concat([pd.read_csv(f, encoding="utf-8-sig") for f in archivos[-2:]]); z = z[z.liga == "lmp"]
    z = z[(z.local.map(M.ap) == j["h"]) & (z.visita.map(M.ap) == j["a"])]
    if z.empty: return r
    d = (pd.to_datetime(z.inicio_utc, utc=True).dt.tz_localize(None) - j["ini"]).abs(); z = z[(d == d.min()) & (d <= pd.Timedelta(hours=2))]
    dec = lambda x: 1 + (x / 100 if x > 0 else 100 / -x)
    m = z[z.mercado == "moneyline"]; m = m[m.ts_utc == m.ts_utc.max()]; q = {x.lado: dec(x.momio) for x in m.itertuples()}
    if {"home", "away"} <= set(q): r["ml"] = (q["home"], q["away"])
    m = z[z.mercado == "total"]; m = m[m.ts_utc == m.ts_utc.max()]; q = {}
    for x in m.itertuples(): q.setdefault(x.linea, {})[x.lado] = dec(x.momio)
    q = [(abs(1 / v["over"] - 1 / v["under"]), k, v) for k, v in q.items() if {"over", "under"} <= set(v)]
    if q: _, k, v = min(q, key=lambda t: t[:2]); r["tot"] = (k, v["over"], v["under"])
    return r


def dobles(J):
    """ids de los juegos por jugar que son doble cartelera (7 entradas): mismos equipos y fecha, aunque la reposicion traiga el local cambiado.
    Cuenta tambien lo ya registrado: el juego 1 sale del calendario en cuanto empieza."""
    v = {str(j["gp"]): (j["x"]["fecha"], frozenset((M.ap(j["x"]["home"]["nombre"]), M.ap(j["x"]["away"]["nombre"])))) for j in J}; hoy = set(v)
    if os.path.exists(HIST):
        with open(HIST, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh): v.setdefault(r["id"], (r["fecha"], frozenset((M.ap(r["local"]), M.ap(r["visita"])))))
    c = collections.Counter(v.values()); return {k for k in hoy if c[v[k]] > 1}


def predecir(datos, dias, ahora):
    P = json.load(open(S("modelos", "bayes_lmp.json"), encoding="utf-8")); J = proximos(dias, ahora)
    g, L = M.cargar(datos); hasta = str(g.fecha.max().date())
    if not J: return [], hasta
    N = lanzadores(datos); f = S("semillas", "lmp_abridores_2026.csv"); an = {}
    if os.path.exists(f):
        for r in csv.DictReader(open(f, encoding="utf-8-sig", newline="")): an[(r["fecha"], M.ap(r["equipo"]))] = r["abridor"]
    filas, ids, piz = [], {}, {}; con_historia = set(N.player_id)
    for j in J:
        x = j["x"]; F = pd.Timestamp(x["fecha"]); temp = F.year if F.month >= 7 else F.year - 1
        hr = int(x["hora"][:2]) + int(x["hora"][3:5]) / 60 + PARQUES.get(j["park"], (0, 0, -1))[2]
        j["t"], j["tf"] = temperatura(j["park"], j["ini"], g, temp, j["gp"]); ids[j["gp"]] = {}
        for lado, es, e in (("home", 1, j["h"]), ("away", 0, j["a"])):
            nom = x[lado].get("probable") or an.get((x["fecha"], e)); nom = nom.get("nombre") if isinstance(nom, dict) else nom
            pid = buscar(N, nom, e, temp) if nom else None
            if temp not in piz: piz[temp] = pizarra(temp)
            if (j["gp"], es) in piz[temp]:                      # la pizarra oficial manda sobre la prensa y trae el id del lanzador
                pid, nom = piz[temp][(j["gp"], es)]; pid = pid if pid in con_historia else None
            j["ab_" + lado] = (nom + ("" if pid else " (sin cruce en LMP)")) if nom else ""
            if pid: ids[j["gp"]][es] = pid
        filas.append(dict(gp=j["gp"], fecha=F, temp_=temp, h=j["h"], a=j["a"], rh=np.nan, ra=np.nan, clima="%d degrees" % j["t"], wind="", park=j["park"], hr=hr))
    g = pd.concat([g[~g.gp.isin(ids)], pd.DataFrame(filas)], ignore_index=True)
    g = g.sort_values(["fecha", "hr", "gp"], kind="stable").reset_index(drop=True); g["dh"] = g.duplicated(["fecha", "h", "a"], keep=False) | g.gp.astype(str).isin(dobles(J))
    O, _, _, _ = M.Datos(g, M.rasgos(g, L, ids)).correr(P["grupos"], P["th"]); ix = {k: i for i, k in enumerate(g.gp)}; out = []
    for j in J:
        i = ix[j["gp"]]; p, Q = M.dist(O[i], math.exp(P["th"][7])); x = j["x"]; k = np.arange(81); mu = np.exp(O[i][:2] + O[i][2:4] / 2)
        r = dict.fromkeys(COLS, ""); q = pinnacle(j)
        r.update(id=j["gp"], fecha=x["fecha"], hora=x["hora"], local=x["home"]["nombre"], visita=x["away"]["nombre"], registrado=ahora.strftime("%Y-%m-%dT%H:%M:%SZ"),
                 abridor_local=j["ab_home"], abridor_visita=j["ab_away"], temp_f=j["t"], temp_fuente=j["tf"], entradas=7 if g.dh[i] else 9,
                 carreras_local=round(float(mu[0]), 2), carreras_visita=round(float(mu[1]), 2), total=round(float(Q @ k), 2), p_local=round(float(p), 4))
        if "ml" in q:
            c1, c2 = q["ml"]; pm = (1 / c1) / (1 / c1 + 1 / c2); w = P["peso_ganador"]; pz = float(M.sg((1 - w) * M.lg(pm) + w * M.lg(p)))
            e = max(((pz * c1 - 1, "local"), ((1 - pz) * c2 - 1, "visita")))
            r.update(ml_local=round(c1, 3), ml_visita=round(c2, 3), p_local_mezcla=round(pz, 4), pick_ganador=e[1], ev_ganador=round(e[0], 4))
        if "tot" in q:
            ln, c1, c2 = q["tot"]; o, u = Q[k > ln].sum(), Q[k < ln].sum(); po = float(o / (o + u)); pm = (1 / c1) / (1 / c1 + 1 / c2)
            w = P["mezcla_total"]; pz = float(M.sg(w[0] + w[1] * M.lg(pm) + w[2] * M.lg(po))); e = max(((pz * c1 - 1, "over"), ((1 - pz) * c2 - 1, "under")))
            r.update(linea=ln, over=round(c1, 3), under=round(c2, 3), p_over=round(po, 4), p_over_mezcla=round(pz, 4), pick_total=e[1], ev_total=round(e[0], 4))
        r["_dist"] = {str(l): round(float(Q[k > l].sum()), 4) for l in np.arange(6.5, 15, 1)}; out.append(r)
    return out, hasta


def historial(R, datos):
    H = {}
    if os.path.exists(HIST): H = {r["id"]: r for r in csv.DictReader(open(HIST, encoding="utf-8-sig", newline=""))}
    for r in R: H[str(r["id"])] = {c: r[c] for c in COLS}           # solo llegan juegos sin empezar
    g, _ = M.cargar(datos); res = {str(a): (b, c) for a, b, c in zip(g.gp, g.rh, g.ra)}
    for k, r in H.items():
        if k in res: r["real_local"], r["real_visita"] = int(res[k][0]), int(res[k][1])
    H = sorted(H.values(), key=lambda r: (r["fecha"], r["hora"], str(r["id"])))
    with open(HIST, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(H)
    return H


def resumen(H):
    """Mezcla contra Pinnacle sin margen (log-loss, positivo = gana la mezcla) y apuestas sombra de 1 u con EV >= 4 %."""
    out = {"juegos": len(H), "con_resultado": sum(r["real_local"] != "" for r in H)}
    for nm, c1, c2, pz, pk, ev in (("ganador", "ml_local", "ml_visita", "p_local_mezcla", "pick_ganador", "ev_ganador"),
                                   ("total", "over", "under", "p_over_mezcla", "pick_total", "ev_total")):
        d, u = [], []
        for r in H:
            v = [num(r[c]) for c in (c1, c2, pz, ev, "real_local", "real_visita")]
            if None in v: continue
            a, b, p, e, x, y = v; dif = x - y if nm == "ganador" else x + y - float(r["linea"])
            if dif == 0: continue
            gana1 = dif > 0; pm = (1 / a) / (1 / a + 1 / b); d.append(float(M.ll(pm, gana1) - M.ll(p, gana1)))
            if e >= EV_MIN:
                l1 = r[pk] in ("local", "over"); u.append((a if l1 else b) - 1 if l1 == gana1 else -1.0)
        out[nm] = {"n": len(d), "vs_pinnacle_milesimas": round(1000 * float(np.mean(d)), 2) if d else None,
                   "z": round(float(np.mean(d) / np.std(d, ddof=1) * len(d) ** .5), 2) if len(d) >= 30 else None,
                   "apuestas_ev4": len(u), "ganadas": sum(x > 0 for x in u), "unidades": round(sum(u), 2)}
    return out


def main():
    a = argparse.ArgumentParser(); a.add_argument("--dias", type=float, default=1.5); a.add_argument("--ver", action="store_true"); a.add_argument("--datos", default="")
    a = a.parse_args(); datos = a.datos or next((d for d in (S("datos"), S("trabajo", "datos", "datos")) if os.path.exists(os.path.join(d, "beisbol.csv"))), S("datos"))
    ahora = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None); R, hasta = predecir(datos, a.dias, ahora); H = historial(R, datos); res = resumen(H)
    json.dump({"generado": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"), "datos_hasta": hasta, "partidos": [{**{c: r[c] for c in COLS}, "p_over_por_linea": r["_dist"]} for r in R]},
              open(S("salida", "bayes_lmp.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(res, open(S("salida", "bayes_lmp_resumen.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.ver:
        for r in R: print({c: r[c] for c in COLS if r[c] != ""}, r["_dist"])
    print("Bayes LMP: %d juegos registrados; %s" % (len(R), res))


if __name__ == "__main__":
    main()
