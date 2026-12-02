# -*- coding: utf-8 -*-
"""
utilidades/entrenar_filtro_perro_lmp.py - filtro de local perro en LMP (ángulos contra el mercado de cierre).

Entrena una logística con offset logit(p mercado sin vig) + rasgos as-of (nucleo/rasgos_equipo.py, nucleo/abridor_asof.py)
con las cuotas de cierre de BetExplorer (mercado/betexplorer/lmp_*_principal.csv). Walk-forward por temporada para medir;
el ajuste final (todas las temporadas) se guarda en modelos/filtro_perro_lmp.json para que utilidades/decision_mixta.py
lo use en producción (solo stdlib allí).

Medición del 1-dic-2026 (claude/lmp-modelo-angulos-cuotas-2026-12-01.md): local perro con EV > 8 % del modelo n 267,
ROI +14.3 %, z 2.18, mitades +14.4 % / +14.3 %; los que el modelo descarta −0.4 %.

Corre fuera de Actions (necesita numpy y scipy):  python utilidades/entrenar_filtro_perro_lmp.py
"""
import glob, io, json, math, os, sys, csv, datetime as dt
import numpy as np
from scipy.optimize import minimize

AQUI = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(AQUI)
sys.path.insert(0, REPO)
from nucleo import rasgos_equipo as RE, abridor_asof as AB  # noqa: E402

SALIDA = os.path.join(REPO, "modelos", "filtro_perro_lmp.json")
NOMBRES = {"Mazatlan": "Venados de Mazatlan", "Jalisco": "Charros de Jalisco", "Monterrey": "Sultanes de Monterrey",
           "Jaguares de Nayarit": "Jaguares de Nayarit", "Mayos de Navojoa": "Mayos de Navojoa",
           "Tomateros": "Tomateros de Culiacan", "Tucson": "Tucson Baseball Team", "Aguilas de Mexicali": "Aguilas de Mexicali",
           "Yaquis de Obregon": "Yaquis de Obregon", "Hermosillo": "Naranjeros de Hermosillo",
           "Caneros Mochis": "Caneros de los Mochis", "Algodoneros": "Algodoneros de Guasave"}
RASGOS = ["perro_local", "perro_local_racha", "perro_local_fip", "vis_perro_35_40", "d_cerrados", "d_suerte", "sp_fip",
          "sp_kbb", "d_dif_L10", "d_dif_L5", "h_racha", "a_racha", "d_ult_marg", "d_wpct", "d_descanso", "gira_visita",
          "regreso_local", "temprano", "sin_abridor", "d_rf_L10", "d_ra_L10", "d_revancha", "d_ult_paliza_perdida"]
UMBRAL_EV = 0.08
CUOTA_MIN, CUOTA_MAX = 1.60, 3.50
C_GRID = (0.003, 0.01, 0.03, 0.1, 0.3)


def lg(p):
    p = min(max(p, 1e-6), 1 - 1e-6); return math.log(p / (1 - p))


def vector(x, p_mkt, sp_h, sp_a):
    """rasgos del filtro; la misma función la usa producción (decision_mixta.py la copia en stdlib)."""
    perro = 1.0 if p_mkt < 0.5 else 0.0
    sin = 1.0 if (sp_h is None or sp_a is None) else 0.0
    fip = 0.0 if sin else (sp_a["sp_fip"] - sp_h["sp_fip"])     # + = abridor local mejor
    kbb = 0.0 if sin else (sp_h["sp_kbb"] - sp_a["sp_kbb"])
    v = dict(perro_local=perro, perro_local_racha=perro * max(-5.0, min(5.0, x["h_racha"])), perro_local_fip=perro * fip,
             vis_perro_35_40=1.0 if 0.60 < p_mkt <= 0.65 else 0.0, sp_fip=fip, sp_kbb=kbb, sin_abridor=sin)
    for k in RASGOS:
        if k not in v:
            v[k] = float(x.get(k, 0.0))
    return [v[k] for k in RASGOS]


def mercado():
    out = []
    for f in sorted(glob.glob(os.path.join(REPO, "mercado", "betexplorer", "lmp_*_principal.csv"))):
        with io.open(f, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                if (r.get("etapa") or "") not in ("Main", "") or not r.get("fecha"):
                    continue
                try:
                    dl, dv = float(r["ml_local"]), float(r["ml_visita"])
                    cl, cv = float(r["carreras_local"]), float(r["carreras_visita"])
                except (TypeError, ValueError, KeyError):
                    continue
                if dl <= 1 or dv <= 1 or cl == cv:
                    continue
                out.append(dict(fecha=r["fecha"][:10], local=NOMBRES.get(r["local"], r["local"]),
                                visita=NOMBRES.get(r["visita"], r["visita"]), dl=dl, dv=dv, y=1.0 if cl > cv else 0.0,
                                cl=cl, cv=cv))
    return out


def armar():
    H = RE.Historial("LMP"); F = H.juegos(); A = AB.Abridores("LMP")
    idx = {}
    for r in F:
        idx.setdefault((r["fecha"], r["local"], r["visita"]), []).append(r)
    filas = []
    for m in mercado():
        # BetExplorer guarda la fecha en UTC (un dia despues en juegos nocturnos) y la serie repite el cruce:
        # se exige el mismo marcador para no tomar el juego de al lado (eso metia el resultado en los rasgos).
        r = None
        for dd in (-1, 0, 1):
            f = (dt.date.fromisoformat(m["fecha"]) + dt.timedelta(days=dd)).isoformat()
            for c in idx.get((f, m["local"], m["visita"]), []):
                if abs(c["total"] - (m["cl"] + m["cv"])) < 0.5 and c["y"] == m["y"] and not c.get("_usado"):
                    r = c; break
            if r:
                break
        if r is None:
            continue
        r["_usado"] = True
        pm = (1 / m["dl"]) / (1 / m["dl"] + 1 / m["dv"])
        sh, sa = A.del_juego(r["fecha"], m["local"]), A.del_juego(r["fecha"], m["visita"])
        filas.append(dict(fecha=r["fecha"], temp=int(str(r["temp"])[:4]), pm=pm, dl=m["dl"], dv=m["dv"], y=m["y"],
                          v=vector(r["x"], pm, sh, sa)))
    filas.sort(key=lambda q: q["fecha"])
    return filas


def ajustar(X, y, off, C):
    k = X.shape[1]
    def f(w):
        eta = off + w[0] + X @ w[1:]; p = 1 / (1 + np.exp(-eta))
        return (np.sum(np.logaddexp(0, eta) - y * eta) + 0.5 * np.sum(w[1:] ** 2) / C,
                np.r_[np.sum(p - y), X.T @ (p - y) + w[1:] / C])
    return minimize(f, np.zeros(k + 1), jac=True, method="L-BFGS-B").x


def _ll(p, y):
    p = np.clip(p, 1e-9, 1 - 1e-9); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def elegir_C(X, y, off, t, temps):
    fit_ = temps < t - 1; val = temps == t - 1
    if fit_.sum() < 300 or val.sum() < 50:
        return 0.03
    best = None
    for C in C_GRID:
        w = ajustar(X[fit_], y[fit_], off[fit_], C)
        v = _ll(1 / (1 + np.exp(-(off[val] + w[0] + X[val] @ w[1:]))), y[val]).mean()
        if best is None or v < best[0]:
            best = (v, C)
    return best[1]


def main():
    fil = armar()
    X = np.array([q["v"] for q in fil]); y = np.array([q["y"] for q in fil]); pm = np.array([q["pm"] for q in fil])
    temps = np.array([q["temp"] for q in fil]); dl = np.array([q["dl"] for q in fil]); dv = np.array([q["dv"] for q in fil])
    off = np.log(pm / (1 - pm))
    print("juegos con mercado y rasgos: %d (%s a %s)" % (len(fil), fil[0]["fecha"], fil[-1]["fecha"]))
    # walk-forward
    P = np.full(len(fil), np.nan)
    for t in sorted(set(temps)):
        if t < 2016:
            continue
        tr = temps < t; te = temps == t
        mu = X[tr].mean(0); sd = X[tr].std(0); sd[sd < 1e-9] = 1
        Z = (X - mu) / sd
        C = elegir_C(Z, y, off, t, temps)
        w = ajustar(Z[tr], y[tr], off[tr], C)
        P[te] = 1 / (1 + np.exp(-(off[te] + w[0] + Z[te] @ w[1:])))
    ok = ~np.isnan(P)
    ev = P * dl - 1
    perro = pm < 0.5
    sel = ok & perro & (ev > UMBRAL_EV) & (dl >= CUOTA_MIN) & (dl <= CUOTA_MAX)
    r = np.where(y[sel] == 1, dl[sel] - 1, -1.0)
    rech = ok & perro & ~(ev > UMBRAL_EV) & (dl <= CUOTA_MAX)
    rr = np.where(y[rech] == 1, dl[rech] - 1, -1.0)
    todos = ok & perro & (dl <= CUOTA_MAX)
    ra = np.where(y[todos] == 1, dl[todos] - 1, -1.0)
    def res(v):
        h = np.array_split(v, 2)
        return dict(n=int(len(v)), roi=float(v.mean()), z=float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))),
                    mitades=[float(h[0].mean()), float(h[1].mean())])
    wf = dict(filtro=res(r), rechazados=res(rr), todos_perros=res(ra),
              por_temporada={int(t): float(np.mean(r[temps[sel] == t])) for t in sorted(set(temps[sel]))})
    print("walk-forward local perro con EV > %.0f%%: %s" % (100 * UMBRAL_EV, wf["filtro"]))
    print("  rechazados: %s\n  todos los locales perros: %s" % (wf["rechazados"], wf["todos_perros"]))
    # ajuste final
    mu = X.mean(0); sd = X.std(0); sd[sd < 1e-9] = 1; Z = (X - mu) / sd
    C = elegir_C(Z, y, off, temps.max() + 1, temps)
    w = ajustar(Z, y, off, C)
    # sd aproximada de cada beta (inversa del hessiano penalizado) para la capa bayesiana
    p = 1 / (1 + np.exp(-(off + w[0] + Z @ w[1:])))
    Wd = p * (1 - p)
    Hs = (Z * Wd[:, None]).T @ Z + np.eye(Z.shape[1]) / C
    cov = np.linalg.inv(Hs)
    out = dict(generado=dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), rasgos=RASGOS, media=mu.tolist(), sd=sd.tolist(),
               intercepto=float(w[0]), beta=w[1:].tolist(), cov=cov.tolist(), C=C, n=int(len(fil)),
               umbral_ev=UMBRAL_EV, cuota_min=CUOTA_MIN, cuota_max=CUOTA_MAX, walk_forward=wf,
               nota="Sombra: no decide picks hasta medirlo en vivo (CLAUDE.md, capa de decision mixta).")
    with io.open(SALIDA, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("escrito %s (C %.3f)" % (SALIDA, C))
    print("betas por 1 sd:", ", ".join("%s %+.3f" % (k, b) for k, b in sorted(zip(RASGOS, w[1:]), key=lambda kv: -abs(kv[1]))[:10]))


if __name__ == "__main__":
    main()
