# -*- coding: utf-8 -*-
"""
nucleo/anclaje.py - probabilidad del modelo ANCLADA a la linea de la casa (27-dic-2026).

El modelo se validaba en lineas ~promedio de la liga, y ahi le gana a la tasa historica. Lo que se publica y se apuesta esta en la
linea de la casa, que ya trae casi todo lo que el modelo sabe: ahi el modelo prometia 59-73 % y acertaba 47-53 %.

    logit p* = logit q + a + b (logit p_modelo - logit q)

q = probabilidad de la casa sin comision. b = cuanto pesa el modelo cuando ya se conoce la linea; a = sesgo del lado (local u over).
Prior: b ~ N(0, 0.25), a ~ N(0, 0.05): si los datos no dicen otra cosa, p* = q. Solo stdlib.
"""
import json, math

from nucleo import io

SD_A, SD_B = 0.05, 0.25
MIN_AJUSTE = 200          # partidos previos con linea para ajustar; con menos, p* = q
_CFG = None


def lg(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sig(z):
    return 1 / (1 + math.exp(-max(min(z, 30.0), -30.0)))


def ajustar(filas):
    """filas = [(p_modelo, q, y, peso)] -> (a, b) por Newton con los priors de arriba."""
    D = [(lg(q), lg(p) - lg(q), y, w) for p, q, y, w in filas]
    a = b = 0.0
    for _ in range(25):
        ga, gb = -a / SD_A ** 2, -b / SD_B ** 2
        haa, hbb, hab = 1 / SD_A ** 2, 1 / SD_B ** 2, 0.0
        for o, d, y, w in D:
            p = sig(o + a + b * d); e = w * (y - p); v = w * p * (1 - p)
            ga += e; gb += e * d; haa += v; hbb += v * d * d; hab += v * d
        det = haa * hbb - hab * hab
        da, db = (hbb * ga - hab * gb) / det, (haa * gb - hab * ga) / det
        a += da; b += db
        if abs(da) + abs(db) < 1e-7:
            break
    return a, b


def aplicar(p, q, coef):
    a, b = coef
    return sig(lg(q) + a + b * (lg(p) - lg(q)))


def en_linea(p_gana, linea):
    """P(ganar la apuesta) sin contar lo que se devuelve. p_gana(L) = P(resultado > L) para L terminada en .5.
    Linea entera: el empate con la linea se devuelve. Cuarto de linea (.25 / .75): mitad en cada linea vecina."""
    r = round(linea * 4) / 4.0
    partes = [r] if abs(r * 2 - round(r * 2)) < 1e-9 else [r - 0.25, r + 0.25]
    g = p = 0.0
    for L in partes:
        if abs(L - round(L)) < 1e-9:
            g += p_gana(L + 0.5); p += 1 - p_gana(L - 0.5)
        else:
            x = p_gana(L); g += x; p += 1 - x
    return g / (g + p) if g + p > 0 else 0.5


def resultado(valor, linea):
    """(y, peso) de la apuesta 'valor > linea': peso 0 si se devuelve toda, 0.5 si se devuelve la mitad."""
    r = round(linea * 4) / 4.0
    partes = [r] if abs(r * 2 - round(r * 2)) < 1e-9 else [r - 0.25, r + 0.25]
    s = [1 if valor > L else (0 if valor < L else None) for L in partes]
    v = [x for x in s if x is not None]
    return (v[0], len(v) / float(len(partes))) if v else (None, 0.0)


def coeficientes(liga, mercado):
    """(a, b) guardados por utilidades/validar_mercados.py en modelos/anclaje.json, o None."""
    global _CFG
    if _CFG is None:
        try:
            with open(io.ruta("modelos", "anclaje.json"), encoding="utf-8") as fh:
                _CFG = json.load(fh).get("ligas") or {}
        except Exception:
            _CFG = {}
    d = (_CFG.get((liga or "").lower()) or {}).get(mercado)
    return (d["a"], d["b"]) if d else None
