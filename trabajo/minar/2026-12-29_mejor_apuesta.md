# La mejor apuesta de cada partido, por deporte (29-dic-2026)

Pedido de Alejandro: "que todos los deportes tengan ganancias, con capas de decision", "que diga que apuesta es mejor".
Reproducir: `python utilidades/medir_mejor_apuesta.py --lmp res.csv` (1 min).

Regla: la opcion mas probable del partido (ganador con 55 %+, handicap o total) que pague 1.50 o mas, 1 u a la cuota mediana de cierre; probabilidad = casa sin comision.
El handicap de NBA y NCAA se paga a 1.909 porque la fuente no trae su precio.

| liga | n | acierto | ROI | primera mitad | segunda mitad (95 %) |
|---|---|---|---|---|---|
| bundesliga | 2178 | 49.4 % | -8.7 | -8.9 | -8.5 (-14.5 a -2.5) |
| laliga | 2729 | 53.4 % | -3.0 | -1.4 | -4.5 (-9.7 a +0.6) |
| ligamx | 452 | 60.2 % | -4.2 | -5.6 | -2.9 (-13.0 a +7.3) |
| ligue1 | 2382 | 52.9 % | -6.3 | -7.3 | -5.4 (-10.6 a -0.1) |
| mlb | 9347 | 55.0 % | -4.5 | -1.8 | -7.2 (-9.6 a -4.7) |
| mls | 867 | 59.9 % | -3.5 | -4.2 | -2.8 (-10.3 a +4.7) |
| nba | 5285 | 53.9 % | -2.7 | -3.1 | -2.2 (-5.7 a +1.2) |
| ncaafb | 3452 | 52.7 % | -4.0 | -6.7 | -1.3 (-5.5 a +2.9) |
| ncaamb | 16996 | 52.7 % | -4.4 | -4.7 | -4.2 (-6.1 a -2.3) |
| nfl | 2466 | 55.0 % | -2.2 | -5.5 | +1.0 (-3.9 a +5.9) |
| nhl | 6973 | 55.0 % | -3.5 | -2.2 | -4.8 (-7.6 a -1.9) |
| premier | 2710 | 54.4 % | -2.1 | -0.0 | -4.2 (-9.4 a +0.9) |
| seriea | 2710 | 56.1 % | -1.1 | -1.3 | -0.8 (-5.5 a +4.0) |
| LMP total 60 % o mas | 474 | 64.8 % | +19.7 | +23.5 | +15.6 (+4.0 a +27.2) |
| LMP total 55 a 60 % | 918 | 55.1 % | +2.1 | +9.1 | -6.7 (-15.7 a +2.3) |
| LMP total 50 a 55 % | 1463 | 50.7 % | -5.4 | -3.7 | -7.9 (-15.5 a -0.4) |

LMP: "antes" = temporadas 2017 a 2022 y "reciente" = 2023 en adelante (modelo bayesiano fuera de muestra).

## Capas, medidas por separado
- Movimiento de la linea, ROI con la linea a favor / en contra: NCAAMB total -2.5 / -6.7 (n 13,855 por lado); NBA ganador -0.5 / -9.2 (n 1,315 / 1,608); NHL ganador -2.4 / -5.0;
  MLB total -4.8 / -3.8. En NBA y NCAAMB ir contra el movimiento pierde mas; ir a favor no llega a ganar.
- El modelo ve valor (EV > 0) en vivo, oct-dic 2026: -4.9 % (n 5,046) contra -5.2 % sin valor (n 2,299). No separa.
- Angulos a favor 1 pp o mas, ganador en vivo: -2.0 % (n 604); en contra -6.0 % (n 503). Diferencia sin fuerza estadistica.
- Tipo de apuesta que mas dejo en anos pasados, aplicado al ano siguiente: -3.9 % (n 38,220).
- Dentro de LMP 60 %+: abridores del lado del pick, temperatura del lado del pick, mercado del mismo lado y linea arriba de 7.5 no separan en los dos periodos. No se usan.
  Los abridores se exigen porque la probabilidad se mide con ellos.

## Lo que juega en contra
- El corte de 60 % en LMP se eligio viendo estas temporadas; la prueba limpia es en vivo.
- Las cuotas son de cierre; en vivo se apuesta a la de ese momento.
