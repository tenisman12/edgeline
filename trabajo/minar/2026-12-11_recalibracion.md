# Recalibracion validada de todos los mercados (11-dic-2026)

Alejandro: "No me vuelvas a decir que algo no esta validado. Quiero que quede validado todo ya."

## Que se hizo
- `nucleo/recalibrar.py` (stdlib): cada mercado de la validacion oficial se recalibra walk-forward as-of:
  - probabilidad: p* = sig(a + b logit(p_modelo) + c logit(p_base)) (Platt con la tasa historica como segundo termino)
  - conteo: T* = a + b T_modelo + c T_base
  - se ajusta SOLO con filas anteriores (24 meses de precalentamiento + lo ya calificado), peso por recencia con vida
    media de 300 filas (`VIDA`), ridge 1.0, reajuste cada 50 filas, minimo 200 filas previas.
- Se califica con el MISMO criterio estricto (n >= 300, mejora a la base, z >= 2.0 (futbol 1.64), dos mitades, calibrado).
- Cada mercado en `salida/validacion_mercados.json` / `validacion_futbol.json` trae ahora `acierto`, `recal` (n, skill, z,
  calibracion, dos mitades, coeficientes, peso del modelo) y `uso`:
  - `modelo`: pasa con el modelo tal cual.
  - `recalibrado`: pasa con la recalibracion; plataforma la aplica (`plataforma._recalibrar`, `modelo.recalibracion`).
  - `mercado`: no le gana a la tasa de la liga ni recalibrado. La p del modelo queda como lectura y la decision sale del
    mercado (NO_PUBLICABLE -> decidir_v2 w = 0, p final = Pinnacle/consenso). Sin pick del modelo en ese mercado.
- Nuevos mercados medidos en beisbol: `Over/Under (motor)` y `Total esperado (motor)` (motor de carreras as-of).
- La validacion guarda `bases` (distribucion historica de total, local, visita y margen por liga) para que produccion
  calcule la tasa base en cualquier linea del mercado. Futbol guarda `base_final` por mercado.
- `EDGELINE_RECAL=0` apaga la recalibracion en plataforma (regresa al comportamiento anterior).

## Resultado (datos hasta 7-dic-2026 futbol y 10-dic-2026 el resto)
- Beisbol/hockey/NFL/NBA/NCAA/tenis: 195 mercados. 91 pasan con el modelo, 22 pasan recalibrados, 82 decide el mercado.
- Futbol (7 ligas): 256 mercados. 86 con el modelo, 24 recalibrados, 146 decide el mercado (corners, tarjetas y varios
  O/U de goles y AA no le ganan a la tasa de la liga).
- LMP: todos sus over/under pasan (total y por equipo). Over/Under (capa) z 5.73 (modelo); Over/Under del motor de carreras recalibrado
  z 6.62 (acierto 60.7 %, p 0.501 vs 0.523); Over/Under del modelo recalibrado z 6.28; Carreras local z 3.88, visita z 2.09;
  run line local/visita z 2.02. Sin pasar: run line del favorito (z 1.75) y el total esperado puntual del motor (z 3.35 pero
  sesgo -0.48 carreras, la temporada 2026-27 anota mas que el historico).
- Liga MX: over 2.5 (recal z 0.94), ambos anotan (z 0.52), corners y tarjetas no pasan: decide el mercado.
- Mercados que pasaban y con los datos nuevos solo pasan recalibrados: KBO ganador, LMP run line, LMP total esperado (capa),
  LVBP Over/Under (capa). AHL goles local O/U ya no pasa (z 1.73).
- Hiperparametro: VIDA se eligio entre 300/600/1000 mirando LMP (300 adapta mejor el cambio de ambiente de 2026-27).
  Es una eleccion hecha con la ventana calificada: medir en vivo.

## Tabla completa
## Beisbol, hockey, NFL, NBA, NCAA, tenis (salida/validacion_mercados.json)

| liga | mercado | n | acierto | skill | z | calibracion | acierto recal | skill recal | z recal | calibracion recal | peso modelo | uso |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tenis_ATP | Ganador | 4717 | 63.5% | +10.9% | 13.74 | p 0.511/0.519 | 63.2% | +10.4% | 12.35 | p 0.517/0.518 | 0.551 | **modelo** |
| tenis_ATP | Breaks totales [5 sets] | 869 | - | +10.2% | 4.68 | sesgo -0.26 | - | +11.5% | 5.76 | sesgo -0.28 | 0.23 | **modelo** |
| tenis_ATP | Breaks over/under [5 sets] | 2607 | 65.9% | +8.1% | 5.16 | p 0.378/0.389 | 65.9% | +9.7% | 7.78 | p 0.374/0.392 | 0.778 | **modelo** |
| tenis_ATP | Total games [5 sets] | 837 | - | +3.3% | 3.56 | sesgo +0.34 | - | +3.5% | 2.89 | sesgo -0.70 | 0.442 | **modelo** |
| tenis_ATP | Over/Under games [5 sets] | 2511 | 64.6% | +4.0% | 5.55 | p 0.402/0.398 | 64.3% | +2.7% | 3.45 | p 0.388/0.391 | 0.912 | **modelo** |
| tenis_ATP | Ganador en sets corridos [5 sets] | 837 | 59.3% | +3.1% | 2.57 | p 0.468/0.453 | 58.1% | +2.1% | 1.49 | p 0.449/0.465 | 0.479 | **modelo** |
| tenis_ATP | Total games [3 sets] | 3722 | - | -1.1% | -2.74 | sesgo +0.01 | - | -1.0% | -3.11 | sesgo -0.01 | 0.244 | **mercado** |
| tenis_ATP | Over/Under games [3 sets] | 11166 | 58.7% | +1.1% | 3.86 | p 0.497/0.495 | 58.2% | +0.7% | 2.57 | p 0.494/0.494 | 0.748 | **modelo** |
| tenis_ATP | Ganador en sets corridos [3 sets] | 3722 | 63.2% | +0.4% | 1.12 | p 0.631/0.632 | 63.2% | +0.2% | 0.62 | p 0.632/0.632 | 0.381 | **mercado** |
| tenis_ATP | Breaks totales [3 sets] | 3848 | - | +13.5% | 13.96 | sesgo -0.03 | - | +13.3% | 15.64 | sesgo +0.02 | 0.435 | **modelo** |
| tenis_ATP | Breaks over/under [3 sets] | 11544 | 68.4% | +13.3% | 18.65 | p 0.441/0.436 | 68.2% | +13.4% | 20.81 | p 0.437/0.436 | 0.556 | **modelo** |
| tenis_WTA | Ganador | 4347 | 64.0% | +11.6% | 13.24 | p 0.520/0.530 | 63.5% | +10.7% | 11.37 | p 0.531/0.526 | 0.499 | **modelo** |
| tenis_WTA | Total games [3 sets] | 4222 | - | -0.5% | -1.87 | sesgo +0.06 | - | -0.5% | -1.95 | sesgo +0.01 | 0.199 | **mercado** |
| tenis_WTA | Over/Under games [3 sets] | 12666 | 60.6% | +1.1% | 4.8 | p 0.413/0.410 | 60.1% | +0.4% | 2.0 | p 0.410/0.412 | 0.837 | **modelo** |
| tenis_WTA | Ganador en sets corridos [3 sets] | 4222 | 65.2% | +0.7% | 1.83 | p 0.639/0.652 | 65.0% | +0.6% | 1.87 | p 0.652/0.650 | 0.338 | **mercado** |
| tenis_WTA | Breaks totales [3 sets] | 4345 | - | +5.3% | 7.86 | sesgo +0.00 | - | +5.9% | 11.37 | sesgo -0.01 | 0.412 | **modelo** |
| tenis_WTA | Breaks over/under [3 sets] | 13035 | 63.7% | +4.7% | 8.76 | p 0.442/0.422 | 63.5% | +5.0% | 11.97 | p 0.422/0.424 | 0.849 | **modelo** |
| nfl | Ganador | 567 | 63.7% | +11.3% | 4.57 | p 0.551/0.543 | 63.3% | +11.0% | 4.3 | p 0.552/0.543 | 0.568 | **modelo** |
| nfl | Total esperado | 567 | - | -0.2% | -0.37 | sesgo +0.32 | - | +0.0% | 0.1 | sesgo +0.08 | 0.074 | **mercado** |
| nfl | Margen esperado (local) | 567 | - | +9.5% | 4.51 | sesgo -0.01 | - | +9.3% | 4.91 | sesgo +0.43 | 0.097 | **modelo** |
| nfl | Over/Under (lineas ~promedio) | 1701 | 62.2% | -0.3% | -0.45 | p 0.526/0.490 | 61.8% | -0.5% | -1.32 | p 0.495/0.490 | 0.822 | **mercado** |
| nfl | Local cubre margen > -6.5 | 567 | 74.4% | +9.8% | 3.23 | p 0.722/0.746 | 75.0% | +9.3% | 3.69 | p 0.763/0.746 | 0.553 | **modelo** |
| nfl | Local cubre margen > -2.5 | 567 | 65.3% | +11.7% | 4.64 | p 0.622/0.584 | 66.3% | +12.0% | 4.6 | p 0.603/0.584 | 0.541 | **modelo** |
| nfl | Local cubre margen > +2.5 | 567 | 64.4% | +12.6% | 4.84 | p 0.486/0.489 | 65.3% | +12.0% | 4.84 | p 0.498/0.489 | 0.517 | **modelo** |
| nfl | Local cubre margen > +6.5 | 567 | 71.4% | +14.3% | 5.03 | p 0.377/0.346 | 71.4% | +14.2% | 5.59 | p 0.342/0.346 | 0.591 | **modelo** |
| nfl | Total esperado (capa) | 567 | - | +2.6% | 2.4 | sesgo -0.47 | - | +2.5% | 2.23 | sesgo +0.20 | 0.052 | **modelo** |
| nfl | Over/Under (capa) | 1701 | 64.8% | +3.3% | 3.86 | p 0.488/0.490 | 64.3% | +2.4% | 2.79 | p 0.506/0.490 | 0.851 | **modelo** |
| hockey | Ganador | 2846 | 55.7% | +2.8% | 5.35 | p 0.534/0.540 | 56.5% | +2.9% | 4.77 | p 0.543/0.540 | 0.683 | **modelo** |
| hockey | Total esperado | 2846 | - | -0.1% | -0.65 | sesgo -0.01 | - | -0.1% | -0.37 | sesgo -0.03 | 0.488 | **mercado** |
| hockey | Goles local esperados | 2846 | - | +0.6% | 1.68 | sesgo +0.04 | - | +0.8% | 2.51 | sesgo -0.01 | 0.676 | **recalibrado** |
| hockey | Goles visita esperados | 2846 | - | -0.2% | -0.67 | sesgo +0.02 | - | +0.1% | 0.23 | sesgo -0.01 | 0.615 | **mercado** |
| hockey | Goles local O/U | 2846 | 59.5% | +1.4% | 2.89 | p 0.436/0.408 | 59.2% | +1.4% | 2.76 | p 0.406/0.408 | 0.612 | **modelo** |
| hockey | Goles visita O/U | 2846 | 59.0% | +1.9% | 4.37 | p 0.597/0.589 | 58.9% | +1.8% | 3.58 | p 0.584/0.589 | 0.64 | **modelo** |
| hockey | Over/Under (lineas ~promedio) | 8538 | 61.8% | -0.1% | -0.84 | p 0.431/0.423 | 61.5% | -0.2% | -1.32 | p 0.420/0.423 | 0.522 | **mercado** |
| hockey | Empate a 60 min | 2846 | 77.1% | -2.5% | -5.22 | p 0.160/0.229 | 77.1% | +0.1% | 0.58 | p 0.229/0.229 | 0.492 | **mercado** |
| hockey | Puck line local -1.5 | 2846 | 67.8% | +2.4% | 5.11 | p 0.305/0.322 | 67.5% | +2.7% | 4.73 | p 0.327/0.322 | 0.659 | **modelo** |
| hockey | Puck line visita +1.5 | 2846 | 67.8% | +2.4% | 5.11 | p 0.695/0.678 | 67.5% | +2.7% | 4.73 | p 0.673/0.678 | 0.659 | **modelo** |
| hockey | Total esperado (capa) | 2846 | - | -0.2% | -0.65 | sesgo -0.02 | - | -0.1% | -0.4 | sesgo -0.04 | 0.367 | **mercado** |
| hockey | Over/Under (capa) | 8538 | 61.8% | -0.0% | -0.18 | p 0.415/0.423 | 61.0% | -0.2% | -1.27 | p 0.421/0.423 | 0.545 | **mercado** |
| nba | Ganador | 2627 | 65.9% | +12.6% | 9.97 | p 0.558/0.542 | 65.7% | +12.4% | 9.9 | p 0.544/0.542 | 0.519 | **modelo** |
| nba | Total esperado | 2627 | - | +1.0% | 2.27 | sesgo -0.07 | - | +1.1% | 2.49 | sesgo +0.66 | 0.065 | **modelo** |
| nba | Margen esperado (local) | 2627 | - | +10.4% | 10.87 | sesgo +0.60 | - | +10.3% | 11.17 | sesgo +0.14 | 0.106 | **modelo** |
| nba | Over/Under (lineas ~promedio) | 7881 | 62.2% | +1.0% | 2.99 | p 0.507/0.497 | 62.8% | +1.9% | 4.82 | p 0.512/0.497 | 0.871 | **recalibrado** |
| nba | Local cubre margen > -8.5 | 2627 | 74.7% | +9.7% | 7.1 | p 0.755/0.737 | 74.8% | +9.8% | 7.39 | p 0.735/0.737 | 0.846 | **modelo** |
| nba | Local cubre margen > -4.5 | 2627 | 68.6% | +12.4% | 9.78 | p 0.668/0.643 | 68.4% | +12.6% | 9.63 | p 0.644/0.643 | 0.466 | **modelo** |
| nba | Local cubre margen > +0.5 | 2627 | 66.0% | +12.8% | 10.0 | p 0.547/0.542 | 65.8% | +12.5% | 10.03 | p 0.544/0.542 | 0.52 | **modelo** |
| nba | Local cubre margen > +4.5 | 2627 | 65.1% | +12.2% | 9.7 | p 0.445/0.453 | 65.0% | +12.1% | 9.72 | p 0.451/0.453 | 0.724 | **modelo** |
| nba | Local cubre margen > +8.5 | 2627 | 68.6% | +10.2% | 7.65 | p 0.347/0.341 | 68.4% | +10.1% | 8.21 | p 0.344/0.341 | 0.855 | **modelo** |
| nba | Total esperado (capa) | 2627 | - | +5.4% | 5.88 | sesgo -0.42 | - | +5.7% | 6.97 | sesgo +0.21 | 0.063 | **modelo** |
| nba | Over/Under (capa) | 7881 | 64.8% | +6.3% | 9.2 | p 0.496/0.497 | 65.5% | +7.0% | 10.96 | p 0.501/0.497 | 0.6 | **modelo** |
| ncaafb | Ganador | 1908 | 71.1% | +18.7% | 10.26 | p 0.614/0.638 | 71.3% | +18.9% | 11.29 | p 0.642/0.638 | 0.68 | **modelo** |
| ncaafb | Total esperado | 1908 | - | +2.2% | 4.03 | sesgo +0.51 | - | +1.8% | 3.44 | sesgo +0.55 | 0.29 | **modelo** |
| ncaafb | Over/Under (lineas ~promedio) | 5724 | 62.0% | +2.1% | 5.07 | p 0.487/0.462 | 61.9% | +2.1% | 5.02 | p 0.465/0.462 | 0.788 | **modelo** |
| ncaafb | Local cubre margen > -10.5 | 1908 | 82.2% | +12.4% | 9.41 | p 0.802/0.818 | 82.2% | +14.2% | 7.53 | p 0.825/0.818 | 0.857 | **modelo** |
| ncaafb | Local cubre margen > -6.5 | 1908 | 77.4% | +14.1% | 11.78 | p 0.738/0.760 | 77.5% | +16.7% | 9.42 | p 0.762/0.760 | 0.882 | **modelo** |
| ncaafb | Local cubre margen > -2.5 | 1908 | 70.9% | +14.6% | 13.69 | p 0.665/0.674 | 72.6% | +16.9% | 10.17 | p 0.681/0.674 | 0.833 | **modelo** |
| ncaafb | Local cubre margen > +2.5 | 1908 | 69.1% | +14.3% | 12.3 | p 0.564/0.608 | 69.5% | +17.5% | 10.88 | p 0.619/0.608 | 0.76 | **recalibrado** |
| ncaafb | Local cubre margen > +6.5 | 1908 | 67.7% | +15.6% | 15.4 | p 0.479/0.507 | 67.7% | +19.3% | 12.09 | p 0.521/0.507 | 0.65 | **modelo** |
| ncaafb | Local cubre margen > +10.5 | 1908 | 67.2% | +15.4% | 15.9 | p 0.396/0.421 | 69.2% | +19.1% | 11.43 | p 0.432/0.421 | 0.516 | **modelo** |
| ncaafb | Total esperado (capa) | 1908 | - | +3.3% | 4.77 | sesgo +0.89 | - | +2.9% | 4.25 | sesgo +0.42 | 0.317 | **modelo** |
| ncaafb | Over/Under (capa) | 5724 | 62.6% | +3.4% | 6.47 | p 0.492/0.462 | 62.5% | +3.5% | 6.78 | p 0.468/0.462 | 0.848 | **modelo** |
| beisbol_mlb | Ganador | 4791 | 55.6% | +1.4% | 2.89 | p 0.529/0.534 | 55.3% | +1.3% | 3.7 | p 0.532/0.534 | 0.567 | **modelo** |
| beisbol_mlb | Total esperado | 4791 | - | -0.4% | -0.84 | sesgo -0.02 | - | +0.5% | 1.77 | sesgo +0.00 | 0.258 | **mercado** |
| beisbol_mlb | Over/Under (lineas ~promedio) | 14373 | 57.0% | -0.1% | -0.15 | p 0.451/0.477 | 57.1% | +0.6% | 2.48 | p 0.477/0.477 | 0.577 | **recalibrado** |
| beisbol_mlb | Total esperado (motor) | 4791 | - | +0.6% | 1.58 | sesgo +0.07 | - | +0.8% | 2.57 | sesgo +0.01 | 0.333 | **recalibrado** |
| beisbol_mlb | Over/Under (motor) | 14373 | 57.4% | +1.2% | 4.28 | p 0.486/0.477 | 57.3% | +1.0% | 3.99 | p 0.477/0.477 | 0.8 | **modelo** |
| beisbol_mlb | Carreras local O/U | 4791 | 56.9% | +0.9% | 2.26 | p 0.427/0.437 | 56.4% | +0.6% | 2.08 | p 0.434/0.437 | 0.509 | **modelo** |
| beisbol_mlb | Carreras visita O/U | 4791 | 59.7% | +2.4% | 5.21 | p 0.422/0.411 | 59.6% | +2.3% | 5.0 | p 0.412/0.411 | 0.551 | **modelo** |
| beisbol_mlb | Run line local -1.5 | 4791 | 63.8% | +0.5% | 1.0 | p 0.377/0.357 | 64.7% | +0.9% | 2.59 | p 0.355/0.357 | 0.477 | **recalibrado** |
| beisbol_mlb | Run line visita +1.5 | 4791 | 63.8% | +0.5% | 1.0 | p 0.623/0.643 | 64.7% | +0.9% | 2.59 | p 0.645/0.643 | 0.477 | **recalibrado** |
| beisbol_mlb | Run line favorito -1.5 | 4791 | 60.3% | +0.6% | 1.19 | p 0.417/0.396 | 60.8% | +0.8% | 2.5 | p 0.396/0.396 | 0.557 | **recalibrado** |
| beisbol_mlb | Total esperado (capa) | 4791 | - | +0.3% | 1.08 | sesgo -0.06 | - | +0.2% | 0.79 | sesgo +0.00 | 0.161 | **mercado** |
| beisbol_mlb | Over/Under (capa) | 14373 | 57.9% | +1.0% | 4.87 | p 0.482/0.477 | 57.3% | +0.6% | 2.53 | p 0.476/0.477 | 0.914 | **modelo** |
| beisbol_npb | Ganador | 1692 | 57.6% | +2.2% | 2.75 | p 0.527/0.533 | 56.4% | +1.8% | 2.7 | p 0.533/0.533 | 0.629 | **modelo** |
| beisbol_npb | Total esperado | 1692 | - | +0.4% | 0.47 | sesgo -0.35 | - | +1.1% | 1.96 | sesgo -0.05 | 0.102 | **mercado** |
| beisbol_npb | Over/Under (lineas ~promedio) | 5076 | 57.8% | -0.8% | -1.16 | p 0.431/0.489 | 58.1% | +1.4% | 3.12 | p 0.487/0.489 | 0.904 | **recalibrado** |
| beisbol_npb | Total esperado (motor) | 1692 | - | +1.5% | 2.31 | sesgo -0.05 | - | +1.6% | 2.83 | sesgo -0.11 | 0.161 | **modelo** |
| beisbol_npb | Over/Under (motor) | 5076 | 58.5% | +1.9% | 4.2 | p 0.475/0.489 | 58.4% | +2.0% | 4.33 | p 0.486/0.489 | 0.698 | **modelo** |
| beisbol_npb | Carreras local O/U | 1692 | 59.6% | +2.7% | 3.74 | p 0.409/0.414 | 60.1% | +2.5% | 3.53 | p 0.409/0.414 | 0.791 | **modelo** |
| beisbol_npb | Carreras visita O/U | 1692 | 59.9% | +2.0% | 2.68 | p 0.394/0.411 | 59.8% | +1.9% | 2.35 | p 0.401/0.411 | 0.633 | **modelo** |
| beisbol_npb | Run line local -1.5 | 1692 | 66.3% | +2.4% | 2.88 | p 0.336/0.334 | 66.1% | +2.1% | 2.76 | p 0.337/0.334 | 0.669 | **modelo** |
| beisbol_npb | Run line visita +1.5 | 1692 | 66.3% | +2.4% | 2.88 | p 0.664/0.666 | 66.1% | +2.1% | 2.76 | p 0.663/0.666 | 0.669 | **modelo** |
| beisbol_npb | Run line favorito -1.5 | 1692 | 60.1% | +2.5% | 3.47 | p 0.377/0.395 | 59.9% | +2.5% | 3.24 | p 0.390/0.395 | 0.322 | **modelo** |
| beisbol_npb | Total esperado (capa) | 1692 | - | +0.7% | 1.16 | sesgo -0.04 | - | +0.9% | 1.6 | sesgo -0.01 | 0.108 | **mercado** |
| beisbol_npb | Over/Under (capa) | 5076 | 58.5% | +1.4% | 3.49 | p 0.486/0.489 | 58.1% | +1.3% | 3.03 | p 0.489/0.489 | 0.68 | **modelo** |
| beisbol_kbo | Ganador | 1420 | 55.2% | +1.6% | 1.74 | p 0.517/0.499 | 54.5% | +1.5% | 2.26 | p 0.500/0.499 | 0.604 | **recalibrado** |
| beisbol_kbo | Total esperado | 1420 | - | -0.7% | -0.82 | sesgo -0.15 | - | +0.1% | 0.27 | sesgo +0.00 | 0.141 | **mercado** |
| beisbol_kbo | Over/Under (lineas ~promedio) | 4260 | 56.5% | -0.8% | -1.49 | p 0.434/0.474 | 56.5% | -0.1% | -0.2 | p 0.477/0.474 | 0.078 | **mercado** |
| beisbol_kbo | Total esperado (motor) | 1420 | - | -0.3% | -0.76 | sesgo +0.15 | - | -0.5% | -1.5 | sesgo +0.06 | 0.222 | **mercado** |
| beisbol_kbo | Over/Under (motor) | 4260 | 56.6% | +0.3% | 1.14 | p 0.474/0.474 | 55.7% | -0.4% | -1.25 | p 0.479/0.474 | 0.076 | **mercado** |
| beisbol_kbo | Carreras local O/U | 1420 | 55.3% | +1.6% | 3.46 | p 0.464/0.469 | 54.4% | +0.8% | 1.21 | p 0.481/0.469 | 0.812 | **modelo** |
| beisbol_kbo | Carreras visita O/U | 1420 | 53.0% | +0.5% | 1.0 | p 0.470/0.484 | 53.4% | +0.1% | 0.3 | p 0.492/0.484 | 0.646 | **mercado** |
| beisbol_kbo | Run line local -1.5 | 1420 | 64.2% | +1.9% | 2.08 | p 0.376/0.358 | 64.4% | +1.8% | 2.52 | p 0.362/0.358 | 0.599 | **modelo** |
| beisbol_kbo | Run line visita +1.5 | 1420 | 64.2% | +1.9% | 2.08 | p 0.624/0.642 | 64.4% | +1.8% | 2.52 | p 0.638/0.642 | 0.599 | **modelo** |
| beisbol_kbo | Run line favorito -1.5 | 1420 | 59.4% | +1.7% | 1.99 | p 0.424/0.408 | 58.9% | +1.2% | 1.74 | p 0.410/0.408 | 0.611 | **mercado** |
| beisbol_kbo | Total esperado (capa) | 1420 | - | -0.4% | -0.76 | sesgo +0.09 | - | +0.7% | 1.65 | sesgo -0.17 | 0.127 | **mercado** |
| beisbol_kbo | Over/Under (capa) | 4260 | 55.3% | -0.5% | -1.44 | p 0.488/0.474 | 56.2% | -0.4% | -1.05 | p 0.472/0.474 | 0.123 | **mercado** |
| ncaamb | Ganador | 12588 | 71.0% | +15.6% | 22.56 | p 0.659/0.665 | 71.4% | +16.4% | 25.13 | p 0.666/0.665 | 0.413 | **modelo** |
| ncaamb | Total esperado | 12588 | - | +5.9% | 23.82 | sesgo -1.08 | - | +6.8% | 17.97 | sesgo -0.08 | 0.095 | **modelo** |
| ncaamb | Over/Under (lineas ~promedio) | 37764 | 65.6% | +7.4% | 38.78 | p 0.511/0.517 | 65.9% | +8.5% | 29.09 | p 0.518/0.517 | 0.792 | **modelo** |
| ncaamb | Local cubre margen > -8.5 | 12588 | 85.1% | +10.7% | 16.87 | p 0.841/0.849 | 85.3% | +11.3% | 15.34 | p 0.849/0.849 | 0.524 | **modelo** |
| ncaamb | Local cubre margen > -4.5 | 12588 | 77.3% | +13.4% | 24.55 | p 0.767/0.760 | 77.9% | +14.4% | 20.67 | p 0.761/0.760 | 0.492 | **modelo** |
| ncaamb | Local cubre margen > +0.5 | 12588 | 71.3% | +15.2% | 27.76 | p 0.652/0.665 | 71.4% | +16.5% | 25.28 | p 0.666/0.665 | 0.525 | **modelo** |
| ncaamb | Local cubre margen > +4.5 | 12588 | 66.6% | +15.5% | 30.76 | p 0.548/0.552 | 67.6% | +17.4% | 28.24 | p 0.552/0.552 | 0.408 | **modelo** |
| ncaamb | Local cubre margen > +8.5 | 12588 | 67.1% | +15.9% | 32.42 | p 0.440/0.439 | 68.1% | +18.5% | 30.0 | p 0.438/0.439 | 0.467 | **modelo** |
| ncaamb | Total esperado (capa) | 12588 | - | +10.0% | 22.26 | sesgo -1.15 | - | +9.8% | 22.1 | sesgo -0.15 | 0.119 | **modelo** |
| ncaamb | Over/Under (capa) | 37764 | 67.8% | +11.9% | 35.34 | p 0.512/0.517 | 67.9% | +12.2% | 36.24 | p 0.518/0.517 | 0.837 | **modelo** |
| beisbol_lmp | Ganador | 695 | 58.8% | +2.8% | 2.22 | p 0.540/0.542 | 57.6% | +2.4% | 1.93 | p 0.538/0.542 | 0.51 | **modelo** |
| beisbol_lmp | Total esperado | 695 | - | +2.9% | 1.34 | sesgo -0.16 | - | +4.7% | 3.05 | sesgo -0.33 | 0.089 | **recalibrado** |
| beisbol_lmp | Over/Under (lineas ~promedio) | 2085 | 59.0% | +5.7% | 4.63 | p 0.462/0.523 | 60.5% | +7.3% | 6.28 | p 0.507/0.523 | 0.496 | **recalibrado** |
| beisbol_lmp | Total esperado (motor) | 695 | - | +4.7% | 2.91 | sesgo -0.74 | - | +5.1% | 3.35 | sesgo -0.48 | 0.1 | **mercado** |
| beisbol_lmp | Over/Under (motor) | 2085 | 58.2% | +5.7% | 5.04 | p 0.445/0.523 | 60.7% | +7.9% | 6.62 | p 0.501/0.523 | 0.557 | **recalibrado** |
| beisbol_lmp | Carreras local O/U | 695 | 57.3% | +5.6% | 3.5 | p 0.407/0.481 | 57.1% | +6.9% | 3.88 | p 0.441/0.481 | 0.399 | **recalibrado** |
| beisbol_lmp | Carreras visita O/U | 695 | 53.8% | +2.2% | 1.41 | p 0.464/0.508 | 55.3% | +2.5% | 2.09 | p 0.470/0.508 | 0.968 | **recalibrado** |
| beisbol_lmp | Run line local -1.5 | 695 | 64.5% | +2.6% | 1.82 | p 0.389/0.353 | 64.0% | +2.8% | 2.02 | p 0.364/0.353 | 0.486 | **recalibrado** |
| beisbol_lmp | Run line visita +1.5 | 695 | 64.5% | +2.6% | 1.82 | p 0.611/0.647 | 64.0% | +2.8% | 2.02 | p 0.636/0.647 | 0.486 | **recalibrado** |
| beisbol_lmp | Run line favorito -1.5 | 695 | 58.3% | +1.6% | 1.15 | p 0.418/0.413 | 58.4% | +2.2% | 1.75 | p 0.421/0.413 | 0.348 | **mercado** |
| beisbol_lmp | Total esperado (capa) | 695 | - | +4.5% | 2.91 | sesgo -0.48 | - | +3.7% | 2.23 | sesgo -0.13 | 0.584 | **recalibrado** |
| beisbol_lmp | Over/Under (capa) | 2085 | 59.7% | +7.4% | 5.96 | p 0.496/0.523 | 59.2% | +7.2% | 5.73 | p 0.518/0.523 | 0.483 | **modelo** |
| hockey_liiga | Ganador | 894 | 60.2% | +4.4% | 4.1 | p 0.557/0.557 | 61.4% | +4.1% | 2.33 | p 0.547/0.571 | 0.625 | **modelo** |
| hockey_liiga | Total esperado | 894 | - | +2.3% | 5.32 | sesgo -0.01 | - | +3.9% | 4.85 | sesgo -0.05 | 0.678 | **modelo** |
| hockey_liiga | Goles local esperados | 894 | - | +1.6% | 1.75 | sesgo -0.16 | - | +1.4% | 1.22 | sesgo -0.06 | 0.805 | **mercado** |
| hockey_liiga | Goles visita esperados | 894 | - | +2.5% | 3.66 | sesgo -0.04 | - | +2.7% | 2.75 | sesgo +0.04 | 0.922 | **modelo** |
| hockey_liiga | Goles local O/U | 894 | 65.5% | +3.6% | 4.05 | p 0.340/0.357 | 64.1% | +3.5% | 2.6 | p 0.354/0.370 | 0.93 | **modelo** |
| hockey_liiga | Goles visita O/U | 894 | 57.3% | +2.6% | 2.78 | p 0.502/0.507 | 55.0% | +2.1% | 1.87 | p 0.505/0.481 | 0.759 | **modelo** |
| hockey_liiga | Over/Under (lineas ~promedio) | 2682 | 64.4% | +1.2% | 2.41 | p 0.485/0.500 | 63.0% | +1.0% | 2.25 | p 0.501/0.497 | 0.81 | **modelo** |
| hockey_liiga | Empate a 60 min | 894 | 78.7% | -0.6% | -0.64 | p 0.174/0.213 | 78.2% | -0.4% | -1.06 | p 0.208/0.218 | 0.249 | **mercado** |
| hockey_liiga | Puck line local -1.5 | 894 | 67.6% | +3.7% | 3.98 | p 0.285/0.324 | 64.4% | +4.0% | 2.54 | p 0.323/0.341 | 0.801 | **modelo** |
| hockey_liiga | Puck line visita +1.5 | 894 | 67.6% | +3.7% | 3.98 | p 0.715/0.676 | 64.4% | +4.0% | 2.54 | p 0.677/0.659 | 0.801 | **modelo** |
| hockey_liiga | Total esperado (capa) | 569 | - | +4.1% | 4.12 | sesgo +0.11 | - | +5.6% | 4.23 | sesgo -0.11 | 0.465 | **modelo** |
| hockey_liiga | Over/Under (capa) | 1707 | 63.5% | +2.3% | 2.72 | p 0.520/0.486 | 64.1% | +1.9% | 1.8 | p 0.466/0.480 | 0.622 | **modelo** |
| hockey_ahl | Ganador | 2355 | 56.1% | +2.1% | 3.42 | p 0.510/0.510 | 55.3% | +1.8% | 2.84 | p 0.514/0.510 | 0.502 | **modelo** |
| hockey_ahl | Total esperado | 2355 | - | -0.3% | -1.34 | sesgo +0.03 | - | -0.2% | -1.28 | sesgo +0.01 | 0.088 | **mercado** |
| hockey_ahl | Goles local esperados | 2355 | - | -0.5% | -0.88 | sesgo +0.08 | - | +0.3% | 0.98 | sesgo +0.02 | 0.238 | **mercado** |
| hockey_ahl | Goles visita esperados | 2355 | - | -0.9% | -1.84 | sesgo -0.05 | - | -0.8% | -1.86 | sesgo -0.02 | 0.442 | **mercado** |
| hockey_ahl | Goles local O/U | 2355 | 58.6% | +1.1% | 1.69 | p 0.415/0.401 | 58.7% | +1.0% | 1.73 | p 0.410/0.400 | 0.531 | **mercado** |
| hockey_ahl | Goles visita O/U | 2355 | 59.1% | +1.4% | 2.08 | p 0.560/0.571 | 59.5% | +1.1% | 2.01 | p 0.590/0.586 | 0.603 | **modelo** |
| hockey_ahl | Over/Under (lineas ~promedio) | 7065 | 62.8% | -0.3% | -1.63 | p 0.414/0.398 | 62.6% | -0.3% | -1.34 | p 0.398/0.399 | 0.089 | **mercado** |
| hockey_ahl | Empate a 60 min | 2355 | 77.9% | -1.8% | -3.24 | p 0.161/0.221 | 77.5% | -0.2% | -1.0 | p 0.224/0.225 | 0.949 | **mercado** |
| hockey_ahl | Puck line local -1.5 | 2355 | 69.0% | +1.1% | 1.51 | p 0.304/0.310 | 69.3% | +1.1% | 1.92 | p 0.311/0.306 | 0.449 | **mercado** |
| hockey_ahl | Puck line visita +1.5 | 2355 | 69.0% | +1.1% | 1.51 | p 0.696/0.690 | 69.3% | +1.1% | 1.92 | p 0.689/0.694 | 0.449 | **mercado** |
| hockey_ahl | Total esperado (capa) | 2007 | - | -0.7% | -2.65 | sesgo -0.01 | - | -0.2% | -1.14 | sesgo +0.05 | 0.046 | **mercado** |
| hockey_ahl | Over/Under (capa) | 6021 | 62.7% | -0.2% | -2.68 | p 0.397/0.398 | 62.4% | -0.2% | -0.85 | p 0.398/0.396 | 0.314 | **mercado** |
| hockey_del | Ganador | 524 | 62.6% | +8.2% | 3.79 | p 0.577/0.569 | 61.4% | +4.4% | 1.23 | p 0.550/0.559 | 0.588 | **modelo** |
| hockey_del | Total esperado | 524 | - | -0.8% | -2.0 | sesgo -0.00 | - | -0.5% | -2.02 | sesgo +0.10 | 0.225 | **mercado** |
| hockey_del | Goles local esperados | 524 | - | +1.1% | 0.83 | sesgo -0.06 | - | +0.6% | 0.4 | sesgo +0.03 | 0.848 | **mercado** |
| hockey_del | Goles visita esperados | 524 | - | +3.5% | 2.83 | sesgo +0.07 | - | +2.4% | 1.16 | sesgo +0.12 | 0.763 | **modelo** |
| hockey_del | Goles local O/U | 524 | 55.3% | +0.4% | 0.26 | p 0.417/0.437 | 53.1% | -0.5% | -0.3 | p 0.431/0.444 | 0.408 | **mercado** |
| hockey_del | Goles visita O/U | 524 | 60.1% | +4.8% | 2.98 | p 0.576/0.550 | 60.5% | +3.6% | 1.5 | p 0.573/0.552 | 0.764 | **modelo** |
| hockey_del | Over/Under (lineas ~promedio) | 1572 | 63.9% | -0.9% | -2.28 | p 0.416/0.391 | 63.8% | -0.8% | -2.53 | p 0.403/0.388 | 0.179 | **mercado** |
| hockey_del | Empate a 60 min | 524 | 82.4% | +0.3% | 0.33 | p 0.158/0.176 | 80.9% | -0.8% | -0.71 | p 0.154/0.191 | 0.449 | **mercado** |
| hockey_del | Puck line local -1.5 | 524 | 64.3% | +4.1% | 2.17 | p 0.308/0.366 | 62.0% | +0.3% | 0.08 | p 0.388/0.346 | 0.585 | **mercado** |
| hockey_del | Puck line visita +1.5 | 524 | 64.3% | +4.1% | 2.17 | p 0.692/0.634 | 62.0% | +0.3% | 0.08 | p 0.612/0.654 | 0.585 | **mercado** |
| hockey_del | Total esperado (capa) | 224 | - | +0.8% | 0.68 | sesgo +0.01 | - | - | - | - | - | **mercado** |
| hockey_del | Over/Under (capa) | 672 | 64.6% | +0.3% | 0.35 | p 0.385/0.375 | 64.2% | -3.0% | -3.5 | p 0.411/0.337 | 0.256 | **mercado** |
| beisbol_lvbp | Ganador | 778 | 53.1% | -1.4% | -1.62 | p 0.536/0.559 | 55.6% | -0.8% | -2.54 | p 0.548/0.564 | 0.215 | **mercado** |
| beisbol_lvbp | Total esperado | 778 | - | -0.7% | -0.58 | sesgo -0.61 | - | +1.0% | 0.84 | sesgo -0.35 | 0.026 | **mercado** |
| beisbol_lvbp | Over/Under (lineas ~promedio) | 2334 | 53.9% | +2.5% | 3.42 | p 0.494/0.579 | 57.7% | +6.4% | 7.02 | p 0.552/0.579 | 0.086 | **recalibrado** |
| beisbol_lvbp | Total esperado (motor) | 778 | - | +0.9% | 2.27 | sesgo -1.31 | - | +1.2% | 1.07 | sesgo -0.44 | 0.108 | **mercado** |
| beisbol_lvbp | Over/Under (motor) | 2334 | 53.7% | +2.6% | 7.13 | p 0.476/0.579 | 58.1% | +6.5% | 7.49 | p 0.545/0.579 | 0.531 | **recalibrado** |
| beisbol_lvbp | Carreras local O/U | 778 | 50.5% | +2.7% | 4.42 | p 0.450/0.536 | 52.7% | +4.5% | 3.2 | p 0.507/0.538 | 0.631 | **recalibrado** |
| beisbol_lvbp | Carreras visita O/U | 778 | 49.9% | +0.2% | 0.4 | p 0.458/0.519 | 48.1% | +1.5% | 1.59 | p 0.498/0.515 | 0.109 | **mercado** |
| beisbol_lvbp | Run line local -1.5 | 778 | 60.8% | -0.0% | -0.03 | p 0.407/0.387 | 61.1% | -0.2% | -0.53 | p 0.376/0.389 | 0.463 | **mercado** |
| beisbol_lvbp | Run line visita +1.5 | 778 | 60.8% | -0.0% | -0.03 | p 0.593/0.613 | 61.1% | -0.2% | -0.53 | p 0.624/0.611 | 0.463 | **mercado** |
| beisbol_lvbp | Run line favorito -1.5 | 778 | 60.0% | +0.2% | 0.17 | p 0.421/0.389 | 61.2% | +0.1% | 0.37 | p 0.381/0.388 | 0.602 | **mercado** |
| beisbol_lvbp | Total esperado (capa) | 654 | - | +0.3% | 0.2 | sesgo +0.06 | - | +2.4% | 1.42 | sesgo -0.20 | 0.036 | **mercado** |
| beisbol_lvbp | Over/Under (capa) | 1962 | 57.8% | +6.0% | 4.71 | p 0.583/0.586 | 59.1% | +8.3% | 6.8 | p 0.576/0.595 | 0.512 | **recalibrado** |
| beisbol_lidom | Ganador | 510 | 52.0% | -0.4% | -0.58 | p 0.533/0.529 | 50.3% | -2.0% | -2.13 | p 0.520/0.557 | 0.57 | **mercado** |
| beisbol_lidom | Total esperado | 510 | - | -3.4% | -1.56 | sesgo +0.46 | - | +0.6% | 0.45 | sesgo -0.28 | 0.06 | **mercado** |
| beisbol_lidom | Over/Under (lineas ~promedio) | 1530 | 56.3% | +1.4% | 1.22 | p 0.540/0.545 | 54.7% | -0.6% | -0.64 | p 0.516/0.545 | 0.123 | **mercado** |
| beisbol_lidom | Total esperado (motor) | 510 | - | +0.9% | 1.48 | sesgo -0.77 | - | +0.5% | 0.31 | sesgo -0.12 | 0.068 | **mercado** |
| beisbol_lidom | Over/Under (motor) | 1530 | 53.5% | +0.8% | 2.31 | p 0.475/0.545 | 56.1% | +1.0% | 1.35 | p 0.514/0.545 | 0.132 | **mercado** |
| beisbol_lidom | Carreras local O/U | 510 | 55.5% | +0.4% | 0.86 | p 0.396/0.445 | 52.3% | -0.2% | -0.24 | p 0.406/0.479 | 0.491 | **mercado** |
| beisbol_lidom | Carreras visita O/U | 510 | 48.8% | +0.3% | 0.75 | p 0.463/0.547 | 53.4% | +1.5% | 0.85 | p 0.537/0.523 | 0.073 | **mercado** |
| beisbol_lidom | Run line local -1.5 | 510 | 65.1% | -2.2% | -2.1 | p 0.391/0.347 | 63.7% | -1.1% | -1.45 | p 0.346/0.363 | 0.523 | **mercado** |
| beisbol_lidom | Run line visita +1.5 | 510 | 65.1% | -2.2% | -2.1 | p 0.609/0.653 | 63.7% | -1.1% | -1.45 | p 0.654/0.637 | 0.523 | **mercado** |
| beisbol_lidom | Run line favorito -1.5 | 510 | 64.7% | -1.7% | -1.56 | p 0.398/0.351 | 63.2% | -0.8% | -1.35 | p 0.336/0.368 | 0.571 | **mercado** |
| beisbol_lidom | Total esperado (capa) | 280 | - | +1.3% | 0.79 | sesgo -0.50 | - | +0.4% | 0.08 | sesgo -0.04 | 0.162 | **mercado** |
| beisbol_lidom | Over/Under (capa) | 840 | 55.8% | +3.8% | 3.18 | p 0.512/0.537 | 55.5% | +3.0% | 1.74 | p 0.541/0.555 | 0.289 | **modelo** |
| beisbol_abl | Ganador | 200 | 60.0% | +4.0% | 1.37 | p 0.529/0.500 | - | - | - | - | - | **mercado** |
| beisbol_abl | Total esperado | 200 | - | +1.1% | 0.38 | sesgo -0.16 | - | - | - | - | - | **mercado** |
| beisbol_abl | Over/Under (lineas ~promedio) | 600 | 60.5% | -0.6% | -0.27 | p 0.399/0.380 | 57.0% | -0.9% | -0.74 | p 0.405/0.422 | 0.362 | **mercado** |
| beisbol_abl | Run line local -1.5 | 200 | 61.5% | +4.0% | 1.25 | p 0.386/0.340 | - | - | - | - | - | **mercado** |
| beisbol_abl | Run line visita +1.5 | 200 | 61.5% | +4.0% | 1.25 | p 0.614/0.660 | - | - | - | - | - | **mercado** |
| beisbol_abl | Run line favorito -1.5 | 200 | 48.0% | +2.9% | 1.01 | p 0.446/0.470 | - | - | - | - | - | **mercado** |
| hockey_shl | Ganador | 165 | 64.8% | +5.1% | 1.73 | p 0.573/0.642 | - | - | - | - | - | **mercado** |
| hockey_shl | Total esperado | 165 | - | -0.3% | -0.57 | sesgo +0.10 | - | - | - | - | - | **mercado** |
| hockey_shl | Goles local esperados | 165 | - | +0.5% | 0.23 | sesgo -0.18 | - | - | - | - | - | **mercado** |
| hockey_shl | Goles visita esperados | 165 | - | +1.9% | 0.97 | sesgo +0.30 | - | - | - | - | - | **mercado** |
| hockey_shl | Goles local O/U | 165 | 61.8% | +3.3% | 1.37 | p 0.571/0.600 | - | - | - | - | - | **mercado** |
| hockey_shl | Goles visita O/U | 165 | 59.4% | +0.6% | 0.22 | p 0.517/0.388 | - | - | - | - | - | **mercado** |
| hockey_shl | Over/Under (lineas ~promedio) | 495 | 68.7% | -1.7% | -1.95 | p 0.476/0.424 | 70.2% | +1.3% | 0.86 | p 0.421/0.407 | 0.08 | **mercado** |
| hockey_shl | Empate a 60 min | 165 | 78.8% | -0.8% | -0.78 | p 0.168/0.212 | - | - | - | - | - | **mercado** |
| hockey_shl | Puck line local -1.5 | 165 | 65.5% | +5.0% | 1.58 | p 0.290/0.370 | - | - | - | - | - | **mercado** |
| hockey_shl | Puck line visita +1.5 | 165 | 65.5% | +5.0% | 1.58 | p 0.710/0.630 | - | - | - | - | - | **mercado** |

## Futbol (salida/validacion_futbol.json; z minimo 1.64)

| liga | mercado | n | acierto | skill | z | calibracion | acierto recal | skill recal | z recal | calibracion recal | peso modelo | uso |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bundesliga | 1 | 573 | 66.7% | +14.9% | 6.23 | p 0.449/0.415 | 66.1% | +14.7% | 5.49 | p 0.411/0.415 | 0.9 | **modelo** |
| Bundesliga | 12 | 573 | 75.4% | +0.6% | 0.72 | p 0.765/0.754 | 75.4% | +0.1% | 0.07 | p 0.744/0.754 | 0.566 | **mercado** |
| Bundesliga | 1T_1 | 573 | 66.5% | +7.4% | 3.85 | p 0.365/0.358 | 65.6% | +6.7% | 3.08 | p 0.335/0.358 | 0.863 | **modelo** |
| Bundesliga | 1T_2 | 573 | 71.4% | +5.6% | 3.05 | p 0.270/0.284 | 70.7% | +5.1% | 1.85 | p 0.308/0.284 | 0.801 | **modelo** |
| Bundesliga | 1T_X | 573 | 64.0% | +0.3% | 0.35 | p 0.365/0.358 | 64.2% | -0.8% | -1.71 | p 0.357/0.358 | 0.463 | **mercado** |
| Bundesliga | 1T_over_0.5 | 573 | 77.5% | +0.4% | 0.34 | p 0.763/0.775 | 77.5% | -0.1% | -0.21 | p 0.771/0.775 | 0.473 | **mercado** |
| Bundesliga | 1T_over_1.5 | 573 | 56.7% | +2.7% | 2.24 | p 0.428/0.429 | 56.9% | +2.1% | 1.88 | p 0.427/0.429 | 0.696 | **modelo** |
| Bundesliga | 1X | 573 | 68.2% | +10.0% | 4.0 | p 0.684/0.661 | 68.1% | +9.2% | 3.22 | p 0.665/0.661 | 0.731 | **modelo** |
| Bundesliga | 2 | 573 | 68.2% | +10.0% | 4.0 | p 0.316/0.339 | 68.1% | +9.2% | 3.22 | p 0.335/0.339 | 0.731 | **modelo** |
| Bundesliga | X | 573 | 75.4% | +0.6% | 0.72 | p 0.235/0.246 | 75.4% | +0.1% | 0.07 | p 0.256/0.246 | 0.566 | **mercado** |
| Bundesliga | X2 | 573 | 66.7% | +14.9% | 6.23 | p 0.551/0.585 | 66.1% | +14.7% | 5.49 | p 0.589/0.585 | 0.9 | **modelo** |
| Bundesliga | aa_no | 573 | 58.5% | -0.4% | -0.37 | p 0.408/0.400 | 59.9% | -0.2% | -0.2 | p 0.411/0.400 | 0.468 | **mercado** |
| Bundesliga | aa_si | 573 | 58.5% | -0.4% | -0.37 | p 0.592/0.600 | 59.9% | -0.2% | -0.2 | p 0.589/0.600 | 0.468 | **mercado** |
| Bundesliga | corners_over_10.5 | 573 | 59.2% | +0.6% | 0.48 | p 0.374/0.408 | 59.0% | +0.9% | 1.08 | p 0.410/0.408 | 0.503 | **mercado** |
| Bundesliga | corners_over_11.5 | 573 | 68.2% | +0.1% | 0.09 | p 0.267/0.319 | 68.1% | +0.7% | 1.07 | p 0.303/0.319 | 0.364 | **mercado** |
| Bundesliga | corners_over_8.5 | 573 | 62.3% | -0.3% | -0.22 | p 0.622/0.625 | 62.5% | +0.2% | 0.38 | p 0.622/0.625 | 0.469 | **mercado** |
| Bundesliga | corners_over_9.5 | 573 | 54.6% | +0.2% | 0.17 | p 0.495/0.532 | 53.2% | +0.8% | 1.14 | p 0.527/0.532 | 0.491 | **mercado** |
| Bundesliga | corners_under_10.5 | 573 | 59.2% | +0.6% | 0.48 | p 0.626/0.592 | 59.0% | +0.9% | 1.08 | p 0.590/0.592 | 0.503 | **mercado** |
| Bundesliga | corners_under_11.5 | 573 | 68.2% | +0.1% | 0.09 | p 0.733/0.681 | 68.1% | +0.7% | 1.07 | p 0.697/0.681 | 0.364 | **mercado** |
| Bundesliga | corners_under_8.5 | 573 | 62.3% | -0.3% | -0.22 | p 0.378/0.375 | 62.5% | +0.2% | 0.38 | p 0.378/0.375 | 0.469 | **mercado** |
| Bundesliga | corners_under_9.5 | 573 | 54.6% | +0.2% | 0.17 | p 0.505/0.468 | 53.2% | +0.8% | 1.14 | p 0.473/0.468 | 0.491 | **mercado** |
| Bundesliga | local_gana_por_2 | 573 | 75.9% | +11.4% | 4.15 | p 0.262/0.253 | 76.3% | +10.8% | 3.69 | p 0.249/0.253 | 0.81 | **modelo** |
| Bundesliga | over_1.5 | 573 | 82.0% | -0.1% | -0.09 | p 0.819/0.820 | 82.0% | +0.4% | 0.37 | p 0.824/0.820 | 0.368 | **mercado** |
| Bundesliga | over_2.5 | 573 | 63.2% | +2.1% | 1.24 | p 0.600/0.634 | 63.0% | +2.2% | 1.53 | p 0.605/0.634 | 0.418 | **mercado** |
| Bundesliga | over_3.5 | 573 | 58.6% | +3.4% | 2.07 | p 0.384/0.442 | 58.1% | +3.2% | 2.19 | p 0.410/0.442 | 0.413 | **recalibrado** |
| Bundesliga | tarjetas_over_2.5 | 573 | 72.3% | -1.1% | -0.75 | p 0.775/0.724 | 72.4% | +0.1% | 0.13 | p 0.746/0.724 | 0.925 | **mercado** |
| Bundesliga | tarjetas_over_3.5 | 573 | 54.3% | -1.0% | -0.63 | p 0.591/0.536 | 55.5% | +0.3% | 0.32 | p 0.576/0.536 | 0.892 | **mercado** |
| Bundesliga | tarjetas_over_4.5 | 573 | 64.0% | -0.5% | -0.29 | p 0.402/0.344 | 66.1% | +0.7% | 0.79 | p 0.398/0.344 | 0.362 | **mercado** |
| Bundesliga | tarjetas_over_5.5 | 573 | 80.5% | -0.3% | -0.18 | p 0.245/0.195 | 80.5% | +0.4% | 0.45 | p 0.250/0.195 | 0.407 | **mercado** |
| Bundesliga | tarjetas_under_2.5 | 573 | 72.3% | -1.1% | -0.75 | p 0.225/0.276 | 72.4% | +0.1% | 0.13 | p 0.254/0.276 | 0.925 | **mercado** |
| Bundesliga | tarjetas_under_3.5 | 573 | 54.3% | -1.0% | -0.63 | p 0.409/0.464 | 55.5% | +0.3% | 0.32 | p 0.424/0.464 | 0.892 | **mercado** |
| Bundesliga | tarjetas_under_4.5 | 573 | 64.0% | -0.5% | -0.29 | p 0.598/0.656 | 66.1% | +0.7% | 0.79 | p 0.602/0.656 | 0.362 | **mercado** |
| Bundesliga | tarjetas_under_5.5 | 573 | 80.5% | -0.3% | -0.18 | p 0.755/0.805 | 80.5% | +0.4% | 0.45 | p 0.750/0.805 | 0.407 | **mercado** |
| Bundesliga | under_1.5 | 573 | 82.0% | -0.1% | -0.09 | p 0.181/0.180 | 82.0% | +0.4% | 0.37 | p 0.176/0.180 | 0.368 | **mercado** |
| Bundesliga | under_2.5 | 573 | 63.2% | +2.1% | 1.24 | p 0.400/0.366 | 63.0% | +2.2% | 1.53 | p 0.395/0.366 | 0.418 | **mercado** |
| Bundesliga | under_3.5 | 573 | 58.6% | +3.4% | 2.07 | p 0.616/0.558 | 58.1% | +3.2% | 2.19 | p 0.590/0.558 | 0.413 | **recalibrado** |
| Bundesliga | visita_gana_por_2 | 573 | 84.5% | +6.5% | 2.24 | p 0.156/0.157 | 84.1% | +5.8% | 1.91 | p 0.170/0.157 | 0.618 | **modelo** |
| LaLiga | 1 | 716 | 67.3% | +14.3% | 7.03 | p 0.437/0.454 | 64.2% | +14.2% | 5.84 | p 0.462/0.454 | 0.746 | **modelo** |
| LaLiga | 12 | 716 | 75.4% | +3.1% | 4.71 | p 0.740/0.754 | 75.4% | +3.5% | 4.01 | p 0.751/0.754 | 0.772 | **modelo** |
| LaLiga | 1T_1 | 716 | 68.3% | +6.9% | 4.14 | p 0.340/0.342 | 68.6% | +6.5% | 3.88 | p 0.349/0.342 | 0.74 | **modelo** |
| LaLiga | 1T_2 | 716 | 77.9% | +3.5% | 1.85 | p 0.244/0.221 | 77.9% | +3.0% | 1.85 | p 0.228/0.221 | 0.658 | **modelo** |
| LaLiga | 1T_X | 716 | 56.7% | +1.1% | 1.37 | p 0.416/0.437 | 55.3% | +0.9% | 1.03 | p 0.423/0.437 | 0.756 | **mercado** |
| LaLiga | 1T_over_0.5 | 716 | 67.6% | +1.6% | 1.58 | p 0.690/0.676 | 67.6% | +0.8% | 0.8 | p 0.698/0.676 | 0.925 | **mercado** |
| LaLiga | 1T_over_1.5 | 716 | 67.0% | +3.4% | 2.79 | p 0.333/0.332 | 66.8% | +2.9% | 2.02 | p 0.333/0.332 | 0.654 | **modelo** |
| LaLiga | 1X | 716 | 72.3% | +11.9% | 5.25 | p 0.698/0.700 | 72.1% | +11.6% | 4.87 | p 0.712/0.700 | 0.627 | **modelo** |
| LaLiga | 2 | 716 | 72.3% | +11.9% | 5.25 | p 0.302/0.300 | 72.1% | +11.6% | 4.87 | p 0.288/0.300 | 0.627 | **modelo** |
| LaLiga | X | 716 | 75.4% | +3.1% | 4.71 | p 0.260/0.246 | 75.4% | +3.5% | 4.01 | p 0.249/0.246 | 0.772 | **modelo** |
| LaLiga | X2 | 716 | 67.3% | +14.3% | 7.03 | p 0.563/0.546 | 64.2% | +14.2% | 5.84 | p 0.538/0.546 | 0.746 | **modelo** |
| LaLiga | aa_no | 716 | 54.6% | +1.5% | 1.4 | p 0.488/0.434 | 58.0% | +2.0% | 1.8 | p 0.445/0.434 | 0.631 | **recalibrado** |
| LaLiga | aa_si | 716 | 54.6% | +1.5% | 1.4 | p 0.512/0.566 | 58.0% | +2.0% | 1.8 | p 0.555/0.566 | 0.631 | **recalibrado** |
| LaLiga | corners_over_10.5 | 716 | 62.4% | +1.3% | 1.05 | p 0.359/0.385 | 61.9% | +1.5% | 2.23 | p 0.371/0.385 | 0.539 | **mercado** |
| LaLiga | corners_over_11.5 | 716 | 71.2% | +0.9% | 0.77 | p 0.255/0.288 | 71.2% | +1.5% | 1.97 | p 0.269/0.288 | 0.431 | **recalibrado** |
| LaLiga | corners_over_8.5 | 716 | 60.8% | +2.8% | 2.22 | p 0.607/0.594 | 60.9% | +2.5% | 2.91 | p 0.591/0.594 | 0.617 | **modelo** |
| LaLiga | corners_over_9.5 | 716 | 55.4% | +2.6% | 2.02 | p 0.480/0.480 | 55.0% | +2.3% | 2.66 | p 0.473/0.480 | 0.612 | **modelo** |
| LaLiga | corners_under_10.5 | 716 | 62.4% | +1.3% | 1.05 | p 0.641/0.615 | 61.9% | +1.5% | 2.23 | p 0.629/0.615 | 0.539 | **mercado** |
| LaLiga | corners_under_11.5 | 716 | 71.2% | +0.9% | 0.77 | p 0.745/0.712 | 71.2% | +1.5% | 1.97 | p 0.731/0.712 | 0.431 | **recalibrado** |
| LaLiga | corners_under_8.5 | 716 | 60.8% | +2.8% | 2.22 | p 0.393/0.406 | 60.9% | +2.5% | 2.91 | p 0.409/0.406 | 0.617 | **modelo** |
| LaLiga | corners_under_9.5 | 716 | 55.4% | +2.6% | 2.02 | p 0.520/0.520 | 55.0% | +2.3% | 2.66 | p 0.527/0.520 | 0.612 | **modelo** |
| LaLiga | local_gana_por_2 | 716 | 81.8% | +13.6% | 4.41 | p 0.240/0.203 | 81.7% | +14.3% | 4.69 | p 0.202/0.203 | 0.711 | **modelo** |
| LaLiga | over_1.5 | 716 | 76.3% | +3.9% | 2.82 | p 0.748/0.763 | 76.1% | +3.5% | 2.68 | p 0.757/0.763 | 0.611 | **modelo** |
| LaLiga | over_2.5 | 716 | 55.9% | +3.2% | 1.98 | p 0.499/0.514 | 55.6% | +2.8% | 1.92 | p 0.510/0.514 | 0.487 | **modelo** |
| LaLiga | over_3.5 | 716 | 74.7% | +2.8% | 1.44 | p 0.287/0.264 | 73.3% | +2.3% | 1.35 | p 0.273/0.264 | 0.565 | **mercado** |
| LaLiga | tarjetas_over_2.5 | 716 | 80.7% | -0.6% | -0.7 | p 0.869/0.807 | 80.7% | +0.9% | 0.9 | p 0.799/0.807 | 0.762 | **mercado** |
| LaLiga | tarjetas_over_3.5 | 716 | 65.4% | +0.3% | 0.28 | p 0.729/0.654 | 65.4% | +2.0% | 1.8 | p 0.651/0.654 | 0.929 | **recalibrado** |
| LaLiga | tarjetas_over_4.5 | 716 | 51.3% | +1.3% | 1.0 | p 0.556/0.471 | 55.0% | +3.5% | 2.56 | p 0.471/0.471 | 0.757 | **recalibrado** |
| LaLiga | tarjetas_over_5.5 | 716 | 67.3% | +0.9% | 0.58 | p 0.386/0.318 | 68.2% | +3.0% | 2.24 | p 0.318/0.318 | 0.93 | **recalibrado** |
| LaLiga | tarjetas_under_2.5 | 716 | 80.7% | -0.6% | -0.7 | p 0.131/0.193 | 80.7% | +0.9% | 0.9 | p 0.201/0.193 | 0.762 | **mercado** |
| LaLiga | tarjetas_under_3.5 | 716 | 65.4% | +0.3% | 0.28 | p 0.271/0.346 | 65.4% | +2.0% | 1.8 | p 0.349/0.346 | 0.929 | **recalibrado** |
| LaLiga | tarjetas_under_4.5 | 716 | 51.3% | +1.3% | 1.0 | p 0.444/0.529 | 55.0% | +3.5% | 2.56 | p 0.529/0.529 | 0.757 | **recalibrado** |
| LaLiga | tarjetas_under_5.5 | 716 | 67.3% | +0.9% | 0.58 | p 0.614/0.682 | 68.2% | +3.0% | 2.24 | p 0.682/0.682 | 0.93 | **recalibrado** |
| LaLiga | under_1.5 | 716 | 76.3% | +3.9% | 2.82 | p 0.252/0.237 | 76.1% | +3.5% | 2.68 | p 0.243/0.237 | 0.611 | **modelo** |
| LaLiga | under_2.5 | 716 | 55.9% | +3.2% | 1.98 | p 0.501/0.486 | 55.6% | +2.8% | 1.92 | p 0.490/0.486 | 0.487 | **modelo** |
| LaLiga | under_3.5 | 716 | 74.7% | +2.8% | 1.44 | p 0.713/0.736 | 73.3% | +2.3% | 1.35 | p 0.727/0.736 | 0.565 | **mercado** |
| LaLiga | visita_gana_por_2 | 716 | 88.1% | +8.9% | 2.76 | p 0.135/0.119 | 88.1% | +8.7% | 3.16 | p 0.114/0.119 | 0.681 | **modelo** |
| LigaMX | 1 | 664 | 62.7% | +9.6% | 4.71 | p 0.442/0.453 | 63.0% | +9.2% | 3.74 | p 0.474/0.453 | 0.735 | **modelo** |
| LigaMX | 12 | 664 | 75.3% | +1.1% | 1.97 | p 0.750/0.753 | 75.3% | +0.8% | 0.98 | p 0.761/0.753 | 0.809 | **modelo** |
| LigaMX | 1X | 664 | 70.6% | +8.0% | 3.66 | p 0.692/0.700 | 71.1% | +7.6% | 3.44 | p 0.713/0.700 | 0.581 | **modelo** |
| LigaMX | 2 | 664 | 70.6% | +8.0% | 3.66 | p 0.308/0.300 | 71.1% | +7.6% | 3.44 | p 0.287/0.300 | 0.581 | **modelo** |
| LigaMX | X | 664 | 75.3% | +1.1% | 1.97 | p 0.250/0.247 | 75.3% | +0.8% | 0.98 | p 0.239/0.247 | 0.809 | **modelo** |
| LigaMX | X2 | 664 | 62.7% | +9.6% | 4.71 | p 0.558/0.547 | 63.0% | +9.2% | 3.74 | p 0.526/0.547 | 0.735 | **modelo** |
| LigaMX | aa_no | 664 | 58.4% | -0.7% | -0.8 | p 0.437/0.410 | 59.0% | +0.2% | 0.52 | p 0.432/0.410 | 0.151 | **mercado** |
| LigaMX | aa_si | 664 | 58.4% | -0.7% | -0.8 | p 0.563/0.590 | 59.0% | +0.2% | 0.52 | p 0.568/0.590 | 0.151 | **mercado** |
| LigaMX | corners_over_10.5 | 664 | 58.3% | -9.0% | -4.43 | p 0.313/0.408 | 59.2% | +0.4% | 0.69 | p 0.379/0.408 | 0.004 | **mercado** |
| LigaMX | corners_over_11.5 | 664 | 71.2% | -5.8% | -3.07 | p 0.218/0.286 | 71.4% | -0.1% | -0.22 | p 0.276/0.286 | 0.053 | **mercado** |
| LigaMX | corners_over_8.5 | 664 | 57.4% | -7.8% | -3.37 | p 0.549/0.640 | 63.1% | +1.5% | 1.87 | p 0.606/0.640 | 0.072 | **mercado** |
| LigaMX | corners_over_9.5 | 664 | 48.9% | -8.5% | -3.82 | p 0.426/0.515 | 50.9% | +0.5% | 0.69 | p 0.491/0.515 | 0.041 | **mercado** |
| LigaMX | corners_under_10.5 | 664 | 58.3% | -9.0% | -4.43 | p 0.687/0.592 | 59.2% | +0.4% | 0.69 | p 0.621/0.592 | 0.004 | **mercado** |
| LigaMX | corners_under_11.5 | 664 | 71.2% | -5.8% | -3.07 | p 0.782/0.714 | 71.4% | -0.1% | -0.22 | p 0.724/0.714 | 0.053 | **mercado** |
| LigaMX | corners_under_8.5 | 664 | 57.4% | -7.8% | -3.37 | p 0.451/0.360 | 63.1% | +1.5% | 1.87 | p 0.394/0.360 | 0.072 | **mercado** |
| LigaMX | corners_under_9.5 | 664 | 48.9% | -8.5% | -3.82 | p 0.574/0.485 | 50.9% | +0.5% | 0.69 | p 0.509/0.485 | 0.041 | **mercado** |
| LigaMX | local_gana_por_2 | 664 | 77.9% | +7.9% | 3.17 | p 0.247/0.221 | 78.0% | +7.4% | 2.96 | p 0.234/0.221 | 0.771 | **modelo** |
| LigaMX | over_1.5 | 664 | 78.0% | -0.2% | -0.15 | p 0.791/0.780 | 78.0% | +0.5% | 0.7 | p 0.779/0.780 | 0.118 | **mercado** |
| LigaMX | over_2.5 | 664 | 53.0% | +0.7% | 0.55 | p 0.552/0.551 | 55.4% | +0.9% | 0.94 | p 0.559/0.551 | 0.735 | **mercado** |
| LigaMX | over_3.5 | 664 | 67.5% | +0.6% | 0.43 | p 0.332/0.324 | 67.6% | +0.8% | 1.02 | p 0.318/0.324 | 0.381 | **mercado** |
| LigaMX | tarjetas_over_2.5 | 664 | 81.6% | -0.7% | -0.54 | p 0.788/0.816 | 81.6% | -0.2% | -0.27 | p 0.777/0.816 | 0.201 | **mercado** |
| LigaMX | tarjetas_over_3.5 | 664 | 61.9% | -3.7% | -2.72 | p 0.606/0.673 | 67.3% | -0.7% | -0.9 | p 0.641/0.673 | 0.094 | **mercado** |
| LigaMX | tarjetas_over_4.5 | 664 | 49.8% | -5.0% | -3.46 | p 0.416/0.488 | 48.2% | -0.8% | -1.5 | p 0.473/0.488 | 0.111 | **mercado** |
| LigaMX | tarjetas_over_5.5 | 664 | 68.7% | -4.2% | -3.0 | p 0.256/0.313 | 68.7% | -0.7% | -2.25 | p 0.303/0.313 | 0.108 | **mercado** |
| LigaMX | tarjetas_under_2.5 | 664 | 81.6% | -0.7% | -0.54 | p 0.212/0.184 | 81.6% | -0.2% | -0.27 | p 0.223/0.184 | 0.201 | **mercado** |
| LigaMX | tarjetas_under_3.5 | 664 | 61.9% | -3.7% | -2.72 | p 0.394/0.327 | 67.3% | -0.7% | -0.9 | p 0.359/0.327 | 0.094 | **mercado** |
| LigaMX | tarjetas_under_4.5 | 664 | 49.8% | -5.0% | -3.46 | p 0.584/0.512 | 48.2% | -0.8% | -1.5 | p 0.527/0.512 | 0.111 | **mercado** |
| LigaMX | tarjetas_under_5.5 | 664 | 68.7% | -4.2% | -3.0 | p 0.744/0.687 | 68.7% | -0.7% | -2.25 | p 0.697/0.687 | 0.108 | **mercado** |
| LigaMX | under_1.5 | 664 | 78.0% | -0.2% | -0.15 | p 0.209/0.220 | 78.0% | +0.5% | 0.7 | p 0.221/0.220 | 0.118 | **mercado** |
| LigaMX | under_2.5 | 664 | 53.0% | +0.7% | 0.55 | p 0.448/0.449 | 55.4% | +0.9% | 0.94 | p 0.441/0.449 | 0.735 | **mercado** |
| LigaMX | under_3.5 | 664 | 67.5% | +0.6% | 0.43 | p 0.668/0.676 | 67.6% | +0.8% | 1.02 | p 0.682/0.676 | 0.381 | **mercado** |
| LigaMX | visita_gana_por_2 | 664 | 88.7% | +5.5% | 2.1 | p 0.141/0.113 | 88.7% | +5.9% | 2.63 | p 0.114/0.113 | 0.705 | **modelo** |
| Ligue1 | 1 | 580 | 61.6% | +10.3% | 4.47 | p 0.429/0.457 | 59.7% | +10.0% | 3.94 | p 0.453/0.457 | 0.681 | **modelo** |
| Ligue1 | 12 | 580 | 78.3% | +1.0% | 1.62 | p 0.751/0.783 | 78.3% | +0.9% | 1.14 | p 0.783/0.783 | 0.761 | **mercado** |
| Ligue1 | 1T_1 | 580 | 67.9% | +3.6% | 2.02 | p 0.338/0.328 | 67.2% | +2.9% | 1.56 | p 0.335/0.328 | 0.655 | **modelo** |
| Ligue1 | 1T_2 | 580 | 71.6% | +5.6% | 3.19 | p 0.271/0.288 | 70.3% | +5.3% | 2.62 | p 0.283/0.288 | 0.71 | **modelo** |
| Ligue1 | 1T_X | 580 | 61.6% | -0.5% | -0.75 | p 0.392/0.384 | 61.6% | -0.5% | -1.45 | p 0.387/0.384 | 0.493 | **mercado** |
| Ligue1 | 1T_over_0.5 | 580 | 71.7% | -1.1% | -1.45 | p 0.726/0.717 | 71.7% | -0.6% | -1.77 | p 0.722/0.717 | 0.147 | **mercado** |
| Ligue1 | 1T_over_1.5 | 580 | 66.0% | -0.8% | -0.76 | p 0.375/0.333 | 66.7% | -0.6% | -1.11 | p 0.361/0.333 | 0.498 | **mercado** |
| Ligue1 | 1X | 580 | 71.4% | +11.4% | 4.68 | p 0.677/0.674 | 71.9% | +10.9% | 4.05 | p 0.667/0.674 | 0.717 | **modelo** |
| Ligue1 | 2 | 580 | 71.4% | +11.4% | 4.68 | p 0.323/0.326 | 71.9% | +10.9% | 4.05 | p 0.333/0.326 | 0.717 | **modelo** |
| Ligue1 | X | 580 | 78.3% | +1.0% | 1.62 | p 0.249/0.217 | 78.3% | +0.9% | 1.14 | p 0.217/0.217 | 0.761 | **mercado** |
| Ligue1 | X2 | 580 | 61.6% | +10.3% | 4.47 | p 0.571/0.543 | 59.7% | +10.0% | 3.94 | p 0.547/0.543 | 0.681 | **modelo** |
| Ligue1 | aa_no | 580 | 54.1% | +0.1% | 0.13 | p 0.444/0.457 | 53.8% | -0.4% | -1.25 | p 0.455/0.457 | 0.448 | **mercado** |
| Ligue1 | aa_si | 580 | 54.1% | +0.1% | 0.13 | p 0.556/0.543 | 53.8% | -0.4% | -1.25 | p 0.545/0.543 | 0.448 | **mercado** |
| Ligue1 | corners_over_10.5 | 580 | 64.5% | -0.8% | -0.8 | p 0.348/0.355 | 64.5% | -0.4% | -1.82 | p 0.341/0.355 | 0.356 | **mercado** |
| Ligue1 | corners_over_11.5 | 580 | 74.8% | -0.0% | -0.0 | p 0.243/0.252 | 74.8% | -0.2% | -0.38 | p 0.244/0.252 | 0.479 | **mercado** |
| Ligue1 | corners_over_8.5 | 580 | 58.6% | -0.4% | -0.42 | p 0.599/0.590 | 59.0% | -0.5% | -0.97 | p 0.567/0.590 | 0.464 | **mercado** |
| Ligue1 | corners_over_9.5 | 580 | 52.6% | -0.5% | -0.54 | p 0.469/0.469 | 53.1% | -0.4% | -1.03 | p 0.444/0.469 | 0.457 | **mercado** |
| Ligue1 | corners_under_10.5 | 580 | 64.5% | -0.8% | -0.8 | p 0.652/0.645 | 64.5% | -0.4% | -1.82 | p 0.659/0.645 | 0.356 | **mercado** |
| Ligue1 | corners_under_11.5 | 580 | 74.8% | -0.0% | -0.0 | p 0.757/0.748 | 74.8% | -0.2% | -0.38 | p 0.756/0.748 | 0.479 | **mercado** |
| Ligue1 | corners_under_8.5 | 580 | 58.6% | -0.4% | -0.42 | p 0.401/0.410 | 59.0% | -0.5% | -0.97 | p 0.433/0.410 | 0.464 | **mercado** |
| Ligue1 | corners_under_9.5 | 580 | 52.6% | -0.5% | -0.54 | p 0.531/0.531 | 53.1% | -0.4% | -1.03 | p 0.556/0.531 | 0.457 | **mercado** |
| Ligue1 | local_gana_por_2 | 580 | 76.2% | +5.7% | 2.17 | p 0.233/0.238 | 76.0% | +5.2% | 1.96 | p 0.249/0.238 | 0.732 | **modelo** |
| Ligue1 | over_1.5 | 580 | 76.2% | -0.7% | -0.66 | p 0.788/0.762 | 76.2% | -0.5% | -0.74 | p 0.784/0.762 | 0.45 | **mercado** |
| Ligue1 | over_2.5 | 580 | 57.1% | +1.3% | 0.99 | p 0.549/0.536 | 54.3% | +0.9% | 1.05 | p 0.558/0.536 | 0.709 | **mercado** |
| Ligue1 | over_3.5 | 580 | 65.2% | +1.1% | 0.78 | p 0.330/0.333 | 65.5% | +1.2% | 0.96 | p 0.341/0.333 | 0.749 | **mercado** |
| Ligue1 | tarjetas_over_2.5 | 580 | 75.5% | +1.5% | 1.16 | p 0.741/0.755 | 75.5% | +0.9% | 1.15 | p 0.763/0.755 | 0.832 | **mercado** |
| Ligue1 | tarjetas_over_3.5 | 580 | 56.6% | +0.3% | 0.25 | p 0.543/0.553 | 55.3% | +0.2% | 0.44 | p 0.566/0.553 | 0.637 | **mercado** |
| Ligue1 | tarjetas_over_4.5 | 580 | 64.3% | +0.5% | 0.4 | p 0.352/0.350 | 65.2% | +0.8% | 0.94 | p 0.371/0.350 | 0.545 | **mercado** |
| Ligue1 | tarjetas_over_5.5 | 580 | 82.1% | +0.5% | 0.4 | p 0.203/0.179 | 82.1% | +0.9% | 1.13 | p 0.194/0.179 | 0.527 | **mercado** |
| Ligue1 | tarjetas_under_2.5 | 580 | 75.5% | +1.5% | 1.16 | p 0.259/0.245 | 75.5% | +0.9% | 1.15 | p 0.237/0.245 | 0.832 | **mercado** |
| Ligue1 | tarjetas_under_3.5 | 580 | 56.6% | +0.3% | 0.25 | p 0.457/0.447 | 55.3% | +0.2% | 0.44 | p 0.434/0.447 | 0.637 | **mercado** |
| Ligue1 | tarjetas_under_4.5 | 580 | 64.3% | +0.5% | 0.4 | p 0.648/0.650 | 65.2% | +0.8% | 0.94 | p 0.629/0.650 | 0.545 | **mercado** |
| Ligue1 | tarjetas_under_5.5 | 580 | 82.1% | +0.5% | 0.4 | p 0.797/0.821 | 82.1% | +0.9% | 1.13 | p 0.806/0.821 | 0.527 | **mercado** |
| Ligue1 | under_1.5 | 580 | 76.2% | -0.7% | -0.66 | p 0.212/0.238 | 76.2% | -0.5% | -0.74 | p 0.216/0.238 | 0.45 | **mercado** |
| Ligue1 | under_2.5 | 580 | 57.1% | +1.3% | 0.99 | p 0.451/0.464 | 54.3% | +0.9% | 1.05 | p 0.442/0.464 | 0.709 | **mercado** |
| Ligue1 | under_3.5 | 580 | 65.2% | +1.1% | 0.78 | p 0.670/0.667 | 65.5% | +1.2% | 0.96 | p 0.659/0.667 | 0.749 | **mercado** |
| Ligue1 | visita_gana_por_2 | 580 | 83.8% | +8.3% | 3.01 | p 0.159/0.160 | 83.6% | +7.0% | 2.0 | p 0.178/0.160 | 0.82 | **modelo** |
| MLS | 1 | 1068 | 58.9% | +4.6% | 3.6 | p 0.465/0.456 | 59.7% | +4.4% | 3.38 | p 0.451/0.456 | 0.677 | **modelo** |
| MLS | 12 | 1068 | 75.2% | +0.7% | 1.61 | p 0.758/0.752 | 75.2% | +0.4% | 0.87 | p 0.756/0.752 | 0.731 | **mercado** |
| MLS | 1X | 1068 | 70.6% | +2.9% | 2.12 | p 0.707/0.704 | 70.5% | +2.5% | 2.04 | p 0.695/0.704 | 0.792 | **modelo** |
| MLS | 2 | 1068 | 70.6% | +2.9% | 2.12 | p 0.293/0.296 | 70.5% | +2.5% | 2.04 | p 0.305/0.296 | 0.792 | **modelo** |
| MLS | X | 1068 | 75.2% | +0.7% | 1.61 | p 0.242/0.248 | 75.2% | +0.4% | 0.87 | p 0.244/0.248 | 0.731 | **mercado** |
| MLS | X2 | 1068 | 58.9% | +4.6% | 3.6 | p 0.535/0.544 | 59.7% | +4.4% | 3.38 | p 0.549/0.544 | 0.677 | **modelo** |
| MLS | aa_no | 1068 | 61.8% | +0.5% | 0.8 | p 0.396/0.385 | 61.3% | +0.3% | 0.57 | p 0.382/0.385 | 0.491 | **mercado** |
| MLS | aa_si | 1068 | 61.8% | +0.5% | 0.8 | p 0.604/0.615 | 61.3% | +0.3% | 0.57 | p 0.618/0.615 | 0.491 | **mercado** |
| MLS | corners_over_10.5 | 1068 | 58.9% | +0.4% | 0.34 | p 0.369/0.403 | 59.3% | +1.5% | 1.76 | p 0.386/0.403 | 0.376 | **recalibrado** |
| MLS | corners_over_11.5 | 1068 | 69.1% | -0.9% | -0.78 | p 0.264/0.309 | 69.1% | +1.0% | 1.4 | p 0.294/0.309 | 0.273 | **mercado** |
| MLS | corners_over_8.5 | 1068 | 58.9% | -1.6% | -1.29 | p 0.614/0.620 | 62.0% | -0.1% | -0.24 | p 0.621/0.620 | 0.38 | **mercado** |
| MLS | corners_over_9.5 | 1068 | 54.2% | -1.2% | -0.95 | p 0.489/0.515 | 54.6% | +0.5% | 0.79 | p 0.507/0.515 | 0.257 | **mercado** |
| MLS | corners_under_10.5 | 1068 | 58.9% | +0.4% | 0.34 | p 0.631/0.597 | 59.3% | +1.5% | 1.76 | p 0.614/0.597 | 0.376 | **recalibrado** |
| MLS | corners_under_11.5 | 1068 | 69.1% | -0.9% | -0.78 | p 0.736/0.691 | 69.1% | +1.0% | 1.4 | p 0.706/0.691 | 0.273 | **mercado** |
| MLS | corners_under_8.5 | 1068 | 58.9% | -1.6% | -1.29 | p 0.386/0.380 | 62.0% | -0.1% | -0.24 | p 0.379/0.380 | 0.38 | **mercado** |
| MLS | corners_under_9.5 | 1068 | 54.2% | -1.2% | -0.95 | p 0.511/0.485 | 54.6% | +0.5% | 0.79 | p 0.493/0.485 | 0.257 | **mercado** |
| MLS | local_gana_por_2 | 1068 | 76.3% | +4.1% | 2.61 | p 0.275/0.236 | 76.7% | +4.6% | 3.53 | p 0.239/0.236 | 0.714 | **modelo** |
| MLS | over_1.5 | 1068 | 80.3% | +0.5% | 0.62 | p 0.821/0.803 | 80.3% | +0.4% | 0.73 | p 0.806/0.803 | 0.513 | **mercado** |
| MLS | over_2.5 | 1068 | 59.9% | +1.8% | 1.99 | p 0.598/0.613 | 60.8% | +1.6% | 1.84 | p 0.616/0.613 | 0.532 | **modelo** |
| MLS | over_3.5 | 1068 | 62.2% | +1.8% | 1.61 | p 0.378/0.384 | 61.5% | +1.8% | 2.05 | p 0.382/0.384 | 0.607 | **mercado** |
| MLS | tarjetas_over_2.5 | 1068 | 78.2% | +1.3% | 1.85 | p 0.776/0.782 | 78.2% | +0.9% | 1.49 | p 0.788/0.782 | 0.742 | **modelo** |
| MLS | tarjetas_over_3.5 | 1068 | 61.0% | +1.1% | 1.37 | p 0.589/0.610 | 61.2% | +0.8% | 1.31 | p 0.616/0.610 | 0.514 | **mercado** |
| MLS | tarjetas_over_4.5 | 1068 | 59.2% | +1.1% | 1.44 | p 0.396/0.417 | 57.8% | +0.9% | 1.35 | p 0.428/0.417 | 0.664 | **mercado** |
| MLS | tarjetas_over_5.5 | 1068 | 75.7% | +0.3% | 0.43 | p 0.237/0.243 | 75.7% | +0.2% | 0.43 | p 0.245/0.243 | 0.551 | **mercado** |
| MLS | tarjetas_under_2.5 | 1068 | 78.2% | +1.3% | 1.85 | p 0.224/0.218 | 78.2% | +0.9% | 1.49 | p 0.212/0.218 | 0.742 | **modelo** |
| MLS | tarjetas_under_3.5 | 1068 | 61.0% | +1.1% | 1.37 | p 0.411/0.390 | 61.2% | +0.8% | 1.31 | p 0.384/0.390 | 0.514 | **mercado** |
| MLS | tarjetas_under_4.5 | 1068 | 59.2% | +1.1% | 1.44 | p 0.604/0.583 | 57.8% | +0.9% | 1.35 | p 0.572/0.583 | 0.664 | **mercado** |
| MLS | tarjetas_under_5.5 | 1068 | 75.7% | +0.3% | 0.43 | p 0.763/0.757 | 75.7% | +0.2% | 0.43 | p 0.755/0.757 | 0.551 | **mercado** |
| MLS | under_1.5 | 1068 | 80.3% | +0.5% | 0.62 | p 0.179/0.197 | 80.3% | +0.4% | 0.73 | p 0.194/0.197 | 0.513 | **mercado** |
| MLS | under_2.5 | 1068 | 59.9% | +1.8% | 1.99 | p 0.402/0.387 | 60.8% | +1.6% | 1.84 | p 0.384/0.387 | 0.532 | **modelo** |
| MLS | under_3.5 | 1068 | 62.2% | +1.8% | 1.61 | p 0.622/0.616 | 61.5% | +1.8% | 2.05 | p 0.618/0.616 | 0.607 | **mercado** |
| MLS | visita_gana_por_2 | 1068 | 87.0% | +3.2% | 2.31 | p 0.127/0.130 | 87.0% | +3.0% | 2.37 | p 0.134/0.130 | 0.787 | **modelo** |
| Premier | 1 | 721 | 65.5% | +11.8% | 5.92 | p 0.431/0.412 | 64.5% | +11.4% | 5.17 | p 0.423/0.412 | 0.634 | **modelo** |
| Premier | 12 | 721 | 73.5% | +0.9% | 1.59 | p 0.752/0.735 | 73.5% | +0.7% | 1.07 | p 0.750/0.735 | 0.486 | **mercado** |
| Premier | 1T_1 | 721 | 64.5% | +6.2% | 4.18 | p 0.338/0.370 | 65.5% | +6.4% | 3.9 | p 0.364/0.370 | 0.666 | **modelo** |
| Premier | 1T_2 | 721 | 74.8% | +3.7% | 2.24 | p 0.269/0.254 | 74.2% | +3.3% | 2.17 | p 0.262/0.254 | 0.679 | **modelo** |
| Premier | 1T_X | 721 | 62.4% | +1.0% | 1.8 | p 0.393/0.376 | 62.4% | +0.9% | 1.39 | p 0.375/0.376 | 0.711 | **modelo** |
| Premier | 1T_over_0.5 | 721 | 73.1% | +0.3% | 0.37 | p 0.726/0.731 | 73.1% | -0.3% | -0.42 | p 0.747/0.731 | 0.756 | **mercado** |
| Premier | 1T_over_1.5 | 721 | 65.0% | +0.6% | 0.69 | p 0.374/0.348 | 65.2% | +0.5% | 0.92 | p 0.364/0.348 | 0.649 | **mercado** |
| Premier | 1X | 721 | 70.0% | +10.4% | 4.97 | p 0.679/0.677 | 69.8% | +9.9% | 4.09 | p 0.674/0.677 | 0.597 | **modelo** |
| Premier | 2 | 721 | 70.0% | +10.4% | 4.97 | p 0.321/0.323 | 69.8% | +9.9% | 4.09 | p 0.326/0.323 | 0.597 | **modelo** |
| Premier | X | 721 | 73.5% | +0.9% | 1.59 | p 0.248/0.265 | 73.5% | +0.7% | 1.07 | p 0.250/0.265 | 0.486 | **mercado** |
| Premier | X2 | 721 | 65.5% | +11.8% | 5.92 | p 0.569/0.588 | 64.5% | +11.4% | 5.17 | p 0.577/0.588 | 0.634 | **modelo** |
| Premier | aa_no | 721 | 53.7% | -1.4% | -1.66 | p 0.436/0.454 | 54.2% | -1.5% | -2.3 | p 0.424/0.454 | 0.575 | **mercado** |
| Premier | aa_si | 721 | 53.7% | -1.4% | -1.66 | p 0.564/0.546 | 54.2% | -1.5% | -2.3 | p 0.576/0.546 | 0.575 | **mercado** |
| Premier | corners_over_10.5 | 721 | 56.2% | +0.3% | 0.24 | p 0.451/0.423 | 54.8% | +0.1% | 0.06 | p 0.469/0.423 | 0.502 | **mercado** |
| Premier | corners_over_11.5 | 721 | 70.5% | +2.0% | 1.44 | p 0.338/0.293 | 71.0% | +1.5% | 1.27 | p 0.327/0.293 | 0.658 | **mercado** |
| Premier | corners_over_8.5 | 721 | 64.4% | -0.8% | -0.64 | p 0.691/0.650 | 65.0% | -0.4% | -0.52 | p 0.689/0.650 | 0.336 | **mercado** |
| Premier | corners_over_9.5 | 721 | 56.4% | +0.3% | 0.21 | p 0.572/0.541 | 55.2% | +0.1% | 0.13 | p 0.576/0.541 | 0.448 | **mercado** |
| Premier | corners_under_10.5 | 721 | 56.2% | +0.3% | 0.24 | p 0.549/0.577 | 54.8% | +0.1% | 0.06 | p 0.531/0.577 | 0.502 | **mercado** |
| Premier | corners_under_11.5 | 721 | 70.5% | +2.0% | 1.44 | p 0.662/0.707 | 71.0% | +1.5% | 1.27 | p 0.673/0.707 | 0.658 | **mercado** |
| Premier | corners_under_8.5 | 721 | 64.4% | -0.8% | -0.64 | p 0.309/0.350 | 65.0% | -0.4% | -0.52 | p 0.311/0.350 | 0.336 | **mercado** |
| Premier | corners_under_9.5 | 721 | 56.4% | +0.3% | 0.21 | p 0.428/0.459 | 55.2% | +0.1% | 0.13 | p 0.424/0.459 | 0.448 | **mercado** |
| Premier | local_gana_por_2 | 721 | 77.5% | +6.7% | 3.05 | p 0.235/0.226 | 77.7% | +6.3% | 3.03 | p 0.221/0.226 | 0.733 | **modelo** |
| Premier | over_1.5 | 721 | 79.5% | -0.4% | -0.39 | p 0.793/0.795 | 79.5% | -0.5% | -0.71 | p 0.813/0.795 | 0.848 | **mercado** |
| Premier | over_2.5 | 721 | 58.0% | +0.6% | 0.57 | p 0.556/0.538 | 54.1% | +0.2% | 0.23 | p 0.571/0.538 | 0.724 | **mercado** |
| Premier | over_3.5 | 721 | 69.2% | -0.4% | -0.35 | p 0.337/0.307 | 69.3% | -0.1% | -0.17 | p 0.347/0.307 | 0.513 | **mercado** |
| Premier | tarjetas_over_2.5 | 721 | 73.1% | +2.5% | 2.03 | p 0.753/0.731 | 73.1% | +1.0% | 1.17 | p 0.760/0.731 | 0.774 | **modelo** |
| Premier | tarjetas_over_3.5 | 721 | 58.1% | +2.4% | 1.72 | p 0.561/0.564 | 55.3% | +1.4% | 1.25 | p 0.590/0.564 | 0.815 | **modelo** |
| Premier | tarjetas_over_4.5 | 721 | 60.9% | +1.4% | 0.97 | p 0.371/0.369 | 62.3% | +0.3% | 0.32 | p 0.399/0.369 | 0.731 | **mercado** |
| Premier | tarjetas_over_5.5 | 721 | 78.8% | -0.4% | -0.3 | p 0.220/0.212 | 78.8% | -1.0% | -1.23 | p 0.238/0.212 | 0.984 | **mercado** |
| Premier | tarjetas_under_2.5 | 721 | 73.1% | +2.5% | 2.03 | p 0.247/0.269 | 73.1% | +1.0% | 1.17 | p 0.240/0.269 | 0.774 | **modelo** |
| Premier | tarjetas_under_3.5 | 721 | 58.1% | +2.4% | 1.72 | p 0.439/0.436 | 55.3% | +1.4% | 1.25 | p 0.410/0.436 | 0.815 | **modelo** |
| Premier | tarjetas_under_4.5 | 721 | 60.9% | +1.4% | 0.97 | p 0.629/0.631 | 62.3% | +0.3% | 0.32 | p 0.601/0.631 | 0.731 | **mercado** |
| Premier | tarjetas_under_5.5 | 721 | 78.8% | -0.4% | -0.3 | p 0.780/0.788 | 78.8% | -1.0% | -1.23 | p 0.762/0.788 | 0.984 | **mercado** |
| Premier | under_1.5 | 721 | 79.5% | -0.4% | -0.39 | p 0.207/0.205 | 79.5% | -0.5% | -0.71 | p 0.187/0.205 | 0.848 | **mercado** |
| Premier | under_2.5 | 721 | 58.0% | +0.6% | 0.57 | p 0.444/0.462 | 54.1% | +0.2% | 0.23 | p 0.429/0.462 | 0.724 | **mercado** |
| Premier | under_3.5 | 721 | 69.2% | -0.4% | -0.35 | p 0.663/0.693 | 69.3% | -0.1% | -0.17 | p 0.653/0.693 | 0.513 | **mercado** |
| Premier | visita_gana_por_2 | 721 | 85.2% | +7.2% | 3.14 | p 0.158/0.146 | 85.2% | +7.0% | 2.69 | p 0.166/0.146 | 0.489 | **modelo** |
| SerieA | 1 | 735 | 66.7% | +15.0% | 6.94 | p 0.408/0.411 | 67.2% | +15.1% | 6.35 | p 0.395/0.411 | 0.675 | **modelo** |
| SerieA | 12 | 735 | 74.8% | +1.4% | 2.27 | p 0.730/0.748 | 74.8% | +1.2% | 1.41 | p 0.717/0.748 | 0.655 | **modelo** |
| SerieA | 1T_1 | 735 | 69.1% | +5.9% | 3.55 | p 0.308/0.302 | 69.1% | +5.6% | 3.26 | p 0.284/0.302 | 0.873 | **modelo** |
| SerieA | 1T_2 | 735 | 73.1% | +5.8% | 3.52 | p 0.261/0.271 | 73.5% | +5.6% | 3.07 | p 0.270/0.271 | 0.695 | **modelo** |
| SerieA | 1T_X | 735 | 57.8% | +0.5% | 0.76 | p 0.432/0.427 | 56.9% | +0.2% | 0.27 | p 0.447/0.427 | 0.855 | **mercado** |
| SerieA | 1T_over_0.5 | 735 | 67.1% | +0.2% | 0.26 | p 0.667/0.671 | 67.1% | +0.0% | 0.03 | p 0.663/0.671 | 0.949 | **mercado** |
| SerieA | 1T_over_1.5 | 735 | 69.7% | +0.8% | 0.86 | p 0.304/0.305 | 69.5% | +0.4% | 0.59 | p 0.298/0.305 | 0.809 | **mercado** |
| SerieA | 1X | 735 | 71.2% | +16.2% | 7.29 | p 0.678/0.663 | 72.1% | +16.7% | 5.87 | p 0.677/0.663 | 0.775 | **modelo** |
| SerieA | 2 | 735 | 71.2% | +16.2% | 7.29 | p 0.322/0.337 | 72.1% | +16.7% | 5.87 | p 0.323/0.337 | 0.775 | **modelo** |
| SerieA | X | 735 | 74.8% | +1.4% | 2.27 | p 0.270/0.252 | 74.8% | +1.2% | 1.41 | p 0.283/0.252 | 0.655 | **modelo** |
| SerieA | X2 | 735 | 66.7% | +15.0% | 6.94 | p 0.592/0.589 | 67.2% | +15.1% | 6.35 | p 0.605/0.589 | 0.675 | **modelo** |
| SerieA | aa_no | 735 | 54.1% | +0.4% | 0.39 | p 0.521/0.507 | 52.1% | +0.3% | 0.62 | p 0.504/0.507 | 0.64 | **mercado** |
| SerieA | aa_si | 735 | 54.1% | +0.4% | 0.39 | p 0.479/0.493 | 52.1% | +0.3% | 0.62 | p 0.496/0.493 | 0.64 | **mercado** |
| SerieA | corners_over_10.5 | 735 | 66.8% | +1.5% | 0.98 | p 0.329/0.331 | 66.7% | +1.2% | 1.08 | p 0.329/0.331 | 0.878 | **mercado** |
| SerieA | corners_over_11.5 | 735 | 76.9% | +2.3% | 1.58 | p 0.229/0.230 | 77.0% | +2.0% | 1.64 | p 0.220/0.230 | 0.995 | **recalibrado** |
| SerieA | corners_over_8.5 | 735 | 55.5% | +1.7% | 1.22 | p 0.574/0.556 | 55.9% | +1.4% | 1.08 | p 0.546/0.556 | 0.87 | **mercado** |
| SerieA | corners_over_9.5 | 735 | 58.8% | +2.7% | 1.82 | p 0.447/0.441 | 59.0% | +2.2% | 1.7 | p 0.436/0.441 | 0.923 | **modelo** |
| SerieA | corners_under_10.5 | 735 | 66.8% | +1.5% | 0.98 | p 0.671/0.669 | 66.7% | +1.2% | 1.08 | p 0.671/0.669 | 0.878 | **mercado** |
| SerieA | corners_under_11.5 | 735 | 76.9% | +2.3% | 1.58 | p 0.771/0.770 | 77.0% | +2.0% | 1.64 | p 0.780/0.770 | 0.995 | **recalibrado** |
| SerieA | corners_under_8.5 | 735 | 55.5% | +1.7% | 1.22 | p 0.426/0.444 | 55.9% | +1.4% | 1.08 | p 0.454/0.444 | 0.87 | **mercado** |
| SerieA | corners_under_9.5 | 735 | 58.8% | +2.7% | 1.82 | p 0.553/0.559 | 59.0% | +2.2% | 1.7 | p 0.564/0.559 | 0.923 | **modelo** |
| SerieA | local_gana_por_2 | 735 | 81.4% | +11.6% | 4.3 | p 0.205/0.188 | 81.4% | +11.4% | 4.8 | p 0.174/0.188 | 0.873 | **modelo** |
| SerieA | over_1.5 | 735 | 74.0% | -1.3% | -1.11 | p 0.718/0.740 | 74.0% | -0.5% | -0.76 | p 0.726/0.740 | 0.873 | **mercado** |
| SerieA | over_2.5 | 735 | 52.4% | -1.0% | -0.81 | p 0.456/0.486 | 51.7% | -0.3% | -0.32 | p 0.467/0.486 | 0.698 | **mercado** |
| SerieA | over_3.5 | 735 | 75.8% | +0.5% | 0.46 | p 0.246/0.242 | 75.8% | +0.4% | 0.43 | p 0.243/0.242 | 0.877 | **mercado** |
| SerieA | tarjetas_over_2.5 | 735 | 72.7% | +1.7% | 1.55 | p 0.808/0.727 | 72.7% | +4.2% | 2.1 | p 0.732/0.727 | 0.29 | **recalibrado** |
| SerieA | tarjetas_over_3.5 | 735 | 55.2% | +5.9% | 4.33 | p 0.637/0.524 | 58.5% | +10.7% | 4.63 | p 0.531/0.524 | 0.38 | **recalibrado** |
| SerieA | tarjetas_over_4.5 | 735 | 65.9% | +8.0% | 5.21 | p 0.453/0.339 | 68.3% | +13.4% | 5.84 | p 0.339/0.339 | 0.541 | **recalibrado** |
| SerieA | tarjetas_over_5.5 | 735 | 81.2% | +4.6% | 2.47 | p 0.290/0.192 | 80.7% | +10.2% | 4.98 | p 0.189/0.192 | 0.574 | **recalibrado** |
| SerieA | tarjetas_under_2.5 | 735 | 72.7% | +1.7% | 1.55 | p 0.192/0.273 | 72.7% | +4.2% | 2.1 | p 0.268/0.273 | 0.29 | **recalibrado** |
| SerieA | tarjetas_under_3.5 | 735 | 55.2% | +5.9% | 4.33 | p 0.363/0.476 | 58.5% | +10.7% | 4.63 | p 0.469/0.476 | 0.38 | **recalibrado** |
| SerieA | tarjetas_under_4.5 | 735 | 65.9% | +8.0% | 5.21 | p 0.547/0.661 | 68.3% | +13.4% | 5.84 | p 0.661/0.661 | 0.541 | **recalibrado** |
| SerieA | tarjetas_under_5.5 | 735 | 81.2% | +4.6% | 2.47 | p 0.710/0.808 | 80.7% | +10.2% | 4.98 | p 0.811/0.808 | 0.574 | **recalibrado** |
| SerieA | under_1.5 | 735 | 74.0% | -1.3% | -1.11 | p 0.282/0.260 | 74.0% | -0.5% | -0.76 | p 0.274/0.260 | 0.873 | **mercado** |
| SerieA | under_2.5 | 735 | 52.4% | -1.0% | -0.81 | p 0.544/0.514 | 51.7% | -0.3% | -0.32 | p 0.533/0.514 | 0.698 | **mercado** |
| SerieA | under_3.5 | 735 | 75.8% | +0.5% | 0.46 | p 0.754/0.758 | 75.8% | +0.4% | 0.43 | p 0.757/0.758 | 0.877 | **mercado** |
| SerieA | visita_gana_por_2 | 735 | 85.4% | +9.1% | 3.36 | p 0.153/0.148 | 85.6% | +8.3% | 2.85 | p 0.140/0.148 | 0.665 | **modelo** |