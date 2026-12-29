# Medición de datos externos

Resultados en `trabajo/minar/2026-12-29_datos_externos_todas_ligas.md`. Necesita numpy, pandas, pyarrow, scikit-learn y lightgbm (fuera de Actions).

Rutas por variable: `EDGELINE_EXT` (descarga masiva), `EDGELINE_HF` (copias de Hugging Face), `EDGELINE_TMP` (temporales). Los datos no van al repo.

    python nfl.py
    python nhl.py
    python mlb_variables.py && python mlb.py
    python basquet_variables.py nba && python basquet.py nba sp        # sp, ml, to
    python basquet_variables.py ncaamb && python basquet.py ncaamb sp
    python ncaamb_spread.py && python ncaamb_grupos.py && python ncaamb_casas.py && python ncaamb_vivo.py
