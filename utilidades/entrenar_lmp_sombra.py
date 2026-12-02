"""Entrena los dos modelos de LMP en sombra (nucleo/lmp_sombra.py) con los cierres de BetExplorer y los rasgos de
produccion (datos/beisbol.csv). Fuera de Actions (numpy, scipy):  python utilidades/entrenar_lmp_sombra.py
Escribe modelos/lmp_totales_residual.json y modelos/lmp_ganador_serie.json e imprime el walk-forward por temporada."""
import datetime as dt, glob, io, csv, json, math, os, sys
import numpy as np
AQUI = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(AQUI)
sys.path.insert(0, REPO); sys.path.insert(0, AQUI)
import entrenar_filtro_perro_lmp as EF  # noqa: E402
from nucleo import lmp_sombra as LS, abridor_asof as AB  # noqa: E402


def mercado():
    out = []
    for f in sorted(glob.glob(os.path.join(REPO, "mercado", "betexplorer", "lmp_*_principal.csv"))):
        for r in csv.DictReader(io.open(f, encoding="utf-8-sig")):
            if (r.get("etapa") or "") not in ("Main", "") or not r.get("fecha"):
                continue
            try:
                d = {k: float(r[k]) for k in ("carreras_local", "carreras_visita", "ml_local", "ml_visita")}
            except (TypeError, ValueError, KeyError):
                continue
            for k in ("total", "over", "under"):
                try: d[k] = float(r[k])
                except (TypeError, ValueError, KeyError): d[k] = None
            d.update(fecha=r["fecha"][:10], local=EF.NOMBRES.get(r["local"], r["local"]), visita=EF.NOMBRES.get(r["visita"], r["visita"]))
            out.append(d)
    return out


def armar():
    L = LS.Liga("LMP"); A = AB.Abridores("LMP")
    idx = {}
    for r in L.F:
        idx.setdefault((r["fecha"], r["local"], r["visita"]), []).append(r)
    T, G = [], []
    for m in mercado():
        cl, cv = m["carreras_local"], m["carreras_visita"]; y = 1.0 if cl > cv else 0.0
        r = None
        for dd in (-1, 0, 1):
            f = (dt.date.fromisoformat(m["fecha"]) + dt.timedelta(days=dd)).isoformat()
            for c in idx.get((f, m["local"], m["visita"]), []):
                if abs(c["total"] - (cl + cv)) < 0.5 and (cl == cv or c["y"] == y) and not c.get("_u"):
                    r = c; break
            if r: break
        if r is None:
            continue
        r["_u"] = True
        xt, serie = L.previos[r["gamePk"]]
        sh, sa = A.del_juego(r["fecha"], m["local"]), A.del_juego(r["fecha"], m["visita"])
        temp = int(str(r["temp"])[:4])
        if xt is not None and m["total"] and m["over"] and m["under"] and m["over"] > 1 and m["under"] > 1:
            x = list(xt); x[6] = (sh or {}).get("sp_fip", 0.0) + (sa or {}).get("sp_fip", 0.0)
            T.append(dict(temp=temp, x=x, line=m["total"], co=m["over"], cu=m["under"],
                          po=(1 / m["over"]) / (1 / m["over"] + 1 / m["under"]), real=cl + cv))
        if cl != cv and m["ml_local"] > 1 and m["ml_visita"] > 1:
            pm = (1 / m["ml_local"]) / (1 / m["ml_local"] + 1 / m["ml_visita"])
            G.append(dict(temp=temp, pm=pm, dl=m["ml_local"], dv=m["ml_visita"], y=y,
                          v=LS.vector_ganador(r["x"], pm, sh, sa, serie)))
    return T, G


def ridge(X, y, lam=5.0):
    mu = X.mean(0); sd = X.std(0) + 1e-9; Z = (X - mu) / sd
    w = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return dict(media=mu.tolist(), sd=sd.tolist(), w=w.tolist(), ybar=float(y.mean()))


def pred(M, X):
    return M["ybar"] + ((X - np.array(M["media"])) / np.array(M["sd"])) @ np.array(M["w"])


def ll(p, y):
    p = np.clip(p, 1e-9, 1 - 1e-9); return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def roi(p, c1, c2, w1, w2, um, sel0):
    e1 = p * c1 - 1; e2 = (1 - p) * c2 - 1; s = sel0 & ((e1 > um) | (e2 > um))
    g = np.where(e1 >= e2, np.where(w1, c1 - 1, -1), np.where(w2, c2 - 1, -1))[s]
    return int(s.sum()), (100 * g.mean() if len(g) else 0.0), (g.mean() / g.std() * math.sqrt(len(g)) if len(g) > 1 else 0.0)


def main():
    T, G = armar()
    print("totales con linea: %d | ganador: %d" % (len(T), len(G)))
    X = np.array([q["x"] for q in T]); line = np.array([q["line"] for q in T]); real = np.array([q["real"] for q in T])
    po = np.array([q["po"] for q in T]); co = np.array([q["co"] for q in T]); cu = np.array([q["cu"] for q in T])
    tt = np.array([q["temp"] for q in T]); valid = real != line; yo = (real > line).astype(float)
    P = np.full(len(T), np.nan)
    for t in sorted(set(tt)):
        tr = tt < t; te = tt == t
        if tr.sum() < 600: continue
        M = ridge(X[tr], real[tr]); vt = tr & valid
        w = EF.ajustar((pred(M, X[vt]) - line[vt])[:, None], yo[vt], np.log(po[vt] / (1 - po[vt])), 0.1)
        P[te] = 1 / (1 + np.exp(-(np.log(po[te] / (1 - po[te])) + w[0] + w[1] * (pred(M, X[te]) - line[te]))))
    ok = ~np.isnan(P) & valid
    d = ll(po[ok], yo[ok]) - ll(P[ok], yo[ok])
    print("TOTALES walk-forward n %d  log-loss %+.2f milesimas z %.2f" % (ok.sum(), 1000 * d.mean(), d.mean() / d.std() * math.sqrt(len(d))))
    for um in (0.04, 0.06):
        for nm, s in (("todo", ok), ("2024+", ok & (tt >= 2024))):
            n, r, z = roi(P, co, cu, real > line, real < line, um, s); print("  EV>%d%% %-6s n %4d ROI %+5.1f%% z %+.2f" % (100 * um, nm, n, r, z))
    M = ridge(X, real); w = EF.ajustar((pred(M, X[valid]) - line[valid])[:, None], yo[valid], np.log(po[valid] / (1 - po[valid])), 0.1)
    M.update(b0=float(w[0]), b1=float(w[1]), rasgos=["atk_loc_def_vis_L10", "atk_vis_def_loc_L10", "atk_loc_def_vis_temp",
             "atk_vis_def_loc_temp", "parque_x_media", "media_liga_300", "fip_abridores", "temprano"], n=int(valid.sum()),
             medicion="claude/afinacion-lmp-2026-12-01.md", generado=dt.date.today().isoformat())
    json.dump(M, io.open(os.path.join(REPO, "modelos", "lmp_totales_residual.json"), "w"), indent=1)
    # ganador
    Xg = np.array([q["v"] for q in G]); y = np.array([q["y"] for q in G]); pm = np.array([q["pm"] for q in G])
    dl = np.array([q["dl"] for q in G]); dv = np.array([q["dv"] for q in G]); tg = np.array([q["temp"] for q in G])
    mu = Xg.mean(0); sd = Xg.std(0) + 1e-9; Z = (Xg - mu) / sd; off = np.log(pm / (1 - pm))
    Pg = np.full(len(G), np.nan)
    for t in sorted(set(tg)):
        if t < 2016: continue
        tr = tg < t; te = tg == t
        C = EF.elegir_C(Z[tr], y[tr], off[tr], t, tg[tr]); w = EF.ajustar(Z[tr], y[tr], off[tr], C)
        Pg[te] = 1 / (1 + np.exp(-(off[te] + w[0] + Z[te] @ w[1:])))
    okg = ~np.isnan(Pg)
    d = ll(pm[okg], y[okg]) - ll(Pg[okg], y[okg])
    print("GANADOR walk-forward n %d  log-loss %+.2f milesimas z %.2f" % (okg.sum(), 1000 * d.mean(), d.mean() / d.std() * math.sqrt(len(d))))
    for um in (0.04, 0.06):
        for nm, s in (("todo", okg), ("2024+", okg & (tg >= 2024))):
            n, r, z = roi(Pg, dl, dv, y == 1, y == 0, um, s); print("  EV>%d%% %-6s n %4d ROI %+5.1f%% z %+.2f" % (100 * um, nm, n, r, z))
    C = EF.elegir_C(Z, y, off, 2100, tg); w = EF.ajustar(Z, y, off, C)
    json.dump(dict(rasgos=LS.RASGOS_GAN, media=mu.tolist(), sd=sd.tolist(), intercepto=float(w[0]), beta=w[1:].tolist(), C=C,
                   n=len(G), umbral_ev=0.06, medicion="claude/afinacion-lmp-2026-12-01.md", generado=dt.date.today().isoformat()),
              io.open(os.path.join(REPO, "modelos", "lmp_ganador_serie.json"), "w"), indent=1)
    print("escritos modelos/lmp_totales_residual.json y modelos/lmp_ganador_serie.json")


if __name__ == "__main__":
    main()
