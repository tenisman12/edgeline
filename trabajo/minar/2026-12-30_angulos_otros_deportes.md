# Ángulos nuevos en NFL, NCAAF, NBA, NCAAB, NHL, fútbol y tenis contra la casa (30-dic-2026)

Pedido de Alejandro: "Si de lo demás también" (minería de ángulos, como en béisbol). Escrito ANTES de ver resultados.

## Protocolo
- Base: probabilidad de la casa sin comisión en su línea. Exceso = resultado - probabilidad. Empates con la línea fuera del acierto y devueltos en el ROI.
- ROI al precio publicado; spread y total sin precio: -110 (1.909).
- Búsqueda / confirmación (la confirmación se mira una vez):
  NFL 1999-2014 / 2015-2026; NCAAF 2022-2024 / 2025-2026; NBA 2011-12 a 2018-19 / 2019-20 a 2026-27; NCAAB spread 2015-16 a 2020-21 / 2021-22 a 2026-27,
  ganador y total 2023-24 y 2024-25 / 2025-26 y 2026-27; NHL 2011-12 a 2018-19 / 2019-20 a 2026-27; fútbol 2017-18 a 2020-21 / 2021-22 a 2026-27;
  tenis 2010-2016 / 2017-2025.
- Pasa: z >= 2 en la confirmación en la dirección escrita, n >= 300, las dos mitades a favor, ROI > 0 y Benjamini-Hochberg 10 % sobre toda la lista.
  n < 300 y z >= 2: candidato. Si sale al revés, se dice y no cuenta como pase.
- Todo as-of. Aviso: parte de la confirmación (2018-2026) ya la usaron minados anteriores con otras variables; estos cortes no.

## Todos los deportes con temporada (G)
- G1 Sobrerreacción: la línea se aleja 2+ desviaciones (NFL/NCAAF 3 puntos, NBA 4, NCAAB 4, NHL y fútbol 0.35 logit) de la fuerza que las líneas pasadas dan a los dos
  equipos: contra el movimiento.
- G2 Segundo juego entre los dos en la temporada: a favor del que NO cubrió el primero. G2T Under en el segundo.
- G3 Total del segundo juego: contra el primero (si pasó la línea por mucho, Under; si quedó muy abajo, Over).
- G4 La línea del total sube mucho contra el promedio de las líneas de los dos (tercio extremo ~ 10 %): Under; si baja mucho, Over.
- G5 Total extremo (10 % más alto de la temporada hasta ese día): Under; 10 % más bajo: Over.
- G6 Prórroga en el juego anterior: contra él. G7 Perdió su último en prórroga: a favor.
- G8 Primer juego en casa después de gira de 4+ (NFL/NCAAF 2+): contra el local. G9 Último juego de gira de 4+: contra la visita.
- G10 Tres seguidos sin cubrir contra rival con tres seguidos cubriendo: a favor del que no cubre.
- G11 Los dos vienen de 3+ Over seguidos: Under. Los dos de 3+ Under: Over.
- G12 Favorito que perdió su último como favorito de 7+ (baloncesto y americano): a favor. G13 Perro que ganó de plano su último como perro de 7+: contra él.
## NFL y NCAAF
- N1 Teaser de 6 puntos por 3 y 7: favorito -7.5 a -8.5 y perro +1.5 a +2.5. Cada pata necesita 72.4 % (dos patas a -110) o 73.9 % (-120).
- N2 Perro de local de 7+: a favor. N3 Perro en total bajo (NFL 40 o menos, NCAAF 45): a favor. N4 Favorito de 10+ en total alto (NFL 47, NCAAF 60): a favor.
- N5 Quarterback distinto al del juego anterior (NFL): a favor del equipo; N5T Under. N6 Quarterback titular que regresa (jugó 4+ antes en la temporada): a favor.
- N7 Suerte de pérdidas: ganó la batalla por 3+ el juego anterior: contra; la perdió por 3+: a favor.
- N8 Su última victoria trajo touchdown defensivo o de equipos especiales: contra. N9 Defensa con 75+ jugadas el juego anterior y descanso de 7 días o menos: contra.
- N10 Tercera oportunidad: ataque con EPA de tercera muy arriba de su EPA de primera y segunda (tercio alto - bajo): contra.
- N11 Semanas 1 y 2: a favor del que no fue a playoffs contra el que sí. N12 Últimas 2 semanas: Over; N13 septiembre Over, N14 diciembre+ Under al aire libre.
- N15 Equipo de domo o clima cálido al aire libre con 4 C o menos: contra. N16 Viento de 15+ mph: Under y perro.
- N17 Partido nocturno: Under. N18 Costa oeste contra este de noche: a favor del oeste. N19 Playoffs: perro; N19T Under. N20 Favorito de visita tras descanso: a favor.
- N21 Total de zona roja: los dos con TD en zona roja muy arriba de lo normal: Under. N22 Tercer juego seguido de visita: contra.
- N23 Entrenador en su primer año, semanas 1 a 4: contra. N24 Favorito por 3 exactos: a favor del perro; favorito por 2.5: del favorito.
## NBA y NCAAB
- B1 Playoffs: el que perdió el juego anterior: a favor (spread); al ir 0-2 y volver a casa: a favor; juego 5+ Under; juego 7 Under; juego 1 Over.
- B2 Favorito de 13+ (NBA) o 20+ (NCAAB): a favor del perro. B3 Mismo rival en 3 días o menos: a favor del que perdió; Under.
- B4 Titulares con 38+ minutos en promedio ayer (5 con más minutos): contra (segunda noche). B5 Ventaja de 15+ perdida el juego anterior: a favor del que la perdió.
- B6 Tiros libres del rival: el rival viene metiendo muy arriba de lo normal en sus últimos 5: a favor del que lo sufrió; B6T Under si fue en los dos.
- B7 Ausencia: el máximo anotador faltó hoy no se usa (no se sabe la hora); faltó el juego anterior y el equipo ganó: contra.
- B8 Inicio antes de las 15:30 ET: Under. B9 Primeros 14 días de temporada: NBA Under, NCAAB Under. B10 Después del All-Star los primeros 3 días: Over.
- B11 Últimos 14 días de temporada NBA: perro. B12 NCAAB torneo de conferencia: Under; el que jugó ayer contra uno descansado: contra.
- B13 NCAAB sede neutral: perro; Under. B14 NCAAB local perro contra conferencia grande: a favor. B15 NCAAB marzo local en su último juego en casa: a favor.
- B16 Puntos de la banca... sin dato fiable: fuera. B17 Ritmo: equipo rápido de visita con un lento local: Under.
## NHL (ganador, total; línea de gol 2011-22 con precio)
- H1 Perro local: a favor. H2 Favorito de 68 %+: contra. H3 Playoffs: el que perdió el anterior: a favor; Under en playoffs; Under en juego 5+.
- H4 Blanqueado en su último: a favor. H5 Metió 6+ en su último: contra. H6 Total 5.5 o menos: Over; 6.5 o más: Under.
- H7 Perro +1.5 en total bajo: a favor; favorito -1.5 en total alto: a favor; favorito visitante -1.5: a favor.
- H8 Mismo rival en 3 días: a favor del que perdió. H9 Ganó sus últimos dos en prórroga o penales: contra. H10 Portero suplente ayer, titular hoy: a favor.
- H11 Octubre Over; marzo y abril Under. H12 Perro que recibió 5+ en su último: a favor.
## Fútbol (1X2, Over 2.5, hándicap asiático)
- F1 Empate: partido parejo (diferencia local-visita menor a 6 pp) y Over 2.5 abajo de 48 %. F2 Favorito de 70 %+: a favor. F3 Visitante de 6.00 o más: contra.
- F4 Expulsión en su último: contra. F5 Recién ascendido de local, primeras 8 jornadas: a favor. F6 Últimas 3 jornadas: Over. F7 Primeras 3 jornadas: Under.
- F8 Entre semana: perro. F9 Regreso de 12+ días sin jugar los dos: Under. F10 Sin goles en su último los dos: Over. F11 Perdió ganando al medio tiempo: a favor.
- F12 Movimiento de la línea de apertura a cierre 3 pp o más: a favor del que subió. F13 Domingo al mediodía (antes de 14:00 local de la hora publicada): Under.
- F14 Goleado por 3+ en su último, hoy de local: a favor. F15 Racha de 3+ empates: empate. F16 Liga MX liguilla (mayo, dic): Under no hay precio: empate.
- F17 Tiros a puerta: dominó y no ganó en sus dos últimos: a favor. F18 Hándicap -0.25/0 local: visita.
## Tenis (ganador, cuota Pinnacle o promedio)
- T1 Se retiró o perdió por retiro en su último partido (45 días): contra. T2 60+ días sin jugar: contra; T2b el rival lleva 5+ partidos en 14 días.
- T3 Ganó título la semana anterior y hoy juega primera ronda en otro torneo: contra. T4 Finalista perdedor igual: contra.
- T5 Primer partido en superficie nueva contra uno que ya jugó en ella (30 días): contra. T6 Top 10 en torneo 250 la semana anterior a un Grand Slam: contra.
- T7 Favorito en partido a 5 sets: a favor; T8 a 3 sets perro de 4.00+: contra. T9 Le ganó a este rival las últimas 2+ y hoy es perro: a favor.
- T10 Mejor ranking y es perro: a favor del perro. T11 Perdió contra el mismo rival en los últimos 60 días: a favor. T12 Venía de ganar tras ir un set abajo: contra.
- T13 Favorito de 1.10 a 1.25: a favor. T14 Final: perro. T15 Primera ronda de Grand Slam, favorito de 1.30 o menos: a favor.
- T16 Ganó sus últimos dos partidos cediendo 6 games o menos en cada uno: contra. T17 Más de 3 h ... sin minutos en esta fuente: usa sets: jugó 5 sets o 3 sets largos (30+ games): contra.
- T18 Bet365 paga más que Pinnacle: apostar ese lado en Bet365.
## Búsqueda automática
- Todas las señales de arriba solas y en pareja, más local/visita, favorito/perro, rango de línea, mes y fase. Se eligen en la búsqueda (|z| >= 2.5, n >= 150) y se confirman
  aparte; el azar se mide barajando los resultados.

## Resultado (añadido después de medir)
- Ajustes hechos al programar, antes de ver la confirmación correcta: el "segundo juego" (G2) usa el enfrentamiento anterior más reciente de la temporada; la sede neutral de NCAAB
  no viene en los datos y se infiere (torneo o los dos jugaron ayer). La primera corrida tenía el signo mal en los ángulos de Under y se repitió completa.
- Pasan (búsqueda automática, elegidos en la búsqueda y confirmados aparte): NBA línea de 10+ y el que no cubrió el enfrentamiento anterior; NCAAB perro de 10+ con línea 4+ puntos
  arriba de lo que dicen las líneas pasadas.
- Pasa a -110: teaser de NFL por 3 y 7 (n 813 en la confirmación, z 2.48); en la búsqueda sólo empata.
- Detalle por liga en o_*.txt, parejas en p_*.txt, revisión en rev.py y rev2.py.
