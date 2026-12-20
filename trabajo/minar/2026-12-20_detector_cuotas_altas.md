# Hipótesis (escrita antes de ver resultados) — 2026-12-20

Detector de cuotas altas que pueden salir. Script: `utilidades/detector_cuotas_altas.py`. Pedido de Alejandro (20-dic):
"un modelo detector de cuotas altas que pueden salir potencialmente... béisbol y NFL, también NHL".
Va como lista de CONSIDERACIÓN aparte (regla de Alejandro del 18-dic: un perro de baja probabilidad con EV no va como apuesta).

- Ligas y mercado (moneyline, cuota de referencia = cierre/consenso):
  - LMP: BetExplorer promedio de cierre 2013-2026 (`mercado/betexplorer/lmp_*_principal.csv`).
  - MLB y NHL: mediana entre casas de `datos/mercado/espn_cuotas.csv` (sin casas "Live"), cierre si existe; 2021-2026.
  - NFL: `datos/mercado/nfl_lineas.csv` 2018-2026.
  - LVBP y LIDOM: BetExplorer solo tiene 2026-27 -> muestra insuficiente (no se miden).
- Universo: el lado perro de cada juego con cuota >= 2.10.
- Rasgos as-of del perro contra el favorito (`nucleo/rasgos_equipo.py`): racha, último margen, win %, suerte (Pitágoras),
  cerrados, dif L5/L10/temporada, tendencia, descanso, segunda noche, carga de 5 días, revancha, palizas, gira, temprano;
  LMP: K-BB% del abridor as-of (`nucleo/abridor_asof.py`). Más: perro local, logit p mercado.
- A) Logística bayesiana con offset logit(p mercado sin vig) y prior N(0, sd) (sd de {0.05, 0.10, 0.20, 0.40} elegido con
  la temporada anterior), posterior de Laplace. Entrena con todos los juegos de temporadas previas; predice la siguiente.
  Reglas fijas: EV >= 5 %; EV >= 5 % y P(EV>0) >= 0.75.
- B) Minería: cada rasgo en su tercil alto/bajo (o valor binario), elegido si en temporadas previas n >= 150 y z del ROI >= 2.0;
  se apuesta en la temporada siguiente (unión de reglas elegidas).
- Métricas fuera de muestra (temporadas desde la tercera): n, acierto, cuota media, ROI a 1 u, z del ROI, mitades, ROI por
  temporada; log loss del detector contra el mercado en los perros de 2.10+.
- Criterio de la casa: n >= 300, ROI > 0 con z >= 2.0, ambas mitades positivas. Si no, "no pasa".

## C) Movimiento de línea (agregado antes de medirlo, después de ver A y B)
- MLB y NHL (únicas con apertura en `espn_cuotas.csv`, solo una parte de los juegos): perro de 2.10+ cuya probabilidad sin vig
  SUBIÓ 2 pp o más de la apertura al cierre (dinero al perro) contra el que BAJÓ 2 pp o más. Umbral fijo, sin ajuste:
  se mide en toda la muestra a la cuota de cierre. Mismo criterio (n >= 300, z >= 2, mitades).
