# Medición y reentrenamiento del modelo de NHL por jugador

Se corrió fuera de Actions con las rutas fijas /tmp/hf (archivos NHL_*.parquet de NHL_DB, 2010-11 a hoy) y /tmp/n (estos scripts y temporales).
Copiar esta carpeta a /tmp/n con sus nombres cortos (p5.py y p8.py se importan por nombre) y correr en orden: 1_tiros, 2_tramos, 3_partidos_y_momios,
4_rapm (`400 200000`), 5_rasgos (`400_200000`), 6_produccion, 7_medir, 8_pesos (escribe modelos/nhl_jugadores.json y modelos/nhl_xg.txt), 9_goles_handicap.
En 7_medir se leen p8.py y p10.py. Necesita numpy, pandas, pyarrow, scipy, scikit-learn y lightgbm. Los datos crudos no van al repo.
Resultados: trabajo/minar/2026-12-30_nhl_jugadores.md.
