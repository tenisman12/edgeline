# Picks con 60 % de acierto y momio desde 1.75 (27-dic-2026)

Pedido de Alejandro: "60% de acierto con momios a partir de 1.75".

## Donde se busco
| fuente | n | acierto | momio medio | ROI |
|---|---|---|---|---|
| Lista oficial en vivo, 1.80+ (oct-dic 2026) | 440 | 40.2 % | 2.62 | -7.3 % |
| Oficial, prometia 60 % o mas | 21 | 47.6 % | 1.93 | -10.0 % |
| Lecturas en vivo 1.80+ donde el modelo dice 70 % o mas | 519 | 49.7 % | 1.93 | -4.6 % |
| NFL ganador 1.75-1.85 a ciegas (2018-2026) | 220 | 51.8 % | | -6.5 % |
| NFL total, logistica, 25 % mas seguro (2021-2026) | 410 | 54.1 % | | +4.1 % |
| NFL total, logistica, 10 % mas seguro | 164 | 52.4 % | | +0.9 % |
| NFL spread, arboles, 10 % mas seguro | 161 | 52.8 % | | +1.9 % |
| LMP ganador 1.75-1.85 a ciegas (2013-2026) | 996 | 52.9 % | | -5.0 % |

## Lo que llega: totales de LMP, modelo bayesiano + mercado, p >= 0.60
Walk-forward por temporada (`utilidades/minar_bayes_lmp.py`, version "todo"), cierre de BetExplorer/Pinnacle con su comision, sin dobles carteleras.

| p minima | 2017-2022 | 2023-2026 |
|---|---|---|
| 0.50 | 56.3 % (n 1,625) | 52.0 % (n 1,230) |
| 0.55 | 61.6 % (753) | 54.6 % (639) |
| **0.60** | **66.9 % (245)** | **62.4 % (229), ROI +15.6 %** |
| 0.65 | 75.8 % (62) | 78.8 % (52) |

Por temporada con 0.60: 2017 6/6, 2018 69.8, 2019 84.0, 2020 61.5, 2021 53.8, 2022 64.9, 2023 60.8, 2024 55.4, 2025 68.9, 2026 66.7 (22 de 33).

## Revisado
- Solo juegos completos (51+ outs): 63.0 % en 2023-2026. No depende de juegos recortados.
- Version "elegido" (solo grupos que pasan antes): 63.2 % (n 182). Solo parque, sin abridor ni clima: 59.5 % (n 173). Sin parque: 48.9 % (n 45).
  La ventaja sale sobre todo del parque.

## Lo que juega en contra
- 2023-2026 trae +-6 puntos de error: el acierto real puede estar entre 56 y 69 %.
- Con 4 o mas casas en la linea: 53.6 % (n 69) en 2023-2026. Con linea de 7.5 o menos: 50.0 % (n 72). No se usan como filtro: se vieron despues.
- El modelo se diseno el 21-dic viendo estas temporadas; el corte de 60 % viene del pedido. La prueba limpia es la que corre en vivo.
- La prueba usa abridor y temperatura reales y el momio de cierre; en vivo son el anunciado, el pronostico y la casa del usuario.
