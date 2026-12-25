# Modelo de breaks de tenis: busqueda del mejor modelo (24-dic-2026)

## Hipotesis y protocolo (escrito antes de ver resultados)
- Mercado: total de breaks del partido (ATP bo3, ATP bo5, WTA bo3). Pedido de Alejandro: buscar el mejor modelo, evaluarlo e
  implementarlo si mejora.
- Hipotesis: el modelo vigente usa el saque y el resto de TODA la carrera, sin ajustar por rival. Con tasas recientes (decaen
  con el tiempo), ajustadas por rival y por superficie, y medias recalibradas con un GLM de conteo, el error baja.
- Orden sin fuga: los partidos se procesan por (fecha del torneo, ronda) y cada ronda se predice ANTES de actualizar con
  ella. validar_mercados.py ordena por nombre del ganador dentro del torneo, asi que deja ver rondas posteriores.
- Solo partidos completos (con retiro la casa anula) y con 500+ puntos de saque previos por jugador.
- Exploracion: 2010 a 2021. Prueba final: 2022 a la fecha, se mira UNA vez con el candidato elegido, reajustado cada ano
  solo con el pasado. Aparte, los partidos en vivo de oct-dic 2026.
- Metrica principal: RPS (error de toda la distribucion de breaks; menor es mejor). Secundarias: MAE y Brier O/U en tres lineas.
- Criterio: z >= 2 pareado contra el modelo vigente (con Poisson), las dos mitades a favor y calibracion <= 0.04, por grupo.

## Exploracion (2010-2021) y candidato congelado antes de la prueba final
- Se probaron unas 40 variantes de media (recalibrar el vigente, tasas de puntos, tasas de break, varias memorias, boosting) y 5 distribuciones
  (Poisson, binomial negativa, COM-Poisson, mezcla latente por sets, mezcla por sets observados).
- Las medias se estancan casi igual; manda la fuerza encogida (2,000 puntos / 280 games) con vida media de 365 dias. El boosting no gana.
- La mejor distribucion es la mezcla por numero de sets: P(sets) x COM-Poisson con media propia segun los sets.
- Datos: se descartan filas donde los breaks no cuadran con el marcador (WTA 2021 2.3 %, 2025 6.5 %, 2026 1.7 %).
- Candidato: 14 variables, regularizacion 300, peso por ano con vida media de 6 anos, reajuste anual.

## Prueba final 2022-2026 (contra el modelo vigente con Poisson)
| grupo | n | RPS vigente | RPS nuevo | z | dos mitades | MAE (mediana) |
|---|---|---|---|---|---|---|
| ATP bo3 | 9,811 | 1.1673 | 1.1336 | 10.81 | si | 1.642 -> 1.605 |
| ATP bo5 | 2,221 | 1.6049 | 1.5368 | 6.90 | si | 2.261 -> 2.172 |
| WTA bo3 | 10,633 | 1.6011 | 1.5702 | 8.57 | si | 2.265 -> 2.226 |

Los tres grupos cumplen el criterio. Punto debil de esa corrida: WTA oct-dic 2026 (n 203), 1.571 -> 1.650 (z -1.95).

## Correccion DESPUES de la prueba final (error de datos)
- La perdida de WTA en oct-dic venia de 4 partidos de Mia Pohankova con media 0.00: tenis.csv trae estaturas imposibles (fechas y
  numeros de un digito) y el candidato no las revisaba. Ahora: estatura valida solo entre 150 y 215 cm, si falta se usa la ultima
  conocida del jugador, los rasgos se recortan al rango de entrenamiento y la media tiene piso. Las 14 variables, los
  encogimientos y la regularizacion no se tocaron.
- Con la version de produccion (`nucleo/breaks_tenis.py`, reajuste anual), mismos partidos: ATP bo3 1.1336 (z 10.81), ATP bo5 1.5372
  (z 6.87), WTA bo3 1.5659 (z 10.67). WTA oct-dic 2026: 1.571 -> 1.583 (z -0.65), empate. ATP bo3 oct-dic: 1.039 -> 1.025 (z 0.92, n 349).
- Validacion oficial (skill contra la tasa historica, vigente -> nuevo; Over/Under en tres lineas): ATP bo3 13.3 -> 16.1 %,
  ATP bo5 8.5 -> 14.4 %, WTA 4.7 -> 6.8 %. Breaks ya se valida ronda por ronda.
- Contra lineas reales de casa: sin dato (solo hay una linea capturada).
