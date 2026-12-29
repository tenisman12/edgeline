# Totales por fuerzas de equipo (29-dic-2026)

Pedido de Alejandro: error más chico en los totales; literatura, minería, varios modelos y pruebas; dejar el mejor.
Todo es walk-forward: cada juego se predice solo con juegos anteriores. z = mejora del error absoluto por juego, con [primera mitad, segunda mitad].

## Lo que gana
| Liga | n | Error medio antes | Error medio nuevo | z | O/U cerca de la media, acierto | z del O/U (Brier) |
|---|---|---|---|---|---|---|
| NCAAMB | 18,752 | 13.71 | 13.43 | 11.93 [9.1, 8.0] | 63.3 -> 64.9 % | 11.78 |
| NBA | 4,981 | 14.97 | 14.75 | 6.63 [3.2, 5.8] | 61.8 -> 63.5 % | 7.75 |
| NCAAF | 3,827 | 12.91 | 12.71 | 4.62 [4.0, 2.5] | 58.1 -> 59.7 % | 3.12 |
| NFL | 1,677 | 10.77 | 10.71 | 2.18 [1.5, 1.6] | 57.0 -> 58.3 % | 2.30 |
| LMP (bayesiano que ya existía) | 3,030 | 3.413 | 3.374 | 2.92 | en la línea: 53.6 -> 55.0 % | 3.24 (log-loss) |

- "Cerca de la media" = tres líneas alrededor de la media de la liga. No es la línea de la casa.
- NFL pasa justo: se probaron unas 20 ligas, con corrección por pruebas múltiples queda en el límite. Hay que verla en vivo.

## Contra la línea de la casa (solo juegos con línea)
| Liga | Error casa | Antes | Nuevo | Acierto del lado antes -> nuevo |
|---|---|---|---|---|
| NCAAMB | 13.00 | 13.59 | 13.31 | 49.6 -> 49.9 % |
| NBA | 14.37 | 15.02 | 14.82 | 49.6 -> 50.1 % |
| NCAAF | 12.62 | 12.98 | 12.78 | 52.5 -> 52.4 % |
| NFL | 10.43 | 10.83 | 10.77 | 49.7 -> 48.7 % |
El modelo se acerca a la casa y no le gana. La probabilidad publicada en esas ligas sigue siendo la de la casa. En LMP el bayesiano sí tiene menos
error que la línea (3.372 contra 3.412, n 3,478, z 2.75 [2.1, 1.8]); en log-loss contra la casa z 1.17.

## Modelo
Fuerzas de ataque y defensa por equipo, ajustadas por rival (ridge), con tres memorias por liga (corta, media, larga). Se calculan sobre el marcador y las
estadísticas de rendimiento: posesiones, puntos por posesión, triples a tasa esperada, tiros libres, yardas, primeros downs, EPA. Una segunda ridge
las junta en un total y ese total se mezcla con la capa anterior con un peso w aprendido solo con lo ya jugado (NFL 0.77, NBA 0.75, NCAAF 0.85, NCAAMB 0.85).

## Lo que no se aplica
- MLB: la versión por fuerzas de equipo no mejora (3.492 -> 3.491, z 0.55). La versión con abridor y parque sí (3.476, z 7.03 [3.8, 6.2]; casa 3.421):
  candidata para abrir la temporada 2027, falta compararla contra el motor de carreras de producción.
- NHL z 1.48 (1.848 -> 1.845; la media de la liga da 1.855). AHL y LVBP mejoran a la capa y no a la media de la liga. KBO O/U z 1.68.
  NPB, LIDOM, ABL, Liiga no. DEL y SHL sin muestra. Fútbol: MLS z 2.34 con una mitad en 0.4; las otras seis no.
- LightGBM en vez de la segunda ridge, líneas pasadas de la casa y ausencias NBA: suman casi nada (NBA 14.763 -> 14.738).
- Seis distribuciones (empírica, normal, binomial negativa, COM-Poisson, inclinada, mezcla): diferencias de 0.2 % o menos en CRPS; queda la empírica.
- Hueco de datos: la columna `abridor` de NPB está casi vacía (32 filas con 1); aquí se usó `orden_salida == 1`.

## Literatura
- Wheatcroft (https://eprints.lse.ac.uk/103712/): tiros y corners predicen el total mejor que los goles. De ahí las fuerzas sobre rendimiento.
- Koopman y Lit (https://papers.tinbergen.nl/17062.pdf): fuerzas que cambian en el tiempo. De ahí las tres memorias.
- Boshnakov et al. (https://pure.manchester.ac.uk/ws/files/49399144/ijfpaper.pdf) y COM-Poisson en balonmano (https://arxiv.org/pdf/2307.11777): otras distribuciones.
- Bayesiano dinámico ponderado (https://arxiv.org/pdf/2508.05891).

## Uso
`python utilidades/totales_fuerza.py` calcula el estado (corre antes de plataforma.py; reentrena los pesos cada 7 días).
`python utilidades/totales_fuerza.py --medir nba --base <json as-of del validador> [--guardar]` repite la medición. `EDGELINE_TOTALES_FUERZA=0` regresa a lo anterior.
