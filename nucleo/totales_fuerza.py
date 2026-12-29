# -*- coding: utf-8 -*-
"""
nucleo/totales_fuerza.py - TOTAL ESPERADO por fuerzas de equipo (29-dic-2026; trabajo/minar/2026-12-29_totales_fuerza.md).

  R  = c + F[local] + F[visita]     F = cuanto sube o baja cada equipo el total de sus juegos, en puntos
  T* = capa + w (R - capa)          capa = total de nucleo/capa_totales.py; w aprendido solo con juegos anteriores
F sale de ataque y defensa ajustados por rival, con tres memorias (corta, media, larga), sobre el marcador y las estadisticas de rendimiento
(posesiones, puntos por posesion, triples a tasa esperada, yardas, primeros downs, EPA). utilidades/totales_fuerza.py (numpy) lo calcula en
Actions y deja salida/totales_fuerza.json; aqui solo se suma (stdlib). Solo las ligas con "aplicar": true. EDGELINE_TOTALES_FUERZA=0 lo apaga.
"""
import datetime as dt, json, os

RUTA = ("salida", "totales_fuerza.json")
DIAS_MAX = 21            # ultimo juego de la liga mas viejo que esto (cambio de temporada o datos parados): queda la capa
_C = {}


def cargar(base):
    if base not in _C:
        try:
            with open(os.path.join(base, *RUTA), encoding="utf-8") as f: _C[base] = json.load(f)
        except (OSError, ValueError): _C[base] = {}
    return _C[base]


def liga(base, clave, fecha=None):
    if os.environ.get("EDGELINE_TOTALES_FUERZA", "1") == "0": return None
    d = (cargar(base).get("ligas") or {}).get(clave)
    if not d or not d.get("aplicar"): return None
    try:
        if fecha and (dt.date.fromisoformat(str(fecha)[:10]) - dt.date.fromisoformat(d["estado"])).days > DIAS_MAX: return None
    except (KeyError, ValueError): return None
    return d


def total(base, clave, home, away, capa, fecha=None):
    """-> {"total", "fuerzas", "aporte_local", "aporte_visita", "peso"} o None (liga sin aplicar, equipo sin historia o estado viejo)."""
    d = liga(base, clave, fecha)
    if not d or capa is None or home not in d["equipos"] or away not in d["equipos"]: return None
    h, a = d["equipos"][home], d["equipos"][away]
    r = d["c"] + h + a
    return {"total": float(capa) + d["w"] * (r - float(capa)), "fuerzas": round(r, 2), "aporte_local": h, "aporte_visita": a, "peso": d["w"]}


def residuos(base, clave):
    d = (cargar(base).get("ligas") or {}).get(clave) or {}
    return d.get("residuos") or []
