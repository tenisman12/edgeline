# NHL: modelo por jugador en el hielo (30-dic-2026)

Pedido de Alejandro: "Necesito mejorar la NHL". Protocolo escrito ANTES de ver resultados.

## Hipótesis
La fuerza de cada equipo armada con sus jugadores de esa noche (ataque y defensa de cada patinador con ajuste por compañeros y rivales,
puntería, superioridad numérica y portero titular) predice mejor que `modelos/hockey.py`, y sumada a la casa mejora su probabilidad.

## Datos
NHL_DB (Hugging Face, RentoSaijo): jugada por jugada con quién está en el hielo, turnos y alineaciones, 2010-11 a hoy. Momios: SBR 2011-21 y ESPN 2021-26.

## Diseño
- xG propio por tiro, entrenado solo con temporadas anteriores. Patinadores: ridge (RAPM) de xG a 5 contra 5 por tramos de turnos, con olvido, recalculado
  cada semana con lo anterior. Portero: goles salvados sobre lo esperado, encogido. Puntería: goles sobre xG del tirador, encogida.
- Alineación en dos versiones: la real de esa noche (se sabe ~30 min antes) y la proyectada (la del juego anterior del equipo).
- Walk-forward por temporada: los pesos de cada temporada salen de las anteriores.
- Pasa: n >= 300, z >= 2, las dos mitades a favor, calibración <= 0.04. Contra producción y contra la casa, por separado, en ganador y total.
- Las metas de pick (60 % a 1.80 o más) se reportan tal cual salgan.

## Resultados (milésimas de log loss, z, [primera mitad, segunda mitad])
Walk-forward, sin momios en el modelo. "Proyectada" = alineación del juego anterior; "real" = la de esa noche. Portero titular real en las dos.

| Comparación | n | mejora | z | mitades | acierto |
|---|---|---|---|---|---|
| Proyectada contra producción | 10,719 | +7.67 | 5.98 | +10.8 / +4.6 | 59.3 contra 58.8 % |
| Real contra producción | 10,719 | +8.64 | 6.60 | +11.4 / +5.9 | 59.3 contra 58.8 % |
| Proyectada sin saber el portero (con momios pasados) contra producción | 10,719 | +7.70 | 6.32 | +10.8 / +4.6 | 59.6 contra 58.8 % |
| Casa + modelo (proyectada) contra la casa | 11,669 | +1.18 | 2.00 | +1.9 / +0.5 | 59.5 contra 59.8 % |
| Casa + modelo (real) contra la casa | 11,669 | +1.35 | 2.20 | +1.9 / +0.8 | 59.5 contra 59.8 % |

Producción sola contra la casa: -7.14 (z -6.39). El modelo nuevo empata a la casa (15,070 juegos, z -0.26). Calibración +0.005.
Por temporada, casa + modelo contra la casa: 2024-25 -2.59, 2025-26 -0.11, 2026-27 +3.98 (616 juegos, foto de DraftKings unas 4 h antes, z 1.91).
La mejora contra la casa está en el límite, viene más de 2018-22 y no salió en 2024-25 ni 2025-26: seguimiento sin dinero.

Otros mercados moviendo el margen con el ganador nuevo (mismo total), contra producción, n 10,719: local -1.5 z 3.44, visita -1.5 z 4.86, goles local 2.5 z 4.33,
goles visita 2.5 z 4.75, 3.5 z 3.03 y 2.99; las dos mitades a favor. Total: MAE z -0.79 contra la capa (proyectada), no pasa; Over/Under contra la casa z -1.19.

Picks con casa + modelo a 1.80 o más y p >= 55 % (corte visto después de medir): 283 de 488 (58.0 %), momio 1.84, ROI +6.6 %, z 1.61. Con p >= 60 %: 8 de 17.

## Revisiones
- Resultados sorteados con la probabilidad de la casa: z -3.1 (no inventa ventaja). Ignorando el último juego de cada quien (con momios pasados): z 1.44 proyectada y 1.71 real
  contra la casa. Otros parámetros del ridge: z 1.89 a 2.39.
- Consenso de cierre de 18 casas, 2025-26 (1,366 juegos): z -0.10. La mezcla no le gana a ese cierre.
- El programa diario repite al walk-forward: 26 juegos de tres fechas, correlación 0.999, diferencia media 0.45 pp.
- k: 3 ajustes del ridge x 2 alineaciones x 9 grupos de rasgos. El ajuste usado (400 días, 200,000) fue el primero corrido.
- Los pesos de las bajas de ESPN no se pudieron medir hacia atrás (no hay reportes viejos).
