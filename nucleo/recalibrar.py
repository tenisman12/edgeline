# -*- coding: utf-8 -*-
"""
nucleo/recalibrar.py - recalibracion walk-forward (as-of) de CUALQUIER mercado contra su linea base.

Por que (11-dic-2026, Alejandro: "quiero que quede validado todo ya"): muchos mercados que salian `sin_validar` le ganaban
a la base y solo fallaban la calibracion (p media 4-8 pp lejos de la tasa real) o una mitad. Otros no le ganan a la base
por si solos. La misma correccion sirve para los dos casos:

  probabilidad  p* = sig(a + b*logit(p_modelo) + c*logit(p_base))      (Platt con la base como segundo termino)
  conteo        T* = a + b*T_modelo + c*T_base                          (regresion lineal)

Se ajusta SOLO con filas anteriores (precalentamiento + lo ya calificado de la ventana), ventana movil de las ultimas
VENTANA filas, y se reajusta cada PASO filas. Si el modelo no aporta, b tiende a 0 y p* tiende a la base: el mercado
queda en "p = base" (la tasa de la liga). Si aporta, b > 0 y el mercado pasa con su peso medido.

Se califica con el MISMO criterio estricto del validador (n>=300, mejora a la base, z, dos mitades, calibrado) y se
guarda en validacion_*.json -> <mercado>["recal"] con los coeficientes finales (ajustados con toda la muestra).
plataforma.py aplica esos coeficientes con `aplicar_prob` / `aplicar_val` en los mercados que pasan asi.
Solo stdlib.
"""
import math

VENTANA = 3000      # filas mas recientes con que se ajusta (deja que el intercepto siga cambios de ambiente)
PASO = 50           # se reajusta cada PASO filas calificadas
MIN_TRAIN = 200     # filas previas minimas para empezar a predecir
RIDGE = 1.0         # penalizacion L2 en b y c (no en a)
VIDA = 300          # vida media (en filas) del peso por recencia: la fila de hace VIDA filas pesa la mitad.
                    # Sigue cambios de ambiente (p. ej. LMP 2026-27 con reglas nuevas anota mas) sin olvidar todo.


def _lg(p):
    p = min(max(float(p), 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def _sig(z):
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z); return e / (1 + e)


def _solve3(A, b):
    """Gauss con pivoteo para 3x3."""
    M = [list(A[i]) + [b[i]] for i in range(3)]
    for c in range(3):
        piv = max(range(c, 3), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12:
            return None
        M[c], M[piv] = M[piv], M[c]
        for r in range(3):
            if r != c:
                f = M[r][c] / M[c][c]
                for k in range(c, 4):
                    M[r][k] -= f * M[c][k]
    return [M[i][3] / M[i][i] for i in range(3)]


def _pesos(n):
    """peso por recencia normalizado a suma n (la ultima fila pesa mas)."""
    if not VIDA:
        return [1.0] * n
    w = [0.5 ** ((n - 1 - i) / float(VIDA)) for i in range(n)]
    s = sum(w); return [x * n / s for x in w]


def ajustar_prob(filas):
    """filas [(p, y, base)] -> (a, b, c). Newton con ridge; arranca en (0, 0, 1) = la base."""
    X = [(1.0, _lg(p), _lg(bs)) for p, _, bs in filas]
    Y = [y for _, y, _ in filas]
    W = _pesos(len(filas))
    w = [0.0, 0.0, 1.0]
    for _ in range(25):
        g = [0.0, 0.0, 0.0]; H = [[0.0] * 3 for _ in range(3)]
        for x, y, k in zip(X, Y, W):
            q = _sig(w[0] * x[0] + w[1] * x[1] + w[2] * x[2]); r = k * q * (1 - q)
            for i in range(3):
                g[i] += k * (q - y) * x[i]
                for j in range(3):
                    H[i][j] += r * x[i] * x[j]
        for i in (1, 2):
            g[i] += RIDGE * (w[i] - (1.0 if i == 2 else 0.0)); H[i][i] += RIDGE
        d = _solve3(H, g)
        if d is None:
            break
        w = [w[i] - d[i] for i in range(3)]
        if max(abs(x) for x in d) < 1e-7:
            break
    return tuple(w)


def ajustar_val(filas):
    """filas [(pred, real, base)] -> (a, b, c) por minimos cuadrados (ridge leve hacia la base)."""
    A = [[0.0] * 3 for _ in range(3)]; v = [0.0] * 3
    for (pr, re, bs), k in zip(filas, _pesos(len(filas))):
        x = (1.0, pr, bs)
        for i in range(3):
            v[i] += k * x[i] * re
            for j in range(3):
                A[i][j] += k * x[i] * x[j]
    for i in (1, 2):
        A[i][i] += RIDGE
    v[2] += RIDGE   # empuja c hacia 1 (la base) cuando no hay informacion
    s = _solve3(A, v)
    return tuple(s) if s else (0.0, 0.0, 1.0)


def aplicar_prob(coef, p, base):
    a, b, c = coef
    return _sig(a + b * _lg(p) + c * _lg(base))


def aplicar_val(coef, pred, base):
    a, b, c = coef
    return a + b * pred + c * base


def walk_forward(pre, cal, tipo):
    """pre, cal: filas en orden cronologico (pre = precalentamiento, no se califica). Devuelve la lista de filas
    calificadas recalibradas [(p*, y, base)] (o [(T*, real, base)]) y los coeficientes finales con toda la muestra."""
    aj = ajustar_prob if tipo == "prob" else ajustar_val
    ap = aplicar_prob if tipo == "prob" else aplicar_val
    hist = list(pre); out = []; coef = None
    for i, f in enumerate(cal):
        if coef is None or i % PASO == 0:
            if len(hist) >= MIN_TRAIN:
                coef = aj(hist[-VENTANA:])
        if coef is not None and len(hist) >= MIN_TRAIN:
            v = ap(coef, f[0], f[2])
            if tipo == "prob":
                v = min(max(v, 1e-6), 1 - 1e-6)
            out.append((v, f[1], f[2]))
        hist.append(f)
    final = aj(hist[-VENTANA:]) if len(hist) >= MIN_TRAIN else None
    return out, final


def peso_modelo(coef, tipo):
    """Lectura simple: cuanto del logit (o del conteo) viene del modelo frente a la base."""
    if not coef:
        return None
    b, c = abs(coef[1]), abs(coef[2])
    return round(b / (b + c), 3) if (b + c) > 0 else 0.0


# ------------------------------------------------------------------ produccion (plataforma.py)
_CACHE = {}


def _cargar(base_dir):
    import json, os
    if base_dir in _CACHE:
        return _CACHE[base_dir]
    out = {"vm": {}, "fut": {}}
    for k, nom in (("vm", "validacion_mercados.json"), ("fut", "validacion_futbol.json")):
        try:
            with open(os.path.join(base_dir, "salida", nom), encoding="utf-8") as fh:
                out[k] = json.load(fh)
        except Exception:
            pass
    _CACHE[base_dir] = out
    return out


def info(base_dir, clave, mercado):
    """-> dict del mercado en la validacion (estado, uso, recal) o None. clave 'futbol:<Liga>' para futbol."""
    d = _cargar(base_dir)
    if clave.startswith("futbol:"):
        return ((d["fut"].get("ligas") or {}).get(clave.split(":", 1)[1]) or {}).get(mercado)
    return ((d["vm"].get("deportes") or {}).get(clave) or {}).get(mercado)


def tasa(base_dir, clave, serie, linea, cmp=">"):
    """tasa historica de la liga: P(serie > linea) (o >=) con las distribuciones que guarda la validacion (bases)."""
    b = ((_cargar(base_dir)["vm"].get("bases") or {}).get(clave) or {}).get(serie)
    if not b:
        return None
    n = sum(b.values())
    if n < 100:
        return None
    k = sum(c for v, c in b.items() if (float(v) > linea if cmp == ">" else float(v) >= linea))
    return min(max(k / n, 1e-3), 1 - 1e-3)


def recalibrar_p(base_dir, clave, mercado, p, base):
    """Si el mercado paso la validacion RECALIBRADO, devuelve (p*, detalle); si paso con el modelo o no hay base, (p, None).
    Si no paso de ninguna forma devuelve (p, detalle con uso "mercado"): p no cambia y la decision sale del mercado."""
    r = info(base_dir, clave, mercado)
    if not r or p is None or base is None:
        return p, None
    uso = r.get("uso")
    if uso == "modelo" or uso is None:
        return p, None
    rc = r.get("recal") or {}
    if uso == "recalibrado" and rc.get("coef"):
        q = aplicar_prob(rc["coef"], p, base)
        return q, {"uso": "recalibrado", "p_modelo": round(p, 4), "p_base": round(base, 4), "p": round(q, 4),
                   "peso_modelo": rc.get("peso_modelo"), "z": rc.get("z"), "mercado_validacion": mercado}
    # no paso ni recalibrado: p del modelo queda como lectura y decide el mercado (decidir_v2: w = 0 -> p final = Pinnacle /
    # consenso; sin mercado, la tasa historica de la liga es la referencia). No se toca p aqui.
    return p, {"uso": "mercado", "p_modelo": round(p, 4), "p_base": round(base, 4), "p": round(p, 4),
               "z_modelo": r.get("z"), "z_recal": rc.get("z"), "mercado_validacion": mercado}
