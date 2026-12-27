# -*- coding: utf-8 -*-
"""
utilidades/decision_mixta.py - corre la decisión mixta bayesiana + Hanlon (nucleo/decision_mixta.py) sobre la jornada,
EN SOMBRA: no cambia salida/picks_del_dia.json. Solo stdlib.

Lee salida/picks_del_dia.json (lados con p_modelo, p_sharp, peso del modelo, cuota, casa, capa de ángulos en sombra),
salida/proximos.json (equipos, abridores probables, osciladores), y para cada partido y mercado (ganador, total):
  - posterior bayesiana del lado (mercado + modelo + capa de ángulos + filtro de local perro LMP + osciladores),
  - P(EV > 0), Hanlon (A + 2B) x C, filtro PEARL, recomendación de momento (NHL, MLB),
  - lista mixta: los que pasan PEARL, ordenados por puntaje Hanlon, uno por partido, tope de picks y de bank.
Escribe salida/decision_mixta.json y agrega a salida/historial_decision_mixta.csv (para calificar y comparar con la
lista oficial).

Uso:  python utilidades/decision_mixta.py [--dias 1] [--ver]
"""
import argparse, csv, datetime as dt, io, json, os, sys

AQUI = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(AQUI)
sys.path.insert(0, REPO); sys.path.insert(0, AQUI)
from nucleo import decision_mixta as DM  # noqa: E402

BASE = DM.BASE
SAL = os.path.join(BASE, "salida", "decision_mixta.json")
HIST = os.path.join(BASE, "salida", "historial_decision_mixta.csv")
COLS = ["registrado", "fecha", "hora", "liga", "id", "home", "away", "mercado", "lado", "cuota", "casa", "fuente",
        "p_mercado", "p_modelo", "p_post", "sd_logit", "ev_post", "p_ev_pos", "A", "B", "C", "puntaje", "pearl",
        "fallas", "momento", "seleccionado", "oficial"]
VAL_LIGA = {"nhl": "hockey", "ahl": "hockey_ahl", "liiga": "hockey_liiga", "del": "hockey_del", "nba": "nba", "nfl": "nfl",
            "ncaafb": "ncaafb", "ncaamb": "ncaamb", "mlb": "beisbol_mlb", "npb": "beisbol_npb", "kbo": "beisbol_kbo",
            "lmp": "beisbol_lmp", "lvbp": "beisbol_lvbp", "lidom": "beisbol_lidom", "abl": "beisbol_abl",
            "atp": "tenis_ATP", "wta": "tenis_WTA"}
RE_LIGA = {"lmp": "LMP", "mlb": "MLB", "nhl": "NHL", "lidom": "LIDOM", "lvbp": "LVBP", "kbo": "KBO", "npb": "NPB"}


def _leer(ruta, defecto=None):
    try:
        return json.load(io.open(ruta, encoding="utf-8"))
    except Exception:
        return defecto


def contexto():
    ctx = {"validacion": {}, "clv_modelo": {}, "track": {}, "capas_activas": set(), "descalibrados": set()}
    v = (_leer(os.path.join(BASE, "salida", "validacion_mercados.json"), {}) or {}).get("deportes", {})
    for liga, k in VAL_LIGA.items():
        m = v.get(k) or {}
        # 11-dic-2026: un mercado que pasa recalibrado (uso "recalibrado", nucleo/recalibrar.py) cuenta como publicable
        def _e(x):
            return "publicable" if x.get("uso") in ("modelo", "recalibrado") else x.get("estado")
        if "Ganador" in m:
            ctx["validacion"][(liga, "Ganador")] = _e(m["Ganador"])
        tot = [_e(x) for n, x in m.items() if "Over/Under" in n]
        if tot:
            ctx["validacion"][(liga, "Total")] = "publicable" if "publicable" in tot else tot[0]
    c = _leer(os.path.join(BASE, "salida", "clv.json"), {}) or {}
    ctx["clv_modelo"] = (c.get("modelo") or {}).get("por_liga", {})
    t = _leer(os.path.join(BASE, "salida", "track_record.json"), {}) or {}
    for liga, x in (t.get("por_liga") or {}).items():
        if isinstance(x, dict) and isinstance(x.get("valor"), dict):
            ctx["track"][liga] = x["valor"]
    ca = _leer(os.path.join(BASE, "salida", "capa_angulos.json"), {}) or {}
    for gid, g in (ca.get("grupos") or {}).items():
        if isinstance(g, dict) and g.get("activo"):
            partes = gid.split("_")
            ctx["capas_activas"].add((partes[0], "Ganador" if "ganador" in gid else "Total"))
    try:
        import picks_del_dia as PD
        ctx["descalibrados"] = set(PD.descalibrados().keys()) if isinstance(PD.descalibrados(), dict) else set(PD.descalibrados())
    except Exception:
        pass
    return ctx


class Rasgos:
    """historial por liga (una lectura por corrida)."""
    def __init__(self):
        self.H = {}; self.A = None

    def hist(self, liga):
        if liga not in RE_LIGA:
            return None
        if liga not in self.H:
            try:
                from nucleo import rasgos_equipo as RE
                self.H[liga] = RE.Historial(RE_LIGA[liga])
            except Exception as e:
                print("  rasgos %s no disponibles: %s" % (liga, e)); self.H[liga] = None
        return self.H[liga]

    def juego(self, liga, rec, fecha):
        H = self.hist(liga)
        if H is None:
            return None
        for kh, ka in ((rec["home"].get("nombre"), rec["away"].get("nombre")), (rec["home"].get("abrev"), rec["away"].get("abrev"))):
            if kh and ka:
                x = H.rasgos_proximo(kh, ka, fecha)
                if x:
                    return x
        return None

    def abridores(self):
        if self.A is None:
            try:
                from nucleo import abridor_asof as AB
                self.A = AB.Abridores("LMP")
            except Exception:
                self.A = False
        return self.A or None


def _empezado(rec, ahora):
    try:
        f = dt.datetime.fromisoformat("%s %s" % (rec["fecha"], (rec.get("hora") or "00:00")[:5]))
        return f <= ahora
    except Exception:
        return False


def evaluar(pk_rec, px_rec, ctx, R, C, ahora):
    liga = pk_rec["liga"]; out = []
    dv2 = pk_rec.get("decision_v2") or {}
    for mk in ("ganador", "total"):
        g = dv2.get(mk)
        if not g or not g.get("lados"):
            continue
        cand = []
        for l in g["lados"]:
            cuota = l.get("decimal"); p_s = l.get("p_sharp"); p_m = l.get("p_modelo")
            ev_ = []
            if l.get("p_capa_sombra") and l.get("p_final"):
                ev_.append(dict(nombre="capa de ángulos (sombra)", delta_logit=DM.lg(l["p_capa_sombra"]) - DM.lg(l["p_final"]),
                                sd=C["sd_capa_angulos"], peso=1.0, nota="capa bayesiana medida contra el mercado"))
            mom = None
            if mk == "ganador" and px_rec is not None:
                x = R.juego(liga, px_rec, pk_rec["fecha"])
                p_loc = None
                if p_s:
                    p_loc = p_s if l["lado"] == "home" else 1 - p_s
                if liga == "lmp" and x is not None and p_loc:
                    A = R.abridores(); temp = int(pk_rec["fecha"][:4]) if int(pk_rec["fecha"][5:7]) >= 7 else int(pk_rec["fecha"][:4]) - 1
                    sp_h = A.actual(px_rec["home"].get("probable"), temp, px_rec["home"].get("nombre")) if (A and px_rec["home"].get("probable")) else None
                    sp_a = A.actual(px_rec["away"].get("probable"), temp, px_rec["away"].get("nombre")) if (A and px_rec["away"].get("probable")) else None
                    f = DM.filtro_lmp(x, p_loc, sp_h, sp_a)
                    if f:
                        d = f["delta"] if l["lado"] == "home" else -f["delta"]
                        ev_.append(dict(nombre="filtro local perro LMP", delta_logit=d, sd=f["sd"], peso=C["peso_filtro_lmp"],
                                        nota="walk-forward: %s" % f.get("walk_forward")))
                if liga in ("nhl", "mlb") and x is not None and p_loc:
                    mom = DM.recomendacion_momento(DM.momento(liga, x, p_loc), l["lado"] == "home")
            # osciladores: peso medido (0 hoy), se reportan
            if px_rec is not None:
                fo = (px_rec.get("forma") or {})
                oh = ((fo.get("home") or {}).get("osciladores") or {}).get("forma")
                oa = ((fo.get("away") or {}).get("osciladores") or {}).get("forma")
                if oh is not None and oa is not None and l["lado"] in ("home", "away"):
                    d = (oh - oa) if l["lado"] == "home" else (oa - oh)
                    ev_.append(dict(nombre="osciladores (forma %+.2f vs %+.2f)" % (oh, oa), delta_logit=d, sd=C["sd_osciladores"],
                                    peso=C["peso_osciladores"], nota="peso medido 0 (no aportan sobre las capas de producción)"))
            post = DM.posterior(p_s, l.get("fuente"), p_m, l.get("peso_modelo") or 0.0, ev_, C)
            if post is None or not cuota:
                continue
            ev = post["p"] * cuota - 1
            ppos = DM.p_ev_positivo(post["mu"], post["sd"], cuota)
            cand.append((ev, l, post, ppos, mom))
        if not cand:
            continue
        ev, l, post, ppos, mom = max(cand, key=lambda t: t[0])
        l = dict(l, _apostable=(pk_rec.get("apostable") or {}).get(mk) or {})
        C_ef, por = DM.eficacia(liga, l["mercado"], ctx)
        han = DM.hanlon(ev, ppos, C_ef)
        pe = DM.pearl(liga, l["mercado"], l, ev, l.get("decimal"), ctx, C, _empezado(pk_rec, ahora))
        out.append(dict(liga=liga, id=pk_rec["id"], fecha=pk_rec["fecha"], hora=pk_rec.get("hora"), home=pk_rec["home"],
                        away=pk_rec["away"], mercado=l["mercado"], lado=l["lado"], cuota=l.get("decimal"), casa=l.get("casa"),
                        fuente=l.get("fuente"), p_mercado=l.get("p_sharp"), p_modelo=l.get("p_modelo"),
                        p_post=round(post["p"], 4), sd_logit=round(post["sd"], 4), ev_post=round(ev, 4),
                        p_ev_pos=None if ppos is None else round(ppos, 3), hanlon=han, eficacia_por=por, pearl=pe,
                        momento=mom, pasos=post["pasos"]))
    return out


def elegir(filas, C, oficiales):
    sel, usados, stake_tot = [], set(), 0.0
    pmin = C.get("p_ev_pos_min") or 0.0
    for f in sorted([f for f in filas if f["pearl"]["pasa"] and (f.get("p_ev_pos") or 0) >= pmin],
                    key=lambda f: -f["hanlon"]["puntaje"]):
        if f["id"] in usados or (C.get("max_picks") and len(sel) >= C["max_picks"]):
            continue
        if C.get("tope_bank") and stake_tot + C["stake_mxn"] > C["tope_bank"] * C["bank_mxn"] + 1e-9:
            break
        sel.append(dict(f, stake_mxn=C["stake_mxn"], oficial=(f["id"], f["mercado"].split()[0]) in oficiales))
        usados.add(f["id"]); stake_tot += C["stake_mxn"]
    return sel


def calificar():
    """califica salida/historial_decision_mixta.csv con los marcadores de historial_predicciones_calificado.csv
    (último registro por juego y mercado) y resume: lista mixta, lista oficial y todos los que pasan PEARL."""
    import math
    if not os.path.exists(HIST):
        print("sin historial de decision mixta"); return
    marc = {}
    rp = os.path.join(BASE, "salida", "historial_predicciones_calificado.csv")
    if os.path.exists(rp):
        with io.open(rp, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("estado") == "calificado" and r.get("marcador"):
                    marc[str(r["id"])] = r["marcador"]
    ult = {}
    with io.open(HIST, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            ult[(r["id"], r["mercado"])] = r          # el último registro antes del juego manda
    filas = []
    for (gid, mk), r in ult.items():
        m = marc.get(str(gid))
        if not m or "-" not in m:
            continue
        try:
            h, a = [float(x) for x in m.split("-")[:2]]; cuota = float(r["cuota"])
        except ValueError:
            continue
        if mk.startswith("Ganador"):
            if h == a:
                continue
            gano = (h > a) == (r["lado"] == "home")
        else:
            try:
                linea = float(mk.split()[-1])
            except ValueError:
                continue
            if h + a == linea:
                continue
            gano = (h + a > linea) == (r["lado"] == "over")
        filas.append(dict(r, gano=int(gano), ret=round(cuota - 1 if gano else -1.0, 4)))
    def res(sub):
        if not sub:
            return dict(n=0)
        v = [f["ret"] for f in sub]; n = len(v); mu = sum(v) / n
        sd = math.sqrt(sum((x - mu) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
        return dict(n=n, roi=round(mu, 4), z=round(mu / (sd / math.sqrt(n)), 2) if sd > 0 else None, u=round(sum(v), 2))
    resumen = dict(generado=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                   lista_mixta=res([f for f in filas if f["seleccionado"] == "1"]),
                   lista_oficial=res([f for f in filas if f["oficial"] == "1"]),
                   pasan_pearl=res([f for f in filas if f["pearl"] == "1"]),
                   pearl_y_p_ev_pos_70=res([f for f in filas if f["pearl"] == "1" and float(f["p_ev_pos"] or 0) >= 0.70]))
    out = os.path.join(BASE, "salida", "historial_decision_mixta_calificado.csv")
    with io.open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS + ["gano", "ret"]); w.writeheader()
        for f in filas:
            w.writerow(f)
    with io.open(os.path.join(BASE, "salida", "decision_mixta_resumen.json"), "w", encoding="utf-8") as fh:
        json.dump(resumen, fh, ensure_ascii=False, indent=1)
    print("decision mixta calificada:", json.dumps(resumen, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dias", type=int, default=1); ap.add_argument("--ver", action="store_true")
    ap.add_argument("--ahora", help="AAAA-MM-DDTHH:MM hora CDMX (pruebas)")
    ap.add_argument("--sin-historial", action="store_true")
    ap.add_argument("--calificar", action="store_true")
    a = ap.parse_args()
    if a.calificar:
        return calificar()
    C = DM.cfg()
    pk = _leer(os.path.join(BASE, "salida", "picks_del_dia.json"), {}) or {}
    px = _leer(os.path.join(BASE, "salida", "proximos.json"), {}) or {}
    pxi = {str(p["id"]): p for p in px.get("partidos", [])}
    ahora = dt.datetime.fromisoformat(a.ahora) if a.ahora else dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(hours=6)
    hoy = ahora.date(); fin = hoy + dt.timedelta(days=a.dias - 1)
    ctx = contexto(); R = Rasgos()
    oficiales = {(str(p.get("id")), (p.get("mercado") or "").split()[0]) for p in pk.get("picks", [])}
    filas = []
    for rec in pk.get("partidos", []):
        try:
            f = dt.date.fromisoformat(rec["fecha"][:10])
        except Exception:
            continue
        if not (hoy <= f <= fin):
            continue
        try:
            filas += evaluar(rec, pxi.get(str(rec["id"])), ctx, R, C, ahora)
        except Exception as e:
            print("  %s %s: %s" % (rec.get("liga"), rec.get("id"), e))
    sel = elegir(filas, C, oficiales)
    ids_sel = {(s["id"], s["mercado"]) for s in sel}
    out = dict(generado=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), modo="sombra", config=C,
               explicacion=DM.__doc__.strip().splitlines()[0], n_evaluados=len(filas), picks_mixtos=sel,
               oficiales=sorted("%s|%s" % o for o in oficiales),
               evaluados=sorted(filas, key=lambda f: -f["hanlon"]["puntaje"]))
    with io.open(SAL, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1, default=str)
    if a.sin_historial:
        filas_hist = []
    else:
        filas_hist = filas
    nuevo = not os.path.exists(HIST)
    reg = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    with io.open(HIST, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        if nuevo:
            w.writeheader()
        for f in filas_hist:
            if f["fecha"][:10] != hoy.isoformat():
                continue
            w.writerow(dict(registrado=reg, fecha=f["fecha"], hora=f["hora"], liga=f["liga"], id=f["id"], home=f["home"],
                            away=f["away"], mercado=f["mercado"], lado=f["lado"], cuota=f["cuota"], casa=f["casa"],
                            fuente=f["fuente"], p_mercado=f["p_mercado"], p_modelo=f["p_modelo"], p_post=f["p_post"],
                            sd_logit=f["sd_logit"], ev_post=f["ev_post"], p_ev_pos=f["p_ev_pos"], A=f["hanlon"]["A"],
                            B=f["hanlon"]["B"], C=f["hanlon"]["C"], puntaje=f["hanlon"]["puntaje"],
                            pearl=int(f["pearl"]["pasa"]), fallas=" | ".join(f["pearl"]["fallas"]),
                            momento=(f["momento"] or {}).get("accion", ""), seleccionado=int((f["id"], f["mercado"]) in ids_sel),
                            oficial=int((str(f["id"]), f["mercado"].split()[0]) in oficiales)))
    print("decision mixta (sombra): %d mercados evaluados, %d pasan PEARL, %d en la lista mixta" % (
        len(filas), sum(1 for f in filas if f["pearl"]["pasa"]), len(sel)))
    for s in sel:
        print("  %-6s %-24s %-14s %-5s cuota %.2f  p %.3f  EV %+5.1f%%  P(EV>0) %s  Hanlon %.1f (A %.1f B %.1f C %.1f)  %s" % (
            s["liga"], (s["home"] + " vs " + s["away"])[:24], s["mercado"][:14], s["lado"], s["cuota"], s["p_post"],
            100 * s["ev_post"], s["p_ev_pos"], s["hanlon"]["puntaje"], s["hanlon"]["A"], s["hanlon"]["B"], s["hanlon"]["C"],
            (s["momento"] or {}).get("accion", "")))
    if a.ver:
        for f in out["evaluados"][:25]:
            print("   %-6s %-30s %-12s %-5s EV %+5.1f%% P %s Hanlon %6.1f PEARL %s %s" % (
                f["liga"], (f["home"] + " vs " + f["away"])[:30], f["mercado"][:12], f["lado"], 100 * f["ev_post"],
                f["p_ev_pos"], f["hanlon"]["puntaje"], "si" if f["pearl"]["pasa"] else "no", "; ".join(f["pearl"]["fallas"])[:80]))


if __name__ == "__main__":
    main()
