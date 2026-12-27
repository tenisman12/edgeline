# -*- coding: utf-8 -*-
"""
utilidades/minar_linea_casa.py - mineria contra la LINEA de la casa: hay algo, fuera de la linea, que prediga mejor que ella?
(27-dic-2026; trabajo/minar/2026-12-27_linea_casa.md). Fuera de Actions: pide numpy (y scikit-learn para los arboles).

Parte de las predicciones as-of del validador en la linea real:
    VOLCAR_LINEA=lineas.json python utilidades/validar_mercados.py --deporte nba      (una corrida por deporte)
    python utilidades/minar_linea_casa.py lineas.json [mas.json ...]

Para cada (liga, mercado) arma rasgos que se sabian antes del juego (ver RASGOS) y predice walk-forward, bloque a bloque de 30 dias:
  ridge   logistica con offset logit(q) y castigo elegido en el ultimo 25 % del entrenamiento (anidado)
  arboles gradient boosting sobre y - q (mismo anidado: se encoge con el factor que mejor salio en ese 25 %)
y los compara con q, la probabilidad de la casa sin comision. z > 0 = le gana a la casa.
"""
import csv, datetime as dt, json, math, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nucleo import io, lineas_hist as LH

DEP = {"nba": ("nba", "points"), "ncaamb": ("nba", "points"), "nfl": ("americano", "points"), "ncaafb": ("americano", "points"),
       "nhl": ("hockey", "goals"), "mlb": ("beisbol", "runs")}
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
sig = lambda z: 1 / (1 + np.exp(-np.clip(z, -30, 30)))
f_ = LH._f


def movimiento(liga):
    """game_id de ESPN -> (movimiento del ML al local en logit, movimiento del total) entre apertura y ultima linea."""
    M = {}
    for r in LH._filas("mercado", "espn_cuotas.csv"):
        # las filas "Live Odds" son cuotas con el partido en juego: con ellas el movimiento "predecia" con z 44 (fuga)
        if r["liga"] != liga or any(c in (r.get("casa") or "").lower() for c in LH.CASAS_FUERA): continue
        a, b = LH.sin_vig(r["ml_home_open"], r["ml_away_open"]), LH.sin_vig(r["ml_home"], r["ml_away"])
        t0, t1 = f_(r["total_open"]), f_(r["total"])
        g = r["game_id"].split(".")[0]
        if a is not None and b is not None: M.setdefault(g, [None, None])[0] = float(lg(b) - lg(a))
        if t0 and t1 and abs(t1 - t0) < 15: M.setdefault(g, [None, None])[1] = t1 - t0
    return M


def espn(liga):
    E = {}
    for r in LH._filas("equipos", "espn_predictor.csv"):
        if r["liga"] == liga and f_(r["p_visita"]) is not None:
            E[(r["game_date"][:10], LH._equipo(liga, r["local"]))] = 1 - f_(r["p_visita"]) / 100.0; E[r["game_id"]] = E[(r["game_date"][:10], LH._equipo(liga, r["local"]))]
    return E


def tabla(liga, filas):
    """(liga, filas de LINEA) -> {mercado: (X, q, y, w, bloque, nombres)} con rasgos as-of de cada equipo."""
    dep, col = DEP[liga]
    J = [r for r in io.cargar_juegos(dep, liga) if str(r.get("is_home")) in ("1", "1.0")]
    J = [(r["game_date"][:10], str(r["gamePk"]), r["team"], r.get("opp") or r.get("opponent"), f_(r.get(col)),
          f_(r.get(col + "_opp"))) for r in J]
    J = sorted(x for x in J if None not in x[4:])
    casa, MV, ES = LH.cargar(liga), movimiento(liga), espn(liga)
    porg = {}
    for r in filas: porg.setdefault(str(r[1]), {})[r[4]] = r
    H, LIG, sal = {}, [], {}
    dia, pend = None, []
    dias = lambda a, b: (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days
    med = lambda v, n, k: sum(v[-n:]) / (len(v[-n:]) + k) if v else 0.0
    for f, gp, h, a, gh, ga in J:
        if f != dia:
            for z in pend:
                H.setdefault(z[0], []).append(z[1])
                if z[2] is not None: LIG.append(z[2])
            pend, dia = [], f
        k = casa.get(gp, f, h, a) or {}
        sp, tl, qh = k.get("spread_home"), k.get("total"), k.get("q_home")
        P = porg.get(gp)
        if P:
            hh, ha = H.get(h, []), H.get(a, [])
            def eq(v, yo_local):
                d = min(dias(f, v[-1][0]), 15) if v else 15
                tres = sum(1 for x in v[-3:] if dias(f, x[0]) <= 4)
                R = [x for x in v if dias(f, x[0]) < 200]
                ats, ou, gan = [x[1] for x in R if x[1] is not None], [x[2] for x in R if x[2] is not None], [x[4] for x in R]
                rach = 0
                for x in reversed(gan):
                    if rach and (x > 0) != (rach > 0): break
                    rach += 1 if x > 0 else -1
                return [d, 1 if d == 1 else 0, tres, med(ats, 5, 3), med(ats, 40, 15), med(ou, 5, 3), med(ou, 40, 15),
                        ats[-1] if ats else 0, ou[-1] if ou else 0, max(min(rach, 8), -8), min(len(R), 40), 1 if (R and R[-1][3] == yo_local) else 0]
            eh, ea = eq(hh, 1), eq(ha, 0)
            es = ES.get(gp.replace("espn_", ""), ES.get((f, LH._equipo(liga, h))))
            mv = MV.get(gp.replace("espn_", "")) or [None, None]
            mes = int(f[5:7]); wd = dt.date.fromisoformat(f).weekday()
            dm = lambda m: float(lg(P[m][5]) - lg(P[m][6])) if m in P else 0.0
            base = {"modelo_ml": dm("Ganador"), "modelo_total": dm("Total"), "capa_total": dm("Total (capa)"), "modelo_spread": dm("Spread"),
                    "espn_ml": float(lg(es) - lg(qh)) if es is not None and qh else 0.0, "mov_ml": mv[0] or 0.0, "mov_total": mv[1] or 0.0,
                    "ml": float(lg(qh)) if qh else 0.0, "abs_ml": abs(float(lg(qh))) if qh else 0.0, "spread": sp or 0.0, "total": tl or 0.0,
                    "local_underdog": 1 if (qh or .5) < .5 else 0, "liga_ou100": med(LIG, 100, 50), "liga_ou400": med(LIG, 400, 100),
                    "mes_sen": math.sin(mes * math.pi / 6), "mes_cos": math.cos(mes * math.pi / 6), "fin_semana": 1 if wd >= 5 else 0}
            for i, n in enumerate(("descanso", "b2b", "tres_en_4", "ats5", "ats40", "ou5", "ou40", "ats_ult", "ou_ult", "racha", "juegos", "repite_sede")):
                base[n + "_dif"] = eh[i] - ea[i]; base[n + "_suma"] = eh[i] + ea[i]
            N = sorted(base); x = [base[n] for n in N]
            for m, r in P.items():
                if m != "Total (capa)":
                    s = sal.setdefault(m, [[], [], [], [], [], N, []])
                    s[0].append(x); s[1].append(r[6]); s[2].append(r[7]); s[3].append(r[8]); s[4].append(r[2]); s[6].append(f)
        ats = gh - ga + sp if sp is not None else None
        ou = gh + ga - tl if tl else None
        pend.append((h, (f, ats, ou, 1, gh - ga), ou)); pend.append((a, (f, -ats if ats is not None else None, ou, 0, ga - gh), None))
    return sal


def ridge(X, o, y, w, lam):
    b = np.zeros(X.shape[1])
    for _ in range(12):
        p = sig(o + X @ b); W = w * p * (1 - p)
        s = np.linalg.solve(X.T @ (X * W[:, None]) + lam * np.eye(len(b)), X.T @ (w * (y - p)) - lam * b); b += s
        if np.abs(s).max() < 1e-7: break
    return b


ll = lambda p, y, w: -w * (y * np.log(np.clip(p, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1)))
LAMS = (30, 100, 300, 1000, 3000, 10000, 1e5)


def medir(X, q, y, w, bl, arboles=True):
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor as G
    except ImportError:
        arboles = False
    o = lg(q); R = {"ridge": np.full(len(y), np.nan), "arboles": np.full(len(y), np.nan)}
    for b in sorted(set(bl)):
        tr, te = np.where(bl < b)[0], np.where(bl == b)[0]
        if len(tr) < 400: continue
        c = int(len(tr) * .75); t1, t2 = tr[:c], tr[c:]
        m, s = X[tr].mean(0), X[tr].std(0) + 1e-9; Z = np.clip((X - m) / s, -4, 4)
        L = [ll(sig(o[t2] + Z[t2] @ ridge(Z[t1], o[t1], y[t1], w[t1], lam)), y[t2], w[t2]).mean() for lam in LAMS]
        L.append(ll(q[t2], y[t2], w[t2]).mean()); i = int(np.argmin(L))
        R["ridge"][te] = q[te] if i == len(LAMS) else sig(o[te] + Z[te] @ ridge(Z[tr], o[tr], y[tr], w[tr], LAMS[i]))
        if arboles:
            mk = lambda: G(max_depth=3, learning_rate=.03, max_iter=120, min_samples_leaf=80, l2_regularization=50, random_state=0)
            a = mk().fit(X[t1], (y - q)[t1], w[t1]).predict(X[t2])
            F = (0, .25, .5, 1.0); k = F[int(np.argmin([ll(np.clip(q[t2] + k * a, .01, .99), y[t2], w[t2]).mean() for k in F]))]
            R["arboles"][te] = np.clip(q[te] + (k * mk().fit(X[tr], (y - q)[tr], w[tr]).predict(X[te]) if k else 0), .01, .99)
    return R


def main():
    D = {}
    for a in sys.argv[1:]: D.update(json.load(open(a)))
    for liga in D:
        if liga not in DEP: continue
        for m, (X, q, y, w, bl, N, F) in tabla(liga, D[liga]).items():
            X, q, y, w, bl = np.array(X, float), np.array(q), np.array(y, float), np.array(w), np.array(bl)
            R = medir(X, q, y, w, bl)
            for n, p in R.items():
                ok = ~np.isnan(p)
                if ok.sum() < 300: continue
                d = ll(q[ok], y[ok], w[ok]) - ll(p[ok], y[ok], w[ok]); h = len(d) // 2
                ac = lambda v: 100 * np.mean((v[ok] >= .5) == (y[ok] == 1))
                dif = np.where(p[ok] > q[ok], p[ok] - q[ok], q[ok] - p[ok]); lado = p[ok] > q[ok]; s = dif >= .025
                g = np.where(lado, y[ok] == 1, y[ok] == 0); im = np.where(lado, q[ok], 1 - q[ok])
                # apuesta con comision tipica de 4.5 %
                roi = np.where(g, 1 / (im * 1.045) - 1, -1.0)[s]
                print("%-7s %-8s %-8s n %5d | casa %.1f %% modelo %.1f %% | %+.2f milesimas z %+.2f (mitades %+.2f / %+.2f) | EV: n %d ROI %+.1f %% z %+.2f" % (
                    liga, m, n, ok.sum(), ac(q), ac(p), 1000 * d.mean(), d.mean() / (d.std(ddof=1) / math.sqrt(len(d)) + 1e-12), 1000 * d[:h].mean(), 1000 * d[h:].mean(),
                    s.sum(), 100 * roi.mean() if s.sum() else 0, roi.mean() / (roi.std() / math.sqrt(len(roi)) + 1e-12) if s.sum() > 5 else 0))
            # cada rasgo solo, contra la casa (toda la muestra)
            o = lg(q); Z = np.clip((X - X.mean(0)) / (X.std(0) + 1e-9), -4, 4); r = w * (y - q); v = w * w * q * (1 - q)
            t = sorted(((float((Z[:, j] * r).sum() / math.sqrt((Z[:, j] ** 2 * v).sum() + 1e-12)), N[j]) for j in range(len(N))), key=lambda x: -abs(x[0]))
            print("        rasgos solos (z, k %d): %s" % (len(N), ", ".join("%s %+.1f" % (b, a) for a, b in t[:6])))


if __name__ == "__main__":
    main()
