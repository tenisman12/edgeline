# -*- coding: utf-8 -*-
"""
utilidades/detector_cuotas_altas.py - DETECTOR DE CUOTAS ALTAS (30-dic-2026, Alejandro: "donde se junten la probabilidad, el edge,
el conjunto de angulos"). Ganador a 2.10 o mas en LMP, MLB, NHL, NFL, NBA, NCAAMB, NCAAF y futbol (sin empate).
Es una lista de CONSIDERACION aparte: no es pick, no entra a la lectura unica y no cambia ninguna probabilidad ni EV.

Tres piezas por equipo, con cortes fijos escritos antes de medir (trabajo/minar/2026-12-30_detector_cuotas_altas.md):
  probabilidad  p del detector >= 40 %
  edge          p x cuota - 1 >= 5 % y P(EV > 0) >= 0.75
  angulos       la suma de los angulos activos mueve >= 1 pp hacia el equipo y hay mas a favor que en contra
JUNTA = las tres. La p del detector parte de la casa sin comision y se mueve con el desacuerdo del modelo, los rasgos as-of del equipo
(nucleo/rasgos_equipo.py; K-BB% del abridor en LMP) y los angulos de nucleo/angulos.py, con pesos aprendidos (logistica con offset y
prior N(0, sd), posterior de Laplace).

    python utilidades/detector_cuotas_altas.py --hoy         lista de los partidos por jugar -> salida/detector_cuotas_altas.json y registro
    python utilidades/detector_cuotas_altas.py --calificar   resultados en vivo -> salida/detector_cuotas_altas_vivo.json
    python utilidades/detector_cuotas_altas.py --medir [LMP,NHL...]   walk-forward y modelos/detector_cuotas_altas.json (numpy y scipy, fuera de Actions)
--hoy y --calificar usan solo la biblioteca estandar. PowerShell: cd C:\\Edgeline_repo ; $env:EDGELINE_BASE = "C:\\Edgeline_repo"
"""
import sys as _sys
try:
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
import contextlib, csv, datetime as dt, io, json, math, os, pickle, sys
from collections import defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(AQUI))
os.environ["EDGELINE_BASE"] = REPO          # sin esto nucleo.io busca los datos en otra carpeta y los angulos salen vacios
sys.path.insert(0, REPO); sys.path.insert(0, AQUI)
from nucleo import angulos as ANG, lineas_hist as LH, rasgos_equipo as RE  # noqa: E402
from nucleo.mercado import sin_vig_ganador  # noqa: E402

# mismas cuentas que rasgos_equipo ya trae para beisbol y NHL: (archivo, a favor, en contra, margen "cerrado", margen de paliza)
RE.FUENTE.setdefault("NFL", ("americano.csv", "points", "points_opp", 3, 17))
RE.FUENTE.setdefault("NCAAFB", ("americano.csv", "points", "points_opp", 3, 17))
RE.FUENTE.setdefault("NBA", ("nba.csv", "points", "points_opp", 3, 20))
RE.FUENTE.setdefault("NCAAMB", ("nba.csv", "points", "points_opp", 3, 20))

S = lambda *a: os.path.join(REPO, *a)
MODELO, SALIDA = S("modelos", "detector_cuotas_altas.json"), S("salida", "detector_cuotas_altas.json")
HIST, VIVO = S("salida", "historial_detector_cuotas_altas.csv"), S("salida", "detector_cuotas_altas_vivo.json")
RESULT = S("trabajo", "minar", "2026-12-30_detector_cuotas_altas_resultados.json")

CUOTA_MIN, P_MIN, EV_MIN, PEV_MIN, ANG_MIN = 2.10, 0.40, 0.05, 0.75, 1.0
SD_GRID = (0.05, 0.10, 0.20)
GRUPOS = ("LMP", "MLB", "NHL", "NFL", "NBA", "NCAAMB", "NCAAFB", "FUTBOL")
FUT = ("premier", "laliga", "seriea", "bundesliga", "ligue1", "ligamx", "mls")
# no se pueden reconstruir igual en el pasado: calendario futuro, abridor anunciado, lesiones, historial en vivo
FUERA = {"Q3", "Q4", "H15", "B11", "S9", "S15", "S16", "K14"} | {"R%d" % i for i in range(4, 12)}
DIF = ["racha", "ult_marg", "wpct", "suerte", "cerrados", "dif_L5", "dif_L10", "dif_temp", "tendencia", "descanso", "b2b", "j5",
       "revancha", "ult_paliza_perdida", "ult_paliza_ganada"]
BASE = ["es_local", "nivel", "d_modelo"]
CAMPOS = ["id", "liga", "fecha", "hora", "local", "visita", "equipo", "lado", "cuota", "casa", "p_casa", "p_modelo", "p_detector", "ev", "p_ev_pos",
          "angulos_pp", "a_favor", "en_contra", "ok_prob", "ok_edge", "ok_angulos", "piezas", "junta", "registrado", "resultado", "unidades"]


def grupo(liga):
    return "FUTBOL" if (liga or "").lower() in FUT else (liga or "").upper()


def dec(ml):
    ml = LH._f(ml)
    return None if not ml or abs(ml) < 100 else (1 + ml / 100.0 if ml > 0 else 1 + 100.0 / -ml)


def lg(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def sg(z):
    return 1 / (1 + math.exp(-max(-35.0, min(35.0, z))))


def angulos_de(p, todos=None, detalle=None):
    """{codigo: x} (+ apunta al local) con las definiciones de nucleo/angulos.py, menos FUERA."""
    guardado = ANG._rober_x, ANG._senal_modelo, ANG._deriva_modelo
    ANG._rober_x, ANG._senal_modelo, ANG._deriva_modelo = (lambda *a: {}), (lambda *a: None), (lambda *a: None)
    try:
        A = [a for a in ANG.calcular(p, todos) if a["codigo"] not in FUERA]
        if todos is not None:
            from nucleo import revisar_angulos as REV
            A = REV.revisar(p, A, todos)[0]
        if detalle is not None:
            detalle.update({a["codigo"]: a.get("detalle") for a in A})
        return {a["codigo"]: float(a["x"]) for a in A}
    finally:
        ANG._rober_x, ANG._senal_modelo, ANG._deriva_modelo = guardado


def rasgos_lado(lado, q, pm, x, sp, angs):
    """rasgos vistos desde un equipo. q = p de la casa y pm = p del modelo para ese equipo; x = rasgos_juego (local - visita)."""
    s = 1.0 if lado == "home" else -1.0
    v = {"es_local": float(lado == "home"), "nivel": lg(q), "d_modelo": 0.0 if pm is None else max(-1.0, min(1.0, lg(pm) - lg(q)))}
    if x is not None:
        v.update({"r_" + k: s * float(x.get("d_" + k, 0.0)) for k in DIF})
    if sp is not None:
        v["r_sp_kbb"] = s * sp
    v.update({"a_" + k: s * z for k, z in angs.items()})
    return v


# ----------------------------------------------------------------------------------------------- aplicar (stdlib)
def evaluar(m, v, q, cuota):
    """m = modelo del deporte (json), v = rasgos_lado. Devuelve p, ev, P(EV>0), pp de los angulos y las tres piezas."""
    N = m["rasgos"]; z = [1.0] + [(v.get(k, 0.0) - m["mu"][i]) / m["sd_x"][i] for i, k in enumerate(N)]
    eta = lg(q) + sum(a * b for a, b in zip(m["w"], z))
    var = sum(z[i] * m["cov"][i][j] * z[j] for i in range(len(z)) for j in range(len(z)))
    p = sg(eta); se = math.sqrt(max(var, 1e-12)); ev = p * cuota - 1
    pev = 0.5 * math.erfc((lg(1 / cuota) - eta) / (se * math.sqrt(2)))
    ang = []
    for i, k in enumerate(N):
        if k.startswith("a_") and v.get(k):
            b = m["w"][1 + i] * v[k] / m["sd_x"][i]
            ang.append((k[2:], 100 * (sg(lg(p)) - sg(lg(p) - b)), v[k] > 0))
    pp = 100 * (p - sg(eta - sum(m["w"][1 + i] * v.get(k, 0.0) / m["sd_x"][i] for i, k in enumerate(N) if k.startswith("a_"))))
    return dict(p=p, ev=ev, pev=pev, ang_pp=pp, angulos=sorted(ang, key=lambda t: -abs(t[1])), **piezas(p, ev, pev, pp, [a[1] for a in ang]))


def piezas(p, ev, pev, pp, ang):
    r = dict(ok_prob=p >= P_MIN, ok_edge=ev >= EV_MIN and pev >= PEV_MIN,
             ok_angulos=pp >= ANG_MIN and sum(a > 0 for a in ang) > sum(a < 0 for a in ang))
    r["n_piezas"] = sum(r.values()); return r


# ----------------------------------------------------------------------------------------------- medir (numpy)
def _modelo_asof(g):
    """{gamePk: (p local, p visita)} del modelo, as-of (utilidades/minar_situacionales.py)."""
    cache = os.environ.get("DETECTOR_CACHE")
    ruta = cache and os.path.join(cache, "m_%s.pkl" % g)
    if ruta and os.path.exists(ruta):
        F = pickle.load(open(ruta, "rb"))
    else:
        import minar_situacionales as M
        M.evaluar = lambda *a, **k: None
        with contextlib.redirect_stdout(io.StringIO()):
            {"NHL": lambda: M.correr_hockey("NHL"), "NBA": lambda: M.correr_basquet(g), "NCAAMB": lambda: M.correr_basquet(g),
             "NFL": lambda: M.correr_americano(g), "NCAAFB": lambda: M.correr_americano(g), "FUTBOL": M.correr_futbol,
             "MLB": lambda: M.correr_beisbol([g]), "LMP": lambda: M.correr_beisbol([g])}[g]()
        F = M.ULTIMO["BEISBOL" if g in ("MLB", "LMP") else g][0]
    return {str(r["gp"]): (r["p"], r["paway"] if r.get("paway") is not None else 1 - r["p"]) for r in F}


def _cuotas(g):
    """LH.Lineas con (cuota local, cuota visita): mediana de las casas, cierre si lo hay."""
    L = LH.Lineas(g.lower())
    if g == "NFL":
        for r in LH._filas("mercado", "nfl_lineas.csv"):
            a, b = dec(r["home_moneyline"]), dec(r["away_moneyline"])
            if a and b:
                L.poner(r["game_id"], None, None, None, (a, b))
        return L
    med = lambda v: (sorted(v)[(len(v) - 1) // 2] + sorted(v)[len(v) // 2]) / 2
    J = defaultdict(lambda: ([], []))
    for r in LH._filas("mercado", "espn_cuotas.csv"):
        if r["liga"] != g.lower() or any(c in (r.get("casa") or "").lower() for c in LH.CASAS_FUERA + ("live",)):
            continue
        a, b = dec(r["ml_home_close"]), dec(r["ml_away_close"])
        if not (a and b):
            a, b = dec(r["ml_home"]), dec(r["ml_away"])
        if a and b and 1.0 <= 1 / a + 1 / b <= 1.15:
            J[r["game_id"].split(".")[0]][0].append(a); J[r["game_id"].split(".")[0]][1].append(b)
    orig = LH.cargar(g.lower())                 # reusa sus nombres y fechas por game_id
    inv = {id(d): (eq, f) for eq, D in orig.por_eq.items() for f, d in D.items()}
    for gid, (a, b) in J.items():
        d = (med(a), med(b)); L.por_id[gid] = d
        k = inv.get(id(orig.por_id.get(gid)))
        if k:
            L.por_eq.setdefault(k[0], {})[k[1]] = d
    return L


def temporada(g, f):
    a = int(f[:4])
    return a if g == "MLB" else (a if int(f[5:7]) >= 7 else a - 1)


def am(d):
    return round((d - 1) * 100, 1) if d >= 2 else round(-100 / (d - 1), 1)


def cargar(g):
    """una fila por equipo candidato: el perro de cada juego (futbol: los dos equipos)."""
    PM = _modelo_asof(g); out = []

    def meter(liga, gp, f, local, visita, dl, dv, y, x, sp, q=None):
        m = PM.get(str(gp))
        ph, pa = q or sin_vig_ganador([1 / dl, 1 / dv], liga.lower())
        p = {"liga": liga.lower(), "fecha": f, "home": {"nombre": local}, "away": {"nombre": visita}, "emparejado": {"home": local, "away": visita},
             "cuotas": {"ml_home": am(dl), "ml_away": am(dv)}, "modelo": {"p_home": m[0], "p_away": m[1]} if m else {}}
        A = angulos_de(p)
        for lado, c, q_, gana in (("home", dl, ph, y == 1), ("away", dv, pa, y == 0)):
            if g != "FUTBOL" and c != max(dl, dv) or dl == dv:
                continue
            out.append(dict(liga=liga, fecha=f, temp=temporada(liga.upper(), f), cuota=c, q=q_, gana=bool(gana),
                            v=rasgos_lado(lado, q_, None if m is None else m[0 if lado == "home" else 1], x, sp, A)))
    if g == "FUTBOL":
        for r in LH._filas("mercado", "futbol_cuotas.csv"):
            o = [LH._f(r.get(k)) for k in ("fd_AvgCH", "fd_AvgCD", "fd_AvgCA")]
            if str(r["gamePk"]) in PM and all(o) and min(o) > 1 and r.get("fd_FTR") in ("H", "D", "A"):
                q = sin_vig_ganador([1 / c for c in o], r["league"].lower())
                meter(r["league"], r["gamePk"], r["game_date"][:10], r["home"], r["away"], o[0], o[2],
                      {"H": 1, "A": 0, "D": None}[r["fd_FTR"]], None, None, (q[0], q[2]))
    else:
        J = RE.Historial(g).juegos()
        if g == "LMP":
            import entrenar_filtro_perro_lmp as FP
            from nucleo import abridor_asof as AB
            A = AB.Abridores("LMP"); idx = defaultdict(list)
            for r in J:
                idx[(r["fecha"], r["local"], r["visita"])].append(r)
            for m in FP.mercado():
                if len(m["fecha"]) != 10 or m["fecha"][4] != "-":
                    continue
                # BetExplorer fecha en UTC y la serie repite el cruce: se exige el mismo marcador
                c = [r for k in (0, -1, 1) for r in idx.get(((dt.date.fromisoformat(m["fecha"]) + dt.timedelta(days=k)).isoformat(), m["local"], m["visita"]), [])
                     if not r.get("_u") and abs(r["total"] - m["cl"] - m["cv"]) < .5 and r["y"] == m["y"]]
                if c:
                    r = c[0]; r["_u"] = True
                    a, b = A.del_juego(r["fecha"], m["local"]), A.del_juego(r["fecha"], m["visita"])
                    meter(g, r["gamePk"], r["fecha"], r["local"], r["visita"], m["dl"], m["dv"], r["y"], r["x"],
                          None if a is None or b is None else a["sp_kbb"] - b["sp_kbb"])
        else:
            C = _cuotas(g)
            for r in J:
                d = C.get(r["gamePk"], r["fecha"], r["local"], r["visita"])
                if d:
                    meter(g, r["gamePk"], r["fecha"], r["local"], r["visita"], d[0], d[1], r["y"], r["x"], None)
    out.sort(key=lambda r: r["fecha"])
    return out


def ajustar(X, y, off, sd):
    import numpy as np
    w = np.zeros(X.shape[1] + 1); Z = np.c_[np.ones(len(X)), X]; pr = np.r_[1.0, np.full(X.shape[1], 1 / sd ** 2)]
    for _ in range(25):
        p = 1 / (1 + np.exp(-(off + Z @ w))); H = (Z * (p * (1 - p))[:, None]).T @ Z + np.diag(pr)
        d = np.linalg.solve(H, Z.T @ (y - p) - pr * w); w += d
        if np.abs(d).max() < 1e-8:
            break
    return w, np.linalg.inv(H)


def entrenar(F):
    """ajuste con todas las filas F; sd elegido con la ultima temporada de F como prueba."""
    import numpy as np
    N = BASE + sorted({k for r in F for k in r["v"] if k not in BASE and k[0] == "r"}) + sorted({k for r in F for k in r["v"] if k[:2] == "a_"})
    X = np.array([[r["v"].get(k, 0.0) for k in N] for r in F]); y = np.array([float(r["gana"]) for r in F])
    off = np.array([lg(r["q"]) for r in F]); T = np.array([r["temp"] for r in F])
    usa = np.array([(np.abs(X[:, j]) > 1e-9).sum() >= 30 for j in range(len(N))])      # angulo con menos de 30 casos: fuera
    N = [n for n, u in zip(N, usa) if u]; X = X[:, usa]
    mu, s = X.mean(0), X.std(0); s[s < 1e-9] = 1.0; Z = (X - mu) / s
    sd = 0.10; a, b = T < T.max(), T == T.max()
    if a.sum() >= 300 and b.sum() >= 80:
        def ll(e):
            w, _ = ajustar(Z[a], y[a], off[a], e); t = off[b] + w[0] + Z[b] @ w[1:]
            return (np.logaddexp(0, t) - y[b] * t).mean()
        sd = min(SD_GRID, key=ll)
    w, C = ajustar(Z, y, off, sd)
    return dict(rasgos=N, mu=mu.round(6).tolist(), sd_x=s.round(6).tolist(), w=w.round(6).tolist(), cov=[[float("%.3g" % c) for c in f] for f in C],
                sd_prior=sd, n=len(F), desde=F[0]["fecha"], hasta=F[-1]["fecha"])


def resumen(R):
    n = len(R)
    if not n:
        return dict(n=0)
    R = sorted(R, key=lambda r: r["fecha"]); u = [r["cuota"] - 1 if r["gana"] else -1.0 for r in R]; m = sum(u) / n; h = n // 2
    de = math.sqrt(sum((a - m) ** 2 for a in u) / (n - 1)) if n > 1 else 0
    return dict(n=n, ganados=sum(r["gana"] for r in R), acierto=round(100 * sum(r["gana"] for r in R) / n, 1), promete=round(100 * sum(r["p"] for r in R) / n, 1),
                cuota=round(sum(r["cuota"] for r in R) / n, 2), equilibrio=round(100 * n / sum(r["cuota"] for r in R), 1), roi=round(100 * m, 1),
                z=round(m / (de / math.sqrt(n)), 2) if de else 0.0, mitades=[round(100 * sum(v) / max(len(v), 1), 1) for v in (u[:h], u[h:])])


def fuera_de_muestra(g):
    F = cargar(g); out = []; T = sorted({r["temp"] for r in F})
    for t in T:
        tr, te = [r for r in F if r["temp"] < t], [r for r in F if r["temp"] == t]
        if len(tr) < 600:
            continue
        m = entrenar(tr)
        for r in te:
            if r["cuota"] >= CUOTA_MIN:
                e = evaluar(m, r["v"], r["q"], r["cuota"]); out.append(dict(r, grupo=g, **e))
    return F, out


REGLAS = {"JUNTA las tres (principal)": lambda r: r["n_piezas"] == 3, "todos los de 2.10+": lambda r: True,
          "solo probabilidad": lambda r: r["ok_prob"], "solo edge": lambda r: r["ok_edge"], "solo angulos": lambda r: r["ok_angulos"],
          "probabilidad + edge": lambda r: r["ok_prob"] and r["ok_edge"], "probabilidad + angulos": lambda r: r["ok_prob"] and r["ok_angulos"],
          "edge + angulos": lambda r: r["ok_edge"] and r["ok_angulos"], "edge sin angulos": lambda r: r["ok_edge"] and not r["ok_angulos"],
          "ninguna pieza": lambda r: r["n_piezas"] == 0, "cuota 3.00+": lambda r: r["cuota"] >= 3}


def _uno(g):
    F, R = fuera_de_muestra(g)
    return g, len(F), R, entrenar(F)


def medir(gs):
    from concurrent.futures import ProcessPoolExecutor
    todo, tabla, mods = [], {}, {}
    with ProcessPoolExecutor(min(4, len(gs))) as ex:
        for g, n, R, m in ex.map(_uno, gs):
            todo += R; mods[g] = m
            tabla[g] = dict(filas=n, desde_prueba=min((r["fecha"] for r in R), default=None), reglas={k: resumen([r for r in R if f(r)]) for k, f in REGLAS.items()},
                            por_temporada={t: resumen([r for r in R if r["temp"] == t and r["n_piezas"] == 3]) for t in sorted({r["temp"] for r in R})})
    tabla["TODAS"] = dict(filas=len(todo), reglas={k: resumen([r for r in todo if f(r)]) for k, f in REGLAS.items()})
    if os.environ.get("DETECTOR_CACHE"):
        pickle.dump([{k: v for k, v in r.items() if k != "v"} for r in todo], open(os.path.join(os.environ["DETECTOR_CACHE"], "oos.pkl"), "wb"))
    for g, d in tabla.items():
        print("\n== %s (%d filas, prueba desde %s)" % (g, d["filas"], d.get("desde_prueba")))
        for k, x in d["reglas"].items():
            if x["n"]:
                print("  %-28s %5d de %5d (%4.1f %%, promete %4.1f, equilibrio %4.1f) cuota %.2f ROI %+6.1f %% z %+.2f mitades %+.1f / %+.1f" % (
                    k, x["ganados"], x["n"], x["acierto"], x["promete"], x["equilibrio"], x["cuota"], x["roi"], x["z"], *x["mitades"]))
    if set(gs) == set(GRUPOS):
        ahora = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        with io.open(RESULT, "w", encoding="utf-8") as fh:
            json.dump(dict(generado=ahora, cortes=[CUOTA_MIN, P_MIN, EV_MIN, PEV_MIN, ANG_MIN], ligas=tabla), fh, ensure_ascii=False, indent=1)
        hist = {g: dict(junta=d["reglas"]["JUNTA las tres (principal)"], todos=d["reglas"]["todos los de 2.10+"]) for g, d in tabla.items()}
        with io.open(MODELO, "w", encoding="utf-8") as fh:
            json.dump(dict(generado=ahora, nota="Consideracion aparte: no es pick ni cambia p ni EV.", historia=hist, ligas=mods), fh, ensure_ascii=False)


# ----------------------------------------------------------------------------------------------- hoy (stdlib)
def _ahora():
    return dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)          # CDMX


def _pinnacle_lmp():
    """{(fecha CDMX, local, visita): (cuota local, cuota visita)} de la ultima foto de ESE juego. proximos.json repite la del dia
    anterior de la serie, por eso LMP no se toma de ahi."""
    norm = lambda t: LH.io.norm(str(t).replace("Algodonerose", "Algodoneros de"))
    U = {}
    import glob
    for f in glob.glob(S("salida", "pinnacle_beisbol_*.csv")) + glob.glob(S("salida", "lmp_lineas_*.csv")):
        with io.open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("liga", "lmp") != "lmp" or r["mercado"] != "moneyline" or not r["momio"] or r["ts_utc"] >= r["inicio_utc"]:
                    continue
                dia = (dt.datetime.fromisoformat(r["inicio_utc"].replace("Z", "+00:00")) - dt.timedelta(hours=6)).date().isoformat()
                U.setdefault((dia, norm(r["local"]), norm(r["visita"])), {}).setdefault(r["ts_utc"], {})[r["lado"]] = dec(r["momio"])
    out = {}
    for k, fotos in U.items():
        ok = [t for t, d in fotos.items() if d.get("home") and d.get("away")]
        if ok:
            out[k] = (fotos[max(ok)]["home"], fotos[max(ok)]["away"])
    return out


def _kbb_lmp(p, local, visita):
    try:
        from nucleo import abridor_asof as AB
        A = _kbb_lmp.A = getattr(_kbb_lmp, "A", None) or AB.Abridores("LMP")
        r = [A.actual(p[l]["probable"], str(temporada("LMP", p["fecha"])), e) if p[l].get("probable") else None for l, e in (("home", local), ("away", visita))]
        return r[0]["sp_kbb"] - r[1]["sp_kbb"] if all(r) else None
    except Exception as e:
        print("abridores LMP:", e); return None


def hoy(ver=True):
    M = json.load(io.open(MODELO, encoding="utf-8")); P = json.load(io.open(S("salida", "proximos.json"), encoding="utf-8"))["partidos"]
    ahora = _ahora().strftime("%Y-%m-%dT%H:%M"); lista, sin_cuota, sin_datos, rasg, pin = [], [], [], {}, _pinnacle_lmp()
    for p in P:
        g = grupo(p.get("liga")); m = M["ligas"].get(g)
        if not m or p.get("pretemporada") or "%sT%s" % (p["fecha"], p.get("hora") or "23:59") <= ahora:
            continue
        nom = "%s %s %s @ %s" % (p["liga"].upper(), p["fecha"], p["away"]["nombre"], p["home"]["nombre"]); c = p.get("cuotas") or {}
        eq = p.get("emparejado") or {}; local, visita = eq.get("home"), eq.get("away"); casa = c.get("casa")
        dl, dv, de = dec(c.get("ml_home")), dec(c.get("ml_away")), dec(c.get("ml_draw"))
        if g == "LMP":
            dl, dv = pin.get((p["fecha"], LH.io.norm(local or p["home"]["nombre"]), LH.io.norm(visita or p["away"]["nombre"])), (None, None)); casa = "Pinnacle"
        if not dl or not dv or (g == "FUTBOL" and not de):
            sin_cuota.append(nom); continue
        T = ANG._calendario(p["liga"])
        if local not in T or visita not in T:          # sin calendario no hay angulos: no se evalua a medias
            sin_datos.append(nom); continue
        x = None
        if g != "FUTBOL":
            if g not in rasg:
                rasg[g] = RE.Historial(g)
            x = rasg[g].rasgos_proximo(local, visita, p["fecha"])
            if x is None:
                sin_datos.append(nom); continue
        mod = p.get("modelo") or {}; q = sin_vig_ganador([1 / dl, 1 / dv] + ([1 / de] if g == "FUTBOL" else []), p["liga"].lower())
        det = {}; A = angulos_de(dict(p, cuotas={"ml_home": am(dl), "ml_away": am(dv)}), P, det); sp = _kbb_lmp(p, local, visita) if g == "LMP" else None
        for lado, cu, q_, pm in (("home", dl, q[0], mod.get("p_home")), ("away", dv, q[1], mod.get("p_away"))):
            if cu < CUOTA_MIN or (g != "FUTBOL" and cu != max(dl, dv)) or dl == dv:
                continue
            e = evaluar(m, rasgos_lado(lado, q_, pm, x, sp, A), q_, cu)
            tx = lambda s: [dict(codigo=k, nombre=det.get(k) or ANG.NOMBRES.get(k, k), pp=round(b, 1)) for k, b, suyo in e["angulos"] if b * s >= 0.05]
            lista.append(dict(id=str(p.get("id")), liga=p["liga"], fecha=p["fecha"], hora=p.get("hora"), local=local, visita=visita,
                              partido="%s @ %s" % (p["away"]["nombre"], p["home"]["nombre"]), equipo=p[lado]["nombre"], lado=lado, cuota=round(cu, 3), casa=casa,
                              p_casa=round(q_, 4), p_modelo=None if pm is None else round(pm, 4), p_detector=round(e["p"], 4), ev=round(e["ev"], 4),
                              p_ev_pos=round(e["pev"], 3), cuota_min=round((1 + EV_MIN) / e["p"], 2), angulos_pp=round(e["ang_pp"], 1), a_favor=tx(1), en_contra=tx(-1),
                              ok_prob=e["ok_prob"], ok_edge=e["ok_edge"], ok_angulos=e["ok_angulos"], piezas=e["n_piezas"], junta=e["n_piezas"] == 3))
    lista.sort(key=lambda r: (-r["piezas"], -r["ev"]))
    out = dict(generado_cdmx=ahora, nota="Consideracion aparte: no es pick ni cambia p, EV ni la lectura.",
               cortes=dict(cuota=CUOTA_MIN, probabilidad=P_MIN, edge=EV_MIN, p_ev_pos=PEV_MIN, angulos_pp=ANG_MIN),
               historia={g: h["junta"] for g, h in M["historia"].items()}, equipos=lista, sin_cuota=sin_cuota, sin_datos=sin_datos)
    json.dump(out, io.open(SALIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    registrar(lista)
    if ver:
        print(texto(out))


def texto(o):
    si = lambda b: "SI" if b else "no"; L = ["Cuotas altas, %s CDMX. %s" % (o["generado_cdmx"].replace("T", " "), o["nota"])]
    ang = lambda v: ", ".join("%s (%+.1f pp)" % (a["nombre"], a["pp"]) for a in v) or "ninguno"
    for r in o["equipos"]:
        L.append("\n[%d de 3%s] %s %s %s | %s a %.2f (%s) en %s" % (r["piezas"], ", SE JUNTAN" if r["junta"] else "", r["liga"].upper(), r["fecha"], r["hora"], r["equipo"], r["cuota"], r["casa"], r["partido"]))
        L.append("  probabilidad %s: detector %.1f %%, casa %.1f %%, modelo %s" % (si(r["ok_prob"]), 100 * r["p_detector"], 100 * r["p_casa"], "sin dato" if r["p_modelo"] is None else "%.1f %%" % (100 * r["p_modelo"])))
        L.append("  edge %s: EV %+.1f %%, P(EV > 0) %.0f %%, cuota desde la que entra %.2f" % (si(r["ok_edge"]), 100 * r["ev"], 100 * r["p_ev_pos"], r["cuota_min"]))
        L.append("  angulos %s: suman %+.1f pp. A favor: %s. En contra: %s" % (si(r["ok_angulos"]), r["angulos_pp"], ang(r["a_favor"]), ang(r["en_contra"])))
    h = o["historia"]
    L.append("\nCuando se juntan las tres (temporadas que el modelo no vio): " + "; ".join("%s %d de %d, ROI %+.1f %%" % (g, x["ganados"], x["n"], x["roi"]) for g, x in h.items() if x["n"]))
    if o["sin_cuota"]:
        L.append("Sin cuota todavia: %d partidos" % len(o["sin_cuota"]))
    if o["sin_datos"]:
        L.append("Sin historia suficiente: " + "; ".join(o["sin_datos"]))
    return "\n".join(L)


def _leer():
    if not os.path.exists(HIST):
        return []
    with io.open(HIST, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _escribir(filas):
    with io.open(HIST, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS, extrasaction="ignore"); w.writeheader(); w.writerows(filas)


def registrar(lista):
    """una fila por equipo; antes del inicio se reemplaza con la foto mas reciente. hoy() ya quito los partidos empezados."""
    F = _leer(); pos = {(r["id"], r["lado"]): i for i, r in enumerate(F)}; sello = _ahora().strftime("%Y-%m-%dT%H:%M")
    # si el equipo dejo de pagar 2.10 antes de empezar, su fila se queda con la ultima cuota alta que tuvo
    for q in lista:
        r = dict(q, registrado=sello, **{k: " | ".join("%s %+.1f" % (a["codigo"], a["pp"]) for a in q[k]) for k in ("a_favor", "en_contra")})
        k = (q["id"], q["lado"])
        if k in pos:
            F[pos[k]] = r
        else:
            pos[k] = len(F); F.append(r)
    _escribir(F)


def calificar():
    F = _leer(); hoy_ = _ahora().date()
    for r in F:
        if r.get("resultado"):
            continue
        f = dt.date.fromisoformat(r["fecha"]); T = ANG._calendario(r["liga"])
        c = [g for g in T.get(r["local"], []) if g["local"] and g["rival"] == r["visita"] and g["gf"] is not None and abs((g["fecha"] - f).days) <= 1]
        if r["id"].startswith("mlbapi-"):
            c = [g for g in c if g["gp"] == r["id"].split("-", 1)[1]]
        else:
            c = [g for g in c if g["fecha"] == f] or c
        if len(c) == 1:
            dif = (c[0]["gf"] - c[0]["ga"]) * (1 if r["lado"] == "home" else -1)
            if dif == 0 and grupo(r["liga"]) == "NFL":
                r["resultado"], r["unidades"] = "anulado", 0          # empate: el ganador se devuelve
            else:
                r["resultado"] = "gana" if dif > 0 else "pierde"; r["unidades"] = round(float(r["cuota"]) - 1, 3) if dif > 0 else -1.0
        elif (hoy_ - f).days > 10:
            r["resultado"], r["unidades"] = "anulado", 0
    _escribir(F)
    J = [dict(fecha=r["fecha"], liga=grupo(r["liga"]), cuota=float(r["cuota"]), gana=r["resultado"] == "gana", p=float(r["p_detector"]), n=int(r["piezas"]))
         for r in F if r.get("resultado") in ("gana", "pierde")]
    por = {"%d de 3" % k: resumen([r for r in J if r["n"] == k]) for k in (3, 2, 1, 0)}
    out = dict(generado_cdmx=_ahora().strftime("%Y-%m-%dT%H:%M"), nota="1 u por equipo a la ultima cuota antes del juego. Con 100 de '3 de 3' se le lleva a Alejandro.",
               por_piezas=por, junta_por_liga={g: resumen([r for r in J if r["n"] == 3 and r["liga"] == g]) for g in GRUPOS},
               pendientes=sum(not r.get("resultado") for r in F))
    json.dump(out, io.open(VIVO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Cuotas altas en vivo:", {k: (x.get("ganados"), x["n"], x.get("roi")) for k, x in por.items()}, "pendientes", out["pendientes"])


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--medir" in a:
        k = a.index("--medir"); medir(a[k + 1].upper().split(",") if len(a) > k + 1 else list(GRUPOS))
    if "--hoy" in a:
        hoy()
    if "--calificar" in a:
        calificar()
    if not a:
        print(__doc__)
