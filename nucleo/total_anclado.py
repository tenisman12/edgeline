"""Total NFL anclado al mercado (20-dic-2026, utilidades/minar_totales_anclado.py, modelos/total_anclado.json).

El total propio del modelo de NFL prometia 59 % y acertaba 47 % en vivo (160 juegos, log loss -37 milesimas contra el
mercado). Aqui el p_over parte de la probabilidad SIN VIG de la linea y se mueve poco con rasgos de partido:
    logit p_over = logit p_mercado + sum(beta_i * (x_i - media_i) / desv_i)
rasgos: linea, spread <= 3, viento sobre 8 mph (aire libre), frio < 35 F, techado, horario estelar, semana 13+.
Medido walk-forward anidado 2021-2026 (n 1,459): log loss +1.96 milesimas contra el cierre (z 1.45, las dos mitades +),
promete 52.1 % y acierta 53.3 %. En los mismos 160 de vivo: promete 52.6 % y acierta 56.9 % (+6.3 milesimas, z 1.24).
Ninguna cifra llega a z 2: le gana poco al mercado; su valor es que deja de prometer de mas.
Stdlib (corre en Actions).
"""
import datetime as dt
import json
import math
import os

_RUTA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modelos", "total_anclado.json")
_M = None


def _modelo():
    global _M
    if _M is None:
        try:
            with open(_RUTA, encoding="utf-8") as fh:
                _M = json.load(fh)
        except Exception:
            _M = {}
    return _M


def _lg(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _imp(a):
    a = float(a)
    return 100.0 / (a + 100.0) if a > 0 else -a / (-a + 100.0)


def rasgos_nfl(linea, spread_abs, viento_mph, temp_f, techado, estelar, fecha):
    """Mismas definiciones que utilidades/minar_totales_anclado.nfl_datos. Sin dato de clima: viento 8 mph y 60 F (neutro)."""
    viento = 0.0 if techado else (8.0 if viento_mph is None else float(viento_mph))
    temp = 70.0 if techado else (60.0 if temp_f is None else float(temp_f))
    f = fecha if isinstance(fecha, dt.date) else dt.date.fromisoformat(str(fecha)[:10])
    # semana 13+ de la NFL ~ desde el primer jueves de diciembre (o enero/febrero)
    tarde = f.month in (1, 2) or (f.month == 12 and f.day >= 1) or (f.month == 11 and f.day >= 28)
    return {"line": (float(linea) - 45.0) / 5.0, "spr_le3": 1.0 if spread_abs is not None and abs(spread_abs) <= 3 else 0.0,
            "wind": max(viento - 8.0, 0.0) / 5.0, "cold": 1.0 if temp < 35 else 0.0, "dome": 1.0 if techado else 0.0,
            "prime": 1.0 if estelar else 0.0, "late": 1.0 if tarde else 0.0}


def p_over(p_mercado_over, rasgos, liga="nfl"):
    m = _modelo().get(liga)
    if not m or p_mercado_over is None:
        return None
    z = _lg(p_mercado_over)
    for k, mu, sd, b in zip(m["rasgos"], m["media"], m["desv"], m["beta"]):
        z += b * (rasgos.get(k, mu) - mu) / sd
    return 1.0 / (1.0 + math.exp(-z))


def aplicar_nfl(g, q, linea):
    """g = juego de plataforma (clima, fecha, hora CDMX), q = cuotas con over_odds/under_odds. Devuelve dict o None."""
    if linea is None or q.get("over_odds") is None or q.get("under_odds") is None or not _modelo().get("nfl"):
        return None
    io_, iu = _imp(q["over_odds"]), _imp(q["under_odds"])
    pm = io_ / (io_ + iu)
    cl = g.get("clima") or {}
    techado = bool(cl.get("techado"))
    v = cl.get("viento_mph")
    if v is None and cl.get("viento_kmh") is not None:
        v = float(cl["viento_kmh"]) / 1.609
    t = cl.get("temp_f")
    if t is None and cl.get("temp_c") is not None:
        t = float(cl["temp_c"]) * 9 / 5 + 32
    fecha = dt.date.fromisoformat(str(g.get("fecha"))[:10])
    try:
        hora_et = int(str(g.get("hora") or "13:00").split(":")[0]) + 1    # hora de proximos = CDMX; ET = CDMX + 1
    except ValueError:
        hora_et = 13
    estelar = fecha.weekday() != 6 or hora_et >= 19
    sp = q.get("spread_home")
    x = rasgos_nfl(linea, None if sp is None else abs(float(sp)), v, t, techado, estelar, fecha)
    p = p_over(pm, x)
    if p is None:
        return None
    return {"aplicado": True, "p_mercado_over": round(pm, 4), "p_over": round(p, 4), "ajuste_pp": round(100 * (p - pm), 2),
            "rasgos": {k: round(v_, 3) for k, v_ in x.items()}, "fuente": "modelos/total_anclado.json"}
