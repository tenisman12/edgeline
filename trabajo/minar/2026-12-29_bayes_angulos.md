# Modelo bayesiano jerárquico con ángulos (29-dic-2026)

Base = ★ (bayesiano + mercado) en totales de LMP y casa sin comisión en lo demás. Se suman más de 20 ángulos por mercado con efecto común a todas las
ligas más un ajuste por liga; el tamaño de los efectos lo elige la evidencia (Laplace). Segunda versión con colas de herradura. Reajuste cada 3 meses
con partidos anteriores, prueba desde 2020. Ángulos calculados solo con juegos previos. Milésimas de log-loss, positivo = mejora.

| Mercado | LMP | NFL | NCAAF | NBA | NCAAMB | NHL | MLB | Todas |
|---|---|---|---|---|---|---|---|---|
| Total, z | 0.00 | +2.18 (mitades +3.1/0.0) | +0.43 | -2.37 | +0.07 | -2.02 | -0.51 | -1.00 |
| Ganador, z | +2.00 (+1.9/+0.4) | -0.65 | +0.96 | -1.45 | +1.71 | +0.65 | -0.01 | +1.56 |
| Spread, z | | -0.04 | -0.30 | +0.14 | -1.31 | | | -1.05 |

LMP sola, por temporada desde 2018: total z -1.62, ganador z +0.69.
Totales LMP 2023-26 a 1.80+: p 60 %+ sin ángulos 129/194 (66.5 %), con ángulos 135/208 (64.9 %); p 65 %+ 36/43 contra 35/46.
★ con los ángulos a favor 76/114 (66.7 %), en contra 53/80 (66.2 %).
Ganador LMP 2023-26: acierto 55.6 % -> 56.1 %; a 1.80+ 101/187 -> 169/311 (54.3 %). Ganador en las 7 ligas: 66.5 % -> 66.5 %.
Efectos más firmes en ganador: el que va 0-2 en la serie de béisbol (+2.3 pp, z 3.0), favorito local amplio (+2.2 pp, z 3.7, es corrección de comisión),
segunda noche seguida (-1.3 pp, z -1.9).

Fechas de BetExplorer: `nucleo/capa_angulos.filas_lmp` toma cuota y marcador de la misma fila y las rachas del mismo archivo; el error de pegado no le afecta.
Capa de NFL total activa y forzada: su prueba reciente sigue en z -0.57 (n 734).
Límite: los ángulos se definieron aquí de nuevo, con las mismas ideas de `nucleo/angulos.py`; faltan los de abridor (R) y lesiones (K14, ya en el modelo NBA).
