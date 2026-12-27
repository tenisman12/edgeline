# Handicap de tenis, games y sets (27-dic-2026)

## Hipotesis y protocolo (escrito antes de ver resultados)
- Pedido de Alejandro: "valida el handicap de tenis... todo alto accuracy... si es necesario haz una mineria de datos extensa".
- Punto de partida: tenis no tenia bloque de handicap (modelo.spread vacio en ATP y WTA); no habia nada que calificar.
- Mercado: diferencia de games del partido (handicap de games) y de sets (handicap -1.5 / -2.5). Grupos: ATP bo3, ATP bo5, WTA bo3.
- Solo partidos completos (con retiro la casa anula).
- Hipotesis: una fuerza por jugador con ELO, saque/resto con olvido y ajuste por rival, superficie y ranking da la distribucion
  completa de la diferencia mejor que lo que se deduce del modelo vigente (modelos/tenis.py).
- Orden sin fuga: (fecha del torneo, ronda); cada ronda se predice ANTES de aprender de ella.
- Exploracion: hasta 2021 (se elige con 2018-2021, reajuste anual). Prueba final 2022 a la fecha: UNA vez con el candidato
  congelado, reajuste anual solo con el pasado.
- Metrica principal: RPS de la diferencia de games. Secundarias: Brier por linea, MAE, acierto de cubrir.
- Bases: (1) tasa historica con que cubre el mejor ranking; (2) la distribucion que se deduce del modelo vigente.
- Criterio: n >= 300, z >= 2 pareado, las dos mitades a favor, calibracion <= 0.04, por grupo.
- Contra la casa: lineas de handicap de Pinnacle y consenso capturadas en oct-nov 2026 (cuotas_sharp_2026.csv), una sola vez.

## Datos
- 58 partidos de 2026 (34 ATP, 24 WTA) venian repetidos con el nombre de torneo de ESPN y el de TML: el modelo veia el
  resultado antes de predecirlo. El lector del handicap los quita (mismo par, mismos sets, 30 dias o menos).

## Exploracion (validacion 2018-2021) y candidato congelado antes de la prueba final
- Unas 45 variantes: solo ELO, ELO + ranking, fuerzas de saque/resto, fuerza de games ganados ajustada por rival, contexto (edad,
  descanso, carga, minutos, H2H, experiencia), 4 memorias, ajuste por ganador o por diferencia, y boosting (LightGBM).
- RPS de los extremos (vigente = modelos/tenis.py): ATP bo3 2.679 -> 2.569, ATP bo5 3.456 -> 3.165, WTA 3.063 -> 2.900.
- Todas las buenas empatan en la tercera decimal. El boosting baja 0.002 a 0.006 y exige otra libreria: no entra.
- Minutos y partidos en el mismo torneo ayudan en WTA (z 3), pero dependen de casar el nombre del torneo en vivo: quedan fuera.
- Candidato: 9 rasgos (ELO, ranking, saque/resto, games, games por superficie, ultimos 10, edad, descanso, carga 30 dias), vida
  media 250 dias, y una logistica por cada numero de games.

## Prueba final 2022-2026 (una corrida, `utilidades/medir_handicap_tenis.py`)
| grupo | n | RPS tasa historica | RPS vigente | RPS nuevo | z contra vigente | mitades | MAE vigente -> nuevo |
|---|---|---|---|---|---|---|---|
| ATP bo3 | 10,036 | 2.7074 | 2.6052 | 2.5103 | 11.71 | las dos | 3.987 -> 3.798 |
| ATP bo5 | 2,241 | 3.7297 | 3.4440 | 3.1818 | 8.36 | las dos | 5.240 -> 4.732 |
| WTA bo3 | 11,273 | 3.1524 | 3.0318 | 2.8868 | 15.53 | las dos | 4.656 -> 4.403 |

Los tres grupos cumplen el criterio y mejoran en los cinco anos. Contra las casas empata. Salida completa:

```

ATP al mejor de 3 | n 10036 (20220103 a 20261129)
  RPS diferencia de games: tasa historica 2.7074 | vigente 2.6052 | nuevo 2.5103
    contra tasa historica  z  18.54 | mitades +0.2030 / +0.1911 | por ano 2022 +0.208 2023 +0.189 2024 +0.216 2025 +0.153 2026 +0.216
    contra vigente         z  11.71 | mitades +0.1147 / +0.0750 | por ano 2022 +0.096 2023 +0.135 2024 +0.086 2025 +0.091 2026 +0.064
  MAE de la diferencia: vigente 3.987 | nuevo 3.798 | sesgo del favorito +0.053
  mejor ranking -1.5 games: Brier base 0.2449 vigente 0.2343 nuevo 0.2240 (z 15.5) | acierto 62.4 % (vigente 60.4, base 57.5) | p media 0.576 real 0.575
  mejor ranking -3.5 games: Brier base 0.2465 vigente 0.2354 nuevo 0.2250 (z 16.3) | acierto 63.2 % (vigente 60.9, base 57.0) | p media 0.438 real 0.430
  mejor ranking -5.5 games: Brier base 0.1665 vigente 0.1602 nuevo 0.1534 (z 14.9) | acierto 79.5 % (vigente 79.3, base 79.2) | p media 0.215 real 0.208
  mejor ranking -1.5 sets:  Brier base 0.2423 nuevo 0.2242 (z 14.9) | acierto 63.1 % | p media 0.415 real 0.412
  ganador: Brier vigente 0.2259 nuevo 0.2174 (z 9.2) | acierto 62.3 -> 64.5 %
  calibracion a -3.5/+3.5: 0-10 %: dice 6.8 sale 4.8 (n 500) | 10-20 %: dice 15.5 sale 15.7 (n 1757) | 20-30 %: dice 25.1 sale 24.5 (n 2415) | 30-40 %: dice 35.1 sale 35.8 (n 2504) | 40-50 %: dice 45.1 sale 42.6 (n 2469) | 50-60 %: dice 55.1 sale 54.8 (n 2524) | 60-70 %: dice 65.0 sale 65.4 (n 2607) | 70-80 %: dice 74.8 sale 74.2 (n 2529) | 80-90 %: dice 84.7 sale 84.1 (n 2023) | 90-100 %: dice 93.2 sale 91.1 (n 744)

ATP al mejor de 5 | n 2241 (20220117 a 20260913)
  RPS diferencia de games: tasa historica 3.7297 | vigente 3.4440 | nuevo 3.1818
    contra tasa historica  z  13.98 | mitades +0.5591 / +0.5367 | por ano 2022 +0.515 2023 +0.660 2024 +0.493 2025 +0.554 2026 +0.517
    contra vigente         z   8.36 | mitades +0.2618 / +0.2626 | por ano 2022 +0.235 2023 +0.247 2024 +0.363 2025 +0.235 2026 +0.230
  MAE de la diferencia: vigente 5.240 | nuevo 4.732 | sesgo del favorito +0.200
  mejor ranking -3.5 games: Brier base 0.2418 vigente 0.2189 nuevo 0.1978 (z 12.4) | acierto 68.8 % (vigente 65.0, base 59.6) | p media 0.604 real 0.596
  mejor ranking -6.5 games: Brier base 0.2397 vigente 0.2199 nuevo 0.2003 (z 11.5) | acierto 69.5 % (vigente 65.5, base 61.4) | p media 0.404 real 0.386
  mejor ranking -9.5 games: Brier base 0.1280 vigente 0.1220 nuevo 0.1121 (z 7.9) | acierto 85.3 % (vigente 85.1, base 85.1) | p media 0.151 real 0.149
  mejor ranking -1.5 sets:  Brier base 0.2446 nuevo 0.2059 (z 11.4) | acierto 67.8 % | p media 0.589 real 0.573
  mejor ranking -2.5 sets:  Brier base 0.2250 nuevo 0.2008 (z 7.2) | acierto 69.1 % | p media 0.371 real 0.342
  ganador: Brier vigente 0.1950 nuevo 0.1780 (z 6.8) | acierto 70.5 -> 72.9 %
  calibracion a -3.5/+3.5: 0-10 %: dice 5.1 sale 6.3 (n 332) | 10-20 %: dice 15.0 sale 12.3 (n 383) | 20-30 %: dice 25.0 sale 26.4 (n 409) | 30-40 %: dice 35.2 sale 34.0 (n 435) | 40-50 %: dice 45.1 sale 47.7 (n 461) | 50-60 %: dice 54.9 sale 55.7 (n 497) | 60-70 %: dice 64.8 sale 64.0 (n 511) | 70-80 %: dice 75.1 sale 74.7 (n 510) | 80-90 %: dice 85.0 sale 82.8 (n 489) | 90-100 %: dice 95.1 sale 96.0 (n 455)

WTA al mejor de 3 | n 11273 (20220103 a 20261213)
  RPS diferencia de games: tasa historica 3.1524 | vigente 3.0318 | nuevo 2.8868
    contra tasa historica  z  21.62 | mitades +0.2673 / +0.2638 | por ano 2022 +0.258 2023 +0.267 2024 +0.309 2025 +0.252 2026 +0.239
    contra vigente         z  15.53 | mitades +0.1496 / +0.1403 | por ano 2022 +0.182 2023 +0.137 2024 +0.167 2025 +0.093 2026 +0.144
  MAE de la diferencia: vigente 4.656 | nuevo 4.403 | sesgo del favorito +0.047
  mejor ranking -1.5 games: Brier base 0.2431 vigente 0.2300 nuevo 0.2189 (z 18.8) | acierto 64.3 % (vigente 61.4, base 58.8) | p media 0.597 real 0.588
  mejor ranking -3.5 games: Brier base 0.2511 vigente 0.2394 nuevo 0.2267 (z 18.8) | acierto 62.1 % (vigente 59.7, base 49.5) | p media 0.503 real 0.495
  mejor ranking -5.5 games: Brier base 0.2184 vigente 0.2136 nuevo 0.1996 (z 17.2) | acierto 70.3 % (vigente 68.7, base 68.1) | p media 0.328 real 0.319
  mejor ranking -1.5 sets:  Brier base 0.2453 nuevo 0.2241 (z 17.8) | acierto 63.2 % | p media 0.439 real 0.431
  ganador: Brier vigente 0.2211 nuevo 0.2109 (z 11.7) | acierto 63.8 -> 66.1 %
  calibracion a -3.5/+3.5: 0-10 %: dice 6.5 sale 8.2 (n 461) | 10-20 %: dice 15.6 sale 16.5 (n 1368) | 20-30 %: dice 25.2 sale 26.4 (n 2364) | 30-40 %: dice 35.1 sale 34.8 (n 2993) | 40-50 %: dice 45.1 sale 45.9 (n 3378) | 50-60 %: dice 55.0 sale 54.5 (n 3402) | 60-70 %: dice 65.0 sale 65.6 (n 3211) | 70-80 %: dice 74.8 sale 76.1 (n 2765) | 80-90 %: dice 84.6 sale 86.0 (n 1858) | 90-100 %: dice 93.9 sale 94.8 (n 746)

CONTRA LA CASA (handicap de games, ultima foto antes del inicio): 288 partidos con linea, 214 casados con resultado, 71 sin casar
  todos     n 214 | Brier casa 0.2448, nuevo 0.2448, vigente 0.2469 | log loss casa - nuevo +0.0008 (z 0.09) | el lado que prefiere el modelo cubre 50.9 % (z contra 50 %: 0.27) | MAE linea 4.01, modelo 3.98
  Pinnacle  n  94 | Brier casa 0.2493, nuevo 0.2557, vigente 0.2698 | log loss casa - nuevo -0.0132 (z -0.94) | el lado que prefiere el modelo cubre 48.9 % (z contra 50 %: -0.21) | MAE linea 3.79, modelo 3.95
  consenso  n 120 | Brier casa 0.2413, nuevo 0.2362, vigente 0.2290 | log loss casa - nuevo +0.0117 (z 0.97) | el lado que prefiere el modelo cubre 52.5 % (z contra 50 %: 0.55) | MAE linea 4.19, modelo 4.00
  ATP       n 111 | Brier casa 0.2456, nuevo 0.2450, vigente 0.2470 | log loss casa - nuevo +0.0019 (z 0.14) | el lado que prefiere el modelo cubre 53.2 % (z contra 50 %: 0.66) | MAE linea 3.36, modelo 3.33
  WTA       n 103 | Brier casa 0.2440, nuevo 0.2445, vigente 0.2468 | log loss casa - nuevo -0.0004 (z -0.03) | el lado que prefiere el modelo cubre 48.5 % (z contra 50 %: -0.30) | MAE linea 4.72, modelo 4.69
  apostar con EV del modelo > 0 %: n 165, aciertos 84, -3.32 u, ROI -2.0 % (z -0.27)
  apostar con EV del modelo > 3 %: n 128, aciertos 68, +3.53 u, ROI +2.8 % (z 0.32)
  apostar con EV del modelo > 5 %: n 109, aciertos 57, +0.70 u, ROI +0.6 % (z 0.07)
  apostar con EV del modelo > 8 %: n 79, aciertos 46, +9.75 u, ROI +12.3 % (z 1.14)
```

## Validacion oficial (validar_mercados.py, 24 meses, contra la tasa con que cubre el mejor ranking)
Handicap games: ATP bo3 skill 8.1 % (z 15.4), ATP bo5 15.8 % (z 11.4), WTA 9.3 % (z 19.6). Handicap sets -1.5: ATP bo3 7.0 % (z 8.4),
ATP bo5 16.4 % (z 7.4), WTA 9.4 % (z 12.2); -2.5 ATP bo5 11.6 % (z 5.4). Todos publicables. En games hay tres lineas por partido, que
no son independientes: dividiendo la z entre raiz de 3 la menor queda en 6.6.
