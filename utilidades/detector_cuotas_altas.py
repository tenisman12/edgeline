# -*- coding: utf-8 -*-
"""
utilidades/detector_cuotas_altas.py - detector de cuotas altas (perros de 2.10 o más) que pueden salir.
LMP, MLB, NHL y NFL. Es una lista de CONSIDERACIÓN aparte: no es pick, no cambia p, EV ni la lista oficial.

Hipótesis registrada antes de ver resultados: trabajo/minar/2026-12-20_detector_cuotas_altas.md

Dos partes:
  --medir   (numpy + scipy, fuera de Actions) arma cada juego con cuota de mercado y rasgos as-of del perro
            (nucleo/rasgos_equipo.py; abridor K-BB% en LMP con nucleo/abridor_asof.py) y mide walk-forward por temporada:
            A) logística bayesiana con offset logit(p mercado sin vig) y prior N(0, sd) (sd elegido con la temporada previa),
               posterior por Laplace -> p del perro, EV y P(EV>0);
            B) minería de reglas simples (un rasgo, tercil alto o bajo) elegidas SOLO con temporadas previas
               (n >= 150 y z del ROI >= 2.0) y apostadas en la temporada siguiente.
            Guarda modelos/detector_cuotas_altas.json (ajuste con todas las temporadas, para --hoy) y
            trabajo/minar/2026-12-20_detector_cuotas_altas_resultados.json.
  --hoy     (solo stdlib) lee salida/proximos.json y lista los perros de 2.10+ de hoy con p del detector, EV, P(EV>0),
            movimiento de la línea y las reglas que se encienden -> salida/detector_cuotas_altas.json. Registra cada perro
            antes de empezar en salida/historial_detector_cuotas_altas.csv (la última foto antes del juego queda).
  --calificar (solo stdlib) cruza el historial con los resultados de datos/<deporte>.csv ->
            salida/detector_cuotas_altas_vivo.json (n, acierto, ROI y z en vivo, todos y "prometedores", por liga).

Uso (PowerShell):
    cd C:\\Edgeline_repo
    $env:EDGELINE_BASE = "C:\\Edgeline_repo"
    python utilidades/detector_cuotas_altas.py --medir
    python utilidades/detector_cuotas_altas.py --hoy
    python utilidades/detector_cuotas_altas.py --calificar
"""
import sys as _sys
try:
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
import csv, datetime as dt, io, json, math, os, sys
from collections import defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(AQUI))
sys.path.insert(0, REPO); sys.path.insert(0, AQUI)
from nucleo import rasgos_equipo as RE  # noqa: E402

# NFL no está en rasgos_equipo: misma maquinaria con datos/americano.csv (un punto de "cerrado" = 3, paliza = 17)
RE.FUENTE.setdefault("NFL", ("americano.csv", "points", "points_opp", 3, 17))

MODELO = os.path.join(REPO, "modelos", "detector_cuotas_altas.json")
RESULT = os.path.join(REPO, "trabajo", "minar", "2026-12-20_detector_cuotas_altas_resultados.json")
SALIDA = os.path.join(REPO, "salida", "detector_cuotas_altas.json")
HIST = os.path.join(REPO, "salida", "historial_detector_cuotas_altas.csv")
VIVO = os.path.join(REPO, "salida", "detector_cuotas_altas_vivo.json")
CAMPOS = ["id", "liga", "fecha", "hora", "local", "visita", "perro", "lado", "cuota", "casa", "p_mercado", "p_detector", "ev",
          "p_ev_pos", "prometedor", "mov_linea_pp", "reglas", "a_favor", "en_contra", "registrado"]
DATOS = os.path.join(REPO, "datos")
MERC = os.path.join(DATOS, "mercado")

CUOTA_MIN = 2.10          # "cuota alta": el perro paga 2.10 o más (+110)
EV_MIN = 0.05
PEV_MIN = 0.75
SD_GRID = (0.05, 0.10, 0.20, 0.40)
REGLA_N, REGLA_Z = 150, 2.0
LIGAS = ("LMP", "MLB", "NHL", "NFL")

# rasgos del juego (local - visita) que se voltean al lado del perro
DIF = ["racha", "ult_marg", "wpct", "suerte", "cerrados", "dif_L5", "dif_L10", "dif_temp", "tendencia", "descanso",
       "b2b", "j5", "revancha", "ult_paliza_perdida", "ult_paliza_ganada"]
RASGOS = (["perro_local", "lp_perro"] + ["p_" + k for k in DIF] +
          ["racha_perro", "racha_fav", "gira_perro", "temprano", "sp_kbb", "sin_abridor"])
NOMBRE = {
    "perro_local": "el perro es local", "lp_perro": "qué tan perro es (logit p mercado)",
    "p_racha": "racha del perro menos la del favorito", "p_ult_marg": "margen del último juego (perro - fav)",
    "p_wpct": "win % de temporada (perro - fav)", "p_suerte": "suerte: win % - Pitágoras (perro - fav)",
    "p_cerrados": "win % en juegos cerrados (perro - fav)", "p_dif_L5": "diferencial últimos 5 (perro - fav)",
    "p_dif_L10": "diferencial últimos 10 (perro - fav)", "p_dif_temp": "diferencial de temporada (perro - fav)",
    "p_tendencia": "tendencia: dif L10 - dif temporada (perro - fav)", "p_descanso": "días de descanso (perro - fav)",
    "p_b2b": "segunda noche seguida (perro - fav)", "p_j5": "juegos en 5 días (perro - fav)",
    "p_revancha": "revancha: perdió el último cruce (perro - fav)",
    "p_ult_paliza_perdida": "viene de una paliza en contra (perro - fav)",
    "p_ult_paliza_ganada": "viene de ganar por paliza (perro - fav)", "racha_perro": "racha del perro (con signo)",
    "racha_fav": "racha del favorito (con signo)", "gira_perro": "visitas seguidas del perro",
    "temprano": "menos de 10 juegos en la temporada", "sp_kbb": "K-BB% del abridor (perro - fav, LMP)",
    "sin_abridor": "sin abridor conocido (LMP)", "perro_visita": "el perro es visitante",
}


# ----------------------------------------------------------------------------------------------- utilidades
def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def dec(ml):
    ml = _f(ml)
    if not ml:
        return None
    return 1 + ml / 100.0 if ml > 0 else 1 + 100.0 / -ml


def lg(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def sg(z):
    return 1 / (1 + math.exp(-max(-35.0, min(35.0, z))))


def vector(x, dl, dv, sp=None):
    """rasgos del lado perro. x = rasgos_juego (local - visita). Devuelve (lado, cuota, p_mkt_perro, vector)."""
    pl = (1 / dl) / (1 / dl + 1 / dv)
    local = dl > dv          # el perro paga más
    s = 1.0 if local else -1.0
    p = pl if local else 1 - pl
    v = {"perro_local": 1.0 if local else 0.0, "lp_perro": lg(p)}
    for k in DIF:
        v["p_" + k] = s * float(x.get("d_" + k, 0.0))
    v["racha_perro"] = float(x.get("h_racha" if local else "a_racha", 0.0))
    v["racha_fav"] = float(x.get("a_racha" if local else "h_racha", 0.0))
    v["gira_perro"] = 0.0 if local else float(x.get("gira_visita", 0.0))
    v["temprano"] = float(x.get("temprano", 0.0))
    if sp is None:
        v["sp_kbb"], v["sin_abridor"] = 0.0, 1.0
    else:
        v["sp_kbb"], v["sin_abridor"] = s * sp, 0.0
    return ("local" if local else "visita"), (dl if local else dv), p, [v[k] for k in RASGOS]


# ----------------------------------------------------------------------------------------------- datos (medir)
def _indice(H):
    idx = defaultdict(list)
    for r in H.juegos():
        idx[(r["fecha"], r["local"], r["visita"])].append(r)
    return idx


def _buscar(idx, fecha, local, visita, total=None, y=None):
    for dd in (0, -1, 1):
        f = (dt.date.fromisoformat(fecha[:10]) + dt.timedelta(days=dd)).isoformat()
        cand = [c for c in idx.get((f, local, visita), []) if not c.get("_usado")]
        if total is not None:
            cand = [c for c in cand if abs(c["total"] - total) < 0.5 and c["y"] == y]
        if len(cand) == 1 or (cand and total is not None):
            cand[0]["_usado"] = True
            return cand[0]
        if len(cand) > 1:
            return None          # doble cartelera sin marcador: ambiguo
    return None


def filas_lmp():
    import entrenar_filtro_perro_lmp as FP
    from nucleo import abridor_asof as AB
    H = RE.Historial("LMP"); idx = _indice(H); A = AB.Abridores("LMP")
    out = []
    for m in FP.mercado():
        if len(m["fecha"]) != 10 or m["fecha"][4] != "-":
            continue          # fecha sin año (BetExplorer "13.12.")
        r = _buscar(idx, m["fecha"], m["local"], m["visita"], m["cl"] + m["cv"], m["y"])
        if r is None:
            continue
        sh, sa = A.del_juego(r["fecha"], m["local"]), A.del_juego(r["fecha"], m["visita"])
        sp = None if (sh is None or sa is None) else (sh["sp_kbb"] - sa["sp_kbb"])
        out.append(dict(fecha=r["fecha"], temp=int(str(r["temp"])[:4]), dl=m["dl"], dv=m["dv"], y=r["y"], x=r["x"], sp=sp,
                        local=m["local"], visita=m["visita"]))
    return out


def filas_espn(liga):
    from nucleo.equipos import NOMBRE_ABREV
    H = RE.Historial(liga); idx = _indice(H)
    nombres = {}
    with io.open(os.path.join(DATOS, "equipos", "espn_%s_juegos.csv" % liga.lower()), encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            nombres[r["game_id"]] = (r["game_date"], r["local"], r["visita"])
    porjuego = defaultdict(lambda: ([], []))
    aperturas = defaultdict(lambda: ([], []))
    with io.open(os.path.join(MERC, "espn_cuotas.csv"), encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            if r["liga"] != liga.lower() or r.get("estado") != "ok" or "live" in (r.get("casa") or "").lower():
                continue
            h = dec(r.get("ml_home_close")) or dec(r.get("ml_home")); a = dec(r.get("ml_away_close")) or dec(r.get("ml_away"))
            if h and a and h > 1 and a > 1:
                porjuego[r["game_id"]][0].append(h); porjuego[r["game_id"]][1].append(a)
                ho, ao = dec(r.get("ml_home_open")), dec(r.get("ml_away_open"))
                if ho and ao and ho > 1 and ao > 1 and r.get("ml_home_close"):
                    aperturas[r["game_id"]][0].append(ho); aperturas[r["game_id"]][1].append(ao)

    def med(v):
        v = sorted(v); n = len(v)
        return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2

    def nom(s):
        if liga == "NHL":
            k = " ".join(s.lower().replace(".", "").replace("é", "e").split())
            return NOMBRE_ABREV.get(k, s)
        return s
    out = []
    for gid, (hs, as_) in porjuego.items():
        if gid not in nombres:
            continue
        f, l, v = nombres[gid]
        r = _buscar(idx, f, nom(l), nom(v))
        if r is None:
            continue
        dl, dv = med(hs), med(as_)
        if 1 / dl + 1 / dv < 1.0 or 1 / dl + 1 / dv > 1.15:
            continue
        t = r["temp"]; t = int(str(t)[:4])
        po = None
        if aperturas[gid][0]:
            ho, ao = med(aperturas[gid][0]), med(aperturas[gid][1])
            po = (1 / ho) / (1 / ho + 1 / ao)
        out.append(dict(fecha=r["fecha"], temp=t, dl=dl, dv=dv, y=r["y"], x=r["x"], sp=None, local=r["local"],
                        visita=r["visita"], p_open_local=po))
    return out


def filas_nfl():
    H = RE.Historial("NFL"); idx = _indice(H)
    out = []
    with io.open(os.path.join(MERC, "nfl_lineas.csv"), encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            dl, dv = dec(r.get("home_moneyline")), dec(r.get("away_moneyline"))
            hs, as_ = _f(r.get("home_score")), _f(r.get("away_score"))
            if not dl or not dv or hs is None or as_ is None or hs == as_:
                continue
            y = 1.0 if hs > as_ else 0.0
            c = _buscar(idx, r["game_date"], r["home_team"], r["away_team"], hs + as_, y)
            if c is None:
                continue
            out.append(dict(fecha=c["fecha"], temp=int(r["season"]), dl=dl, dv=dv, y=y, x=c["x"], sp=None,
                            local=r["home_team"], visita=r["away_team"]))
    return out


def cargar(liga):
    F = filas_lmp() if liga == "LMP" else filas_nfl() if liga == "NFL" else filas_espn(liga)
    out = []
    for r in F:
        if r["dl"] == r["dv"]:
            continue
        lado, cuota, p, v = vector(r["x"], r["dl"], r["dv"], r["sp"])
        gana = r["y"] == (1.0 if lado == "local" else 0.0)
        po = r.get("p_open_local")
        mov = None if po is None else (p - (po if lado == "local" else 1 - po))
        out.append(dict(fecha=r["fecha"], temp=r["temp"], lado=lado, cuota=cuota, p=p, v=v, gana=gana, mov=mov,
                        perro=r["local"] if lado == "local" else r["visita"]))
    out.sort(key=lambda q: q["fecha"])
    return out


# ----------------------------------------------------------------------------------------------- modelo (numpy)
def ajustar(X, y, off, sd):
    import numpy as np
    from scipy.optimize import minimize
    k = X.shape[1]

    def f(w):
        eta = off + w[0] + X @ w[1:]; p = 1 / (1 + np.exp(-eta))
        return (np.sum(np.logaddexp(0, eta) - y * eta) + 0.5 * np.sum(w[1:] ** 2) / sd ** 2 + 0.5 * w[0] ** 2,
                np.r_[np.sum(p - y) + w[0], X.T @ (p - y) + w[1:] / sd ** 2])
    w = minimize(f, np.zeros(k + 1), jac=True, method="L-BFGS-B").x
    Z = np.c_[np.ones(len(X)), X]
    p = 1 / (1 + np.exp(-(off + Z @ w)))
    Hm = (Z * (p * (1 - p))[:, None]).T @ Z + np.diag(np.r_[1.0, np.full(k, 1 / sd ** 2)])
    return w, np.linalg.inv(Hm)


def predecir(X, off, w, Cov):
    import numpy as np
    Z = np.c_[np.ones(len(X)), X]
    eta = off + Z @ w
    var = np.einsum("ij,jk,ik->i", Z, Cov, Z)
    return eta, np.sqrt(np.maximum(var, 0))


def p_ev_pos(eta, se, cuota):
    """P(p * cuota > 1) con eta ~ N(eta, se)."""
    from scipy.stats import norm
    import numpy as np
    corte = np.log(1 / (cuota - 1))       # logit(1/cuota)
    return 1 - norm.cdf((corte - eta) / np.maximum(se, 1e-9))


def _ll(p, y):
    import numpy as np
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def estandarizar(X, ref):
    import numpy as np
    mu = ref.mean(0); s = ref.std(0); s[s < 1e-9] = 1.0
    return (X - mu) / s, mu, s


def elegir_sd(X, y, off, temps, t):
    fit_ = temps < t - 1; val = temps == t - 1
    if fit_.sum() < 300 or val.sum() < 80:
        return 0.10
    best = None
    for sd in SD_GRID:
        w, C = ajustar(X[fit_], y[fit_], off[fit_], sd)
        eta, _ = predecir(X[val], off[val], w, C)
        v = _ll(1 / (1 + __import__("numpy").exp(-eta)), y[val]).mean()
        if best is None or v < best[0]:
            best = (v, sd)
    return best[1]


def resumen(mask, cuota, gana, temps=None):
    import numpy as np
    n = int(mask.sum())
    if n == 0:
        return dict(n=0)
    g = np.where(gana[mask], cuota[mask] - 1, -1.0)
    roi = g.mean(); sdv = g.std(ddof=1) if n > 1 else 0.0
    z = roi / (sdv / math.sqrt(n)) if sdv > 0 else 0.0
    h = n // 2
    out = dict(n=n, acierto=round(float(gana[mask].mean()) * 100, 1), cuota_media=round(float(cuota[mask].mean()), 2),
               roi=round(float(roi) * 100, 1), unidades=round(float(g.sum()), 1), z=round(float(z), 2),
               mitades=[round(float(g[:h].mean()) * 100, 1) if h else None, round(float(g[h:].mean()) * 100, 1) if h else None])
    if temps is not None:
        out["por_temporada"] = {int(t): round(float(np.where(gana[mask & (temps == t)], cuota[mask & (temps == t)] - 1, -1.0).mean()) * 100, 1)
                                for t in sorted(set(temps[mask]))}
    return out


def reglas_de(V):
    """candidatas: un rasgo arriba de su tercil alto o abajo de su tercil bajo (cortes de la muestra de exploración)."""
    import numpy as np
    out = []
    for j, k in enumerate(RASGOS):
        col = V[:, j]
        if len(set(np.round(col, 6))) <= 2:
            vals = sorted(set(np.round(col, 6)))
            for c in vals:
                out.append((k, "==", float(c)))
            continue
        lo, hi = np.quantile(col, [1 / 3, 2 / 3])
        if hi > lo:
            out.append((k, ">=", float(hi))); out.append((k, "<=", float(lo)))
    return out


def aplica(V, regla):
    j = RASGOS.index(regla[0]); op, c = regla[1], regla[2]
    col = V[:, j]
    return (abs(col - c) < 1e-6) if op == "==" else (col >= c) if op == ">=" else (col <= c)


def medir_liga(liga):
    import numpy as np
    F = cargar(liga)
    if len(F) < 600:
        return dict(liga=liga, n_juegos=len(F), veredicto="muestra insuficiente"), None
    V = np.array([q["v"] for q in F], float); y = np.array([1.0 if q["gana"] else 0.0 for q in F])
    p = np.array([q["p"] for q in F]); off = np.log(p / (1 - p)); cuota = np.array([q["cuota"] for q in F])
    temps = np.array([q["temp"] for q in F]); alta = cuota >= CUOTA_MIN
    tt = sorted(set(temps)); empieza = tt[2] if len(tt) > 3 else tt[-1]
    eta_wf = np.full(len(F), np.nan); se_wf = np.full(len(F), np.nan)
    reglas_wf = np.zeros(len(F), bool); elegidas = {}
    for t in tt:
        if t < empieza:
            continue
        tr = temps < t; te = temps == t
        X, mu, s = estandarizar(V, V[tr])
        sd = elegir_sd(X[tr], y[tr], off[tr], temps[tr], t)
        w, C = ajustar(X[tr], y[tr], off[tr], sd)
        e, se = predecir(X[te], off[te], w, C)
        eta_wf[te] = e; se_wf[te] = se
        # minería de reglas con temporadas previas (solo perros de 2.10+)
        cand = reglas_de(V[tr & alta]); ok = []
        for rg in cand:
            m = tr & alta & aplica(V, rg)
            r = resumen(m, cuota, y.astype(bool))
            if r["n"] >= REGLA_N and r["z"] >= REGLA_Z:
                ok.append(rg)
        elegidas[int(t)] = [list(r) for r in ok]
        for rg in ok:
            reglas_wf |= te & alta & aplica(V, rg)
    g = ~np.isnan(eta_wf)
    pd_ = np.where(g, 1 / (1 + np.exp(-np.nan_to_num(eta_wf))), np.nan)
    ev = pd_ * cuota - 1
    pev = np.where(g, p_ev_pos(np.nan_to_num(eta_wf), np.nan_to_num(se_wf), cuota), 0)
    gb = y.astype(bool)
    # log loss del detector contra el mercado en los perros de 2.10+ fuera de muestra
    m = g & alta
    d = _ll(p[m], y[m]) - _ll(pd_[m], y[m])
    zll = d.mean() / (d.std(ddof=1) / math.sqrt(m.sum())) if m.sum() > 2 else 0.0
    res = dict(liga=liga, n_juegos=len(F), desde=F[0]["fecha"], hasta=F[-1]["fecha"],
               fuera_de_muestra_desde=int(empieza), perros_210=int(m.sum()),
               logloss_vs_mercado_milesimas=round(float(d.mean()) * 1000, 2), z_logloss=round(float(zll), 2),
               calibracion=dict(p_media_detector=round(float(pd_[m].mean()) * 100, 1),
                                p_media_mercado=round(float(p[m].mean()) * 100, 1),
                                tasa_real=round(float(y[m].mean()) * 100, 1)),
               base_todos_los_perros_210=resumen(m, cuota, gb, temps),
               base_210_299=resumen(m & (cuota < 3.0), cuota, gb, temps),
               base_300_mas=resumen(m & (cuota >= 3.0), cuota, gb, temps),
               detector_ev5=resumen(m & (ev >= EV_MIN), cuota, gb, temps),
               detector_ev5_pev75=resumen(m & (ev >= EV_MIN) & (pev >= PEV_MIN), cuota, gb, temps),
               reglas_minadas=resumen(m & reglas_wf, cuota, gb, temps),
               reglas_elegidas_por_temporada={t: [_txt(r) for r in v] for t, v in elegidas.items()},
               k_reglas_candidatas=len(reglas_de(V[alta])))
    mov = np.array([q["mov"] if q.get("mov") is not None else np.nan for q in F])
    if (~np.isnan(mov)).sum() > 100:
        tiene = alta & ~np.isnan(mov)
        res["movimiento"] = dict(con_apertura=resumen(tiene, cuota, gb),
                                 dinero_al_perro_2pp=resumen(tiene & (mov >= 0.02), cuota, gb, temps),
                                 dinero_al_favorito_2pp=resumen(tiene & (mov <= -0.02), cuota, gb, temps))
    # ajuste final con todo (para --hoy) + reglas que pasan con toda la muestra
    X, mu, s = estandarizar(V, V)
    sd = elegir_sd(X, y, off, temps, max(tt) + 1)
    w, C = ajustar(X, y, off, sd)
    fin = []
    for rg in reglas_de(V[alta]):
        r = resumen(alta & aplica(V, rg), cuota, gb)
        if r["n"] >= REGLA_N and r["z"] >= REGLA_Z:
            fin.append(dict(regla=list(rg), texto=_txt(rg), **{k: r[k] for k in ("n", "roi", "z", "acierto")}))
    coef = {k: round(float(w[1 + i] / s[i]), 5) for i, k in enumerate(RASGOS)}
    modelo = dict(rasgos=RASGOS, mu=[float(v) for v in mu], sd_x=[float(v) for v in s], w=[float(v) for v in w],
                  cov=[[float(v) for v in fila] for fila in C], sd_prior=sd, n=len(F), coef_por_unidad=coef,
                  reglas_toda_muestra=fin)
    res["sd_prior_final"] = sd
    res["coef_por_unidad_final"] = coef
    res["reglas_que_pasan_toda_la_muestra"] = fin
    return res, modelo


def _txt(rg):
    k, op, c = rg[0], rg[1], rg[2]
    if op == "==":
        return "%s = %s" % (NOMBRE.get(k, k), "sí" if c == 1 else "no" if c == 0 else c)
    return "%s %s %.2f" % (NOMBRE.get(k, k), "≥" if op == ">=" else "≤", c)


def medir():
    todo, mods = {}, {}
    for liga in LIGAS:
        print("== %s" % liga, flush=True)
        r, m = medir_liga(liga)
        todo[liga] = r
        if m:
            mods[liga] = m
        _imprimir(r)
    os.makedirs(os.path.dirname(RESULT), exist_ok=True)
    with io.open(RESULT, "w", encoding="utf-8") as fh:
        json.dump(dict(generado=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), cuota_min=CUOTA_MIN,
                       ev_min=EV_MIN, pev_min=PEV_MIN, ligas=todo), fh, ensure_ascii=False, indent=1)
    with io.open(MODELO, "w", encoding="utf-8") as fh:
        json.dump(dict(generado=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), cuota_min=CUOTA_MIN,
                       ev_min=EV_MIN, pev_min=PEV_MIN, nombres=NOMBRE, ligas=mods,
                       nota="Consideración aparte. No es pick ni cambia p/EV. Medición: " + os.path.relpath(RESULT, REPO)),
                  fh, ensure_ascii=False)
    print("\nresultados:", RESULT, "\nmodelo:", MODELO)


def _imprimir(r):
    if "base_todos_los_perros_210" not in r:
        print("  ", r); return
    print("  juegos %d (%s a %s); fuera de muestra desde %s; perros 2.10+: %d" % (
        r["n_juegos"], r["desde"], r["hasta"], r["fuera_de_muestra_desde"], r["perros_210"]))
    print("  log loss vs mercado: %+.2f milésimas (z %.2f); calibración %s" % (
        r["logloss_vs_mercado_milesimas"], r["z_logloss"], r["calibracion"]))
    for k in ("base_todos_los_perros_210", "base_210_299", "base_300_mas", "detector_ev5", "detector_ev5_pev75",
              "reglas_minadas"):
        x = r[k]
        if x.get("n"):
            print("  %-26s n %5d  acierto %5.1f%%  cuota %.2f  ROI %+6.1f%%  z %+.2f  mitades %s" % (
                k, x["n"], x["acierto"], x["cuota_media"], x["roi"], x["z"], x["mitades"]))
        else:
            print("  %-26s n 0" % k)
    for k, x in (r.get("movimiento") or {}).items():
        if x.get("n"):
            print("  mov %-22s n %5d  acierto %5.1f%%  cuota %.2f  ROI %+6.1f%%  z %+.2f  mitades %s" % (
                k, x["n"], x["acierto"], x["cuota_media"], x["roi"], x["z"], x["mitades"]))


# ----------------------------------------------------------------------------------------------- hoy (stdlib)
def _kbb_lmp(nombre, equipo, fecha):
    if not nombre:
        return None
    try:
        from nucleo import abridor_asof as AB
        A = _kbb_lmp.A = getattr(_kbb_lmp, "A", None) or AB.Abridores("LMP")
        f = dt.date.fromisoformat(fecha)
        r = A.actual(nombre, str(f.year if f.month >= 7 else f.year - 1), equipo)
        return r["sp_kbb"] if r else None
    except Exception:
        return None


def hoy():
    with io.open(MODELO, encoding="utf-8") as fh:
        M = json.load(fh)
    with io.open(os.path.join(REPO, "salida", "proximos.json"), encoding="utf-8") as fh:
        P = json.load(fh)["partidos"]
    hist, lista, copiadas = {}, [], []
    hoy_cdmx = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).date().isoformat()
    vistos = {}
    for p in sorted(P, key=lambda q: (q.get("fecha") or "", q.get("hora") or "")):
        c = p.get("cuotas") or {}
        clave = (p.get("liga"), p["home"]["nombre"], p["away"]["nombre"], c.get("ml_home"), c.get("ml_away"))
        empezado = (p.get("estado") or "").lower() in ("final", "in progress", "game over")
        if c.get("ml_home") is not None:
            if empezado:
                continue           # ya no está en la foto de cuotas: el juego siguiente de la serie trae la suya
            if clave in vistos and vistos[clave] != p.get("fecha"):
                p["_cuota_copiada"] = True     # la serie repite el cruce y la foto no distingue el día
            vistos.setdefault(clave, p.get("fecha"))
    for p in P:
        liga = (p.get("liga") or "").upper()
        if liga not in M["ligas"]:
            continue
        c = p.get("cuotas") or {}
        dl, dv = dec(c.get("ml_home")), dec(c.get("ml_away"))
        if (p.get("fecha") or "") < hoy_cdmx or (p.get("estado") or "").lower() in ("final", "in progress", "game over"):
            continue
        if p.get("_cuota_copiada"):
            copiadas.append("%s %s %s @ %s" % (liga, p["fecha"], p["away"]["nombre"], p["home"]["nombre"]))
            continue
        if not dl or not dv or dl == dv:
            continue
        if liga not in hist:
            try:
                hist[liga] = RE.Historial(liga)
            except Exception as e:
                print("sin historial", liga, e); hist[liga] = None
        H = hist[liga]
        if H is None:
            continue
        loc, vis = p["home"]["nombre"], p["away"]["nombre"]
        if liga in ("NHL", "NFL"):
            loc, vis = p["home"].get("abrev") or loc, p["away"].get("abrev") or vis
        x = H.rasgos_proximo(loc, vis, p["fecha"])
        if x is None and liga in ("NHL", "NFL"):
            from nucleo.equipos import ALIAS_ABREV
            for l2 in [loc] + ALIAS_ABREV.get(loc, []):
                for v2 in [vis] + ALIAS_ABREV.get(vis, []):
                    if x is None and H.rasgos_proximo(l2, v2, p["fecha"]) is not None:
                        loc, vis = l2, v2; x = H.rasgos_proximo(loc, vis, p["fecha"])
        if x is None:
            print("sin rasgos (equipo sin historial o temporada nueva):", liga, p["fecha"], vis, "@", loc)
            continue
        sp = None
        if liga == "LMP":
            a, b = _kbb_lmp(p["home"].get("probable"), loc, p["fecha"]), _kbb_lmp(p["away"].get("probable"), vis, p["fecha"])
            sp = None if (a is None or b is None) else a - b
        lado, cuota, pm, v = vector(x, dl, dv, sp)
        if cuota < M["cuota_min"]:
            continue
        m = M["ligas"][liga]
        z = [1.0] + [(v[i] - m["mu"][i]) / m["sd_x"][i] for i in range(len(v))]
        eta = lg(pm) + sum(a * b for a, b in zip(m["w"], z))
        var = sum(z[i] * m["cov"][i][j] * z[j] for i in range(len(z)) for j in range(len(z)))
        pdet = sg(eta); ev = pdet * cuota - 1
        se = math.sqrt(max(var, 0.0)); corte = lg(1 / cuota)
        pev = 0.5 * math.erfc((corte - eta) / (se * math.sqrt(2))) if se > 0 else float(eta > corte)
        reglas = []
        for r in m.get("reglas_toda_muestra", []):
            k, op, cc = r["regla"]; val = v[RASGOS.index(k)]
            if (op == "==" and abs(val - cc) < 1e-6) or (op == ">=" and val >= cc) or (op == "<=" and val <= cc):
                reglas.append("%s (ROI %+.1f%%, n %d, z %.2f)" % (r["texto"], r["roi"], r["n"], r["z"]))
        o = dec(c.get("ml_home_open" if lado == "local" else "ml_away_open"))
        o2 = dec(c.get("ml_away_open" if lado == "local" else "ml_home_open"))
        mov = None
        if o and o2:
            p_open = (1 / o) / (1 / o + 1 / o2)
            mov = round((pm - p_open) * 100, 1)
        aport = sorted(((m["w"][1 + i] * z[1 + i], RASGOS[i] if not (RASGOS[i] == "perro_local" and v[i] == 0) else "perro_visita")
                        for i in range(len(v))), reverse=True)
        lista.append(dict(id=p.get("id"), local=loc, visita=vis, liga=liga, fecha=p["fecha"], hora=p.get("hora"), partido="%s @ %s" % (p["away"]["nombre"], p["home"]["nombre"]),
                          perro=p["home"]["nombre"] if lado == "local" else p["away"]["nombre"], lado=lado,
                          cuota=round(cuota, 2), casa=c.get("casa"), p_mercado=round(pm * 100, 1),
                          p_detector=round(pdet * 100, 1), ev=round(ev * 100, 1), p_ev_pos=round(pev, 2),
                          mov_linea_pp=mov, reglas=reglas,
                          a_favor=[M["nombres"].get(k, k) for a, k in aport[:3] if a > 0.02],
                          en_contra=[M["nombres"].get(k, k) for a, k in aport[::-1][:3] if a < -0.02],
                          prometedor=bool(ev >= M["ev_min"] and pev >= M["pev_min"])))
    lista.sort(key=lambda q: (-q["p_ev_pos"], -q["ev"]))
    out = dict(generado=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               nota="Consideración aparte (perros de %.2f+). No es pick ni cambia p, EV ni la lista oficial." % M["cuota_min"],
               perros=lista, sin_cuota_propia=copiadas)
    with io.open(SALIDA, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    registrar(lista)
    for q in lista:
        print("%s %s %-40s perro %-26s %.2f  mercado %4.1f%%  detector %4.1f%%  EV %+5.1f%%  P(EV>0) %.2f  mov %s  %s%s" % (
            q["liga"], q["fecha"], q["partido"][:40], q["perro"][:26], q["cuota"], q["p_mercado"], q["p_detector"], q["ev"],
            q["p_ev_pos"], q["mov_linea_pp"], "PROMETEDOR " if q["prometedor"] else "", "; ".join(q["reglas"])))
    for t in copiadas:
        print("sin cuota propia (copia del juego anterior de la serie):", t)
    print("\n%d perros de %.2f+ -> %s" % (len(lista), M["cuota_min"], SALIDA))


def _leer_hist():
    if not os.path.exists(HIST):
        return []
    with io.open(HIST, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _escribir_hist(filas, campos):
    with io.open(HIST, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=campos, extrasaction="ignore")
        w.writeheader(); w.writerows(filas)


def registrar(lista):
    """una fila por juego; mientras no empiece se reemplaza con la foto más reciente."""
    filas = _leer_hist(); pos = {(r["id"], r["fecha"]): i for i, r in enumerate(filas)}
    ahora = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    for q in lista:
        r = {k: q.get(k) for k in CAMPOS}
        r["reglas"] = " | ".join(q["reglas"]); r["a_favor"] = " | ".join(q["a_favor"]); r["en_contra"] = " | ".join(q["en_contra"])
        r["registrado"] = ahora
        k = (str(q["id"]), q["fecha"])
        if k in pos:
            filas[pos[k]] = r
        else:
            pos[k] = len(filas); filas.append(r)
    _escribir_hist(filas, CAMPOS + ["resultado", "unidades"])


def calificar():
    filas = _leer_hist()
    if not filas:
        print("sin historial todavía:", HIST); return
    idx = {}
    for liga in sorted({r["liga"] for r in filas}):
        try:
            H = RE.Historial(liga)
        except Exception as e:
            print("sin datos", liga, e); continue
        for g in H.juegos():
            idx.setdefault((liga, g["local"], g["visita"]), []).append(g)
    porpk = {}
    for gs in idx.values():
        for g in gs:
            porpk[str(g["gamePk"])] = g
    for r in filas:
        if r.get("resultado") in ("gana", "pierde"):
            continue
        rid = str(r.get("id") or "")
        if rid.startswith("mlbapi-"):          # béisbol: el id es el gamePk de datos/beisbol.csv
            g = porpk.get(rid.split("-", 1)[1])
            cand = [g] if g else []
        else:                                   # la serie repite el cruce: primero el mismo día; ±1 solo si es único en ±3
            f0 = dt.date.fromisoformat(r["fecha"])
            todos = [g for g in idx.get((r["liga"], r["local"], r["visita"]), [])
                     if abs((dt.date.fromisoformat(g["fecha"]) - f0).days) <= 3]
            cand = [g for g in todos if g["fecha"] == r["fecha"]]
            if not cand and len(todos) == 1 and abs((dt.date.fromisoformat(todos[0]["fecha"]) - f0).days) <= 1:
                cand = todos
        if len(cand) != 1:
            continue
        gana = cand[0]["y"] == (1.0 if r["lado"] == "local" else 0.0)
        r["resultado"] = "gana" if gana else "pierde"
        r["unidades"] = round(float(r["cuota"]) - 1, 3) if gana else -1.0
    _escribir_hist(filas, CAMPOS + ["resultado", "unidades"])

    def res(fs):
        g = [float(x["unidades"]) for x in fs if x.get("resultado") in ("gana", "pierde")]
        n = len(g)
        if not n:
            return dict(n=0)
        m = sum(g) / n
        sdv = math.sqrt(sum((v - m) ** 2 for v in g) / (n - 1)) if n > 1 else 0.0
        return dict(n=n, ganados=sum(1 for v in g if v > 0), roi=round(m * 100, 1), unidades=round(sum(g), 2),
                    z=round(m / (sdv / math.sqrt(n)), 2) if sdv > 0 else 0.0)
    out = dict(generado=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               nota="Consideración aparte; 1 u por perro a la cuota registrada antes del juego.",
               todos=res(filas), prometedores=res([r for r in filas if r.get("prometedor") in ("True", "true", "1")]),
               por_liga={lg_: dict(todos=res([r for r in filas if r["liga"] == lg_]),
                                   prometedores=res([r for r in filas if r["liga"] == lg_ and r.get("prometedor") in ("True", "true", "1")]))
                         for lg_ in sorted({r["liga"] for r in filas})},
               pendientes=sum(1 for r in filas if r.get("resultado") not in ("gana", "pierde")))
    with io.open(VIVO, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ("todos", "prometedores", "pendientes")}, ensure_ascii=False))


if __name__ == "__main__":
    if "--hoy" in sys.argv:
        hoy()
    elif "--calificar" in sys.argv:
        calificar()
    else:
        medir()
