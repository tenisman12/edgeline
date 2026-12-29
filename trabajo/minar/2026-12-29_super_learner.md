# Subir el acierto a 60 % con momio 1.75+ (29-dic-2026)

Pedido de Alejandro: modelos de la literatura (Super Learner / targeted learning), minería de variables y modelo por jugador.
Todo es walk-forward: cada temporada (o media temporada) se predice solo con juegos anteriores. Selección: p >= 0.60 y momio >= 1.75.
No cambia producción. Código: `utilidades/minar_super_learner.py` en la rama `super-learner-60`.

## Totales LMP (n 2,652, 2018-2026)
| Método | 2018-22 | 2023-26 |
|---|---|---|
| Modelo de hoy (bayesiano + casa) | 158/239 = 66.1 % | 143/229 = 62.4 %, ROI +15.6 % |
| Super Learner (11 métodos, 132 variables disponibles) | 175/275 = 63.6 % | 126/202 = 62.4 % |
| Hoy + elevados + pitcheos por juego | 174/277 = 62.8 % | 145/236 = 61.4 % |
| Simulación por jugador sola | 42/72 = 58.3 % | 22/44 = 50.0 % |
| Super Learner + simulación | 185/300 = 61.7 % | 111/195 = 56.9 % |

Modelo de hoy por nivel de p (1.75+):
| p | 2018-22 | 2023-26 | ROI 2023-26 |
|---|---|---|---|
| 0.50-0.55 | 338/668 = 50.6 % | 291/591 = 49.2 % | -7.9 % |
| 0.55-0.60 | 254/435 = 58.4 % | 206/410 = 50.2 % | -6.7 % |
| 0.60-0.65 | 111/177 = 62.7 % | 102/177 = 57.6 % (IC 50-65) | +6.8 % |
| 0.65+ | 47/62 = 75.8 % | 41/52 = 78.8 % (IC 66-88) | +45.4 % |

0.65+ por temporada: 2018 18/27, 2019 6/6, 2020 12/14, 2021 6/8, 2022 5/7, 2023 14/18, 2024 10/13, 2025 12/16, 2026 5/5.
El modelo promete 68.6 % en ese grupo; lo observado es más alto, así que lo prudente es esperar cerca de 68 %.

## Local LMP +1.5 pagando 1.75 o más (perro en casa)
127/198 = 64.1 % (IC 57-71), equilibrio 53.8 %, ROI +19.5 %, z 3.04. Hasta 2020 65.2 % (n 92); 2021+ 63.2 % (n 106); 2024+ 59.7 % (n 72,
ROI +11.4 %, z 1.05). No llega a n 300 y salió de buscar entre muchas opciones. Controles: visita +1.5 a 1.75+ 53.2 %; visita -1.5 33.1 %.
Fuera de la prueba (fotos de Pinnacle, 17-nov a 28-dic-2026, `utilidades/local_mas15_lmp.py`): 13 de 19. Muestra corta.
LVBP y LIDOM 2026-27: 1 de 5, sin muestra para decir nada.

## Lo que no llega (contra la casa)
Super Learner con p >= 0.60 y momio 1.75+ en NFL, NBA, NHL, MLB, NCAAF, NCAAMB y fútbol (19 mercados): 43 de 85 = 50.6 %; con p >= 0.57, 424 de 828 =
51.2 %. Ningún mercado mejora a la casa con z >= 2 (el mejor, spread NCAAF, z 1.11). Fuera del fútbol el momio es la línea de la casa con 4.5 % de comisión. Con modelo por jugador (NFL, NBA, NHL, NCAAMB) tampoco. Las estadísticas individuales sí se predicen
(puntos por jugador NBA correlación 0.72, tiros NHL 0.45), pero la casa ya las trae en la línea.
Ganador LMP: 1 de 4. Local LMP -1.5: 6 de 13.

Corrección: la primera corrida de NHL dio 86 % por una fuga (el número de jugadores delataba el cambio de portero). Esa cifra no sirve.
