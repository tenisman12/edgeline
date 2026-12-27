# Validacion de todas las predicciones en la linea de la casa (27-dic-2026)

Pedido de Alejandro: "quiero que se validen todas las predicciones del edgeline, nada sin validar, todo alto accuracy".

## Que estaba mal
- El validador media los spreads y totales en lineas ~promedio de la liga. Lo que se publica esta en la linea de la casa: ahi el modelo
  prometia 57-66 % y acertaba 48-54 %. En vivo (oct-dic) igual: NBA total 58.9 / 46.9 %, NCAAMB spread 73.2 / 52.5 %.
- La z contaba tres lineas del mismo partido como tres pruebas. Ahora el error va agrupado por partido (`z_partido`).
- `nucleo/features.py`: la media de liga de beisbol usaba la temporada completa (fuga); ahora es as-of. Efecto chico.
- Tenis: las rondas se ordenaban por nombre del ganador; ahora por ronda, y sin partidos repetidos.
- `actualizar.yml`: la revalidacion pedia lunes 11 UTC, hora en la que no hay corrida; ahora corre si tiene 7 dias o mas.

## Contra la casa (walk-forward, toda la historia con linea)
Promete / acierta el lado mas probable. "Anclado" = casa + modelo (`nucleo/anclaje.py`).

| liga | mercado | n | modelo | casa | modelo vs casa z | anclado vs casa z |
|---|---|---|---|---|---|---|
| nfl | Ganador | 1020 | 63.8 / 64.3 | 65.9 / 68.2 | -5.52 | -0.41 |
| nfl | Total | 1015 | 59.9 / 49.4 | 50.8 / 51.4 | -4.53 | -1.47 |
| nfl | Spread | 996 | 59.0 / 47.8 | 51.2 / 50.9 | -4.55 | -0.76 |
| nfl | Total (capa) | 673 | 58.7 / 51.1 | 50.8 / 51.5 | -3.07 | -0.84 |
| nba | Ganador | 4909 | 65.3 / 64.8 | 68.3 / 68.5 | -11.19 | -0.47 |
| nba | Total | 4886 | 62.8 / 50.5 | 51.0 / 52.3 | -10.60 | -1.19 |
| nba | Spread | 4879 | 59.8 / 48.5 | moneda | -10.91 | +0.25 |
| nba | Total (capa) | 4461 | 59.2 / 49.7 | 51.0 / 52.3 | -7.84 | -1.50 |
| premier | Gana local | 639 | 64.0 / 66.2 | 65.8 / 64.9 | -2.78 | -0.69 |
| premier | Empate | 639 | 75.4 / 73.9 | 75.7 / 73.9 | +0.26 | +0.36 |
| premier | Gana visita | 639 | 69.9 / 69.3 | 71.0 / 70.6 | -1.74 | -1.80 |
| premier | Total | 639 | 58.3 / 56.7 | 57.5 / 56.9 | -0.93 | -0.40 |
| premier | Spread | 597 | 57.7 / 50.9 | 51.8 / 47.5 | -1.88 | -2.07 |
| laliga | Gana local | 639 | 64.1 / 66.5 | 64.7 / 67.3 | -4.16 | +0.50 |
| laliga | Empate | 639 | 73.9 / 75.4 | 73.9 / 75.4 | -1.23 | -0.22 |
| laliga | Gana visita | 639 | 71.8 / 72.8 | 73.1 / 74.0 | -3.01 | -0.01 |
| laliga | Total | 640 | 58.9 / 55.8 | 59.3 / 58.9 | -2.25 | -1.15 |
| laliga | Spread | 598 | 56.6 / 50.0 | 51.9 / 52.0 | -3.02 | -1.05 |
| seriea | Gana local | 648 | 65.6 / 66.2 | 67.1 / 68.5 | -2.87 | -0.26 |
| seriea | Empate | 648 | 72.9 / 73.8 | 73.3 / 73.8 | -1.68 | -1.78 |
| seriea | Gana visita | 648 | 70.4 / 70.5 | 71.7 / 72.7 | -3.04 | +0.25 |
| seriea | Total | 648 | 57.6 / 52.6 | 56.5 / 55.9 | -1.36 | -2.02 |
| seriea | Spread | 596 | 57.4 / 49.9 | 52.0 / 54.0 | -2.69 | +0.44 |
| bundesliga | Gana local | 514 | 64.2 / 68.3 | 64.6 / 71.0 | -2.49 | -0.62 |
| bundesliga | Empate | 514 | 76.3 / 75.3 | 76.3 / 75.3 | -1.89 | +0.34 |
| bundesliga | Gana visita | 514 | 70.6 / 68.5 | 71.2 / 68.3 | -2.46 | -0.99 |
| bundesliga | Total | 514 | 61.6 / 63.8 | 60.9 / 64.1 | -2.72 | +1.62 |
| bundesliga | Spread | 481 | 56.7 / 51.1 | 51.8 / 57.0 | -1.83 | -1.55 |
| ligue1 | Gana local | 525 | 64.3 / 62.5 | 66.3 / 65.0 | -2.19 | -0.54 |
| ligue1 | Empate | 525 | 75.1 / 77.0 | 75.6 / 77.0 | -2.20 | -0.61 |
| ligue1 | Gana visita | 525 | 69.7 / 70.7 | 71.0 / 70.1 | -1.62 | -1.27 |
| ligue1 | Total | 525 | 57.4 / 57.3 | 57.6 / 58.7 | -2.67 | +0.29 |
| ligue1 | Spread | 500 | 57.3 / 48.3 | 51.9 / 49.2 | -1.51 | -1.39 |
| ligamx | Gana local | 589 | 63.3 / 63.2 | 64.3 / 64.9 | -2.44 | -0.81 |
| ligamx | Empate | 589 | 75.0 / 76.2 | 75.1 / 76.2 | -1.06 | -1.37 |
| ligamx | Gana visita | 589 | 70.3 / 71.5 | 70.9 / 71.1 | -2.03 | -1.39 |
| mls | Gana local | 936 | 59.6 / 58.4 | 59.9 / 62.0 | -4.45 | +1.92 |
| mls | Empate | 936 | 75.7 / 74.8 | 75.7 / 74.8 | -0.52 | -1.23 |
| mls | Gana visita | 936 | 70.9 / 69.9 | 71.6 / 70.5 | -3.90 | +0.64 |
| ncaafb | Ganador | 2984 | 69.4 / 68.1 | 73.6 / 74.7 | -14.71 | -0.29 |
| ncaafb | Total | 2993 | 60.8 / 53.6 | 51.2 / 51.9 | -4.09 | +0.99 |
| ncaafb | Spread | 2970 | 66.5 / 49.4 | moneda | -12.43 | -0.37 |
| ncaafb | Total (capa) | 2601 | 59.4 / 52.2 | 51.2 / 51.6 | -4.16 | +0.39 |
| ncaamb | Ganador | 15771 | 71.1 / 68.9 | 71.2 / 72.5 | -23.25 | +0.65 |
| ncaamb | Total | 15810 | 62.0 / 49.8 | 51.0 / 51.8 | -18.66 | -1.95 |
| ncaamb | Spread | 15797 | 62.4 / 50.1 | moneda | -20.61 | -1.97 |
| ncaamb | Total (capa) | 14852 | 58.5 / 49.7 | 50.9 / 51.8 | -14.24 | -0.88 |
| nhl | Ganador | 5210 | 57.3 / 57.2 | 60.0 / 60.1 | -5.80 | -0.59 |
| nhl | Total | 5124 | 56.0 / 51.9 | 52.9 / 53.2 | -3.13 | -0.87 |
| nhl | Total (capa) | 4734 | 54.7 / 51.1 | 52.9 / 53.1 | -3.19 | -1.49 |
| mlb | Ganador | 6189 | 57.2 / 55.9 | 57.5 / 57.1 | -4.46 | -2.29 |
| mlb | Total | 6080 | 56.8 / 51.7 | 52.1 / 52.0 | -5.44 | -0.56 |
| mlb | Total (capa) | 5771 | 56.6 / 51.2 | 52.1 / 52.0 | -4.75 | -0.61 |

Con la capa de ESPN (como se publica el ganador): NBA 67.4 % contra 68.5 % de la casa (n 4,909, z -7.03), NCAAF 73.9 contra 74.7 (n 2,916,
z -4.08), NCAAMB 71.4 contra 72.4 (n 15,477, z -8.53). La mezcla 35 % modelo / 65 % casa pierde contra la casa sola en las 13 ligas (NBA z -3.23,
NHL -2.98, LaLiga -3.06, MLS -2.97; el resto entre -0.71 y -1.70; NFL -3.08).

La linea historica es la ultima que guardo ESPN o el cierre; en vivo la prediccion se registra antes, cuando la casa sabe un poco menos.

## Mineria (`utilidades/minar_linea_casa.py`)
41 rasgos as-of (modelo, capa, ESPN, movimiento, nivel de la linea, descanso, b2b, rachas, historial contra el spread y el total, sesgo
reciente de la liga, epoca) en NBA, NCAAMB, NFL, NCAAF, NHL y MLB; ridge y arboles, anidados: 32 pruebas. Solo NCAAMB ganador con arboles pasa
de z 2 (2.45, +0.75 milesimas, ROI -2.3 %): con 32 pruebas se espera cerca de uno por azar y no paga. No se aplica nada.
Primera corrida descartada: el movimiento incluia cuotas "Live Odds" (con el partido en juego) y daba z 44.

## Tenis, ganador
El modelo del handicap le gana al de `modelos/tenis.py` en 24 meses: ATP 66.2 contra 63.7 % (Brier .2120 / .2220), WTA 66.6 contra 64.0 %
(.2095 / .2203). La capa T1 encima no suma (z 1.01).

## Lo que no tiene linea historica
uso = modelo / recalibrado (`nucleo/recalibrar.py`, del PR 10) / mercado (manda la casa; sin cuota, la tasa de la liga).

| liga | mercado | partidos | promete | acierta | z | uso | z recalibrado |
|---|---|---|---|---|---|---|---|
| tenis_ATP | Ganador | 4720 | 62.5 | 63.7 | +14.29 | modelo | 13.16 |
| tenis_ATP | Over/Under games [5 sets] | 842 | 63.9 | 64.3 | +3.35 | modelo | 1.98 |
| tenis_ATP | Ganador en sets corridos [5 sets] | 842 | 58.3 | 59.3 | +2.53 | modelo | 0.52 |
| tenis_ATP | Over/Under games [3 sets] | 3720 | 60.5 | 58.7 | +2.74 | modelo | 1.83 |
| tenis_ATP | Ganador en sets corridos [3 sets] | 3720 | 63.0 | 63.1 | +1.17 | mercado | 0.76 |
| tenis_ATP | Breaks over/under [5 sets] | 841 | 68.6 | 68.1 | +7.34 | modelo | 6.47 |
| tenis_ATP | Breaks over/under [3 sets] | 3719 | 69.2 | 69.6 | +17.29 | modelo | 16.36 |
| tenis_ATP | Ganador (modelo de handicap) | 4680 | 66.8 | 66.2 | +15.51 | modelo | 15.65 |
| tenis_ATP | Handicap games [3 sets] | 3795 | 68.8 | 68.4 | +10.79 | modelo | 10.31 |
| tenis_ATP | Handicap sets -1.5 [3 sets] | 3795 | 63.4 | 62.8 | +8.43 | modelo | 8.67 |
| tenis_ATP | Handicap games [5 sets] | 885 | 74.3 | 74.3 | +8.65 | modelo | 7.51 |
| tenis_ATP | Handicap sets -1.5 [5 sets] | 885 | 66.8 | 67.5 | +7.41 | modelo | 6.04 |
| tenis_ATP | Handicap sets -2.5 [5 sets] | 885 | 69.0 | 68.7 | +5.43 | modelo | 4.8 |
| tenis_WTA | Ganador | 4352 | 63.5 | 64.0 | +13.72 | modelo | 12.32 |
| tenis_WTA | Over/Under games [3 sets] | 4227 | 61.0 | 60.6 | +3.27 | modelo | 1.6 |
| tenis_WTA | Ganador en sets corridos [3 sets] | 4227 | 63.8 | 65.2 | +1.91 | mercado | 1.97 |
| tenis_WTA | Breaks over/under [3 sets] | 4072 | 65.0 | 64.4 | +9.70 | modelo | 8.48 |
| tenis_WTA | Ganador (modelo de handicap) | 4342 | 66.6 | 66.6 | +16.24 | modelo | 15.5 |
| tenis_WTA | Handicap games [3 sets] | 4342 | 65.2 | 65.7 | +12.91 | modelo | 11.49 |
| tenis_WTA | Handicap sets -1.5 [3 sets] | 4342 | 62.5 | 63.7 | +12.15 | modelo | 10.31 |
| nfl | Ganador | 556 | 64.8 | 64.2 | +3.74 | modelo | 3.72 |
| nfl | Over/Under (lineas ~promedio) | 556 | 62.6 | 62.4 | +0.21 | mercado | -0.78 |
| nfl | Local cubre margen > -6.5 | 556 | 73.7 | 74.8 | +1.77 | recalibrado | 2.47 |
| nfl | Local cubre margen > -2.5 | 556 | 67.7 | 64.0 | +3.51 | modelo | 3.67 |
| nfl | Local cubre margen > +2.5 | 556 | 64.8 | 62.6 | +3.73 | modelo | 3.97 |
| nfl | Local cubre margen > +6.5 | 556 | 67.7 | 70.5 | +4.65 | modelo | 5.48 |
| nfl | Over/Under (capa) | 556 | 64.5 | 64.6 | +2.93 | modelo | 2.14 |
| hockey | Ganador | 2849 | 56.5 | 55.4 | +4.65 | modelo | 4.25 |
| hockey | Goles local O/U | 2849 | 57.2 | 58.9 | +2.42 | modelo | 2.15 |
| hockey | Goles visita O/U | 2849 | 59.7 | 59.0 | +3.90 | modelo | 2.91 |
| hockey | Over/Under (lineas ~promedio) | 2849 | 62.6 | 61.8 | -1.07 | mercado | -0.94 |
| hockey | Empate a 60 min | 2849 | 84.0 | 76.7 | -5.71 | mercado | 0.6 |
| hockey | Puck line local -1.5 | 2849 | 69.5 | 68.1 | +5.00 | modelo | 4.39 |
| hockey | Puck line visita +1.5 | 2849 | 69.5 | 68.1 | +5.00 | modelo | 4.39 |
| hockey | Over/Under (capa) | 2849 | 62.4 | 61.8 | -0.05 | mercado | -0.86 |
| nba | Ganador | 2654 | 66.2 | 65.7 | +9.38 | modelo | 9.77 |
| nba | Over/Under (lineas ~promedio) | 2654 | 62.2 | 62.0 | +2.67 | modelo | 3.14 |
| nba | Local cubre margen > -8.5 | 2654 | 76.5 | 74.5 | +6.07 | modelo | 6.79 |
| nba | Local cubre margen > -4.5 | 2654 | 70.6 | 68.3 | +8.75 | modelo | 9.26 |
| nba | Local cubre margen > +0.5 | 2654 | 66.2 | 65.4 | +9.36 | modelo | 9.92 |
| nba | Local cubre margen > +4.5 | 2654 | 66.4 | 65.0 | +8.92 | modelo | 9.44 |
| nba | Local cubre margen > +8.5 | 2654 | 70.0 | 68.8 | +6.87 | modelo | 7.98 |
| nba | Over/Under (capa) | 2654 | 66.6 | 64.8 | +6.15 | modelo | 7.3 |
| ncaafb | Ganador | 1902 | 71.3 | 71.3 | +10.53 | modelo | 11.64 |
| ncaafb | Over/Under (lineas ~promedio) | 1902 | 61.8 | 62.0 | +3.83 | modelo | 3.24 |
| ncaafb | Local cubre margen > -10.5 | 1902 | 80.2 | 82.2 | +9.71 | modelo | 7.8 |
| ncaafb | Local cubre margen > -6.5 | 1902 | 74.1 | 77.7 | +12.07 | modelo | 9.8 |
| ncaafb | Local cubre margen > -2.5 | 1902 | 67.8 | 71.7 | +14.11 | modelo | 10.56 |
| ncaafb | Local cubre margen > +2.5 | 1902 | 61.9 | 70.0 | +12.62 | recalibrado | 11.36 |
| ncaafb | Local cubre margen > +6.5 | 1902 | 60.7 | 67.8 | +15.67 | modelo | 12.69 |
| ncaafb | Local cubre margen > +10.5 | 1902 | 63.5 | 67.3 | +16.32 | modelo | 12.4 |
| ncaafb | Over/Under (capa) | 1902 | 62.6 | 62.3 | +4.26 | modelo | 4.47 |
| beisbol_mlb | Ganador | 4791 | 57.1 | 55.7 | +2.88 | modelo | 3.7 |
| beisbol_mlb | Over/Under (lineas ~promedio) | 4791 | 60.0 | 57.2 | +0.23 | mercado | 1.65 |
| beisbol_mlb | Over/Under (motor) | 4791 | 59.4 | 57.4 | +2.68 | modelo | 2.51 |
| beisbol_mlb | Carreras local O/U | 4791 | 58.2 | 56.9 | +2.26 | modelo | 2.08 |
| beisbol_mlb | Carreras visita O/U | 4791 | 59.6 | 59.7 | +5.21 | modelo | 5.0 |
| beisbol_mlb | Run line local -1.5 | 4791 | 63.0 | 63.7 | +0.97 | recalibrado | 2.6 |
| beisbol_mlb | Run line visita +1.5 | 4791 | 63.0 | 63.7 | +0.97 | recalibrado | 2.6 |
| beisbol_mlb | Run line favorito -1.5 | 4791 | 59.2 | 60.2 | +1.11 | recalibrado | 2.49 |
| beisbol_mlb | Over/Under (capa) | 4791 | 58.2 | 57.8 | +3.15 | modelo | 1.66 |
| beisbol_npb | Ganador | 1692 | 57.2 | 57.6 | +2.74 | modelo | 2.71 |
| beisbol_npb | Over/Under (lineas ~promedio) | 1692 | 61.0 | 57.9 | -0.13 | recalibrado | 2.08 |
| beisbol_npb | Over/Under (motor) | 1692 | 59.8 | 58.5 | +2.64 | modelo | 2.76 |
| beisbol_npb | Carreras local O/U | 1692 | 60.0 | 59.6 | +3.74 | modelo | 3.53 |
| beisbol_npb | Carreras visita O/U | 1692 | 61.4 | 59.9 | +2.68 | modelo | 2.35 |
| beisbol_npb | Run line local -1.5 | 1692 | 66.3 | 66.3 | +2.90 | modelo | 2.78 |
| beisbol_npb | Run line visita +1.5 | 1692 | 66.3 | 66.3 | +2.90 | modelo | 2.78 |
| beisbol_npb | Run line favorito -1.5 | 1692 | 62.2 | 60.1 | +3.47 | modelo | 3.26 |
| beisbol_npb | Over/Under (capa) | 1692 | 59.2 | 58.4 | +2.22 | modelo | 1.99 |
| beisbol_kbo | Ganador | 1420 | 56.9 | 54.9 | +1.71 | recalibrado | 2.25 |
| beisbol_kbo | Over/Under (lineas ~promedio) | 1420 | 59.3 | 56.6 | -0.50 | mercado | -0.03 |
| beisbol_kbo | Over/Under (motor) | 1420 | 56.5 | 56.6 | +0.71 | mercado | -0.79 |
| beisbol_kbo | Carreras local O/U | 1420 | 54.6 | 55.3 | +3.46 | modelo | 1.21 |
| beisbol_kbo | Carreras visita O/U | 1420 | 54.3 | 53.0 | +1.00 | mercado | 0.3 |
| beisbol_kbo | Run line local -1.5 | 1420 | 62.9 | 64.2 | +2.00 | modelo | 2.47 |
| beisbol_kbo | Run line visita +1.5 | 1420 | 62.9 | 64.2 | +2.00 | modelo | 2.47 |
| beisbol_kbo | Run line favorito -1.5 | 1420 | 58.3 | 59.5 | +1.91 | mercado | 1.69 |
| beisbol_kbo | Over/Under (capa) | 1420 | 57.3 | 55.4 | -0.82 | mercado | -0.56 |
| ncaamb | Ganador | 12661 | 72.2 | 71.8 | +23.41 | modelo | 25.76 |
| ncaamb | Over/Under (lineas ~promedio) | 12661 | 64.4 | 65.3 | +20.41 | modelo | 19.56 |
| ncaamb | Local cubre margen > -8.5 | 12661 | 84.2 | 85.1 | +17.51 | modelo | 15.71 |
| ncaamb | Local cubre margen > -4.5 | 12661 | 77.4 | 77.6 | +25.36 | modelo | 21.04 |
| ncaamb | Local cubre margen > +0.5 | 12661 | 68.6 | 71.7 | +28.88 | modelo | 25.89 |
| ncaamb | Local cubre margen > +4.5 | 12661 | 64.3 | 66.9 | +32.57 | modelo | 29.35 |
| ncaamb | Local cubre margen > +8.5 | 12661 | 64.5 | 68.1 | +34.44 | modelo | 31.41 |
| ncaamb | Over/Under (capa) | 12661 | 68.6 | 67.7 | +24.01 | modelo | 24.8 |
| beisbol_lmp | Ganador | 697 | 57.7 | 59.1 | +2.27 | modelo | 1.98 |
| beisbol_lmp | Over/Under (lineas ~promedio) | 697 | 62.3 | 57.3 | +2.77 | recalibrado | 3.54 |
| beisbol_lmp | Over/Under (motor) | 697 | 63.1 | 57.1 | +2.74 | recalibrado | 3.6 |
| beisbol_lmp | Carreras local O/U | 697 | 62.2 | 55.7 | +2.89 | recalibrado | 3.45 |
| beisbol_lmp | Carreras visita O/U | 697 | 59.4 | 53.8 | +1.85 | mercado | 2.44 |
| beisbol_lmp | Run line local -1.5 | 697 | 61.7 | 64.7 | +1.69 | mercado | 1.82 |
| beisbol_lmp | Run line visita +1.5 | 697 | 61.7 | 64.7 | +1.69 | mercado | 1.82 |
| beisbol_lmp | Run line favorito -1.5 | 697 | 58.6 | 57.5 | +1.69 | recalibrado | 2.15 |
| beisbol_lmp | Over/Under (capa) | 697 | 62.7 | 58.2 | +2.83 | modelo | 3.09 |
| hockey_liiga | Ganador | 893 | 58.2 | 60.0 | +3.62 | modelo | 2.29 |
| hockey_liiga | Goles local O/U | 893 | 65.1 | 64.3 | +3.62 | modelo | 1.97 |
| hockey_liiga | Goles visita O/U | 893 | 55.1 | 57.1 | +3.02 | modelo | 2.05 |
| hockey_liiga | Over/Under (lineas ~promedio) | 893 | 61.9 | 64.3 | +2.30 | modelo | 1.75 |
| hockey_liiga | Empate a 60 min | 893 | 82.6 | 78.8 | -0.58 | mercado | -0.74 |
| hockey_liiga | Puck line local -1.5 | 893 | 71.6 | 67.1 | +3.66 | recalibrado | 2.79 |
| hockey_liiga | Puck line visita +1.5 | 893 | 71.6 | 67.1 | +3.66 | recalibrado | 2.79 |
| hockey_liiga | Over/Under (capa) | 590 | 64.5 | 63.3 | +0.72 | mercado | 0.73 |
| hockey_ahl | Ganador | 2363 | 55.9 | 56.6 | +3.52 | modelo | 2.38 |
| hockey_ahl | Goles local O/U | 2363 | 59.7 | 59.4 | +1.69 | recalibrado | 2.37 |
| hockey_ahl | Goles visita O/U | 2363 | 59.1 | 58.6 | +2.38 | modelo | 2.09 |
| hockey_ahl | Over/Under (lineas ~promedio) | 2363 | 63.1 | 62.7 | -1.04 | mercado | -0.88 |
| hockey_ahl | Empate a 60 min | 2363 | 83.9 | 77.8 | -3.44 | mercado | -0.13 |
| hockey_ahl | Puck line local -1.5 | 2363 | 69.8 | 69.3 | +1.52 | mercado | 1.93 |
| hockey_ahl | Puck line visita +1.5 | 2363 | 69.8 | 69.2 | +1.52 | mercado | 1.93 |
| hockey_ahl | Over/Under (capa) | 2018 | 62.6 | 62.6 | -2.20 | mercado | -0.37 |
| hockey_del | Ganador | 591 | 62.8 | 65.0 | +4.01 | modelo | 2.43 |
| hockey_del | Goles local O/U | 591 | 60.5 | 54.7 | +0.36 | mercado | 0.62 |
| hockey_del | Goles visita O/U | 591 | 59.6 | 59.1 | +3.20 | modelo | 1.53 |
| hockey_del | Over/Under (lineas ~promedio) | 591 | 63.0 | 63.8 | -1.68 | mercado | -2.52 |
| hockey_del | Empate a 60 min | 591 | 84.2 | 82.6 | +1.11 | mercado | -0.46 |
| hockey_del | Puck line local -1.5 | 591 | 69.6 | 62.9 | +2.17 | mercado | 1.15 |
| hockey_del | Puck line visita +1.5 | 591 | 69.6 | 62.9 | +2.17 | mercado | 1.15 |
| hockey_del | Over/Under (capa) | 275 | 64.4 | 64.4 | -0.67 | mercado | -2.35 |
| beisbol_lvbp | Ganador | 762 | 55.1 | 53.5 | -1.04 | mercado | -1.17 |
| beisbol_lvbp | Over/Under (lineas ~promedio) | 762 | 56.7 | 54.9 | +3.06 | recalibrado | 4.62 |
| beisbol_lvbp | Over/Under (motor) | 762 | 56.8 | 53.8 | +4.99 | recalibrado | 4.9 |
| beisbol_lvbp | Carreras local O/U | 762 | 55.2 | 48.8 | +4.43 | recalibrado | 3.4 |
| beisbol_lvbp | Carreras visita O/U | 762 | 55.2 | 50.1 | +1.11 | mercado | 1.77 |
| beisbol_lvbp | Run line local -1.5 | 762 | 59.2 | 61.3 | -0.06 | mercado | -0.17 |
| beisbol_lvbp | Run line visita +1.5 | 762 | 59.2 | 61.3 | -0.06 | mercado | -0.17 |
| beisbol_lvbp | Run line favorito -1.5 | 762 | 58.0 | 61.0 | +0.23 | mercado | 0.24 |
| beisbol_lvbp | Over/Under (capa) | 644 | 59.7 | 59.5 | +4.15 | modelo | 4.15 |
| beisbol_lidom | Ganador | 507 | 54.4 | 51.1 | -0.60 | mercado | -1.36 |
| beisbol_lidom | Over/Under (lineas ~promedio) | 507 | 58.2 | 57.3 | +2.25 | modelo | 1.1 |
| beisbol_lidom | Over/Under (motor) | 507 | 56.9 | 53.6 | +3.02 | mercado | 2.38 |
| beisbol_lidom | Carreras local O/U | 507 | 60.0 | 54.8 | +2.22 | mercado | 1.17 |
| beisbol_lidom | Carreras visita O/U | 507 | 54.2 | 47.7 | +1.68 | mercado | 0.92 |
| beisbol_lidom | Run line local -1.5 | 507 | 60.8 | 64.7 | -1.42 | mercado | -1.5 |
| beisbol_lidom | Run line visita +1.5 | 507 | 60.8 | 64.7 | -1.42 | mercado | -1.5 |
| beisbol_lidom | Run line favorito -1.5 | 507 | 59.9 | 64.3 | -0.92 | mercado | -1.36 |
| beisbol_lidom | Over/Under (capa) | 238 | 57.8 | 58.1 | +2.61 | mercado | 2.25 |
| beisbol_abl | Ganador | 235 | 59.1 | 60.9 | +1.84 | mercado | 0.04 |
| beisbol_abl | Over/Under (lineas ~promedio) | 235 | 62.2 | 57.7 | -0.25 | mercado | -1.97 |
| beisbol_abl | Run line local -1.5 | 235 | 62.0 | 62.1 | +1.71 | mercado | 0.91 |
| beisbol_abl | Run line visita +1.5 | 235 | 62.0 | 62.1 | +1.71 | mercado | 0.91 |
| beisbol_abl | Run line favorito -1.5 | 235 | 56.7 | 48.1 | +1.52 | mercado | 0.0 |
| hockey_shl | Ganador | 185 | 60.0 | 63.8 | +1.58 | mercado |  |
| hockey_shl | Goles local O/U | 185 | 58.7 | 60.5 | +0.81 | mercado |  |
| hockey_shl | Goles visita O/U | 185 | 56.8 | 57.8 | +0.04 | mercado |  |
| hockey_shl | Over/Under (lineas ~promedio) | 185 | 62.0 | 69.0 | -2.43 | mercado | 0.9 |
| hockey_shl | Empate a 60 min | 185 | 83.2 | 79.5 | -0.83 | mercado |  |
| hockey_shl | Puck line local -1.5 | 185 | 71.2 | 64.3 | +1.50 | mercado |  |
| hockey_shl | Puck line visita +1.5 | 185 | 71.2 | 64.3 | +1.50 | mercado |  |
| Bundesliga | 1 | 582 | | 66.5 | +6.17 | modelo | 5.51 |
| Bundesliga | 12 | 582 | | 75.3 | +0.75 | mercado | 0.48 |
| Bundesliga | 1T_1 | 582 | | 66.7 | +4.01 | modelo | 3.35 |
| Bundesliga | 1T_2 | 582 | | 71.3 | +3.03 | modelo | 1.89 |
| Bundesliga | 1T_X | 582 | | 64.1 | +0.24 | mercado | -1.35 |
| Bundesliga | 1T_over_0.5 | 582 | | 77.7 | +0.34 | mercado | -0.44 |
| Bundesliga | 1T_over_1.5 | 582 | | 56.7 | +2.12 | modelo | 1.52 |
| Bundesliga | 1X | 582 | | 68.2 | +3.97 | modelo | 3.27 |
| Bundesliga | 2 | 582 | | 68.2 | +3.97 | modelo | 3.27 |
| Bundesliga | X | 582 | | 75.3 | +0.75 | mercado | 0.48 |
| Bundesliga | X2 | 582 | | 66.5 | +6.17 | modelo | 5.51 |
| Bundesliga | aa_no | 582 | | 58.8 | -0.39 | mercado | -0.4 |
| Bundesliga | aa_si | 582 | | 58.8 | -0.39 | mercado | -0.4 |
| Bundesliga | corners_over_10.5 | 582 | | 59.1 | +0.50 | mercado | 1.33 |
| Bundesliga | corners_over_11.5 | 582 | | 68.2 | +0.08 | mercado | 1.39 |
| Bundesliga | corners_over_8.5 | 582 | | 62.9 | -0.04 | mercado | 0.94 |
| Bundesliga | corners_over_9.5 | 582 | | 54.6 | +0.38 | mercado | 1.49 |
| Bundesliga | corners_under_10.5 | 582 | | 59.1 | +0.50 | mercado | 1.33 |
| Bundesliga | corners_under_11.5 | 582 | | 68.2 | +0.08 | mercado | 1.39 |
| Bundesliga | corners_under_8.5 | 582 | | 62.9 | -0.04 | mercado | 0.94 |
| Bundesliga | corners_under_9.5 | 582 | | 54.6 | +0.38 | mercado | 1.49 |
| Bundesliga | local_gana_por_2 | 582 | | 76.3 | +4.13 | modelo | 3.76 |
| Bundesliga | over_1.5 | 582 | | 82.5 | -0.12 | mercado | -0.02 |
| Bundesliga | over_2.5 | 582 | | 63.6 | +1.03 | mercado | 1.32 |
| Bundesliga | over_3.5 | 582 | | 58.6 | +1.97 | recalibrado | 2.13 |
| Bundesliga | tarjetas_over_2.5 | 582 | | 72.7 | -0.68 | mercado | 0.18 |
| Bundesliga | tarjetas_over_3.5 | 582 | | 54.8 | -0.61 | mercado | 0.31 |
| Bundesliga | tarjetas_over_4.5 | 582 | | 63.6 | +0.03 | mercado | 1.07 |
| Bundesliga | tarjetas_over_5.5 | 582 | | 80.4 | +0.17 | mercado | 0.63 |
| Bundesliga | tarjetas_under_2.5 | 582 | | 72.7 | -0.68 | mercado | 0.18 |
| Bundesliga | tarjetas_under_3.5 | 582 | | 54.8 | -0.61 | mercado | 0.31 |
| Bundesliga | tarjetas_under_4.5 | 582 | | 63.6 | +0.03 | mercado | 1.07 |
| Bundesliga | tarjetas_under_5.5 | 582 | | 80.4 | +0.17 | mercado | 0.63 |
| Bundesliga | under_1.5 | 582 | | 82.5 | -0.12 | mercado | -0.02 |
| Bundesliga | under_2.5 | 582 | | 63.6 | +1.03 | mercado | 1.32 |
| Bundesliga | under_3.5 | 582 | | 58.6 | +1.97 | recalibrado | 2.13 |
| Bundesliga | visita_gana_por_2 | 582 | | 84.2 | +2.12 | modelo | 1.75 |
| LaLiga | 1 | 724 | | 67.5 | +7.21 | modelo | 6.06 |
| LaLiga | 12 | 724 | | 75.4 | +4.65 | modelo | 3.69 |
| LaLiga | 1T_1 | 724 | | 68.2 | +4.18 | modelo | 3.87 |
| LaLiga | 1T_2 | 724 | | 77.5 | +2.31 | modelo | 2.42 |
| LaLiga | 1T_X | 724 | | 57.0 | +1.63 | mercado | 0.99 |
| LaLiga | 1T_over_0.5 | 724 | | 67.8 | +1.78 | modelo | 0.8 |
| LaLiga | 1T_over_1.5 | 724 | | 67.3 | +2.86 | modelo | 2.1 |
| LaLiga | 1X | 724 | | 72.8 | +5.43 | modelo | 5.07 |
| LaLiga | 2 | 724 | | 72.8 | +5.43 | modelo | 5.07 |
| LaLiga | X | 724 | | 75.4 | +4.65 | modelo | 3.69 |
| LaLiga | X2 | 724 | | 67.5 | +7.21 | modelo | 6.06 |
| LaLiga | aa_no | 724 | | 54.8 | +1.25 | mercado | 1.56 |
| LaLiga | aa_si | 724 | | 54.8 | +1.25 | mercado | 1.56 |
| LaLiga | corners_over_10.5 | 724 | | 62.0 | +0.39 | mercado | 0.95 |
| LaLiga | corners_over_11.5 | 724 | | 71.0 | +0.19 | mercado | 1.22 |
| LaLiga | corners_over_8.5 | 724 | | 60.5 | +2.02 | modelo | 2.5 |
| LaLiga | corners_over_9.5 | 724 | | 55.2 | +1.64 | recalibrado | 2.0 |
| LaLiga | corners_under_10.5 | 724 | | 62.0 | +0.39 | mercado | 0.95 |
| LaLiga | corners_under_11.5 | 724 | | 71.0 | +0.19 | mercado | 1.22 |
| LaLiga | corners_under_8.5 | 724 | | 60.5 | +2.02 | modelo | 2.5 |
| LaLiga | corners_under_9.5 | 724 | | 55.2 | +1.64 | recalibrado | 2.0 |
| LaLiga | local_gana_por_2 | 724 | | 81.6 | +4.57 | modelo | 4.85 |
| LaLiga | over_1.5 | 724 | | 76.5 | +2.97 | modelo | 2.72 |
| LaLiga | over_2.5 | 724 | | 56.1 | +2.07 | modelo | 1.91 |
| LaLiga | over_3.5 | 724 | | 74.3 | +1.60 | recalibrado | 1.7 |
| LaLiga | tarjetas_over_2.5 | 724 | | 80.9 | -0.58 | mercado | 0.63 |
| LaLiga | tarjetas_over_3.5 | 724 | | 65.7 | +0.53 | mercado | 1.62 |
| LaLiga | tarjetas_over_4.5 | 724 | | 52.1 | +1.25 | recalibrado | 2.36 |
| LaLiga | tarjetas_over_5.5 | 724 | | 67.8 | +0.87 | recalibrado | 2.26 |
| LaLiga | tarjetas_under_2.5 | 724 | | 80.9 | -0.58 | mercado | 0.63 |
| LaLiga | tarjetas_under_3.5 | 724 | | 65.7 | +0.53 | mercado | 1.62 |
| LaLiga | tarjetas_under_4.5 | 724 | | 52.1 | +1.25 | recalibrado | 2.36 |
| LaLiga | tarjetas_under_5.5 | 724 | | 67.8 | +0.87 | recalibrado | 2.26 |
| LaLiga | under_1.5 | 724 | | 76.5 | +2.97 | modelo | 2.72 |
| LaLiga | under_2.5 | 724 | | 56.1 | +2.07 | modelo | 1.91 |
| LaLiga | under_3.5 | 724 | | 74.3 | +1.60 | recalibrado | 1.7 |
| LaLiga | visita_gana_por_2 | 724 | | 87.8 | +3.13 | modelo | 3.62 |
| LigaMX | 1 | 666 | | 62.5 | +4.70 | modelo | 3.72 |
| LigaMX | 12 | 666 | | 75.4 | +1.97 | modelo | 0.97 |
| LigaMX | 1X | 666 | | 70.7 | +3.65 | modelo | 3.43 |
| LigaMX | 2 | 666 | | 70.7 | +3.65 | modelo | 3.43 |
| LigaMX | X | 666 | | 75.4 | +1.97 | modelo | 0.97 |
| LigaMX | X2 | 666 | | 62.5 | +4.70 | modelo | 3.72 |
| LigaMX | aa_no | 666 | | 58.6 | -0.78 | mercado | 0.59 |
| LigaMX | aa_si | 666 | | 58.6 | -0.78 | mercado | 0.59 |
| LigaMX | corners_over_10.5 | 666 | | 58.3 | -4.43 | mercado | 0.71 |
| LigaMX | corners_over_11.5 | 666 | | 71.2 | -3.08 | mercado | -0.17 |
| LigaMX | corners_over_8.5 | 666 | | 57.5 | -3.36 | mercado | 2.01 |
| LigaMX | corners_over_9.5 | 666 | | 48.8 | -3.81 | mercado | 0.83 |
| LigaMX | corners_under_10.5 | 666 | | 58.3 | -4.43 | mercado | 0.71 |
| LigaMX | corners_under_11.5 | 666 | | 71.2 | -3.08 | mercado | -0.17 |
| LigaMX | corners_under_8.5 | 666 | | 57.5 | -3.36 | mercado | 2.01 |
| LigaMX | corners_under_9.5 | 666 | | 48.8 | -3.81 | mercado | 0.83 |
| LigaMX | local_gana_por_2 | 666 | | 77.9 | +3.16 | modelo | 2.96 |
| LigaMX | over_1.5 | 666 | | 78.1 | -0.13 | mercado | 0.73 |
| LigaMX | over_2.5 | 666 | | 53.2 | +0.57 | mercado | 0.96 |
| LigaMX | over_3.5 | 666 | | 67.6 | +0.41 | mercado | 0.99 |
| LigaMX | tarjetas_over_2.5 | 666 | | 81.7 | -0.51 | mercado | -0.24 |
| LigaMX | tarjetas_over_3.5 | 666 | | 62.0 | -2.69 | mercado | -0.84 |
| LigaMX | tarjetas_over_4.5 | 666 | | 49.7 | -3.44 | mercado | -1.45 |
| LigaMX | tarjetas_over_5.5 | 666 | | 68.6 | -2.99 | mercado | -2.25 |
| LigaMX | tarjetas_under_2.5 | 666 | | 81.7 | -0.51 | mercado | -0.24 |
| LigaMX | tarjetas_under_3.5 | 666 | | 62.0 | -2.69 | mercado | -0.84 |
| LigaMX | tarjetas_under_4.5 | 666 | | 49.7 | -3.44 | mercado | -1.45 |
| LigaMX | tarjetas_under_5.5 | 666 | | 68.6 | -2.99 | mercado | -2.25 |
| LigaMX | under_1.5 | 666 | | 78.1 | -0.13 | mercado | 0.73 |
| LigaMX | under_2.5 | 666 | | 53.2 | +0.57 | mercado | 0.96 |
| LigaMX | under_3.5 | 666 | | 67.6 | +0.41 | mercado | 0.99 |
| LigaMX | visita_gana_por_2 | 666 | | 88.7 | +2.10 | modelo | 2.64 |
| Ligue1 | 1 | 588 | | 61.2 | +4.28 | modelo | 3.78 |
| Ligue1 | 12 | 588 | | 78.4 | +1.62 | mercado | 1.19 |
| Ligue1 | 1T_1 | 588 | | 67.7 | +1.97 | modelo | 1.5 |
| Ligue1 | 1T_2 | 588 | | 71.8 | +3.14 | modelo | 2.59 |
| Ligue1 | 1T_X | 588 | | 61.6 | -0.64 | mercado | -1.2 |
| Ligue1 | 1T_over_0.5 | 588 | | 71.6 | -1.28 | mercado | -1.45 |
| Ligue1 | 1T_over_1.5 | 588 | | 66.0 | -0.48 | mercado | -0.91 |
| Ligue1 | 1X | 588 | | 71.4 | +4.47 | modelo | 3.85 |
| Ligue1 | 2 | 588 | | 71.4 | +4.47 | modelo | 3.85 |
| Ligue1 | X | 588 | | 78.4 | +1.62 | mercado | 1.19 |
| Ligue1 | X2 | 588 | | 61.2 | +4.28 | modelo | 3.78 |
| Ligue1 | aa_no | 588 | | 54.1 | +0.27 | mercado | -0.86 |
| Ligue1 | aa_si | 588 | | 54.1 | +0.27 | mercado | -0.86 |
| Ligue1 | corners_over_10.5 | 588 | | 63.9 | -1.01 | mercado | -2.08 |
| Ligue1 | corners_over_11.5 | 588 | | 74.1 | -0.30 | mercado | -0.76 |
| Ligue1 | corners_over_8.5 | 588 | | 58.7 | -0.56 | mercado | -0.98 |
| Ligue1 | corners_over_9.5 | 588 | | 52.2 | -0.69 | mercado | -1.08 |
| Ligue1 | corners_under_10.5 | 588 | | 63.9 | -1.01 | mercado | -2.08 |
| Ligue1 | corners_under_11.5 | 588 | | 74.1 | -0.30 | mercado | -0.76 |
| Ligue1 | corners_under_8.5 | 588 | | 58.7 | -0.56 | mercado | -0.98 |
| Ligue1 | corners_under_9.5 | 588 | | 52.2 | -0.69 | mercado | -1.08 |
| Ligue1 | local_gana_por_2 | 588 | | 75.9 | +2.11 | modelo | 1.89 |
| Ligue1 | over_1.5 | 588 | | 76.2 | -0.74 | mercado | -0.85 |
| Ligue1 | over_2.5 | 588 | | 57.0 | +1.09 | mercado | 1.19 |
| Ligue1 | over_3.5 | 588 | | 65.6 | +0.82 | mercado | 0.95 |
| Ligue1 | tarjetas_over_2.5 | 588 | | 75.5 | +1.22 | mercado | 1.17 |
| Ligue1 | tarjetas_over_3.5 | 588 | | 56.8 | +0.31 | mercado | 0.51 |
| Ligue1 | tarjetas_over_4.5 | 588 | | 64.5 | +0.42 | mercado | 0.96 |
| Ligue1 | tarjetas_over_5.5 | 588 | | 82.0 | +0.24 | mercado | 1.02 |
| Ligue1 | tarjetas_under_2.5 | 588 | | 75.5 | +1.22 | mercado | 1.17 |
| Ligue1 | tarjetas_under_3.5 | 588 | | 56.8 | +0.31 | mercado | 0.51 |
| Ligue1 | tarjetas_under_4.5 | 588 | | 64.5 | +0.42 | mercado | 0.96 |
| Ligue1 | tarjetas_under_5.5 | 588 | | 82.0 | +0.24 | mercado | 1.02 |
| Ligue1 | under_1.5 | 588 | | 76.2 | -0.74 | mercado | -0.85 |
| Ligue1 | under_2.5 | 588 | | 57.0 | +1.09 | mercado | 1.19 |
| Ligue1 | under_3.5 | 588 | | 65.6 | +0.82 | mercado | 0.95 |
| Ligue1 | visita_gana_por_2 | 588 | | 84.2 | +2.90 | modelo | 1.85 |
| MLS | 1 | 1071 | | 58.9 | +3.64 | modelo | 3.4 |
| MLS | 12 | 1071 | | 75.3 | +1.67 | modelo | 0.91 |
| MLS | 1X | 1071 | | 70.7 | +2.12 | modelo | 2.04 |
| MLS | 2 | 1071 | | 70.7 | +2.12 | modelo | 2.04 |
| MLS | X | 1071 | | 75.3 | +1.67 | modelo | 0.91 |
| MLS | X2 | 1071 | | 58.9 | +3.64 | modelo | 3.4 |
| MLS | aa_no | 1071 | | 61.6 | +0.81 | mercado | 0.51 |
| MLS | aa_si | 1071 | | 61.6 | +0.81 | mercado | 0.51 |
| MLS | corners_over_10.5 | 1071 | | 58.8 | +0.41 | recalibrado | 1.83 |
| MLS | corners_over_11.5 | 1071 | | 69.0 | -0.71 | mercado | 1.52 |
| MLS | corners_over_8.5 | 1071 | | 58.9 | -1.25 | mercado | -0.21 |
| MLS | corners_over_9.5 | 1071 | | 54.2 | -0.90 | mercado | 0.84 |
| MLS | corners_under_10.5 | 1071 | | 58.8 | +0.41 | recalibrado | 1.83 |
| MLS | corners_under_11.5 | 1071 | | 69.0 | -0.71 | mercado | 1.52 |
| MLS | corners_under_8.5 | 1071 | | 58.9 | -1.25 | mercado | -0.21 |
| MLS | corners_under_9.5 | 1071 | | 54.2 | -0.90 | mercado | 0.84 |
| MLS | local_gana_por_2 | 1071 | | 76.2 | +2.63 | modelo | 3.51 |
| MLS | over_1.5 | 1071 | | 80.3 | +0.60 | mercado | 0.69 |
| MLS | over_2.5 | 1071 | | 59.8 | +1.93 | modelo | 1.71 |
| MLS | over_3.5 | 1071 | | 62.3 | +1.57 | mercado | 1.96 |
| MLS | tarjetas_over_2.5 | 1071 | | 78.1 | +1.97 | modelo | 1.65 |
| MLS | tarjetas_over_3.5 | 1071 | | 61.0 | +1.47 | mercado | 1.4 |
| MLS | tarjetas_over_4.5 | 1071 | | 59.3 | +1.49 | mercado | 1.42 |
| MLS | tarjetas_over_5.5 | 1071 | | 75.7 | +0.46 | mercado | 0.46 |
| MLS | tarjetas_under_2.5 | 1071 | | 78.1 | +1.97 | modelo | 1.65 |
| MLS | tarjetas_under_3.5 | 1071 | | 61.0 | +1.47 | mercado | 1.4 |
| MLS | tarjetas_under_4.5 | 1071 | | 59.3 | +1.49 | mercado | 1.42 |
| MLS | tarjetas_under_5.5 | 1071 | | 75.7 | +0.46 | mercado | 0.46 |
| MLS | under_1.5 | 1071 | | 80.3 | +0.60 | mercado | 0.69 |
| MLS | under_2.5 | 1071 | | 59.8 | +1.93 | modelo | 1.71 |
| MLS | under_3.5 | 1071 | | 62.3 | +1.57 | mercado | 1.96 |
| MLS | visita_gana_por_2 | 1071 | | 87.0 | +2.31 | modelo | 2.37 |
| Premier | 1 | 712 | | 65.3 | +6.16 | modelo | 5.52 |
| Premier | 12 | 712 | | 73.7 | +1.52 | mercado | 1.07 |
| Premier | 1T_1 | 712 | | 64.2 | +4.45 | modelo | 4.22 |
| Premier | 1T_2 | 712 | | 75.0 | +2.16 | modelo | 2.03 |
| Premier | 1T_X | 712 | | 62.8 | +1.78 | modelo | 1.24 |
| Premier | 1T_over_0.5 | 712 | | 73.5 | +0.00 | mercado | -1.01 |
| Premier | 1T_over_1.5 | 712 | | 64.6 | +0.30 | mercado | 0.11 |
| Premier | 1X | 712 | | 70.8 | +5.02 | modelo | 4.17 |
| Premier | 2 | 712 | | 70.8 | +5.02 | modelo | 4.17 |
| Premier | X | 712 | | 73.7 | +1.52 | mercado | 1.07 |
| Premier | X2 | 712 | | 65.3 | +6.16 | modelo | 5.52 |
| Premier | aa_no | 712 | | 54.1 | -1.65 | mercado | -1.43 |
| Premier | aa_si | 712 | | 54.1 | -1.65 | mercado | -1.43 |
| Premier | corners_over_10.5 | 712 | | 56.7 | +0.38 | mercado | 0.53 |
| Premier | corners_over_11.5 | 712 | | 70.1 | +1.50 | mercado | 1.48 |
| Premier | corners_over_8.5 | 712 | | 65.0 | -0.45 | mercado | 0.11 |
| Premier | corners_over_9.5 | 712 | | 57.2 | +0.32 | mercado | 0.67 |
| Premier | corners_under_10.5 | 712 | | 56.7 | +0.38 | mercado | 0.53 |
| Premier | corners_under_11.5 | 712 | | 70.1 | +1.50 | mercado | 1.48 |
| Premier | corners_under_8.5 | 712 | | 65.0 | -0.45 | mercado | 0.11 |
| Premier | corners_under_9.5 | 712 | | 57.2 | +0.32 | mercado | 0.67 |
| Premier | local_gana_por_2 | 712 | | 77.2 | +3.29 | modelo | 3.29 |
| Premier | over_1.5 | 712 | | 80.1 | -0.63 | mercado | -0.81 |
| Premier | over_2.5 | 712 | | 58.0 | +0.12 | mercado | -0.08 |
| Premier | over_3.5 | 712 | | 68.5 | -0.59 | mercado | 0.01 |
| Premier | tarjetas_over_2.5 | 712 | | 73.3 | +2.27 | modelo | 1.43 |
| Premier | tarjetas_over_3.5 | 712 | | 58.1 | +1.70 | modelo | 1.15 |
| Premier | tarjetas_over_4.5 | 712 | | 60.5 | +1.13 | mercado | 0.56 |
| Premier | tarjetas_over_5.5 | 712 | | 78.1 | -0.06 | mercado | -0.32 |
| Premier | tarjetas_under_2.5 | 712 | | 73.3 | +2.27 | modelo | 1.43 |
| Premier | tarjetas_under_3.5 | 712 | | 58.1 | +1.70 | modelo | 1.15 |
| Premier | tarjetas_under_4.5 | 712 | | 60.5 | +1.13 | mercado | 0.56 |
| Premier | tarjetas_under_5.5 | 712 | | 78.1 | -0.06 | mercado | -0.32 |
| Premier | under_1.5 | 712 | | 80.1 | -0.63 | mercado | -0.81 |
| Premier | under_2.5 | 712 | | 58.0 | +0.12 | mercado | -0.08 |
| Premier | under_3.5 | 712 | | 68.5 | -0.59 | mercado | 0.01 |
| Premier | visita_gana_por_2 | 712 | | 85.7 | +3.09 | modelo | 2.54 |
| SerieA | 1 | 735 | | 66.7 | +6.54 | modelo | 5.83 |
| SerieA | 12 | 735 | | 74.7 | +1.98 | modelo | 1.26 |
| SerieA | 1T_1 | 735 | | 69.4 | +3.55 | modelo | 3.09 |
| SerieA | 1T_2 | 735 | | 72.7 | +3.49 | modelo | 3.07 |
| SerieA | 1T_X | 735 | | 58.5 | +1.01 | mercado | 0.43 |
| SerieA | 1T_over_0.5 | 735 | | 67.8 | +0.42 | mercado | -0.03 |
| SerieA | 1T_over_1.5 | 735 | | 69.5 | +1.41 | mercado | 1.19 |
| SerieA | 1X | 735 | | 70.7 | +7.11 | modelo | 5.66 |
| SerieA | 2 | 735 | | 70.7 | +7.11 | modelo | 5.66 |
| SerieA | X | 735 | | 74.7 | +1.98 | modelo | 1.26 |
| SerieA | X2 | 735 | | 66.7 | +6.54 | modelo | 5.83 |
| SerieA | aa_no | 735 | | 54.6 | +0.73 | mercado | 1.08 |
| SerieA | aa_si | 735 | | 54.6 | +0.73 | mercado | 1.08 |
| SerieA | corners_over_10.5 | 735 | | 67.2 | +1.08 | mercado | 1.18 |
| SerieA | corners_over_11.5 | 735 | | 76.7 | +1.50 | mercado | 1.51 |
| SerieA | corners_over_8.5 | 735 | | 55.1 | +1.24 | mercado | 1.37 |
| SerieA | corners_over_9.5 | 735 | | 58.5 | +1.56 | recalibrado | 1.69 |
| SerieA | corners_under_10.5 | 735 | | 67.2 | +1.08 | mercado | 1.18 |
| SerieA | corners_under_11.5 | 735 | | 76.7 | +1.50 | mercado | 1.51 |
| SerieA | corners_under_8.5 | 735 | | 55.1 | +1.24 | mercado | 1.37 |
| SerieA | corners_under_9.5 | 735 | | 58.5 | +1.56 | recalibrado | 1.69 |
| SerieA | local_gana_por_2 | 735 | | 81.2 | +4.19 | modelo | 4.56 |
| SerieA | over_1.5 | 735 | | 73.7 | -0.60 | mercado | -0.63 |
| SerieA | over_2.5 | 735 | | 53.1 | -0.13 | mercado | 0.68 |
| SerieA | over_3.5 | 735 | | 75.5 | +1.13 | mercado | 1.39 |
| SerieA | tarjetas_over_2.5 | 735 | | 72.9 | +1.57 | recalibrado | 1.72 |
| SerieA | tarjetas_over_3.5 | 735 | | 55.8 | +4.37 | recalibrado | 4.13 |
| SerieA | tarjetas_over_4.5 | 735 | | 65.9 | +5.11 | recalibrado | 5.36 |
| SerieA | tarjetas_over_5.5 | 735 | | 80.8 | +2.50 | recalibrado | 4.62 |
| SerieA | tarjetas_under_2.5 | 735 | | 72.9 | +1.57 | recalibrado | 1.72 |
| SerieA | tarjetas_under_3.5 | 735 | | 55.8 | +4.37 | recalibrado | 4.13 |
| SerieA | tarjetas_under_4.5 | 735 | | 65.9 | +5.11 | recalibrado | 5.36 |
| SerieA | tarjetas_under_5.5 | 735 | | 80.8 | +2.50 | recalibrado | 4.62 |
| SerieA | under_1.5 | 735 | | 73.7 | -0.60 | mercado | -0.63 |
| SerieA | under_2.5 | 735 | | 53.1 | -0.13 | mercado | 0.68 |
| SerieA | under_3.5 | 735 | | 75.5 | +1.13 | mercado | 1.39 |
| SerieA | visita_gana_por_2 | 735 | | 84.9 | +3.47 | modelo | 3.02 |
