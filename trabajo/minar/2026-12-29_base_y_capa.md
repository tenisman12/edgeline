# Acierto base, filtro a 1.80 y capa de decisión (29-dic-2026)

Alejandro: base de 56-57 % en ganador y totales, y una última capa que lleve los picks de 1.80 o más cerca de 70 %.
Conjunto de 11 métodos (incluye la línea de la casa), siempre con partidos anteriores. Momios: reales en LMP y fútbol; en lo demás, el justo
de la casa con 4.5 % de comisión. LMP desde 2023 a 9 entradas. El modelo de producción solo está en `validacion_linea_casa.json`.

| Liga | Ganador, todos | Ganador a 1.80+ | Total, todos | Total a 1.80+ |
|---|---|---|---|---|
| NFL | 1173/1723 68.1 | 69/129 53.5 | 874/1710 51.1 | 873/1709 51.1 |
| NCAAF | 1444/2012 71.8 | 60/107 56.1 | 1046/2035 51.4 | 1042/2025 51.5 |
| NBA | 3015/4383 68.8 | 167/335 49.9 | 2256/4367 51.7 | 2244/4348 51.6 |
| NCAAMB | 8902/12582 70.8 | 486/950 51.2 | 6595/12760 51.7 | 6574/12722 51.7 |
| NHL | 3527/5868 60.1 | 492/943 52.2 | 3020/5736 52.6 | 1883/3613 52.1 |
| MLB | 4134/7211 57.3 | 916/1709 53.6 | 3628/7057 51.4 | 2799/5546 50.5 |
| LMP (mezcla / bayesiano) | 730/1302 56.1 | 157/285 55.1 | 645/1241 52.0 | 576/1093 52.7 |
| Fútbol | favorito 1X2 5817/11018 52.8 | 2927/6625 44.2 | 4125/6997 59.0 | 867/1708 50.8 |

## Capa de decisión
- Fuera de LMP (125,748 lados a 1.80-2.60, desde jul-2023; logística + boosting sobre los 11 métodos, su desacuerdo, momio, mes y liga):
  mejor 10 % 53.0 %, mejor 2 % 52.2 %, mejor 0.5 % 327/629 52.0 %. Ser más exigente no sube el acierto.
- Totales LMP a 1.80+:

| Corte | 2018-22 | 2023-26 |
|---|---|---|
| p 55-60 % | 215/374 57.5 | 184/363 50.7 |
| p 60 %+ | 135/201 67.2 | 129/194 66.5 |
| p 65 %+ | 41/55 74.5 | 36/43 83.7 |

- Más filtros encima (acuerdo de los 11, simulación, línea, over/under, meta-modelo) no mejoran en los dos periodos al corte por p.
- Momio 1.75-1.79 con p 60 %+: 23/38 y 14/35 (37/73, 50.7 %; necesita 56.5 %). Muestra chica.
- En contra: el modelo se diseñó viendo esas temporadas. En vivo lleva 1 de 2.
