# Red neuronal como segunda capa de decision (28-dic-2026)

Pedido de Alejandro: "red neuronal, redes neuronales, convolucionales, aplicar otros metodos de machine learning mas modernos y asi por
capas para decision".

## Protocolo (escrito antes de ver resultados)
- Capa 1: la probabilidad que hoy decide. LMP totales: modelo bayesiano + mercado (`todo_mo` de `minar_bayes_lmp.py`). NFL y demas: la casa sin comision.
- Capa 2: cada metodo recibe la capa 1 como punto de partida y solo aprende una correccion: logit p = logit p1 + f(datos). Si no encuentra nada, f = 0.
- Metodos (k = 8): sencillo (logistica con 4 datos), logistica con todos los datos, arboles (LightGBM), red densa, convolucional 1D, recurrente
  (GRU), atencion (transformer chico) y capas (combina los otros siete con pesos aprendidos en temporadas ya predichas).
- Las redes de secuencia leen los ultimos 10 juegos de cada equipo (y del estadio en LMP). Cada red es el promedio de varias semillas.
- Walk-forward por temporada: entrena con las anteriores; el ultimo 20 % del entrenamiento decide castigo y cuando parar.
- Pasa si le gana a la capa 1 en log-loss con n >= 300, z >= 2.0 y las dos mitades a favor, Y en LMP la lista con p >= 0.60 y momio >= 1.75 acierta
  mas que la regla actual en 2023-2026 (143 de 229, 62.4 %) sin quedarse con menos de la mitad de los picks. Tambien se compara con el mismo numero de picks.
- Como filtro: de los picks de hoy, los que cada metodo deja pasar contra los que quita.
- Con k = 8 por mercado, un "pasa" suelto con z cerca de 2 cabe en el azar: se exige que se sostenga con otras semillas.

## Resultado: nada pasa
128 pruebas (16 mercados x 8 metodos), ninguna con z >= 2; 23 mejoran algo a la capa 1 y 27 la empeoran con z <= -2.

### LMP totales (prueba 2019-2026, n 2374; listas 2023-2026)
| metodo | milesimas vs capa 1 | z | p >= 0.60 | mismo numero de picks | filtro deja / quita |
|---|---|---|---|---|---|
| regla de hoy | | | 143 de 229 (62.4 %) | 143 de 229 | |
| sencillo | -1.01 | -1.65 | 164 de 275 (59.6 %) | 145 de 229 (63.3 %) | 143 de 229 (62.4 %) / 0 |
| logistica | -0.03 | -0.06 | 152 de 248 (61.3 %) | 140 de 229 (61.1 %) | 137 de 222 (61.7 %) / 6 de 7 (85.7 %) |
| arboles | -1.27 | -1.96 | 176 de 300 (58.7 %) | 139 de 229 (60.7 %) | 140 de 226 (61.9 %) / 3 de 3 (100.0 %) |
| densa | -1.31 | -2.31 | 161 de 272 (59.2 %) | 141 de 229 (61.6 %) | 136 de 221 (61.5 %) / 7 de 8 (87.5 %) |
| convolucional | -0.84 | -1.73 | 157 de 261 (60.2 %) | 142 de 229 (62.0 %) | 139 de 225 (61.8 %) / 4 de 4 (100.0 %) |
| recurrente | -0.64 | -1.68 | 155 de 255 (60.8 %) | 141 de 229 (61.6 %) | 141 de 226 (62.4 %) / 2 de 3 (66.7 %) |
| atencion | -0.56 | -1.33 | 157 de 259 (60.6 %) | 142 de 229 (62.0 %) | 140 de 224 (62.5 %) / 3 de 5 (60.0 %) |
| capas | -0.20 | -1.17 | 146 de 233 (62.7 %) | 142 de 229 (62.0 %) | 143 de 229 (62.4 %) / 0 |

Con otras 10 semillas la convolucional queda en 160 de 265, la recurrente en 155 de 262 y la de atencion en 150 de 243: mismo veredicto.

### Los demas mercados (capa 1 = la casa sin comision)
| mercado | n | mejor metodo | z | red convolucional z | capas z | 10 % mas seguro de capas |
|---|---|---|---|---|---|---|
| nfl:Total | 1913 | densa | -0.35 | -0.72 | -0.99 | 90 de 191 (47.1 %) |
| nfl:Spread | 1890 | logistica | +0.22 | -0.62 | -0.55 | 109 de 189 (57.7 %) |
| nfl:Ganador | 1924 | sencillo | +0.47 | -0.74 | +0.04 | 16 de 27 (59.3 %) |
| nba:Total | 3952 | convolucional | +1.95 | +1.95 | +1.92 | 218 de 394 (55.3 %) |
| nba:Spread | 3947 | atencion | +0.48 | -1.16 | -1.13 | 182 de 394 (46.2 %) |
| nba:Ganador | 3962 | atencion | +0.29 | -0.90 | -0.42 | 23 de 50 (46.0 %) |
| ncaafb:Total | 2966 | capas | +0.32 | -0.39 | +0.32 | 166 de 296 (56.1 %) |
| ncaafb:Spread | 2942 | sencillo | -0.44 | -2.39 | -2.05 | 133 de 294 (45.2 %) |
| nhl:Total | 5506 | capas | -0.85 | -1.57 | -0.85 | 262 de 484 (54.1 %) |
| nhl:Ganador | 5605 | capas | -0.99 | -2.88 | -0.99 | 78 de 155 (50.3 %) |
| mlb:Total | 6283 | densa | -0.89 | -2.38 | -1.37 | 325 de 602 (54.0 %) |
| mlb:Ganador | 6396 | arboles | -0.05 | -3.79 | -3.11 | 113 de 248 (45.6 %) |
| ncaamb:Total | 11283 | capas | +0.19 | -1.87 | +0.19 | 587 de 1126 (52.1 %) |
| ncaamb:Spread | 11279 | capas | +0.89 | -1.00 | +0.89 | 599 de 1127 (53.1 %) |
| ncaamb:Ganador | 11210 | recurrente | +1.67 | -0.38 | -2.64 | 78 de 149 (52.3 %) |

- Lo mas cercano: total de NBA (convolucional z 1.95, y 1.17 con otras semillas). La primera mitad no mejora. No pasa.
- Solo NFL y LMP traen el momio de cada juego; en las demas el retorno del .json supone 4.5 % de comision.

## Control
Se planto en LMP un patron falso que solo se ve en el orden de los juegos. Con uno fuerte (techo 37 milesimas) la recurrente lo encuentra (z 4.0) y las
capas tambien (z 6.5). Con uno mediano (techo 12) ninguna llega a z 2: con ~3,000 juegos, un patron chico no se puede descartar, solo no se puede aprovechar.

## Aplicacion
No se activa. Siguen la regla de p >= 0.60 en LMP y la casa en NFL. Correr de nuevo cuando haya datos nuevos (cuotas de apertura, abridores
con lanzamientos, alineaciones) o una temporada mas de LMP.
