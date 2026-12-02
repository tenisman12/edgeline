"""Lee el texto que se copia de la lista de partidos de Novibet y lo agrega a semillas/lmp_cuotas_2026.csv.

Uso (PowerShell):
    python utilidades/leer_novibet.py --fecha 2026-12-01 --hora "19:16" --archivo novibet.txt
    python utilidades/leer_novibet.py --fecha 2026-12-01 --hora "19:16" --ver   (solo muestra, no escribe)

El texto trae por partido: local, "vs", visita (enlaces markdown), hora, moneyline local/visita, handicap
(opcional) y total O/U. Una fila por momio (ML y Total), fuente usuario, casa Novibet.
"""
import argparse, io, os, re, sys

AQUI = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(AQUI)
SEMILLA = os.path.join(REPO, "semillas", "lmp_cuotas_2026.csv")
ENLACE = re.compile(r"\[([^\]]+)\]\((https?://[^)]+/matches/[^)]+)\)")
MOMIO = re.compile(r"^[+-]\d{3,4}$")


def _norm(nombre):
    import unicodedata
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s.replace(" De ", " de ")).strip()


def leer(texto):
    lineas = [l.strip() for l in texto.splitlines() if l.strip()]
    bloques, actual, url = [], None, None
    for l in lineas:
        m = ENLACE.fullmatch(l)
        if m:
            if m.group(2) != url:
                url = m.group(2); actual = dict(equipos=[], tokens=[]); bloques.append(actual)
            if m.group(1).lower() != "vs":
                actual["equipos"].append(_norm(m.group(1)))
            continue
        if actual is not None:
            actual["tokens"].append(l)
    out = []
    for b in bloques:
        if len(b["equipos"]) != 2:
            continue
        loc, vis = b["equipos"]; t = b["tokens"]
        momios = [x for x in t if MOMIO.match(x)]
        reg = dict(local=loc, visita=vis, ml_local=None, ml_visita=None, total=[])
        if len(momios) >= 2:
            reg["ml_local"], reg["ml_visita"] = int(momios[0]), int(momios[1])
        for i, x in enumerate(t):
            m = re.match(r"^([OU])\s+(\d+(?:\.5)?)$", x)
            if m and i + 1 < len(t) and MOMIO.match(t[i + 1]):
                reg["total"].append((m.group(1), float(m.group(2)), int(t[i + 1])))
        out.append(reg)
    return out


def filas(regs, fecha, captura):
    for r in regs:
        base = [fecha, r["local"], r["visita"], "usuario", "Novibet", captura]
        if r["ml_local"] is not None:
            yield base + ["ML", "", r["local"], "", r["ml_local"], "", ""]
            yield base + ["ML", "", r["visita"], "", r["ml_visita"], "", ""]
        for lado, linea, momio in r["total"]:
            yield base + ["Total", "", lado, linea, momio, "", ""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fecha", required=True); ap.add_argument("--hora", required=True)
    ap.add_argument("--archivo"); ap.add_argument("--ver", action="store_true")
    a = ap.parse_args()
    texto = io.open(a.archivo, encoding="utf-8").read() if a.archivo else sys.stdin.read()
    regs = leer(texto)
    fs = list(filas(regs, a.fecha, "%s %s" % (a.fecha, a.hora)))
    for r in regs:
        print("%s vs %s | ML %s / %s | totales %s" % (r["local"], r["visita"], r["ml_local"], r["ml_visita"], r["total"]))
    if a.ver:
        return
    with io.open(SEMILLA, "a", encoding="utf-8") as fh:
        for f in fs:
            fh.write(",".join(str(x) for x in f) + "\n")
    print("%d momios agregados a %s" % (len(fs), SEMILLA))


if __name__ == "__main__":
    main()
