# Ángulos nuevos de béisbol, LMP y MLB contra la casa (30-dic-2026)

Pedido de Alejandro: "Haz minería de datos y encuentra nuevos ángulos para baseball". Escrito ANTES de ver resultados.

## Protocolo
- Base: probabilidad de la casa sin comisión (LMP: cierre promedio de BetExplorer/Pinnacle, pegado por marcador; MLB 2021-25: cierre de Bet365, BetMGM y
  Caesars; MLB 2026: DraftKings por ESPN). Exceso = resultado menos probabilidad de la casa. ROI al precio promedio publicado. Empates con la línea fuera.
- Búsqueda: LMP 2014-2021, MLB 2021-2023. Confirmación (se mira una vez): LMP 2022 al 22-dic-2026, MLB 2024-2026.
- Pasa: dirección escrita aquí, z >= 2 en la confirmación, n >= 300 en la confirmación, las dos mitades de la confirmación a favor y corrección por
  pruebas múltiples (Benjamini-Hochberg 10 %) sobre toda la lista. Con n < 300 y z >= 2: "candidato, falta muestra".
- Totales de LMP: además se mide sobre la probabilidad de la estrella (modelo bayesiano + mercado).
- Todo as-of: solo juegos de días anteriores (o el primero de la doble cartelera).

## Ganador (a quién favorece)
- G1 Mano del abridor: el equipo que batea mejor contra la mano del abridor de hoy que en general (diferencia de los dos equipos, tercio más alto).
- G2 Abridor repetido: contra el abridor que enfrentó al mismo rival hace 14 días o menos.
- G3 Derrota dolorosa: contra el equipo que ayer perdió un juego que iba ganando después de 7 entradas.
- G4 Extra innings ayer: contra el equipo que jugó 11 o más entradas ayer, si el rival no.
- G5 Remontada: contra el equipo que ayer ganó tras ir perdiendo por 3 o más.
- G6 Suerte de secuencia: contra el equipo que anota más (o permite menos) de lo que valen sus hits, bases y jonrones, últimos 15 juegos.
- G7 Suerte de jonrón: contra el abridor que permite menos jonrones por elevado que la liga.
- G8 Cerrador gastado: contra el equipo cuyo cerrador lanzó los dos días anteriores.
- G9 Abridor contra su ex equipo (temporada en curso o anterior): a favor de él.
- G10 Dominio directo: contra el equipo que ganó 4 o más de los últimos 5 entre los dos.
- G11 Abridor que dominó al mismo rival la última vez (5+ entradas, 1 carrera o menos): contra él.
- G12 Abridor desconocido: contra el que no tiene 60 bateadores enfrentados en la liga; el rival tiene 200+.
- G13 Precio movido en la serie: contra el lado cuya probabilidad subió 8 pp o más contra el juego anterior de la misma serie.
- G14 Perro con mejor récord que el favorito (20+ juegos): a favor del perro.
- G15 Favorito que ayer perdió como favorito ante el mismo rival: a favor.
- G16 Perro en total bajo (LMP 7 o menos, MLB 7.5 o menos): a favor del perro.
- G17 Favorito visitante en total alto (LMP 9+, MLB 9.5+): a favor del favorito.
- G18 Noche a día: contra el visitante que jugó anoche y hoy juega de día.
## Totales
- T1 Ayer explotó: Under si el juego anterior de la serie pasó su línea por 5 o más. T2 Ayer se secó: Over si quedó 4 o más abajo.
- T3 Línea movida en la serie: al lado contrario si la línea cambió 1 o más contra el juego anterior de la serie.
- T4 Dos zurdos abriendo: Under. T5 Dos abridores de rodado (tercio alto): Under. T6 Dos de elevado: Over.
- T7 Las dos ofensivas con la mano a favor: Over. T8 Extra innings ayer en alguno: Over. T9 Los dos abridores repiten rival en 14 días: Over.
- T10 Noche a día: Under. T11 Suerte de secuencia alta en las dos ofensivas: Under. T12 Abridores con poca suerte de jonrón... permiten menos
  jonrones por elevado de lo normal los dos: Over. T13 Momio cargado: contra el lado que paga 0.10 menos. T14 Playoffs: Under. T15 Juego de eliminación: Under.
- T16 Algún cerrador gastado: Over. T17 Algún abridor desconocido: Over. T18 Septiembre (MLB): Over. T19 Abril (MLB): Under.
- T20 Viento afuera 12+ mph (MLB): Over. T21 Viento adentro 10+ mph (MLB): Under.
## Línea de carrera
- L1 Favorito visitante -1.5 en total alto: a favor. L2 Perro local +1.5 en total bajo: a favor. L3 Favorito -1.5 contra abridor desconocido: a favor.
## Búsqueda automática
- Todas las señales de arriba solas y en pareja, más mes, día, línea y rango de momio. Se eligen en la búsqueda y se confirman aparte; el azar se mide
  barajando resultados.

## Resultado (añadido después de medir)
- De los 42 escritos aquí ninguno pasa entero en la dirección escrita. L1/G17 en LMP salieron AL REVÉS (z -4.21 y -3.49 en la confirmación).
- Búsqueda en parejas. LMP: 191 reglas con |z| >= 2.5 (azar 44), 45 se confirman (azar 1.2, percentil 95 = 6); casi todas son el mismo hecho: la línea de
  carrera del favorito está cara. MLB: 0 confirmadas.
- A. LMP, perro con carreras (+1, +1.5) en el juego 3 o posterior de la serie: 679 de 1,068 (63.6 %), casa 55.5 %, ROI +7.7 %.
- B. El perro que va 0-2, en el juego 3: 243 de 359 (67.7 %), ROI +14.9 %. En MLB también (244 de 394 en la confirmación, z 2.67, ROI +7.5 %; en la búsqueda z 0.85).
- C. LMP, local perro con carreras y total 9+: 176 de 257 (68.5 %), casa 54.2 %, ROI +18.6 %. Sin Jalisco 126 de 192. En MLB no.
- B o C: 405 de 595 (68.1 %), ROI +16.5 % (IC +10 a +23); a 1.80+ 112 de 171 (65.5 %). Nuevos con Pinnacle, 12-nov a 29-dic-2026: 42 de 65, ROI +10.2 %, z 1.59.
- Candidato: total de LMP contra el movimiento cuando la línea cambia 1+ entre juegos de la serie: 172 de 301 en la confirmación (z 2.29), no pasa la corrección.
- Límites: A, B y C se definieron viendo resultados; ANTI-BARRIDA ya existía en el ganador; en playoffs A va 33 de 59 contando todas las líneas.

Seguimiento sin dinero (Alejandro, 30-dic-2026): `python utilidades/perro_carreras_lmp.py --ver`. Reproduce los 42 de 65 con las fotos de Pinnacle.
