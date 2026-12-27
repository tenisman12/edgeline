# NFL: fuerza por equipo con quarterback (27-dic-2026)

Pedido de Alejandro: afinar las predicciones de NFL y superar al humano. Codigo: `nucleo/fuerza_nfl.py`; medicion:
`python utilidades/medir_fuerza_nfl.py` (baja de nflverse; escribe `2026-12-27_fuerza_nfl.json`).

## Error encontrado
`datos/mercado/nfl_lineas.csv` tenia resultados solo hasta el 28-sep-2026: ningun workflow corria `recolectar_mercado.py nfl`. El motor de
puntos y la capa QB salieron con "QB sin dato, +0.0" en todos los juegos de proximos.json. Ahora `actualizar_todo.py` lo baja en cada corrida, junto con
el QB titular de la tabla de posiciones de ESPN (`colectores/recolectar_qb_nfl.py`), y `revision.py` marca ERROR si se atrasa 4 dias.

## Modelo
Tres regresiones ridge con olvido (equipo + QB titular): linea de cierre de los partidos PASADOS, margen real topado en 24 y EPA. La
linea del partido que se predice no entra. Los pesos de cada temporada salen solo de las anteriores. Vidas medias y castigos se eligieron
mirando 2015-2018. El QB de la prueba es el que abrio el juego.

## Resultado, 2019-2026, mismos 2,179 juegos
| modelo | acierto | log loss | mejora de fuerza (milesimas) | z | z mitades |
|---|---|---|---|---|---|
| casa (cierre) | 66.5 % | 0.60813 | -12.35 | -3.85 | -2.32 / -3.18 |
| fuerza con QB | 66.0 % | 0.62048 | | | |
| motor de puntos (con QB) | 64.4 % | 0.63378 | +13.31 | 4.83 | 4.57 / 2.24 |
| ELO (americano.py) | 64.0 % | 0.63901 | +18.54 | 4.83 | 3.94 / 2.83 |

Pasa el protocolo contra el modelo de produccion. No le gana a la casa, y sumado a la casa pesa cero (z -0.14).

## Contra expertos, 2026 (semanas 1-15 + HOU-PHI, 225 juegos)
Casa 150-73-2, modelo 148-75-2. CBS straight up: Eisenberg 151-72-2, Wilson 146-77-2, Sullivan 146-77-2, Richard 146-76-2, Dubin 145-77-2,
Prisco 142-81-2, Breech 140-83-2 (cbssports.com/nfl/picks/experts/straight-up/16, copia del 25-dic). El modelo supera a 6 de 7, por 2 a 8
juegos: es una sola temporada y la diferencia cabe en el azar.

## Spread contra la linea de cierre
49.6 % en 2,129. Si difiere 2+ puntos 53.0 % (n 754), 3+ 52.9 % (401), 4+ 52.4 % (191). A -110 el equilibrio es 52.4 %: sin ventaja demostrada.

## Probado y descartado
- Bajas por posicion (snaps perdidos en OL, WR, TE, RB, DL, LB, DB) y descanso: no mejoran el log loss de 2019-2025 (0.62278 contra 0.62241).
- Apostar temprano: contra la apertura de ESPN habia valor contra el cierre, pero esa apertura no tiene hora y puede ser anterior al juego previo.
  Con fotos con hora (2026, 174 juegos, primera foto ~56 h antes) la linea se mueve hacia el modelo (corr 0.16, z 2.1), 0.1-0.2 puntos: no alcanza
  para pagar la comision.

## Que cambia
Ganador, margen y spread del MODELO en NFL salen de aqui (`modelo.fuerza_nfl` guarda el ELO anterior). La probabilidad `publicada` sigue siendo la
de la casa y el total no cambia. `EDGELINE_FUERZA_NFL=0` regresa al ELO. El validador semanal sigue midiendo americano.py.
Reentrenar una vez al ano: `python utilidades/medir_fuerza_nfl.py --guardar` (numpy, fuera de Actions).
