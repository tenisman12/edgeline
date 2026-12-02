# -*- coding: utf-8 -*-
"""
nucleo/decision_mixta.py - decisión mixta bayesiana + priorización Hanlon (EN SOMBRA). Solo stdlib.

1) Probabilidad (escala logit, normal):
     previa      = mercado sin vig (Pinnacle; si no hay, el consenso; si no hay, el modelo con varianza grande)
     + modelo    = peso medido del repo (CLAUDE.md: ganador 0.35, total 0, NFL 0) -> equivalente bayesiano
     + capas     = capa de ángulos (sombra/activa) y filtro de local perro LMP, cada una con su varianza
     + osciladores = peso medido (0 hoy: no aportan, trabajo/minar/2026-10-06_osciladores.md); se reportan
   Salida: p posterior, sd del logit y P(EV > 0) = Phi((mu - logit(1/cuota)) / sd).
2) Priorización Hanlon (salud pública, adaptado):  puntaje = (A + 2B) x C, y PEARL como filtro de sí/no.
     A magnitud   = EV posterior (10 % -> 10 puntos)
     B certeza    = P(EV > 0) (0.50 -> 0, 0.95 -> 10)
     C eficacia   = evidencia de la liga y el mercado: validación, CLV hacia el modelo, track record, capa medida
     PEARL        = P pertinencia (moneyline o total, no descalibrado), E economía (cuota en rango, EV > 0),
                    A aceptabilidad (precio sharp donde la regla lo pide, brecha < 15 pp),
                    R recursos (tope de picks y bank), L legalidad/disponibilidad (no empezado, casa permitida)
3) Momento (capa_momento): para el lado elegido, "apostar ya" o "esperar al cierre".
La lista que sale aquí NO reemplaza picks_del_dia.json: se registra para medirla (salida/historial_decision_mixta.csv).
"""
import io, json, math, os

BASE = os.path.abspath(os.environ.get("EDGELINE_BASE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUTA_CFG = os.path.join(BASE, "modelos", "decision_mixta_config.json")

CFG_DEF = {
    # sd del logit de la probabilidad real alrededor de la posterior. Calibradas para que P(EV>0) no sea
    # sobreconfiada: los picks del dia prometieron EV medio +7.4 % y rindieron -8.1 % (track_record, 347 picks).
    "sd_mercado": {"pinnacle": 0.12, "consenso": 0.18, "sin_mercado": 0.40},
    "sd_modelo": 0.30,
    "sd_capa_angulos": 0.06,
    "peso_filtro_lmp": 1.0,
    "peso_osciladores": 0.0,
    "sd_osciladores": 0.10,
    "max_picks": 3,
    "stake_mxn": 1000,
    "bank_mxn": 10000,
    "tope_bank": 0.30,
    "cuota_min": 1.80, "cuota_max": 4.50,
    "cuota_rango_liga": {"nhl": [1.80, 2.60]},
    "brecha_max": 0.15,
    "pinnacle_obligatorio_ganador": [],  # 1-dic-2026 Alejandro: sin Pinnacle se predice igual (cuota buscada en linea)
    "casas_usuario": [],
    "ev_min": 0.0,
    "respetar_mercados_vetados": True,
}


def cfg():
    c = dict(CFG_DEF)
    if os.path.exists(RUTA_CFG):
        try:
            c.update(json.load(io.open(RUTA_CFG, encoding="utf-8")))
        except Exception:
            pass
    return c


def lg(p):
    p = min(max(float(p), 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def sg(z):
    return 1.0 / (1.0 + math.exp(-z))


def phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


# ------------------------------------------------------------------ 1) posterior
def posterior(p_sharp, fuente, p_modelo, peso_modelo, evidencias, C=None):
    """evidencias: lista de dict(nombre, delta_logit, sd, peso). Devuelve mu, sd y el desglose."""
    C = C or cfg()
    pasos = []
    if p_sharp:
        mu = lg(p_sharp); sd0 = C["sd_mercado"]["pinnacle" if fuente == "pinnacle" else "consenso"]
        pasos.append(dict(capa="mercado (%s)" % fuente, logit=round(mu, 4), sd=sd0))
    elif p_modelo:
        mu = lg(p_modelo); sd0 = C["sd_mercado"]["sin_mercado"]
        pasos.append(dict(capa="sin mercado: modelo como previa", logit=round(mu, 4), sd=sd0))
        peso_modelo = 0.0
    else:
        return None
    var = sd0 ** 2
    if p_modelo and peso_modelo and peso_modelo > 0:
        # media: la mezcla medida del repo (w fijo); varianza: la del mercado + la del modelo escalada por w
        w = float(peso_modelo); d = lg(p_modelo) - mu
        mu += w * d; var += (w * C["sd_modelo"]) ** 2
        pasos.append(dict(capa="modelo", delta=round(w * d, 4), peso=w))
    for e in evidencias:
        if e.get("delta_logit") is None or not e.get("peso"):
            pasos.append(dict(capa=e["nombre"], delta=0.0, peso=e.get("peso", 0), nota=e.get("nota", "")))
            continue
        dlt = e["peso"] * e["delta_logit"]
        mu += dlt; var += (e["peso"] * e.get("sd", 0.0)) ** 2
        pasos.append(dict(capa=e["nombre"], delta=round(dlt, 4), peso=e["peso"], sd=e.get("sd"), nota=e.get("nota", "")))
    return dict(mu=mu, sd=math.sqrt(var), p=sg(mu), pasos=pasos)


def p_ev_positivo(mu, sd, cuota):
    if not cuota or cuota <= 1:
        return None
    return phi((mu - lg(1.0 / cuota)) / max(sd, 1e-6))


# ------------------------------------------------------------------ 2) Hanlon
def eficacia(liga, mercado, contexto):
    """C (0-10): evidencia de que en esta liga y mercado el sistema tiene ventaja. contexto trae validación, CLV,
    track record y capas activas ya leídos de salida/."""
    pts, por = 0.0, []
    tipo = "Ganador" if mercado.startswith("Ganador") else "Total"
    est = contexto.get("validacion", {}).get((liga, tipo))
    if est == "publicable":
        pts += 4; por.append("validado (publicable) +4")
    else:
        pts += 1; por.append("sin validar +1")
    clv = contexto.get("clv_modelo", {}).get(liga)
    if clv:
        if clv.get("veredicto") == "DEMOSTRADO" or (clv.get("z") or 0) >= 2:
            pts += 3; por.append("CLV hacia el modelo (z %.1f) +3" % (clv.get("z") or 0))
        elif (clv.get("media") or 0) > 0 and (clv.get("z") or 0) >= 1:
            pts += 1.5; por.append("CLV positivo sin demostrar +1.5")
    tr = contexto.get("track", {}).get(liga)
    if tr and tr.get("apuestas", 0) >= 50:
        if tr.get("roi_pct", 0) > 0:
            pts += 2; por.append("track record +%.1f%% en %d +2" % (tr["roi_pct"], tr["apuestas"]))
        else:
            por.append("track record %.1f%% en %d +0" % (tr["roi_pct"], tr["apuestas"]))
    if (liga, tipo) in contexto.get("capas_activas", set()):
        pts += 1; por.append("capa medida activa +1")
    if (liga, tipo) in contexto.get("descalibrados", set()):
        pts = 0; por.append("descalibrado en vivo: 0")
    return min(10.0, pts), por


def hanlon(ev, p_pos, C_ef):
    A = max(0.0, min(10.0, 10.0 * ev / 0.10)) if ev is not None else 0.0
    B = max(0.0, min(10.0, 10.0 * ((p_pos or 0.5) - 0.5) / 0.45))
    return dict(A=round(A, 2), B=round(B, 2), C=round(C_ef, 2), puntaje=round((A + 2 * B) * C_ef, 2))


def pearl(liga, mercado, lado_rec, ev, cuota, contexto, C=None, empezado=False):
    C = C or cfg()
    tipo = "Ganador" if mercado.startswith("Ganador") else "Total"
    lo, hi = (C.get("cuota_rango_liga") or {}).get(liga, [C.get("cuota_min"), C.get("cuota_max")])
    lo = 1.0 if lo is None else lo
    hi = 1e9 if hi is None else hi
    fallas = []
    if tipo not in ("Ganador", "Total") or (liga, tipo) in contexto.get("descalibrados", set()):
        fallas.append("P: mercado no pertinente o descalibrado")
    if cuota is None or not (lo <= cuota <= hi):
        fallas.append("E: sin cuota" if cuota is None else "E: cuota %s fuera de %.2f-%.2f" % (cuota, lo, hi))
    if ev is None or ev <= C["ev_min"]:
        fallas.append("E: EV posterior %s <= %.2f" % (None if ev is None else round(ev, 4), C["ev_min"]))
    ap = (lado_rec.get("_apostable") or {})
    if C.get("respetar_mercados_vetados", True) and str(ap.get("motivo") or "").lower().startswith("mercado"):
        fallas.append("A: regla del repo: %s" % ap.get("motivo"))
    if tipo == "Ganador" and liga in C["pinnacle_obligatorio_ganador"] and lado_rec.get("fuente") != "pinnacle":
        fallas.append("A: ganador de %s sin Pinnacle" % liga.upper())
    if C.get("brecha_max") and lado_rec.get("brecha_modelo_mercado") is not None and abs(lado_rec["brecha_modelo_mercado"]) >= C["brecha_max"]:
        fallas.append("A: brecha modelo-mercado %.1f pp" % (100 * abs(lado_rec["brecha_modelo_mercado"])))
    if empezado:
        fallas.append("L: el juego ya empezó")
    if C["casas_usuario"] and str(lado_rec.get("casa") or "").lower() not in [c.lower() for c in C["casas_usuario"]]:
        fallas.append("L: precio de una casa fuera de la lista (%s)" % lado_rec.get("casa"))
    return dict(pasa=not fallas, fallas=fallas)


# ------------------------------------------------------------------ filtro LMP y momento (coeficientes en modelos/)
def _json(nombre):
    r = os.path.join(BASE, "modelos", nombre)
    if not os.path.exists(r):
        return None
    try:
        return json.load(io.open(r, encoding="utf-8"))
    except Exception:
        return None


def filtro_lmp(x_rasgos, p_mkt_local, sp_h, sp_a):
    """delta logit del local (y su sd) del filtro de local perro; None si no hay modelo o rasgos."""
    M = _json("filtro_perro_lmp.json")
    if not M or x_rasgos is None or not p_mkt_local:
        return None
    perro = 1.0 if p_mkt_local < 0.5 else 0.0
    sin = 1.0 if (sp_h is None or sp_a is None) else 0.0
    fip = 0.0 if sin else (sp_a["sp_fip"] - sp_h["sp_fip"])
    kbb = 0.0 if sin else (sp_h["sp_kbb"] - sp_a["sp_kbb"])
    v = dict(perro_local=perro, perro_local_racha=perro * max(-5.0, min(5.0, x_rasgos.get("h_racha", 0.0))),
             perro_local_fip=perro * fip, vis_perro_35_40=1.0 if 0.60 < p_mkt_local <= 0.65 else 0.0,
             sp_fip=fip, sp_kbb=kbb, sin_abridor=sin)
    z = []
    for k, mu, sd in zip(M["rasgos"], M["media"], M["sd"]):
        val = v[k] if k in v else float(x_rasgos.get(k, 0.0))
        z.append((val - mu) / (sd or 1.0))
    eta = M["intercepto"] + sum(b * zi for b, zi in zip(M["beta"], z))
    cov = M.get("cov")
    var = 0.0
    if cov:
        zz = [1.0] + z if len(cov) == len(z) + 1 else z
        var = sum(zz[i] * cov[i][j] * zz[j] for i in range(len(zz)) for j in range(len(zz)))
    return dict(delta=eta, sd=math.sqrt(max(var, 0.0)), perro=perro, umbral_ev=M.get("umbral_ev"),
                walk_forward=M.get("walk_forward", {}).get("filtro"))


def momento(liga, x_rasgos, p_apertura_local):
    """movimiento predicho del logit del local hasta el cierre."""
    M = _json("capa_momento.json")
    if not M or liga not in M or x_rasgos is None or not p_apertura_local:
        return None
    m = M[liga]
    v = dict(x_rasgos); v["lg_apertura"] = lg(p_apertura_local)
    d = m["intercepto"] + sum(b * ((float(v.get(k, 0.0)) - mu) / (sd or 1.0))
                              for k, b, mu, sd in zip(m["rasgos"], m["beta"], m["media"], m["sd"]))
    return dict(delta=d, umbral=m.get("umbral", 0.04), walk_forward=m.get("walk_forward"))


def recomendacion_momento(mom, lado_local):
    if not mom:
        return None
    d = mom["delta"] if lado_local else -mom["delta"]
    if abs(d) < mom["umbral"]:
        return dict(accion="sin señal", delta_lado=round(d, 4))
    return dict(accion="apostar ya (su precio va a empeorar)" if d > 0 else "esperar al cierre (su precio va a mejorar)",
                delta_lado=round(d, 4))
