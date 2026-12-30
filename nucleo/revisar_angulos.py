# -*- coding: utf-8 -*-
"""Verificador de angulos (30-dic-2026, Alejandro: "Corrige todos los angulos, no quiero errores").
Vuelve a comprobar cada angulo activo con las filas crudas de datos/<deporte>.csv, el calendario y el momio del partido, con cuentas propias
(no usa las funciones de nucleo/angulos.py). El que no cuadra se quita del partido y queda en salida/revision_angulos.json.
    revisar(p, angs, todos) -> (los que quedan, [errores])
Los que salen de estadisticas de juego (L1-L4, R1-R3, S15, S16, K14, tenis) no tienen aqui segunda cuenta: se les pide solo que digan de quien hablan.
"""
import datetime as dt

from nucleo import io

PTS = {"beisbol": ("runs", "runs_opp"), "hockey": ("goals", "goals_opp"), "futbol": ("goals", "goals_opp")}
UTC = {"kbo", "npb", "abl", "ligamx", "mls"}                     # sus datos traen la fecha de la sede o UTC, no la de CDMX
MARGEN = {"H21": -4, "K10": -20, "N12": -20, "B21": -7, "F13": -3, "M4": 7}
_CRUDO = {}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _crudo(liga):
    if liga not in _CRUDO:
        a, b = PTS.get(io.deporte_de(liga), ("points", "points_opp")); T, ent = {}, {}
        for r in io.cargar_juegos(liga, liga):
            f, x, y = str(r.get("game_date") or "")[:10], _num(r.get(a)), _num(r.get(b))
            if len(f) == 10 and x is not None and y is not None:
                gp = str(r.get("gamePk") or r.get("game_id") or ""); ent[gp] = max(ent.get(gp, 0), _num(r.get("pit_inningsPitched")) or 0)
                T.setdefault(r.get("team"), []).append((dt.date.fromisoformat(f), gp, str(r.get("is_home")) in ("1", "1.0", "True"), x - y, r.get("opp")))
        for L in T.values():
            L.sort(key=lambda t: t[:2])
        _CRUDO[liga] = T, ent
    return _CRUDO[liga]


def _dec(v):
    v = _num(v)
    return None if not v or 0 < abs(v) <= 1 else (v if 1 < v < 100 else 1 + v / 100 if v >= 100 else 1 - 100 / v if v <= -100 else None)


def _racha(L):
    """+n victorias seguidas, -n derrotas seguidas, 0 si el ultimo fue empate; una pausa de 60 dias corta."""
    n = 0; sig = 0; ant = None
    for f, _, _, m, _ in reversed(L):
        s = (m > 0) - (m < 0)
        if (ant is not None and (ant - f).days > 60) or (n and s != sig) or not s:
            break
        n += 1; sig = s; ant = f
    return n * sig


def _hechos(p, todos, quien):
    liga = (p.get("liga") or "").lower(); T, ent = _crudo(liga); eq = p.get("emparejado") or {}
    S = eq.get(quien) or p[quien]["nombre"]
    if S not in T:
        return None
    from nucleo import angulos as A
    f = A._fecha(p); gp = str(p.get("id") or "").replace("mlbapi-", "")
    J = [g for g in T[S] if g[0] < f or (g[0] == f and g[1] != gp and io.deporte_de(liga) == "beisbol")]
    dias = {g[0] for g in J}
    for q in todos or []:                                          # lo que tiene programado antes de este juego
        if q.get("liga") == p.get("liga") and q.get("id") != p.get("id") and (q["fecha"], q.get("hora") or "") < (p["fecha"], p.get("hora") or ""):
            qe = q.get("emparejado") or {}
            for l in ("home", "away"):
                if (qe.get(l) or q[l]["nombre"]) == S:
                    dias.add(A._fecha(q))
    return dict(eq=S, f=f, J=J, dias=sorted(dias), ent=ent, local=quien == "home", ult=J[-1] if J else None, pend=bool(dias) and bool(J) and max(dias) > J[-1][0])


def _prueba(c, p, s, r):
    """True / False, o None si este angulo no tiene segunda cuenta."""
    from nucleo import angulos as A
    f, us, ur = s["f"], s["ult"], r["ult"]
    if not us or not ur:
        return False
    desc = lambda t: (f - t["dias"][-1]).days
    en = lambda t, n: sum(1 for d in t["dias"] if 0 < (f - d).days <= n)
    if c in ("H1", "H2", "K1"):
        return desc(s) == 1 and desc(r) != 1 and s["local"] == (c == "H2" or (c == "K1" and s["local"]))
    if c in ("H6", "K2"):
        return en(s, 3) >= 2 and en(r, 3) < 2
    if c in ("H23", "K12"):
        return en(s, 5) >= 3 and en(r, 5) < 3
    if c == "H7":
        return en(s, 7) > en(r, 7)
    if c in ("H4", "K3"):
        return desc(s) - desc(r) == 1 if c == "H4" else desc(s) > desc(r)
    if c in ("K4", "H8", "B2"):
        n = {"K4": 4, "H8": 7, "B2": 2}[c]
        return desc(s) >= n > desc(r) and desc(s) <= 60
    if c in ("H13", "K8a", "N8", "B13", "H14", "K8b", "B14"):
        n = {"H14": 3, "K8b": 3, "B14": 6}.get(c, 1); L = s["J"][-n:]
        if s["pend"] or (io.deporte_de(p["liga"]) == "beisbol" and len({g[0] for g in s["J"][-n - 1:]}) <= n):      # doble cartelera: la sede no la dice is_home
            return None
        return len(L) == n and not any(g[2] for g in L) and s["local"] == (c in ("H14", "K8b", "B14")) and not p.get("neutral")
    if c in A.DEL_ULTIMO and c != "Q1" and (s["pend"] or r["pend"]):
        return False                                              # falta un resultado: no se sabe como llega
    if c in MARGEN:
        return us[3] <= MARGEN[c] if MARGEN[c] < 0 else us[3] >= MARGEN[c]
    if c == "S1":
        return us[3] > 0
    if c in ("S11", "S13"):
        return us[3] < 0 and (c == "S13" or ur[3] >= 0)
    ks, kr = _racha(s["J"]), _racha(r["J"])
    if c in ("Q6a", "Q6b"):
        return ks <= -5 if c == "Q6a" else ks >= 5
    if c == "S12":
        return max(-5, min(5, ks)) > max(-5, min(5, kr))
    if c == "S4":
        return ks <= -2 and kr >= 2
    if c in ("Q1", "H16"):
        X = [g for g in s["J"] if g[4] == r["eq"]]
        return bool(X) and X[-1][3] < 0 and (c == "Q1" or X[-1][:2] == us[:2])
    if c == "B15":
        return s["ent"].get(us[1], 0) >= 9.95
    if c in ("M2", "M3", "B12", "B10"):
        h = s if s["local"] else r; v = r if s["local"] else s
        X, d = [], f
        for g in reversed(h["J"]):
            if g[4] != v["eq"] or (d - g[0]).days > 1:
                break
            if g[2]:
                X.append(g[3] if s["local"] else -g[3]); d = g[0]
        if c == "B10":
            return not X
        return len(X) >= 2 and all(m > 0 if c == "M3" else m < 0 for m in X) and (c == "B12" or len(X) == 2)
    if c in ("M1", "M5", "M6", "M7", "R7", "R8", "N17", "F15", "F18"):
        q = p.get("cuotas") or {}; ds, dr = (_dec(q.get("ml_" + ("home" if t["local"] else "away"))) for t in (s, r))
        if not ds or not dr:
            return False                                          # sin momio no se sabe quien es favorito
        if c == "M6":
            return not s["local"] and 1.795 <= ds <= 2.055
        if c == "M7":
            return ds <= 1.70
        return (ds < dr if c in ("M5", "R8", "F15") else ds > dr) and (c != "M1" or ks <= -3) and (c != "M5" or ks >= 3) \
            and (c[0] != "R" or _abridores(p))
    if c in A.ROBER_R:
        return _abridores(p)
    if c in ("H24", "K13", "F14", "B25", "Q5"):
        return s["local"] and not p.get("neutral")
    if c == "N14":
        return f.weekday() == 3 and not p.get("neutral")
    return None


def _abridores(p):
    from nucleo import angulos as A
    return bool(A._abridor_confirmado(p, "home") and A._abridor_confirmado(p, "away"))


def revisar(p, angs, todos=None):
    """(angulos que quedan, errores). Un angulo que no cuadra con los datos crudos se quita."""
    if not angs or (p.get("liga") or "").lower() in ("atp", "wta"):
        return angs, []
    H = {l: _hechos(p, todos, l) for l in ("home", "away")}
    if not H["home"] or not H["away"]:
        return angs, []
    quedan, malos = [], []
    for a in angs:
        ls = a.get("lado_sujeto")
        motivo = None if ls and a.get("detalle") else "no dice de que equipo habla"
        if not motivo and _prueba(a["codigo"], p, H[ls], H["away" if ls == "home" else "home"]) is False:
            motivo = "no cuadra con los datos crudos"
        if motivo:
            malos.append({"liga": p["liga"], "id": str(p.get("id")), "fecha": p["fecha"], "partido": "%s @ %s" % (p["away"]["nombre"], p["home"]["nombre"]),
                          "codigo": a["codigo"], "detalle": a.get("detalle") or a.get("nombre"), "motivo": motivo})
        else:
            quedan.append(a)
    ids = {a["codigo"] for a in quedan}
    for a in quedan:                                               # si se cae el que cuenta, su repetido vuelve a contar
        if a.get("repite") and a["repite"] not in ids:
            a.pop("repite")
    return quedan, malos
