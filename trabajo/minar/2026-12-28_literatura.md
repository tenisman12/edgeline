# Literatura contra los datos de Edgeline (28-dic-2026)

Reproducir: `python utilidades/minar_literatura.py` (y `--produccion linea_<deporte>.json`). Mejora = milésimas de log loss; walk-forward o sin parámetros.

## A. Quitar la comisión con Shin en lugar de la proporcional (ganador)
| liga | n | mejora | z | mitades |
|---|---|---|---|---|
| NCAAMB | 16,922 | +1.37 | 5.53 | +1.43 / +1.30 |
| NCAAF | 3,431 | +1.84 | 3.21 | +1.71 / +1.97 |
| fútbol 1X2, 7 ligas | 20,433 | +0.37 | 2.75 | +0.16 / +0.59 |
| NHL | 6,988 | +0.14 | 1.06 | +0.10 / +0.19 |
| NFL | 2,455 | +0.19 | 0.57 | -0.30 / +0.69 |
| NBA | 5,282 | +0.08 | 0.23 | -0.26 / +0.41 |
| MLB | 8,561 | -0.03 | -0.28 | +0.00 / -0.05 |

LMP empeora (z -2.22). NCAAMB, favoritos de 80 a 90 %: proporcional 85.1, Shin 86.8, ganaron 87.7 (n 2,812).
Cambia la probabilidad, el EV y la cuota mínima; el favorito es el mismo. Aplicado en esta rama a NCAAMB, NCAAF y fútbol
(`mercado.sin_vig_ganador`; `EDGELINE_SHIN=0` lo apaga). Totales y spread siguen igual.

## B. Fuerza de equipo sacada de momios de partidos pasados
| liga | n | modelo | momios pasados | casa | contra el modelo |
|---|---|---|---|---|---|
| NBA | 3,962 | 65.6 % | 67.4 % | 68.9 % | z 7.66, mitades +20.8 / +23.6 |
| NHL | 4,214 | 57.1 % | 58.3 % (junto con el modelo) | 59.5 % | z 2.82, mitades +3.0 / +3.6 |

Pierde contra la casa en las seis ligas y sumada a la casa no aporta. Sirve para partidos que todavía no tienen línea. MLB (n 6,162): 55.7 % contra 55.8 % del
modelo, z 1.26, no pasa. NCAAMB suma sobre el predictor de ESPN (n 10,901, z 4.71) con el mismo acierto, 71.8 %. NCAAF y LMP no pasan. Sin integrar.

## C. Totales de LMP, regla selecta (p >= 60 %, momio >= 1.75), 2023-26
- Regla actual: 62.4 % (n 229), ROI +15.6 %.
- Mejor precio entre casas en la misma línea: 61.9 % (n 210), ROI +16.0 %.
- Cualquier línea y casa: 58.7 % (n 491), ROI +6.2 %, z 1.54. No usar.
- Bajar el corte a 55 %: 54.7 %, ROI +1.4 %. No usar.

## D. Tenis, ELO ponderado por games (Angelini 2022)
Sumado al modelo: ATP z 2.43 con la segunda mitad en -0.19; WTA z 1.5. No pasa.
