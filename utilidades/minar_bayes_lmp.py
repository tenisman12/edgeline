# -*- coding: utf-8 -*-
"""
utilidades/minar_bayes_lmp.py - MODELO BAYESIANO JERARQUICO DINAMICO de LMP (ganador y totales) contra el cierre.

Hipotesis y protocolo (escritos antes de ver resultados):
  Modelo. Carreras de cada equipo ~ binomial negativa(mu, r), log mu = nivel de liga(t) + ataque_i(t) - defensa_j(t) +- local
  + parque + beta'x. Ataque, defensa y nivel son estados de Markov (paseo aleatorio en la temporada; entre temporadas regresan a la
  media con rho). Parques y betas llevan previa normal centrada en 0 (encogimiento). Se actualiza juego a juego (Laplace, filtro de
  Kalman extendido): cada prediccion usa solo lo anterior. Dobles carteleras: 7 entradas (offset log 7/9).
  Hiperparametros: maxima verosimilitud predictiva de las temporadas ANTERIORES, se reajustan en cada temporada.
  Grupos candidatos (k = 10): parque, abridor (K-BB% encogido 120 BF), bullpen (K-BB% y pitcheos 3 dias), bateo (K, BB, ISO),
  clima (temperatura y viento afuera/adentro), hora, asistencia (promedio PREVIO del local), osciladores (MACD de carreras a favor
  y en contra, RSI, racha), serie (primer juego, 0-2), descanso.
  El parque se mide sobre la base; los demas, sobre base + parque (cambio hecho tras la primera corrida, que ademas traia el cruce
  de lanzadores vacio por el tipo de game_id; la version "todo", con los 10 grupos dentro, no depende de esa seleccion).
  Entrada. En la temporada S un grupo entra si su ganancia de verosimilitud en las temporadas < S es positiva con z >= 1.
  El veredicto de cada grupo usa el criterio de la casa: n >= 300, z >= 2, las dos mitades positivas.
  Comparacion. Prueba 2016+. Contra el cierre promedio de BetExplorer sin margen: log-loss pareado del modelo solo y de la mezcla
  (logit p = a + b mercado + c modelo, ajustada con temporadas anteriores), z, mitades, y ROI a stake plano con EV >= 2/4/6 %.
  Las cuotas se pegan por MARCADOR y fecha (BetExplorer fecha un dia despues); nunca solo por fecha.

Necesita numpy, pandas, scipy y numba (solo medicion; el pipeline no lo importa).
    python utilidades/minar_bayes_lmp.py --datos trabajo/datos/datos
"""
import argparse, glob, json, math, multiprocessing as mp, os, re, sys, unicodedata
from collections import defaultdict, deque
import numpy as np, pandas as pd
from numba import njit
from scipy.optimize import minimize
from scipy.special import gammaln

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from utilidades.evaluar_lmp_cuotas import _apodo

GRUPOS = {"abridor": ["ab_kbb"], "bullpen": ["bp_kbb", "bp_uso"], "bateo": ["ba_k", "ba_bb", "ba_iso"],
          "clima": ["temp", "viento"], "hora": ["dia", "hora"], "asistencia": ["asis"],
          "osciladores": ["macd_f", "macd_c", "rsi", "racha"], "serie": ["ser_1", "ser_02"], "descanso": ["desc", "gira"]}
RASGOS = [f for g in GRUPOS.values() for f in g]
TODOS = ["parque"] + list(GRUPOS)
EQUIPOS = {"aguilas", "algodoneros", "caneros", "charros", "jaguares", "mayos", "naranjeros", "sultanes", "tomateros", "venados", "yaquis"}


def ap(x):
    a = _apodo(x)
    return "sultanes" if "monterrey" in a else a


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return np.nan


def parque(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    for k, v in (("tomateros", "cul"), ("angel flores", "cul_viejo"), ("sonora", "hmo"), ("valenzuela", "hmo"), ("yaquis", "obr"),
                 ("oroz", "obr_viejo"), ("mariscal", "maz"), ("carranza", "gsv"), ("kuroda", "gsv"), ("almada", "moc"),
                 ("echeverria", "nav"), ("nido", "mxc"), ("b-air", "mxc"), ("farmacias", "mxc"), ("panamericano", "jal"),
                 ("charros", "jal"), ("monterrey", "mty"), ("bbva", "mty"), ("mobil", "mty"), ("chevron", "moc"), ("ley fong", "cul"), ("coloso", "nay")):
        if k in s:
            return v
    return "otro"      # Chevron Park (Mochis) y Juan Ley Fong (Culiacan): nombres 2026-27 de los estadios de siempre


def cargar(datos):
    b = pd.read_csv(os.path.join(datos, "beisbol.csv"), encoding="utf-8-sig", low_memory=False)
    b = b[b.league == "LMP"].copy()
    b["gamePk"] = b.gamePk.astype(int)
    H, A = b[b.is_home == 1].set_index("gamePk"), b[b.is_home == 0].set_index("gamePk")
    A = A.reindex(H.index)
    ok = ~((H.runs == 0) & (H.runs_opp == 0)) & (H.pit_outs.fillna(0) > 0)
    H, A = H[ok], A[ok]
    g = pd.DataFrame({"gp": H.index, "fecha": pd.to_datetime(H.game_date).values, "temp_": H.season.values.astype(int),
                      "h": [ap(x) for x in H.team], "a": [ap(x) for x in H.opp], "rh": H.runs.values, "ra": H.runs_opp.values,
                      "clima": H.clima.values, "wind": H.viento.values, "pp": H.primer_pitcheo.values,
                      "asistencia": [num(x) for x in H.asistencia], "park": [parque(x) for x in H.estadio]})
    for k in ("atBats", "strikeOuts", "baseOnBalls", "plateAppearances", "totalBases", "hits"):
        g["h_" + k], g["a_" + k] = H["bat_" + k].values, A["bat_" + k].values
    def hora(s):
        m = re.match(r"(\d+):(\d+)\s*([AP])M", str(s))
        return np.nan if not m else int(m[1]) % 12 + (12 if m[3] == "P" else 0) + int(m[2]) / 60
    g["hr"] = [hora(x) for x in g.pp]
    g = g.sort_values(["fecha", "hr", "gp"], kind="stable").reset_index(drop=True)
    g["dh"] = g.duplicated(["fecha", "h", "a"], keep=False)
    L = pd.read_csv(os.path.join(datos, "abridores", "lmp_lanzadores.csv"), encoding="utf-8-sig", low_memory=False,
                    usecols=["game_id", "is_home", "player_id", "abridor", "bb", "bf", "k", "pitches", "season"])
    L["game_id"] = L.game_id.astype(int)
    L = L[L.game_id.isin(g.gp)]
    return g, {k: d for k, d in L.groupby("game_id")}


def rasgos(g, L, anunciados=None):
    """anunciados: {gp: {1: player_id del abridor local, 0: visita}} para juegos por jugar.
    Rasgos as-of. X[j, lado] con lado 0 = batea el local, 1 = batea la visita."""
    n = len(g); X = np.zeros((n, 2, len(RASGOS))); ix = {f: i for i, f in enumerate(RASGOS)}
    pit = {}                                  # lanzador -> [bf, k-bb, temporada]  (temporadas pasadas pesan 0.5)
    lig = [2000.0, 0.09 * 2000]               # K-BB% de liga con olvido
    bp = defaultdict(lambda: [0.0, 0.0]); uso = defaultdict(deque)
    bat = defaultdict(lambda: np.zeros(4)); lb = np.array([4000., 800., 360., 500.])
    ema = defaultdict(lambda: [4.0, 4.0, 4.0, 4.0]); rs = defaultdict(lambda: deque(maxlen=14)); st = defaultdict(int)
    ult = {}; asis = defaultdict(lambda: deque(maxlen=20)); asl = deque(maxlen=300); gira = defaultdict(int); serie = {}
    temp = None; pend = []; dia = None

    def cerrar():
        for r in pend:
            if r.rh != r.rh: continue            # juego por jugar: no actualiza nada
            d = L.get(r.gp)
            if d is not None:
                for p in d.itertuples():
                    if not p.bf > 0: continue
                    q = pit.setdefault(p.player_id, [0.0, 0.0, r.temp_])
                    if q[2] != r.temp_:
                        w = 0.5 ** (r.temp_ - q[2]); q[0] *= w; q[1] *= w; q[2] = r.temp_
                    q[0] += p.bf; q[1] += p.k - p.bb
                    lig[0] = lig[0] * (1 - p.bf / 40000) + p.bf; lig[1] = lig[1] * (1 - p.bf / 40000) + p.k - p.bb
                    if not p.abridor:
                        e = r.h if p.is_home else r.a
                        bp[e][0] += p.bf; bp[e][1] += p.k - p.bb
                        uso[e].append((r.fecha, p.pitches if p.pitches == p.pitches else 15))
            for s, e, rf, rc in (("h", r.h, r.rh, r.ra), ("a", r.a, r.ra, r.rh)):
                v = np.array([getattr(r, s + "_plateAppearances"), getattr(r, s + "_strikeOuts"), getattr(r, s + "_baseOnBalls"),
                              getattr(r, s + "_totalBases") - getattr(r, s + "_hits")], float)
                if np.isfinite(v).all():
                    bat[e] += v; lb[:] = lb * (1 - v[0] / 40000) + v
                m = ema[e]
                m[0] += (rf - m[0]) / 3; m[1] += (rf - m[1]) / 10; m[2] += (rc - m[2]) / 3; m[3] += (rc - m[3]) / 10
                if rf != rc:
                    rs[e].append(1 if rf > rc else 0)
                    st[e] = max(st[e], 0) + 1 if rf > rc else min(st[e], 0) - 1
                ult[e] = r.fecha
                gira[e] = gira[e] + 1 if s == "a" else 0
            if r.asistencia > 0:
                asis[r.h].append(r.asistencia); asl.append(r.asistencia)
            k = serie.get((r.h, r.a))
            if not k or (r.fecha - k[0]).days > 2: k = [r.fecha, 0, 0]
            k[0] = r.fecha; k[1] += r.rh > r.ra; k[2] += r.ra > r.rh; serie[(r.h, r.a)] = k
        pend.clear()

    for j, r in enumerate(g.itertuples()):
        if r.fecha != dia:
            cerrar(); dia = r.fecha
        if r.temp_ != temp:
            temp = r.temp_
            for e in list(bp): bp[e] = [0.3 * x for x in bp[e]]
            for e in list(bat): bat[e] *= 0.3
            for e in list(ema): ema[e] = [4.0] * 4; st[e] = 0
            for d in (rs, uso): d.clear()
            ult.clear(); gira.clear(); serie.clear()
        L0 = lig[1] / lig[0]; d = L.get(r.gp); B0 = lb[1:] / lb[0]
        ab = {}
        for es_local, pid in ((anunciados or {}).get(r.gp) or {}).items():
            q = pit.get(pid)
            if q:
                w = 0.5 ** (r.temp_ - q[2]); ab[es_local] = (q[1] * w + 120 * L0) / (q[0] * w + 120) - L0
        if d is not None:
            for p in d[d.abridor == 1].itertuples():
                q = pit.get(p.player_id)
                if q:
                    w = 0.5 ** (r.temp_ - q[2]); ab.setdefault(p.is_home, (q[1] * w + 120 * L0) / (q[0] * w + 120) - L0)
        def rsi(e): return (sum(rs[e]) + 3.5) / (len(rs[e]) + 7) - .5
        t = re.match(r"(-?\d+) deg", str(r.clima)); T = (min(max(float(t[1]), 45), 100) - 75) / 10 if t else 0.0
        w = re.match(r"(\d+) mph, (Out|In)\b", str(r.wind)); W = (min(int(w[1]), 20) / 10 * (1 if w[2] == "Out" else -1)) if w else 0.0
        s = serie.get((r.h, r.a)); s = s if s and (r.fecha - s[0]).days <= 2 else None
        At = (np.mean(asis[r.h]) / np.mean(asl) - 1) if len(asis[r.h]) >= 5 else 0.0
        for lado, (e, o, sg) in enumerate(((r.h, r.a, 1), (r.a, r.h, -1))):
            f = {"ab_kbb": ab.get(lado, 0.0) * 10}        # abridor rival del que batea (0 visita, 1 local)
            f["bp_kbb"] = ((bp[o][1] + 300 * L0) / (bp[o][0] + 300) - L0) * 20
            f["bp_uso"] = sum(x for q, x in uso[o] if 0 < (r.fecha - q).days <= 3) / 100 - 1 if uso[o] else 0.0
            v = (bat[e][1:] + 400 * B0) / (bat[e][0] + 400) - B0
            f["ba_k"], f["ba_bb"], f["ba_iso"] = v[0] * 30, v[1] * 40, v[2] * 30
            f["temp"], f["viento"] = T, W
            f["dia"] = 1.0 if r.hr < 16.5 else 0.0; f["hora"] = (r.hr - 18.5) / 2 if r.hr == r.hr else 0.0
            f["asis"] = sg * np.clip(At, -1, 1.5)
            f["macd_f"], f["macd_c"] = np.clip((ema[e][0] - ema[e][1]) / 1.5, -2, 2), np.clip((ema[o][2] - ema[o][3]) / 1.5, -2, 2)
            f["rsi"] = (rsi(e) - rsi(o)) * 4; f["racha"] = np.clip(st[e] - st[o], -6, 6) / 3
            f["ser_1"] = sg * (s is None); f["ser_02"] = sg * (1.0 if s and s[1] == 0 and s[2] >= 2 else -1.0 if s and s[2] == 0 and s[1] >= 2 else 0.0)
            de, do = [(r.fecha - ult[x]).days if x in ult else 3 for x in (e, o)]
            f["desc"] = (min(de, 4) - min(do, 4)) / 2; f["gira"] = (min(gira[o], 9) - min(gira[e], 9)) / 6
            for k, val in f.items(): X[j, lado, ix[k]] = val if np.isfinite(val) else 0.0
        pend.append(r)
    return X


@njit(cache=True)
def diseno(x, g, hi, ai, pk, X, act, nT, nP):
    x[:] = 0.0
    for s in range(2):
        b, d = (hi[g], ai[g]) if s == 0 else (ai[g], hi[g])
        x[s, 0] = 1; x[s, 1] = 1 if s == 0 else -1
        x[s, 2 + b] = 1; x[s, 2 + nT + d] = -1; x[s, 2 + 2 * nT + pk[g]] = 1
        for i in range(X.shape[2]): x[s, 2 + 2 * nT + nP + i] = X[g, s, i] if act[i] else 0.0


@njit(cache=True)
def lpred(y, mu0, v, r):
    """log verosimilitud predictiva (5 nodos de Gauss-Hermite sobre la incertidumbre del estado)."""
    t = 0.0
    for nd, wt in ((-2.856970, .011257), (-1.355626, .222076), (0.0, .533333), (1.355626, .222076), (2.856970, .011257)):
        mu = math.exp(mu0 + nd * math.sqrt(v))
        t += wt * math.exp(math.lgamma(y + r) - math.lgamma(r) - math.lgamma(y + 1) + r * math.log(r / (r + mu)) + y * math.log(mu / (r + mu)))
    return math.log(t)


@njit(cache=True)
def filtro(hi, ai, pk, day, sea, off, yh, ya, X, act, usa_parque, th, nT, nP):
    """Filtro bayesiano. th: [ln q_nivel_dia, ln q_nivel_temp, ln q_eq_dia, ln sd_eq, logit rho, ln sd_parque, ln tau_beta, ln r]"""
    F = X.shape[2]; D = 2 + 2 * nT + nP + F; n = len(hi)
    qc, qcs, qe, se = math.exp(2 * th[0]), math.exp(2 * th[1]), math.exp(2 * th[2]), math.exp(2 * th[3])
    rho = 1 / (1 + math.exp(-th[4])); sp = math.exp(2 * th[5]); tb = math.exp(2 * th[6]); r = math.exp(th[7])
    m = np.zeros(D); P = np.zeros((D, D)); m[0] = math.log(4.2); m[1] = 0.03
    P[0, 0] = .04; P[1, 1] = .0025
    for i in range(2, 2 + 2 * nT): P[i, i] = se
    for i in range(nP): P[2 + 2 * nT + i, 2 + 2 * nT + i] = sp if usa_parque else 0.0
    for i in range(F): P[2 + 2 * nT + nP + i, 2 + 2 * nT + nP + i] = tb if act[i] else 0.0
    out = np.zeros((n, 5)); ll = np.zeros(n); x = np.zeros((2, D)); fin = 0
    for g in range(n):
        if g > 0:
            if sea[g] != sea[g - 1]:
                for i in range(2, 2 + 2 * nT):
                    m[i] *= rho
                    for k in range(D): P[i, k] *= rho; P[k, i] *= rho
                    P[i, i] += se * (1 - rho * rho)
                P[0, 0] += qcs
            else:
                dd = day[g] - day[g - 1]
                if dd > 0:
                    P[0, 0] += qc * dd
                    for i in range(2, 2 + 2 * nT): P[i, i] += qe * dd
        if g == fin:            # dia nuevo: se predicen TODOS sus juegos antes de actualizar con cualquiera
            while fin < n and day[fin] == day[g]: fin += 1
            for j in range(g, fin):
                diseno(x, j, hi, ai, pk, X, act, nT, nP)
                out[j, 0] = x[0] @ m + off[j]; out[j, 1] = x[1] @ m + off[j]
                Px0 = P @ x[0]; out[j, 2] = x[0] @ Px0; out[j, 3] = x[1] @ (P @ x[1]); out[j, 4] = x[1] @ Px0
                for s in range(2):
                    if yh[j] == yh[j]: ll[j] += lpred(yh[j] if s == 0 else ya[j], out[j, s], out[j, 2 + s], r)
        if yh[g] != yh[g]: continue
        diseno(x, g, hi, ai, pk, X, act, nT, nP)
        for s in range(2):
            y = yh[g] if s == 0 else ya[g]
            Px = P @ x[s]; v = x[s] @ Px; mu0 = x[s] @ m + off[g]
            e = mu0
            for _ in range(6):
                mu = math.exp(e); gr = r * (y - mu) / (r + mu) - (e - mu0) / v; he = r * mu * (r + y) / (r + mu) ** 2 + 1 / v
                e += gr / he
            mu = math.exp(e); w = r * mu * (r + y) / (r + mu) ** 2
            m += Px * ((e - mu0) / v); P -= np.outer(Px, Px) * (w / (1 + w * v))
    return out, ll, m, np.diag(P).copy()


class Datos:
    def __init__(s, g, X):
        eq = sorted(set(g.h) | set(g.a)); pk = sorted(set(g.park)); s.eq, s.pk = eq, pk
        s.a = (g.h.map(eq.index).values.astype(np.int64), g.a.map(eq.index).values.astype(np.int64), g.park.map(pk.index).values.astype(np.int64),
               ((g.fecha - g.fecha.min()).dt.days).values.astype(np.int64), g.temp_.values.astype(np.int64),
               np.where(g.dh, math.log(7 / 9), 0.0), g.rh.values.astype(float), g.ra.values.astype(float), X)

    def correr(s, grupos, th, hasta=None):
        act = np.array([f in {x for k in grupos if k in GRUPOS for x in GRUPOS[k]} for f in RASGOS])
        a = s.a if hasta is None else tuple(x[:hasta] for x in s.a)
        return filtro(*a, act, "parque" in grupos, np.asarray(th, float), len(s.eq), len(s.pk))


TH0 = np.array([math.log(.006), math.log(.08), math.log(.008), math.log(.09), 0.5, math.log(.10), math.log(.03), math.log(4.0)])
SDH = np.array([1., .7, 1., .5, 1., .5, .7, .3])


def ajustar(D, grupos, hasta, desde, th):
    """MAP de hiperparametros con las temporadas anteriores."""
    def f(t):
        if np.any(np.abs(t - TH0) > 5 * SDH): return 1e9
        _, l, _, _ = D.correr(grupos, t, hasta)
        v = -l[desde:].sum() + .5 * (((t - TH0) / SDH) ** 2).sum()
        return v if np.isfinite(v) else 1e9
    r = minimize(f, th, method="Nelder-Mead", options=dict(maxfev=350, xatol=.02, fatol=.05, initial_simplex=np.vstack([th] + [th + np.eye(8)[i] * SDH[i] * .5 for i in range(8)])))
    return r.x


def _aj(hasta, desde):
    return ajustar(_D, TODOS, hasta, desde, TH0)


_rng = np.random.default_rng(7); _Z = _rng.standard_normal((100, 2)); _Z = np.vstack([_Z, -_Z]); _K = np.arange(41)


def dist(o, r):
    """P(local gana) y distribucion del total (0..80) integrando la incertidumbre del estado."""
    C = np.linalg.cholesky(np.array([[o[2], o[4]], [o[4], o[3]]]) + 1e-9 * np.eye(2)); mu = np.exp(o[:2] + _Z @ C.T)
    def pm(m): return np.exp(gammaln(_K + r) - gammaln(r) - gammaln(_K + 1) + r * np.log(r / (r + m))[:, None] + _K * np.log(m / (r + m))[:, None])
    J = pm(mu[:, 0]).T @ pm(mu[:, 1]) / len(_Z)
    gh, ga = np.tril(J, -1).sum(), np.triu(J, 1).sum()
    T = np.array([np.fliplr(J).trace(40 - t) for t in range(81)])
    return gh / (gh + ga), T / T.sum()


def lg(p): p = np.clip(p, 1e-5, 1 - 1e-5); return np.log(p / (1 - p))
def sg(x): return 1 / (1 + np.exp(-x))
def ll(p, y): p = np.clip(p, 1e-6, 1 - 1e-6); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def logit_fit(X, y, prior, lam):
    """Logistica con previa normal (media prior, precision lam)."""
    b = np.array(prior, float); L = np.diag(lam)
    for _ in range(30):
        p = sg(X @ b); b = b + np.linalg.solve(X.T @ (X * (p * (1 - p))[:, None]) + L, X.T @ (y - p) - L @ (b - prior))
    return b


def par(d):
    d = np.asarray(d); n = len(d); h = n // 2
    return dict(n=n, milesimas=round(float(1000 * d.mean()), 2), z=round(float(d.mean() / d.std(ddof=1) * n ** .5), 2),
                mitades=[round(float(1000 * d[:h].mean()), 2), round(float(1000 * d[h:].mean()), 2)])


def cuotas(g):
    q = pd.concat([pd.read_csv(f, encoding="utf-8-sig").assign(t=int(re.search(r"lmp_(\d{4})", f)[1]))
                   for f in sorted(glob.glob(os.path.join(REPO, "mercado", "betexplorer", "lmp_*_principal.csv")))])
    G = defaultdict(list)
    for r in g.itertuples(): G[(r.h, r.a, r.rh, r.ra)].append((r.fecha, r.gp))
    out, us = {}, set()
    for r in q.itertuples():
        f = str(r.fecha); m = re.match(r"(\d\d)\.(\d\d)\.$", f)
        if m: f = f"{r.t + (int(m[2]) < 7)}-{m[2]}-{m[1]}"
        if not re.match(r"\d{4}-", f): continue
        c = [(abs((pd.Timestamp(f) - x[0]).days - 1), x[1]) for x in G.get((ap(r.local), ap(r.visita), r.carreras_local, r.carreras_visita), [])
             if -1 <= (pd.Timestamp(f) - x[0]).days <= 2 and x[1] not in us]
        if c:
            k = min(c)[1]; us.add(k); out[k] = (r.ml_local, r.ml_visita, r.total, r.over, r.under)
    # temporada en curso: ultima foto de Pinnacle antes del juego donde BetExplorer no trae cuota
    f = os.path.join(REPO, "salida", "pinnacle_beisbol_2026.csv")
    if os.path.exists(f):
        z = pd.read_csv(f, encoding="utf-8-sig"); z = z[z.liga == "lmp"]; dec = lambda x: 1 + (x / 100 if x > 0 else 100 / -x)
        z["ts"], z["ini"] = pd.to_datetime(z.ts_utc, utc=True), pd.to_datetime(z.inicio_utc, utc=True); z = z[z.ts <= z.ini]
        D_ = defaultdict(list)
        for r in g[g.temp_ == 2026].itertuples(): D_[(r.fecha, r.h, r.a)].append(r.gp)
        for (i, _), d in z.groupby(["ini", "matchup_id"]):
            c = D_.get(((i - pd.Timedelta(hours=7)).tz_localize(None).normalize(), ap(d.local.iloc[0]), ap(d.visita.iloc[0])), [])
            if len(c) != 1 or c[0] in out: continue
            v = [np.nan] * 5; m = d[d.mercado == "moneyline"]; m = m[m.ts == m.ts.max()]
            x = {r.lado: dec(r.momio) for r in m.itertuples()}
            if {"home", "away"} <= set(x): v[0], v[1] = x["home"], x["away"]
            m = d[d.mercado == "total"]; m = m[m.ts == m.ts.max()]; x = defaultdict(dict)
            for r in m.itertuples(): x[r.linea][r.lado] = dec(r.momio)
            x = [(abs(1 / w["over"] - 1 / w["under"]), l_, w) for l_, w in x.items() if {"over", "under"} <= set(w)]
            if x: _, v[2], w = min(x, key=lambda t: t[:2]); v[3], v[4] = w["over"], w["under"]
            out[c[0]] = tuple(v)
    return g.gp.map(out).apply(lambda v: pd.Series(v if isinstance(v, tuple) else [np.nan] * 5, index=["ml_h", "ml_a", "lin", "co", "cu"]))


def roi(d, p, c1, c2, y, ev, cmin=1.0):
    """Lado de mayor EV por juego, 1 u. y: 1 gana lado 1, 0 lado 2, nan = push."""
    e1, e2 = p * c1 - 1, (1 - p) * c2 - 1; l1 = e1 >= e2; e = np.where(l1, e1, e2); c = np.where(l1, c1, c2)
    k = (e >= ev) & (c >= cmin) & np.isfinite(y); u = np.where(l1 == (y == 1), c - 1, -1.0)[k]
    if len(u) < 5: return dict(n=int(len(u)))
    h = len(u) // 2; w = l1[k]
    return dict(n=len(u), roi=round(float(100 * u.mean()), 1), z=round(float(u.mean() / u.std(ddof=1) * len(u) ** .5), 2),
                mitades=[round(float(100 * u[:h].mean()), 1), round(float(100 * u[h:].mean()), 1)], lado1=int(w.sum()),
                por_temp={int(t): (int((d[k] == t).sum()), round(float(100 * u[d[k] == t].mean()), 1)) for t in np.unique(d[k])})


def contra_mercado(g, p, c1, c2, y, S0=2016):
    """Modelo solo (recalibrado con el pasado), mercado y mezcla, por temporada."""
    ok = np.isfinite(c1) & np.isfinite(c2) & np.isfinite(y) & np.isfinite(p); T = g.temp_.values
    pm = np.where(ok, (1 / c1) / (1 / c1 + 1 / c2), np.nan); q = np.full(len(g), np.nan); mz = q.copy(); mc = q.copy(); pesos = {}
    for S in range(S0 + 1, T.max() + 1):
        a, b = ok & (T < S) & (T >= S0), ok & (T == S)
        if not b.any(): continue
        one = np.ones(a.sum())
        w = logit_fit(np.c_[one, lg(p[a])], y[a], [0, 1], [25, 10]); q[b] = sg(w[0] + w[1] * lg(p[b]))
        w = logit_fit(np.c_[one, lg(pm[a]), lg(p[a])], y[a], [0, 1, 0], [25, 10, 10]); mz[b] = sg(w[0] + w[1] * lg(pm[b]) + w[2] * lg(p[b])); pesos[S] = np.round(w, 2).tolist()
        w = logit_fit(np.c_[one, lg(pm[a])], y[a], [0, 1], [25, 10]); mc[b] = sg(w[0] + w[1] * lg(pm[b]))
    k = np.isfinite(mz); yk = y[k]; base = ll(pm[k], yk); R = {}
    for nm, v in (("modelo_crudo", p), ("modelo", q), ("mezcla", mz), ("mercado_recal", mc)): R[nm + "_vs_mercado"] = par(base - ll(v[k], yk))
    R["mezcla_vs_mercado_recal"] = par(ll(mc[k], yk) - ll(mz[k], yk))
    R["logloss"] = {n: round(float(ll(v[k], yk).mean()), 4) for n, v in (("mercado", pm), ("modelo", q), ("mezcla", mz), ("mercado_recal", mc))}
    r = k & (T >= 2024); R["2024+"] = {n: par(ll(pm[r], y[r]) - ll(v[r], y[r])) for n, v in (("modelo", q), ("mezcla", mz))}
    R["pesos_mezcla"] = pesos; R["margen"] = round(float((1 / c1[k] + 1 / c2[k]).mean() - 1), 4)
    for nm, v in (("modelo", q), ("mezcla", mz), ("mercado_recal", mc)):
        for ev in (.02, .04, .06): R["roi_%s_ev%d" % (nm, 100 * ev)] = roi(T[k], v[k], c1[k], c2[k], yk, ev)
    R["roi_mezcla_ev4_cuota180"] = roi(T[k], mz[k], c1[k], c2[k], yk, .04, 1.80)
    return R, pm, q, mz


def main():
    a = argparse.ArgumentParser(); a.add_argument("--datos", default=os.path.join(REPO, "trabajo", "datos", "datos")); a.add_argument("--salida", default="")
    a.add_argument("--guardar", action="store_true", help="escribe modelos/bayes_lmp.json para utilidades/bayes_lmp_sombra.py")
    a = a.parse_args(); g, L = cargar(a.datos); X = rasgos(g, L); D = Datos(g, X); T = g.temp_.values
    print(len(g), "juegos", g.fecha.min().date(), g.fecha.max().date(), "dobles", int(g.dh.sum()), "parques", D.pk)
    i15 = int(np.argmax(T == 2015)); temporadas = [s for s in range(2016, T.max() + 1)]
    corte = {S: int(np.argmax(T == S)) for S in temporadas}
    # 1) hiperparametros por temporada, con todos los grupos dentro (tau_beta aprende cuanto encoger)
    global _D, _TH
    _D = D
    with mp.get_context("fork").Pool(4) as P_:
        TH = dict(zip(temporadas, P_.starmap(_aj, [(corte[S], i15 // 2) for S in temporadas], chunksize=1)))
    for S in temporadas:
        th = TH[S]
        print(S, "sd nivel/dia %.4f temp %.3f eq/dia %.4f sd_eq %.3f rho %.2f parque %.3f tau %.3f r %.2f" % (*np.exp(th[:4]), sg(th[4]), *np.exp(th[5:])), flush=True)
    # 2) ganancia de cada grupo sobre la base, con los hiperparametros de cada temporada
    def armar(sel):
        O, l = np.full((len(g), 5), np.nan), np.full(len(g), np.nan)
        for S in temporadas:
            fin = corte.get(S + 1, len(g)); o, v, _, _ = D.correr(sel[S], TH[S], fin); O[corte[S]:fin] = o[corte[S]:]; l[corte[S]:fin] = v[corte[S]:]
        return O, l
    fijo = lambda G_: {S: G_ for S in temporadas}
    # (el parque entra primero; los demas se miden encima de base + parque)
    te = T >= 2016; O0, l0 = armar(fijo([])); Ob, lb = armar(fijo(["parque"])); gan = {}; res = {"grupos": {}, "hiper": {str(S): np.round(TH[S], 3).tolist() for S in TH}}
    yw = np.where(g.rh == g.ra, np.nan, (g.rh > g.ra) * 1.0); tot = (g.rh + g.ra).values
    def predecir(O):
        p, Q = np.full(len(g), np.nan), np.full((len(g), 81), np.nan); J = np.where(te)[0]
        with mp.get_context("fork").Pool(4) as P_:
            for j, v in zip(J, P_.starmap(dist, [(O[j], math.exp(TH[T[j]][7])) for j in J], chunksize=100)): p[j], Q[j] = v
        return p, Q
    p0, Q0 = predecir(O0); pb, Qb = predecir(Ob); kw = te & np.isfinite(yw)
    crps = lambda Q: -((np.cumsum(Q[te], 1) - (np.arange(81) >= tot[te][:, None])) ** 2).sum(1)
    cb, c0 = crps(Qb), crps(Q0)
    print("\nGRUPO sobre base + parque; parque sobre la base (milesimas; carreras = verosimilitud, ganador = log-loss, total = CRPS)")
    OG = {}
    for k in TODOS:
        O, l = armar(fijo(["parque"] if k == "parque" else ["parque", k])); p, Q = predecir(O)
        lr, pr, cr = (l0, p0, c0) if k == "parque" else (lb, pb, cb); gan[k] = l - lr
        res["grupos"][k] = dict(carreras=par(gan[k][te]), ganador=par(ll(pr[kw], yw[kw]) - ll(p[kw], yw[kw])), total=par(crps(Q) - cr))
        print("%-12s" % k, *("%s %+.2f z %+.2f %s |" % (m, d["milesimas"], d["z"], d["mitades"]) for m, d in res["grupos"][k].items()), flush=True)
    # 3) entrada por temporada con lo anterior
    sel = {}
    for S in temporadas:
        sel[S] = []
        for k in TODOS:
            if S == 2016: continue
            d = gan[k][(T >= 2016) & (T < S)]
            if d.mean() > 0 and d.mean() / d.std(ddof=1) * len(d) ** .5 >= 1: sel[S].append(k)
        print(S, sel[S])
    res["entran"] = {str(S): v for S, v in sel.items()}
    q = cuotas(g); print("con cuota", int((q.ml_h.notna() & te).sum()), "con total", int((q.lin.notna() & te).sum()))
    prod = {}
    guardar = g[["gp", "fecha", "temp_", "h", "a", "rh", "ra"]].join(q)
    for nombre, s in (("base", fijo([])), ("parque", fijo(["parque"])), ("elegido", sel), ("todo", fijo(TODOS))):
        O, l = armar(s); p, Q = predecir(O); R = {"carreras_vs_base": par((l - l0)[te]) if nombre != "base" else {}}
        tasa = np.array([np.nanmean(yw[T < t]) if t > 2014 else np.nan for t in T]); R["ganador_vs_tasa_local"] = par(ll(tasa[kw], yw[kw]) - ll(p[kw], yw[kw]))
        R["calibracion_ganador"] = [round(float(p[kw].mean()), 3), round(float(yw[kw].mean()), 3)]
        R["total_mae"] = round(float(np.abs((Q[te] @ np.arange(81)) - tot[te]).mean()), 3); R["total_sesgo"] = round(float(((Q[te] @ np.arange(81)) - tot[te]).mean()), 3)
        R["ganador"], pm, qw, mw = contra_mercado(g, p, q.ml_h.values, q.ml_a.values, yw)
        ln = q.lin.values; po = np.full(len(g), np.nan); cc = np.arange(81)
        for j in np.where(te & np.isfinite(ln))[0]:
            u, v = Q[j][cc > ln[j]].sum(), Q[j][cc < ln[j]].sum(); po[j] = u / (u + v)
        yo = np.where(tot == ln, np.nan, (tot > ln) * 1.0); yo[~np.isfinite(ln)] = np.nan
        R["totales"], pmo, qo, mo = contra_mercado(g, po, q.co.values, q.cu.values, yo)
        res[nombre] = R; guardar = guardar.join(pd.DataFrame({nombre + "_" + a_: b_ for a_, b_ in dict(p=p, q=qw, mz=mw, po=po, qo=qo, mo=mo, et=Q @ cc).items()}))
        print("\n=====", nombre)
        for k, v in R.items():
            if isinstance(v, dict) and "logloss" in v:
                print(" --", k); [print("   %-26s %s" % (a_, b_)) for a_, b_ in v.items()]
            else: print(" ", k, v)
    o, _, m, V = D.correr(TODOS, TH[T.max()]); nT, nP = len(D.eq), len(D.pk); b0 = 2 + 2 * nT + nP
    res["betas"] = {f: [round(float(m[b0 + i]), 4), round(float(V[b0 + i] ** .5), 4)] for i, f in enumerate(RASGOS)}
    res["parques"] = {k: [round(float(m[2 + 2 * nT + i]), 3), round(float(V[2 + 2 * nT + i] ** .5), 3)] for i, k in enumerate(D.pk)}
    print("\nbetas (log carreras, media y sd)", res["betas"]); print("parques", res["parques"]); print("local", m[1], V[1] ** .5)
    if a.guardar:
        k = np.isfinite(yo) & np.isfinite(po) & np.isfinite(pmo); w = logit_fit(np.c_[np.ones(k.sum()), lg(pmo[k]), lg(po[k])], yo[k], [0, 1, 0], [25, 10, 10])
        json.dump({"hasta": str(g.fecha.max().date()), "grupos": TODOS, "th": [float(x) for x in TH[T.max()]], "peso_ganador": 0.35,
                   "mezcla_total": [round(float(x), 4) for x in w], "medicion": {m: {q_: res["todo"][m][q_] for q_ in ("mezcla_vs_mercado", "roi_mezcla_ev4")} for m in ("ganador", "totales")}},
                  open(os.path.join(REPO, "modelos", "bayes_lmp.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.salida:
        json.dump(res, open(a.salida, "w"), ensure_ascii=False, indent=1); guardar.to_csv(a.salida.replace(".json", ".csv"), index=False)


if __name__ == "__main__":
    main()
