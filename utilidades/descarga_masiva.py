#!/usr/bin/env python3
"""Descarga masiva de fuentes externas gratuitas (29-dic-2026). Solo stdlib.

    python utilidades/descarga_masiva.py --destino D:/edgeline_externos            # todo
    python utilidades/descarga_masiva.py --destino D:/edgeline_externos --solo nfl  # un grupo
    python utilidades/descarga_masiva.py --lista                                   # que hay y su licencia

NO se sube nada de esto a git: el repo es publico y varias licencias no lo permiten (regla 8 del CLAUDE.md).
Los archivos ya bajados no se piden otra vez, salvo los de la temporada en curso con --refrescar.
Deja <destino>/manifiesto.csv con archivo, url, bytes y estado.
"""
import argparse, csv, os, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

GH = "https://github.com"
RAW = "https://raw.githubusercontent.com"
NFL = GH + "/nflverse/nflverse-data/releases/download/"
SDV = GH + "/sportsdataverse/sportsdataverse-data/releases/download/"
DSW = RAW + "/dsw225/TennisPredictionModel/main/breakpoint/data/csvs/"
HF = "https://huggingface.co/datasets/"
ACTUAL = 2026          # ano de la temporada en curso (NBA y NCAAMB usan el ano en que termina)

LICENCIA = {
    "tenis": "tennis-data.co.uk y Sackmann (CC BY-NC-SA): uso no comercial",
    "sbr": "SportsbookReview, extraido por terceros: repo MIT, los datos no declaran licencia",
    "nfl": "nflverse, CC BY 4.0",
    "nba": "sportsdataverse (origen ESPN): sin licencia comercial clara",
    "ncaamb": "sportsdataverse (origen ESPN): sin licencia comercial clara",
    "hf": "Statcast (MLB Advanced Media, sin licencia comercial) y NHL_DB (RentoSaijo), en Hugging Face",
    "pinnacle": "minmaxxxer en Hugging Face, CC BY 4.0",
}


def fuentes():
    f = []
    def add(g, ruta, url, viva=False): f.append((g, ruta, url, viva))
    for a in range(2000, 2025):
        ext = "xls" if a <= 2012 else "xlsx"
        add("tenis", f"cuotas_atp/{a}.{ext}", f"{DSW}ATP%20(Mens)/Odds/{a}.{ext}")
        if a >= 2007:
            add("tenis", f"cuotas_wta/{a}.{ext}", f"{DSW}WTA%20(Womens)/Odds/{a}.{ext}")
    add("tenis", "cuotas_wta/wta_2007_2025.csv", HF + "Nevoreuven/tennis-betting-odds-model/resolve/main/wta%20(1).csv")
    SA = HF + "Aneeshers/tennis-sackmann-archive/resolve/main/"
    for a in range(2010, 2027):
        add("tenis", f"sackmann/atp_matches_qual_chall_{a}.csv", f"{SA}atp/atp_matches_qual_chall_{a}.csv", a == ACTUAL)
        add("tenis", f"sackmann/wta_matches_qual_itf_{a}.csv", f"{SA}wta/wta_matches_qual_itf_{a}.csv", a == ACTUAL)
    # mlb_archive_10Y.json no se baja: trae juegos mezclados (solo 35 % de los momios cuadra; medido el 29-dic-2026)
    for d in ("nba", "nhl", "nfl"):
        add("sbr", f"{d}_2011_2021.json", f"{RAW}/flancast90/sportsbookreview-scraper/main/data/{d}_archive_10Y.json")
    add("sbr", "mlb_2021_2025_casas.json", GH + "/ArnavSaraogi/mlb-odds-scraper/releases/download/dataset/mlb_odds_dataset.json")
    add("nfl", "games_1999_hoy.csv", RAW + "/nflverse/nfldata/master/data/games.csv", True)
    for a in range(1999, ACTUAL + 1):
        v = a == ACTUAL
        add("nfl", f"pbp/{a}.parquet", f"{NFL}pbp/play_by_play_{a}.parquet", v)
        if a >= 2009: add("nfl", f"lesiones/{a}.parquet", f"{NFL}injuries/injuries_{a}.parquet", v)
        if a >= 2012: add("nfl", f"snaps/{a}.parquet", f"{NFL}snap_counts/snap_counts_{a}.parquet", v)
        if a >= 2016: add("nfl", f"participacion/{a}.parquet", f"{NFL}pbp_participation/pbp_participation_{a}.parquet", v)
    for t in ("passing", "rushing", "receiving"):
        add("nfl", f"ngs_{t}.parquet", f"{NFL}nextgen_stats/ngs_{t}.parquet", True)
    for a in range(2010, ACTUAL + 2):
        v = a > ACTUAL
        for g, lg in (("nba", "nba"), ("ncaamb", "mens_college_basketball")):
            add(g, f"jugadores/{a}.parquet", f"{SDV}espn_{lg}_player_boxscores/player_box_{a}.parquet", v)
            add(g, f"equipos/{a}.parquet", f"{SDV}espn_{lg}_team_boxscores/team_box_{a}.parquet", v)
            add(g, f"pbp/{a}.parquet", f"{SDV}espn_{lg}_pbp/play_by_play_{a}.parquet", v)
    H = HF + "minmaxxxer/historical-sports-betting-odds-nba-nfl-mlb-nhl-soccer-tennis/resolve/main/"
    for n in ("all_sports_2024_25", "tennis", "nba", "mlb", "nhl", "nfl", "soccer"):
        add("pinnacle", f"{n}.csv", f"{H}{n}.csv", True)
    add("pinnacle", "futbol_pinnacle_2024_25.csv", HF + "minmaxxxer/football-soccer-betting-odds-historical/resolve/main/pinnacle_2024_25.csv")
    add("pinnacle", "nba_2025_26.csv", HF + "minmaxxxer/nba-nfl-odds-archive/resolve/main/nba_2025_26_one_row_per_game.csv")
    add("pinnacle", "nba_2026_27.csv", HF + "minmaxxxer/nba-nfl-odds-archive/resolve/main/nba_2026_27_one_row_per_game.csv", True)
    add("pinnacle", "nhl_2025_26.csv", HF + "minmaxxxer/nhl-closing-odds-2025-26/resolve/main/nhl_2025_26_closing_odds.csv")
    # 1.3 GB; aqui quedan con la carpeta que espera utilidades/externos/ (EDGELINE_HF = <destino>/hf/)
    add("hf", "Jensen-holm__statcast-era-pitches/data/statcast_era_pitches.parquet", HF + "Jensen-holm/statcast-era-pitches/resolve/main/data/statcast_era_pitches.parquet")
    for a in range(2010, ACTUAL + 1):
        n = f"data/game/pbps/gc/NHL_PBPS_GC_{a}{a+1}.parquet"
        add("hf", "RentoSaijo__NHL_DB/" + n, HF + "RentoSaijo/NHL_DB/resolve/main/" + n, a == ACTUAL)
    return f


def bajar(x):
    g, ruta, url, viva, dest, refrescar = x
    p = os.path.join(dest, g, ruta)
    if os.path.exists(p) and not (viva and refrescar):
        return g, ruta, url, os.path.getsize(p), "ya estaba"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    for k in range(4):
        try:
            with urllib.request.urlopen(url, timeout=120) as r, open(p + ".part", "wb") as f:
                esperado = r.headers.get("Content-Length")
                while True:
                    b = r.read(1 << 20)
                    if not b: break
                    f.write(b)
            n = os.path.getsize(p + ".part")
            if esperado and int(esperado) != n: raise OSError("incompleto")
            os.replace(p + ".part", p)
            return g, ruta, url, n, "ok"
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(20 * (k + 1)); continue
            return g, ruta, url, 0, f"HTTP {e.code}"
        except OSError as e:
            err = str(e)[:80]; time.sleep(3)
    return g, ruta, url, 0, "fallo: " + locals().get("err", "429")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--destino"); a.add_argument("--solo", default="")
    a.add_argument("--refrescar", action="store_true"); a.add_argument("--lista", action="store_true")
    a = a.parse_args()
    F = [x for x in fuentes() if not a.solo or x[0] in a.solo.split(",")]
    if a.lista or not a.destino:
        for g in dict.fromkeys(x[0] for x in F):
            print(f"{g}: {sum(x[0] == g for x in F)} archivos. {LICENCIA[g]}")
        return 0
    with ThreadPoolExecutor(6) as ex:
        R = list(ex.map(bajar, [(*x, a.destino, a.refrescar) for x in F]))
    m = os.path.join(a.destino, "manifiesto.csv")
    viejo = {}
    if os.path.exists(m):
        with open(m, encoding="utf-8") as f: viejo = {(r[0], r[1]): r for r in list(csv.reader(f))[1:]}
    viejo.update({(r[0], r[1]): list(r) for r in R})
    with open(m, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["grupo", "archivo", "url", "bytes", "estado"]); w.writerows(viejo.values())
    for g in dict.fromkeys(x[0] for x in R):
        r = [x for x in R if x[0] == g]
        print(f"{g}: {sum(x[3] > 0 for x in r)} de {len(r)} archivos, {sum(x[3] for x in r)/1e6:.0f} MB")
    for x in R:
        if not x[3]: print("  sin bajar:", x[0], x[1], x[4])
    return 0


if __name__ == "__main__":
    sys.exit(main())
