# Datos externos contra la línea de la casa, todas las ligas (29-dic-2026)

Pedido: "Mide todo compruébalo". Código: `utilidades/externos/` (LEEME.md) y `utilidades/minar_lmp_verano.py`. Nada cambia en producción.

**Método.** Variables as-of (solo juegos anteriores). Punto de partida: probabilidad de la casa sin comisión. Encima, logística con castigo y LightGBM,
reentrenadas cada temporada solo con las anteriores. Pasa: n >= 300, z >= 2.0 contra la casa y las dos mitades a favor.

| Liga y mercado | n fuera de muestra | z contra la casa (logística) | mitades (milésimas) | veredicto |
|---|---|---|---|---|
| NFL spread | 3,184 | -0.17 | +1.0 / -1.3 | no pasa |
| NFL ganador | 3,255 | -0.17 | -0.5 / +0.3 | no pasa |
| NFL total | 3,240 | -1.53 | -1.2 / -2.4 | no pasa |
| NBA spread | 13,393 | +1.02 | +1.2 / -0.1 | no pasa |
| NBA ganador | 13,576 | -0.74 | -0.3 / -0.3 | no pasa |
| NBA total | 12,794 | -1.79 | -3.0 / +1.1 | no pasa |
| **NCAAB spread** | **45,313** | **+6.27** | **+1.5 / +2.1** | **pasa en la historia** |
| NCAAB ganador | 9,397 | +2.02 (la casa recalibrada sola da +2.06) | +2.6 / +1.2 | es recalibrar la casa |
| NCAAB total | 9,426 | -1.89 | -2.0 / -0.4 | no pasa |
| NHL ganador | 14,358 | +1.76 | +0.3 / +1.3 | no llega a 2 |
| NHL total | 13,507 | -0.02 | +0.1 / -0.2 | no pasa |
| MLB ganador (cierre) | 8,915 | -1.23 | -1.2 / +0.2 | no pasa |
| MLB total (cierre) | 8,526 | -6.19 | -13.7 / -2.1 | no pasa |

Variables: NFL jugada por jugada (EPA, éxito, explosivas, presión, CPOE, zona roja), lesiones ponderadas por snaps previos, descanso, clima. NBA/NCAAB calidad de
tiro, suerte de tiro, ritmo, puntos por posesión sin minutos basura, ausencias ponderadas por minutos y rendimiento. NHL goles esperados propios
(AUC 0.76), portero (GSAx encogido), equipos especiales, suerte. MLB Statcast: xwOBA, ponches, swings fallados y velocidad del abridor; relevo y su carga;
alineación titular contra la mano del abridor; parque.

NBA spread con p >= 60 %: 58 de 90, pero 44 de 68 son de una sola temporada (2021-22) y no hay ninguno después: no se usa.

## NCAAB spread
Lo que aprendió: la casa se deja llevar por la suerte de tiro. Pesa en contra del equipo que venía metiendo más de lo que valen sus tiros y a favor del
que sufrió lo mismo del rival; también cuentan asistencias, rebote ofensivo y ritmo.

Para usarlo antes del juego no se pueden contar las ausencias (en NCAAB no hay reporte de lesiones en el repo), así que la versión utilizable es la de "sin ausencias".

| Corte de p | sin ausencias, 2016 a 2026-27 | sin ausencias, desde 2023-24 |
|---|---|---|
| 52 %+ | 10,375 de 19,485 (53.2 %) | 3,705 de 6,869 (53.9 %) |
| 54 %+ | 3,090 de 5,685 (54.4 %) | 1,135 de 2,075 (54.7 %) |
| 56 %+ | 637 de 1,109 (57.4 %) | 261 de 452 (57.7 %) |
| 57 %+ | 267 de 444 (60.1 %) | 111 de 184 (60.3 %) |

A -110 (1.909) el equilibrio es 52.4 %. Los cortes se vieron todos después de medir: el de 57 % no se eligió antes y su 60 % puede bajar.

Revisiones:
- Sin ausencias z +5.01. Ignorando además el último juego de cada equipo: z +4.37. Resultados barajados: z -3.16 (no inventa ventaja).
- 11 de 12 temporadas arriba de 52.4 % con p >= 54 % (2018-19: 52.2 %).
- Con la peor línea entre casas: 311 de 553 (56.2 %, juegos con 3 o más casas); con la mejor 330 de 551 (59.9 %).
- Las líneas históricas son de ESPN y no traen hora: no se sabe si se podían apostar a ese número.

**Con las líneas que el repo guardó antes de cada juego, nov-dic 2026** (mediana 6 h antes, 548 juegos):
p >= 54 % 68 de 132 (51.5 %); p >= 56 % 26 de 46 (56.5 %). La línea se movió hacia el lado del modelo 0.13 puntos en promedio (z 2.35, p >= 52 %).
Es poca muestra: ni confirma ni descarta la ventaja. Con ESPN / DraftKings (252 juegos): p >= 54 % 29 de 64 (45.3 %).

Siguiente paso propuesto: seguirlo en vivo sin dinero con línea y hora guardadas. Para revisarlo, unos 300 picks con p >= 54 %.

## LMP (sobre el modelo bayesiano vigente)
4,535 juegos turno por turno y las estadísticas de verano de los mismos jugadores desde 2013. La fuente no trae velocidad ni tipo de lanzamiento de LMP.
- Verano del abridor: carreras z +2.46 (dos mitades), total z +1.04; lista de p >= 60 % 2023+: 151 de 245 (61.6 %) contra 144 de 231 (62.3 %) de hoy.
- Verano de los bateadores z 1.54, relevo -0.65, swings fallados y roletazos 1.34, mano -0.39. Ninguno sube el acierto de la lista. No se activa.

## Fuentes
- www.sportsbookreviewsonline.com responde 404 en todo: ya no sirve.
- NHL 2011-2021 (SBR): el momio del over no cuadra; el total se midió a 1.909.
- NCAAB: `home_team_spread` del jugada por jugada trae el signo al revés del de espn_cuotas.csv.
