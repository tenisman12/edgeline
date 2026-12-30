# Hipótesis (escrita antes de ver resultados) — 2026-12-30

Pedido de Alejandro (30-dic): "Implementa un detector de cuotas altas, donde se junten la probabilidad, el edge, el conjunto de ángulos."
Reemplaza al detector del 20-dic (PR 15, que solo medía EV en LMP, MLB, NHL y NFL). Script: `utilidades/detector_cuotas_altas.py`.

- Universo: ganador a 2.10 o más. LMP, MLB, NHL, NFL, NBA, NCAAMB, NCAAF y fútbol (7 ligas; gana local o gana visita, sin empate).
- Cuota: cierre promedio (LMP BetExplorer, fútbol football-data), mediana de casas de ESPN (MLB, NHL, NBA, NCAA), nflverse (NFL).
- Una logística por deporte con offset logit(p de la casa sin comisión) y prior N(0, sd): desacuerdo del modelo as-of, rasgos as-of del
  equipo (y K-BB% del abridor en LMP) y TODOS los ángulos de `nucleo/angulos.calcular` que se pueden reconstruir en el pasado, con las
  mismas definiciones que en vivo. Quedan fuera los que piden calendario futuro, abridor anunciado, lesiones o historial en vivo
  (Q3, Q4, H15, B11, R4-R11, S9, S15, S16, K14). Se entrena SOLO con temporadas anteriores.
- Las tres piezas, con cortes fijos:
  1. Probabilidad: p del detector >= 40 % (regla 5 del repo: sin perros puros).
  2. Edge: p x cuota - 1 >= 5 % y P(EV > 0) >= 0.75.
  3. Ángulos: la suma de los ángulos activos mueve >= 1 pp hacia el perro y hay más a favor que en contra.
- Regla principal (una sola): se juntan las tres. Todo lo demás (cada pieza sola, parejas, por liga, por cuota) es descriptivo.
- Criterio de la casa: n >= 300, ROI > 0 con z >= 2.0 y las dos mitades positivas, juntando todas las ligas y por liga.

## Resultado (30-dic-2026; cada temporada predicha solo con las anteriores)

| liga | "3 de 3" | acierto | equilibrio | ROI | z | todos los de 2.10+, ROI |
|---|---|---|---|---|---|---|
| LMP | 96 de 189 | 50.8 % | 42.3 % | +19.5 % | 2.25 | -0.3 % |
| MLB | 127 de 275 | 46.2 % | 42.9 % | +5.7 % | 0.82 | -0.7 % |
| NHL | 48 de 111 | 43.2 % | 42.0 % | +2.3 % | 0.20 | -4.2 % |
| NFL | 35 de 89 | 39.3 % | 41.4 % | -4.6 % | -0.36 | -7.0 % |
| NBA | 16 de 49 | 32.7 % | 36.8 % | -19.0 % | -1.12 | -8.1 % |
| NCAAMB | 57 de 122 | 46.7 % | 41.0 % | +12.3 % | 1.11 | -16.1 % |
| NCAAF | 20 de 38 | 52.6 % | 42.0 % | +23.7 % | 1.21 | -19.5 % |
| Fútbol | 55 de 133 | 41.4 % | 40.4 % | +1.5 % | 0.14 | -10.6 % |
| **Todas** | **454 de 1,006** | 45.1 % | 41.6 % | **+6.7 %** | **1.79** | -9.9 % |

- Regla principal, todas las ligas: ROI positivo en las dos mitades (+5.4 / +8.0), z 1.79. **No llega al 2.0 del protocolo.** Sin LMP: 358 de 817, ROI +3.8 %, z 0.91.
- Juntarlas separa mejor que cada pieza: solo probabilidad -0.8 %, solo edge -3.4 %, solo ángulos -5.5 %; probabilidad + edge +3.4 % (z 1.10); ninguna -13.3 %.
- El detector promete de más: 48.2 % contra 45.1 % real.
- LMP: 2022-26 72 de 141 (+21.6 %, z 2.13); 2026-27 va 4 de 11. Menos de 300 casos, y varios ángulos de LMP se eligieron viendo estas mismas temporadas.
- Cuota 3.00 o más, a ciegas: 3,192 de 17,197, ROI -18.1 %.
- Los datos son a la cuota de cierre; en vivo se registra la última foto antes del juego.
- Descriptivo, visto después de medir (no es regla): dentro de "3 de 3", cuota 2.10-2.49 338 de 695 (+9.6 %); 2.50 o más 116 de 311 (+0.4 %).

Decisión: lista de consideración aparte, con registro y calificación en vivo. No entra a la lectura ni a los picks.
Rehacer: `python utilidades/detector_cuotas_altas.py --medir` (numpy y scipy; unos 4 minutos, casi todo el modelo de fútbol).
