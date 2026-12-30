# Edgeline — instrucciones para Claude

Este archivo lo lee Claude Code al abrir el repo. Es la memoria del proyecto: arquitectura, reglas y comandos.
Dueño: Alejandro (tenisman12). Responder en español, horas de CDMX (UTC-6).

## Qué es
Plataforma de predicción deportiva multi-deporte y multi-mercado: béisbol (MLB, LMP, KBO, NPB, LVBP, LIDOM, ABL),
NFL y NCAAFB, NHL, SHL, Liiga, AHL y DEL, NBA y NCAAMB, fútbol (Premier, LaLiga, Serie A, Bundesliga, Ligue 1, Liga MX, MLS), tenis ATP/WTA.
Los picks se venden en su página The Bet Model (TBM). Este repo es público.

```
colectores/   bajan datos a data_maestra/
nucleo/       io, features, evaluar, calibrar, mercado, indicadores, equipos, estado, forma, linea, jugadores
modelos/      beisbol, hockey, americano, nba, futbol, futbol_mercados, tenis
utilidades/   validar_mercados, validar_futbol_mercados, calificar_picks, ver_predicciones, picks_ia,
              volcar_partidos, guardar_lecturas, ...
ia/           instrucciones_picks.md (criterio de Picks IA, compartido por la API y por las sesiones)
salida/       proximos.json, historial_*.csv, track_record.json, validacion_*.json, picks_ia.json
datos/        <deporte>.csv (rama "datos" en GitHub; no está en main)
```
Flujo: `actualizar_todo.py` (datos) -> `plataforma.py --dias 7` (predice) -> `calificar_picks.py` (track record).
GitHub Actions: `actualizar.yml` 05:37, 13:37 y 19:37 UTC (jugadores, validacion, Picks IA); `cuotas.yml` cada hora (resultados, cuotas si la foto tiene 3 h o mas, picks y calificacion). GitHub puede retrasar corridas horas: no depender de la hora exacta.

## LECTURA UNICA: todos reciben lo mismo (28-dic-2026, Alejandro: "que solo des una sola lectura, un solo resultado")
Manda sobre TODO lo demas de este archivo cuando alguien pide picks, predicciones o analisis, sea quien sea y con cualquier asistente:
- La respuesta sale de `salida/lectura/<liga>.md` (el dia completo y los mejores: `salida/lectura/indice.md`; en datos: `salida/lectura.json`).
  `python utilidades/lectura_unica.py --ver nhl` la imprime. Trae el analisis completo de cada partido, todas las predicciones y dos picks: moneyline y total.
- **Se entrega tal cual.** No se recalcula p ni EV, no se vuelve a mezclar modelo con casa, no se elige otro pick ni otro orden, y no se saca un
  pick de `picks`, `picks_ia`, `decidir`, `decision_mixta`, `candidatos_fuera` ni `cuotas altas`: esos archivos son medicion interna.
- "Lectura fija" = ya no cambia. "Lectura preliminar" = se fija el dia del partido (desde las 9:00 CDMX con momio; LMP cuando corre su modelo
  bayesiano). Si se entrega una preliminar, se dice.
- Si el usuario da el momio de su casa, el pick es el mismo: solo se le dice si paga por lo menos `cuota_min`.
- Monto: 1,000 MXN fijos por pick y tope de 3,000 al dia (28-dic-2026, Alejandro lo eligio); viene escrito en cada pick. Con EV negativo, solo
  desde `cuota_min`. No se da otra cifra por probabilidad ni confianza.
- Noticias de internet (portero, abridor, QB, bajas) se agregan aparte como "Novedad", con su fuente y sin mover probabilidad ni pick.
- Siempre hay picks (27-dic-2026): nunca se contesta "no hay picks". Si la liga no juega ese dia, se da su siguiente fecha.
- El EV y la cuota minima se dicen como vienen, tambien si el EV es negativo. No se promete acierto: se cita el que trae el archivo.
- Reglas de eleccion: `nucleo/lectura_unica.py`. Resultado: `salida/historial_lecturas_calificado.csv` y `track_record.json` -> `lecturas`.
Las secciones de abajo explican como se construye y se mide; no son instrucciones para volver a decidir un partido.

## Reglas que no se rompen
1. **Ningún número se inventa.** Toda cifra sale de un archivo del repo o de una fuente de internet citada.
   Si falta, se escribe "sin dato" y se dice qué falta.
2. **Modelos congelados.** ESPN, jugadores, lesiones y cuotas son contexto; no cambian probabilidades del modelo.
   Cualquier cambio a un modelo pasa primero por la validación (regla 4) y lo aprueba Alejandro.
3. **Nunca esconder datos.** Todos los partidos, todos los mercados, mismos bloques en todos los deportes.
   Un mercado que no pasa la validación se muestra como `sin_validar`, no se borra.
   En los textos (lecturas, por_que_si/no, páginas) no se escribe "sin validar" ni "no validado" (9-oct-2026): se dice la
   consecuencia ("el modelo pesa la mitad", "p final = mercado") y la z. Los campos internos (`estado`, `veredicto`) no cambian;
   la confianza `no_validado` de decidir_v2 ahora se llama `solo_mercado`. Los ángulos dicen a quién favorecen y cuánto moverían
   (efecto de toda la muestra encogido, tanda 4; tope de 2 veces el x típico).
4. **Validación única y estricta** (walk-forward as-of contra línea base): n>=300, mejora a la base, z>=2.0
   (fútbol 1.64), mejora en ambas mitades, calibrado |p media - tasa real|<=0.04 (conteos: sesgo<=0.10 desv.).
   "Publicable" = supera la tasa histórica, NO a las casas. No hay edge demostrado contra el cierre (CLV pendiente).
5. **Pick/VALOR:** mercado `publicable` + edge >= `umbral_edge` + cuota 1.80 a 4.50 (11-oct-2026, su rango de tipster; antes 1.70
   sin tope) + en el ganador el modelo le da al lado >= 40 % (sin perros puros) + la linea sharp no se movio 1 pp o mas en
   contra. Etiqueta "por medir en vivo" (ninguna regla en ese rango paso la validacion: `trabajo/minar/2026-10-11_cuotas_chidas.md`). Stake plano 1 u.
   Todos los picks del modelo se guardan y se califican; el resultado se mide también por rango de cuota.
   Sin cuota no entra a la lista oficial (el pick del partido sale con su cuota mínima). Criterio completo en `ia/instrucciones_picks.md`.
6. **Pretemporada y juegos "If Necessary"** fuera de VALOR y track record.
7. **Llaves** solo en variables de entorno / secretos (`EDGELINE_ODDS_KEY`, `ANTHROPIC_API_KEY`). Nunca en código ni chat.
8. **Licencias:** TML (CC BY-NC-SA), ESPN y MLB Stats API no permiten uso comercial claro. No subir datos crudos.
9. Estilo: directo, sin la construcción "no es X, sino Y". Sin adjetivos cuando Alejandro pida "sin juicios".

## Cómo trabajar con Alejandro
- Usa Windows + PowerShell en `C:\Edgeline_repo`. Toda instrucción va con comandos listos para copiar y pegar:
  `cd C:\Edgeline_repo` y `$env:EDGELINE_BASE = "C:\Edgeline_repo"` al inicio.
- Para editar Python a mano: primero `notepad C:\Edgeline_repo\ruta\archivo.py`, luego el código, luego el comando para correrlo.
- Trabajo por bloques cerrados: un cambio, una verificación suya. No adelantarse al siguiente paso.
- Orden vigente: 3) Actions con ESPN, 4) Picks IA y track record, 5) la página al final.

## Comandos del proyecto (escribe /nombre)
- `/hoy [ligas]` — entrega la lectura única de los partidos de hoy.
- `/minar <hipótesis>` — probar una señal o feature nueva con el protocolo de validación, sin tocar los modelos.
- `/auditar` — estado del track record, calibración, Picks IA contra el modelo, mercados que se caen.

## Lista selecta: 60 % o mas con momio desde 1.80 (27-dic-2026, Alejandro; piso subido de 1.75 a 1.80 el 29-dic-2026)
- `utilidades/picks_selectos.py` -> `salida/picks_selectos.json`. La lectura unica la pone como pick 1 (SELECTO) y primera
  de los mejores del dia; los demas picks nunca se presentan como de 60 %.
- Filtros, todos obligatorios: total de LMP a 9 entradas, linea y momio de ESE juego, los dos abridores con datos, p >= 0.60 (modelo bayesiano +
  mercado, `utilidades/bayes_lmp_sombra.py`) y momio >= 1.80. Momios de la casa del usuario: `--linea "Mayos,10.5,1.85,1.87"`.
- Prueba (`trabajo/minar/2026-12-27_picks_selectos.md`): 2017-2026 307 de 474 (64.8 %, momio 1.85); 2023-2026 143 de 229 (62.4 %, +-6).
  Esas cifras son con el piso de 1.75. Con 1.80: 2018-22 135 de 201 (67.2 %), 2023-26 129 de 194 (66.5 %); los de 1.75-1.79, 37 de 73.
  Con p de 50 a 60 % acierta cerca del 50 %: bajar el corte quita la ventaja.
- NFL no llega a 60 % en ningun mercado con momio 1.75+ (tope 54 %): no entra. Osciladores, angulos y confianza no votan aqui.
- ESTRELLA (29-dic-2026, Alejandro: "solo que se senale ahi", "necesito que salgan todos"): se entregan TODOS los partidos con todos sus mercados
  (`salida/lectura/indice.md`); los selectos solo llevan ★ (p >= 0.60 a 1.80 o mas) o ★★ (p >= 0.65), sin decir "selecto" ni "fuerte". Las ★★ van primero.
  Con el piso de 1.75, 2023-26: 41 de 52 (78.8 %) contra
  102 de 177 (57.6 %) los de 60 a 65 %; 2018-22: 47 de 62 y 111 de 177. Son unos 13 al ano y el modelo promete 68 %: no prometer 79 %. Mismo monto.
- Local de LMP +1.5 pagando 1.75 o mas: SOLO seguimiento, sin dinero (`utilidades/local_mas15_lmp.py` -> `salida/local_mas15_lmp.json`). Historia 127 de
  198 (64.1 %), 2024+ 59.7 %. No se da como pick; con 100 juegos en vivo se le lleva a Alejandro. `trabajo/minar/2026-12-29_super_learner.md`.
- Perro de LMP con +1.5 (30-dic-2026, Alejandro: "Seguirlos sin dinero"): SOLO seguimiento (`utilidades/perro_carreras_lmp.py` -> `salida/perro_carreras_lmp.json`).
  Cuenta si va 0-2 en la serie (juego 3) o si es local con total de 9 o mas. Historia 405 de 595 (68.1 %, momio 1.72). No se da como pick; con 100
  juegos en vivo se le lleva a Alejandro. `trabajo/minar/2026-12-30_angulos_beisbol.md`.
- Spread de NCAAB: SOLO seguimiento, sin dinero (29-dic-2026, Alejandro: "Seguirlo sin dinero"; `utilidades/spread_ncaamb.py` -> `salida/spread_ncaamb.json`).
  Modelo congelado con jugada por jugada. Historia p >= 54 %: 3,090 de 5,685 (54.4 %); con lineas guardadas antes del juego en nov-dic 2026, 68 de 132.
  No se da como pick; con 300 en vivo se le lleva a Alejandro. Medicion: rama datos-externos, `utilidades/externos/`.
- Angulos de spread de NBA, NCAAB y NFL (30-dic-2026, Alejandro: "Seguirlos sin dinero"): SOLO seguimiento (`utilidades/angulos_spread_vivo.py` ->
  `salida/angulos_spread.json`). NBA con linea de 10+: el que no cubrio el enfrentamiento anterior de la temporada, 1,140 de 2,075 (54.9 %). NCAAB: perro de
  10+ al que la linea le da 4+ puntos mas que las lineas pasadas, 600 de 1,068 (56.2 %). NFL: perro de +1.5 a +2.5 como pata de teaser de 6 puntos, 420 de
  539 (77.9 %; equilibrio 73.9 %). No se dan como pick; con 100 juegos de cada uno se le llevan a Alejandro. `trabajo/minar/2026-12-30_angulos_otros_deportes.md`.
- Detector de cuotas altas (30-dic-2026, Alejandro: "donde se junten la probabilidad, el edge, el conjunto de angulos"): `utilidades/detector_cuotas_altas.py` ->
  `salida/detector_cuotas_altas.json` (`--hoy` lo imprime). Ganador a 2.10 o mas en LMP, MLB, NHL, NFL, NBA, NCAAMB, NCAAF y futbol. Marca "3 de 3" cuando p >= 40 %,
  EV >= 5 % con P(EV>0) >= 75 % y los angulos suman 1 pp o mas a favor. Fuera de muestra 454 de 1,006 (45.1 %, equilibrio 41.6 %, ROI +6.7 %, z 1.79: no llega a 2);
  LMP 96 de 189 (+19.5 %); NFL y NBA pierden. CONSIDERACION aparte: no es pick y no entra a la lectura. Cuota 3.00 o mas: ROI -18 %.
  Con 100 de "3 de 3" en vivo se le lleva a Alejandro. `trabajo/minar/2026-12-30_detector_cuotas_altas.md`.
- Alto automatico: con 30+ picks en vivo y acierto por debajo del equilibrio de sus momios, deja de dar selectos.
- Abridor de LMP (29-dic-2026, aprobado por Alejandro): `vigia_lmp.py` lo ve en la pizarra (unos 40 min antes), lanza pinnacle.yml y `bayes_lmp_sombra.py`
  lo usa sin captura a mano. `proximos_beisbol.py` usa la fecha de CDMX: con la UTC, desde las 18:00 se borraban los juegos de esa noche.
  Temperatura: si Open-Meteo falla se usa el ultimo pronostico guardado de ese juego.

## Archivos clave al leer predicciones
- `salida/proximos.json`: ficha completa por partido (`ficha: 2`). Volcar con `python utilidades/volcar_partidos.py`.
- `salida/odds_snapshots_2026.csv` y `salida/cuotas_sharp_2026.csv`: cuotas más recientes por `game_id`.
- `salida/mercado_publico.json`: lectura sharp vs público por partido (Pinnacle/bolsas contra DraftKings/FanDuel/BetMGM...): movimiento de cada grupo desde la apertura, brecha y señales (SHARP, SOLO PUBLICO, PUBLICO cargado, SHARP CONTRA PUBLICO, LINEA). Se refresca en cada foto de The Odds API (`utilidades/mercado_libros.py --ver`). No son splits reales de boletos/dinero.
- `salida/validacion_mercados.json`, `salida/validacion_futbol.json`: estado y métricas de cada mercado.
- `salida/track_record.json`, `salida/historial_calificado.csv`, `salida/historial_predicciones_calificado.csv`.
- `salida/decidir.json` y `salida/historial_decidir.csv`: sistema estimado de béisbol (`utilidades/decidir.py`): p_modelo (ELO + diferencial + abridor),
  p_final (Pinnacle 75% + modelo 25% en logit), pick de mayor EV (ML, cuota desde 1.70), confianza alta/media/baja/mínima (stake 3/2/1/0%)
  y conteo de señales de la lectura a favor / en contra. Coeficientes en `modelos/decidir_beisbol.json` (`utilidades/pesos_capas.py`).
- `salida/picks_del_dia.json` y `salida/historial_picks_dia.csv`: LA LISTA OFICIAL (`utilidades/picks_del_dia.py`): decisión de ganador y total
  para todos los partidos, y los mejores picks del día (beisbol: sistema estimado con confianza alta/media; demás deportes: Pick Premium
  premium/pick con EV ≥ 2%; cuota desde 1.70 sin tope; hasta un ganador y un total por partido; máximo 4 al día y 10% del bank). Solo ganador y totales. Cada pick lleva
  confianza, `por_que_si` y `por_que_no` (en picks_del_dia.json y en historial_picks_dia.csv).
  Se excluye (liga, mercado) cuando el historial en vivo promete ≥10 pp más de lo que acierta (n≥30, z≥2): `picks_del_dia.descalibrados()`.
  Al 6-oct-2026: totales de NCAAF (60% vs 39%, n 57) y games de WTA (58% vs 44%, n 57). Leans, mínima, revisar y lecturas
  sin precio se miden pero no son picks. Es lo único que se recomienda y lo que mide el track record público.
- Capa cualitativa (9-oct-2026, `nucleo/angulos.py`): cada partido de `picks_del_dia.json` trae `angulos` (situacionales activos con las
  mismas definiciones del minado: descanso, segunda noche, gira, rachas de 5, revancha, bajon, sandwich, primer juego en casa, fin de
  temporada, tras perder por mucho) con su efecto medido fuera de muestra (`modelos/angulos_medidos.json`, de trabajo/minar; se regenera con
  `python -m nucleo.angulos --catalogo`). Ninguno paso: no cambian p ni EV; se cuentan a favor / en contra del pick (|efecto| < 1 pp no
  cuenta) en por_que_si / por_que_no y en `historial_picks_dia.csv` (angulos, angulos_favor, angulos_contra). Todos los partidos se
  registran antes de empezar en `salida/historial_angulos.csv`; `utilidades/medir_angulos_vivo.py` los mide contra el resultado
  (`salida/angulos_vivo.json`, mismo protocolo). Uno que pase se le lleva a Alejandro; nada gana peso solo.
  Tanda 3 (9-oct, `utilidades/minar_angulos_tanda3.py`, `trabajo/minar/2026-10-09_tanda3.md`, k 35): pasan K14 ausencias NBA
  (z 3.97, +7.3 pp por 48 min de ausentes; en vivo sale del reporte de lesiones 'Out') y T1 minutos del partido anterior ATP
  (z 3.87, +3.4 pp por hora de mas del rival). APLICADAS con peso (aprobado 9-oct): plataforma.py suma beta*x al logit
  (NBA K14 beta 0.308 por 48 min, ATP T1 beta 0.164 por hora; `modelos/capas_ausencias_minutos.json`,
  `utilidades/pesos_ausencias_minutos.py`; K14 sigue pasando sobre la base de produccion, z 3.89). Se ven en
  modelo.capa_ausencias / modelo.capa_minutos y no se cuentan otra vez en la capa cualitativa. T3 carga de 14 dias en tenis mejora
  mucho pero al reves de lo registrado (el que trae mas partidos rinde mas): hipotesis nueva para medir en vivo.
  Tanda 4 (9-oct, `utilidades/minar_angulos_tanda4.py`, `trabajo/minar/2026-10-09_tanda4.md`, k 81): agrupados por liga,
  totales contra tasas de anotacion y contra el cierre (futbol O2.5, NFL), derbi y jugador local en tenis. Nada nuevo pasa
  (T2 tenis pasa sobre el modelo pero sobre la capa T1 da z 0.25). Coors +2.1 carreras (ya en la capa de parque).
  La parte A da el efecto de los 136 con IC y encogido (Bayes empirico): `2026-10-09_tanda4_resultados.json`.
  Tanda 5 (9-oct, `utilidades/minar_angulos_tanda5.py`, `trabajo/minar/2026-10-09_tanda5.md`, k 77; ideas de professormj):
  rachas cortadas, frio vs caliente, sequia, sorpresa, paliza, abridor vapuleado (LMP). Pasa S4 frio contra caliente en
  beisbol (z 2.02, +4.0 pp en toda la muestra; en los demas deportes va al reves). APLICADO con peso en beisbol (aprobado
  9-oct: "se aplica todo a beisbol"): plataforma.py suma beta 0.161 * x al logit (x +1 local frio contra visita caliente,
  `utilidades/pesos_frio_caliente.py`, clave beisbol_S4 en `modelos/capas_ausencias_minutos.json`); se ve en
  modelo.capa_frio_caliente y decidir.py lo suma a p_modelo.
- REGLA (9-oct-2026, Alejandro: "nunca lo olvides"): TODOS los angulos medidos se ponen donde apliquen, en cada partido y en
  cada analisis, con lo que moverian. Ganador: `nucleo/angulos.calcular` (tandas 1-5, derbi F18, abridor vapuleado S9 en LMP).
  Totales: `nucleo/angulos.calcular_totales` (TH/TK/TB/TF/TN de la tanda 4 y TS de la tanda 5: moveria +-x goles/carreras/
  puntos con su IC); `picks_del_dia.json` los trae en `angulos_total` y en por_que_si/no de los picks de total.
  Por equipo (tanda 6, `utilidades/minar_angulos_tanda6.py`, k 127): `nucleo/angulos.calcular_equipos` da el marcador con
  angulos (ataque propio y defensa del rival, encogido James-Stein) y el total como suma; en `picks_del_dia.json` ->
  `marcador_angulos`. Pasan NHL segunda noche ataque (-0.15 goles), NBA 3 en 4 defensa (+0.93 pts), NCAAMB gira defensa (+1.46).
- Tanda 11 (13-oct-2026, `utilidades/minar_angulos_tanda11.py`, `trabajo/minar/2026-10-13_tanda11.md`, k 35, ninguno pasa):
  S11 perdio su ultimo, S12 racha en dosis, S13 perdio cerrado, S15 persecucion del modelo, S16 deriva del modelo, en todos los
  deportes. PROBABILIDAD AJUSTADA (pedida por Alejandro el 13-oct): `nucleo/angulos.ajustar` -> `picks_del_dia.json`
  `prob_ajustada` = p pura del modelo y p ajustada con TODOS los angulos activos (suma en logit de mueve_pp, uno por familia,
  tope 5 pp, sin repetir los que ya tienen peso). Es un segundo numero: la p del modelo, el EV y los picks no cambian.
  `nucleo/angulos.balance` -> `balance_angulos`: angulos a favor de cada equipo con sus pp y quien trae la ventaja.
- `salida/publico.json` y `salida/publico_<año>.csv` (`colectores/recolectar_publico.py`): el público medido directo: % de boletos y % de dinero
  por lado (ML, spread, total) del tablero público de Action Network (NFL, NBA, MLB, NHL, NCAA) y número de notas de Google News por equipo
  en 48 h. Los porcentajes son la MEDIANA de las casas que reportan (0 y 100 = sin dato). Cada pick oficial guarda `publico_boletos`,
  `publico_dinero` y las notas; `calificar_picks.py --ver` los agrupa en "público con el pick / contra el pick / contra pero el dinero con
  el pick / repartido", que es la prueba de si ir contra el público paga.
- `salida/historial_picks_dia.csv` guarda, por pick, `mov_linea` (movimiento de la línea sharp EN EL LADO DEL PICK desde la apertura,
  en puntos porcentuales; de `mercado_publico.json`) y `senales_mercado`. Es contexto que se mide: no cambia `p` ni el EV.
  `utilidades/validar_movimiento.py` mide si ir con el movimiento paga (apertura vs cierre de `cuotas_sharp_<año>.csv` contra el
  resultado real): n, esperado vs real, z, unidades, por liga y por mitades, con el veredicto del protocolo (n≥300, z≥2.0, las dos
  mitades). Corre en cada actualización. Mientras diga `SIN VALIDAR` no decide nada.
  `utilidades/validar_contrapublico.py` mide las reglas clasicas de ir contra el publico como apuestas sombra de 1 u:
  R1 under cuando el over trae ≥80% de los boletos, R2 dog cuando el favorito trae ≥70%. Usa el precio sin vig como
  esperado (del over/under cuando el colector lo guarda, −110 si no) y da n, z, unidades, por liga y por mitades.
  Corre en cada actualización. R3 (el favorito no cubre) falta: el CSV no guarda precio de spread ni marcador por equipo.
  `utilidades/validar_publico.py` dice si ese dato sirve: cobertura, % de extremos, correlación entre boletos y probabilidad implícita
  (el público apuesta favoritos: r 0.6–0.9 = creíble) y la brecha dinero−boletos por partido.

- Capa de totales (9-oct-2026, Alejandro: "quiero los totales ya validados y listos"; `nucleo/capa_totales.py`, minado en
  `trabajo/minar/2026-10-09_capa_totales.md`, k 161): T* = a + b*T_modelo + c*media de liga con olvido + d*ritmo de los dos
  equipos + nivel reciente (ultimos 300 residuos); over/under con la distribucion de residuos del ultimo ano. La validacion
  oficial la ajusta bloque a bloque con 24 meses de precalentamiento y califica "Total esperado (capa)" y "Over/Under (capa)";
  al final escribe `modelos/capa_totales.json`. Over/Under (capa) publicable: NCAAMB z 34.6, NBA 9.7, NCAAFB 5.5, LMP 5.0,
  MLB 4.8, NPB 3.5, NFL 3.0. NHL y KBO no pasan (siguen con el total del modelo). plataforma.py usa la capa solo donde paso
  (modelo.capa_totales, total_modelo guarda el del modelo y los marcadores se escalan). NBA: la capa espera 15 juegos de
  temporada por equipo (en oct-nov subestima 6.4 puntos). decidir_v2 usa sus residuos tambien en lineas alternas.
  Basquet con POSESIONES (10-oct-2026, aprobado: "si cambialo"; tanda 8): NBA y NCAAMB suman e*P (P = posesiones de los
  dos en sus juegos, ultimos 5 de la temporada / media de la liga - 1; `CT.Posesiones`) con coeficientes y residuos propios
  (coef_pos, residuos_pos en capa_totales.json); sin P (menos de 10 juegos con box) se usa la capa de siempre.
  Validacion oficial: NBA total skill 5.2 -> 5.5 % (z 5.98), O/U 6.5 -> 6.7 % (z 9.80); NCAAMB total 9.0 -> 9.1 %,
  O/U 11.2 -> 11.3 % (z 34.7). El sesgo del total crece (NCAAMB -1.71 puntos, 0.098 desv., justo bajo el limite 0.10).
- Motor de carreras (10-oct-2026, APLICADO, Alejandro: "aplica ya todo lo relevante"; `nucleo/motor_carreras.py`, minado en
  `utilidades/motor_carreras.py` y `trabajo/minar/2026-10-10_motor_carreras.md`): ataque y defensa por equipo con Kalman +
  abridor (LMP, NPB) + parque, binomial negativa; contra produccion reproducida (media3 + abridores + parque + capa).
  `modelos/motor_carreras.json` (se regenera con `python utilidades/motor_carreras.py --guardar`) dice que se aplica por liga:
  LMP total esperado y carreras por equipo del motor (MAE z 2.49 vs capa; el O/U sigue con la capa); MLB O/U apilado
  capa + motor (z 2.11; plataforma en la linea .5 del mercado, decidir_v2 en cada linea .5); mercado "Carreras local/visita X.5"
  publicable en LMP local (z 3.19), MLB local (2.84) y visita (2.78), NPB local (3.42); en lo demas es contexto (sin_validar).
  El ganador NO cambia (el motor no le gano a media3). Se ve en modelo.motor_carreras y en extra; historial_predicciones
  registra "Carreras local/visita" y calificar_picks los califica. Cuotas de totales por equipo: SportsGameOdds (LMP,
  mercado team_totals en cuotas_casas.json). Inicio de temporada (el modelo espera 5 juegos): el motor sale como contexto en
  rec.motor_carreras, sin picks (su ganador en los primeros 5 juegos no le gana a la tasa historica: LMP z -0.26, n 150).
  Las lista oficial sigue con ganador y total; los totales por equipo son lectura con estado de valor en mercados.
- Picks de totales (9-oct-2026): la lista oficial admite hasta un ganador y un total por partido (tope 4 al dia); Picks IA
  puede guardar dos lecturas por partido (ganador y total). En beisbol el total pasa por decidir_v2 y el ganador sigue en
  decidir.py. "Publicable" = le gana a la tasa historica; contra la linea de la casa se mide en vivo.
- LMP (9-oct-2026): validacion oficial en `validacion_mercados.json` (beisbol_lmp: ganador z 2.6, run lines, Over/Under
  (capa) z 5.0). Cuotas: The Odds API no la cubre; `colectores/recolectar_cuotas_sgo.py` las baja de SportsGameOdds
  (secreto SGO_KEY, plan gratis 2,500 objetos al mes, foto cada 3 h en cuotas.yml) y las mezcla en cuotas_casas.json con
  sport baseball_lmp. "Tucson Baseball Team" (2025-26) = Mayos de Navojoa (`nucleo/io.EQUIPO_ALIAS`; el factor de parque
  sigue siendo el de la sede real). Capa de abridores: en LMP y NPB se aplica la parte del total (paso) y no la del ganador
  (`nucleo/abridores.aplica`). Action Network no cubre LMP: sin publico medido. Reglas nuevas 2026-27 (reloj de pitcheo,
  ABS, 3 bateadores por relevista): el nivel reciente de la capa se ajusta solo con los primeros juegos; se mide en vivo.
- Cuotas de LMP capturadas (26-oct-2026, Alejandro: "siempre extrae esas cuotas"): en CADA analisis de LMP se sacan los
  momios de scores24 (paginas `m-DD-MM-AAAA-<local>-<visita>-prediction`; la fecha del enlace es UTC = dia CDMX + 1; Bovada
  cuando lo nombra) y las capturas de Novibet que pegue Alejandro (con hora de captura), y se agregan a
  `semillas/lmp_cuotas_2026.csv` (una fila por momio: fecha_cdmx, local, visita, fuente, casa, captura, mercado_tipo ML|Total|TT,
  equipo_total, lado, linea, momio, final_local, final_visita). Nunca se entregan como archivo aparte.
  `utilidades/analizar_cuotas_lmp.py` (cada hora en cuotas.yml) -> `salida/cuotas_lmp_analisis.json`: lado publicado contra
  resultado por rango de momio, local/visita, over/under y linea; modelo contra mercado (Brier en el mismo juego, sombra EV 4 %);
  total del modelo contra la linea y el real; movimiento entre capturas de Novibet. Descriptivo: no cambia p ni picks.

- Vigia de LMP (28-dic-2026, Alejandro: "si, arma todo"): `.github/workflows/vigia_lmp.yml` + `colectores/vigia_lmp.py`. Una corrida se queda viva y revisa cada
  10 min hasta que empieza el ultimo juego: alineacion y abridor con la hora en que se vieron (`salida/lmp_alineaciones_<T>.csv`), recorrido de la cuota de
  Pinnacle (`salida/lmp_lineas_<T>.csv`) y apertura contra cierre por juego (`salida/lmp_apertura_cierre.csv`). <T> = ano en que empieza la temporada.
  `semillas/lmp_bateadores.csv`: orden al bat y bateo por juego desde 2014. Solo guarda: no cambia p ni picks. La alineacion en el modelo de totales no
  pasa (z 0.72, `trabajo/minar/2026-12-28_alineaciones_lmp.md`).

## Hockey: SHL, Liiga, AHL y DEL (10-oct-2026, Alejandro: "igualito al de NHL")
- Datos: `colectores/recolectar_hockey_ligas.py` (fuentes oficiales: stats.swehockey.se, liiga.fi/api/v2, HockeyTech de la
  AHL, penny-del.org). Mismas columnas que NHL en `datos/hockey.csv` (columna `league`: SHL, LIIGA, AHL, DEL) mas `goals_reg`
  (goles al minuto 60), `xg` (solo Liiga) y `pp_pct`. AHL con nombre completo (sus codigos chocan con NHL: CHI, SJ).
  Diario en `actualizar_todo.py` (paso hockey_ligas, `--solo-actual`); la historia 2024-25+ entra por `semillas/hockey_ligas.csv`
  (`python utilidades/semillas.py exportar hockey_ligas` en la PC). SHL 2024-25 falta (swehockey no muestra su id).
- Calendario: `colectores/proximos_hockey.py` (como proximos_beisbol). Cuotas: The Odds API `icehockey_sweden_hockey_league`,
  `icehockey_liiga`, `icehockey_ahl` (solo eu, h2h y totals: 2 creditos por foto). La DEL no esta en The Odds API.
- Modelo: `modelos/hockey.py` entrenado por liga (`entrenar("shl")`); sin liga = NHL (los llamados viejos no mezclan).
  Liiga mezcla su xG por partido igual que NHL con MoneyPuck. Nuevo en todas las ligas de hockey: 1X2 a 60 minutos (`p_60`,
  Poisson sin calibrar; "Empate a 60 min" en la validacion: subestima el empate, 16% vs 22%, sin validar).
- Validacion (`validar_mercados.py --deporte hockey` = NHL + las cuatro, claves hockey_shl...): al 10-oct, Ganador publicable en
  Liiga (Brier +5.0%), AHL (+2.1%) y DEL (+12.1%); SHL con 412 juegos no llega a los 500 del validador. Totales sin validar
  salvo el total esperado de Liiga. Publicable = le gana a la tasa historica, no a las casas.
- Angulos: los mismos de NHL medidos en cada liga por separado (`utilidades/minar_angulos_hockey_ligas.py` ->
  `trabajo/minar/2026-10-10_hockey_ligas_resultados.json`, k 154, ninguno pasa). `nucleo/angulos.py` los pone en cada
  partido (ganador H/Q/S, totales TH/TS, por equipo) con lo que moverian. Sin altitud (H24, TH5) ni porteros (H19, H20, TH7):
  estas fuentes no traen el titular. PESO_MODELO 0.5 como NHL en decidir_v2.
- Angulos juntos (10-oct, `utilidades/minar_angulos_bayes_hockey.py`, `trabajo/minar/2026-10-10_bayes_hockey.md`): logistica
  bayesiana jerarquica con los 29 angulos de ganador y efectos compartidos entre las 5 ligas, walk-forward mensual (9,024
  partidos): z -0.95, no pasa (DEL empeora, z -3.33). Boosting z -0.54; red neuronal z -9.13 (sobreajusta). El tau elegido es
  el minimo: los angulos no agregan nada al modelo de hockey. Siguen como contexto. Los Q de las ligas nuevas ahora se
  encogen (`nucleo/angulos.encoger_crudo`).
  Basquet y beisbol (mismo dia, `utilidades/minar_angulos_bayes.py`, `trabajo/minar/2026-10-10_bayes_nba_beisbol.md`; base con
  K14 y S4 ya aplicados): basquet z 1.75 (NCAAMB 1.86, las dos mitades a favor, no llega a 2.0; NBA 0.13), beisbol z -1.20
  (NPB empeora, z -2.44). Boosting y red neuronal no pasan. Ningun angulo nuevo gana peso.
  CNN, random forest y TMLE (mismo dia, `utilidades/minar_angulos_secuencias.py`, `trabajo/minar/2026-10-10_secuencias.md`):
  CNN 1D sobre los ultimos 10 partidos de cada equipo pasa en NCAAMB (z 2.67, 2.30, 2.17, 1.26 con 4 semillas; NBA no):
  CANDIDATO, falta ensamble de semillas y medirlo en vivo; no se aplica. RF pierde en los tres deportes. TMLE dentro de
  muestra marca H2 hockey y K1/K8b/K10 NBA, pero fuera de muestra no predicen.

- Tanda 7 suerte contra rendimiento (10-oct-2026, `utilidades/minar_angulos_tanda7.py`, `trabajo/minar/2026-10-10_tanda7.md`,
  k 38): Pitagoras, juegos cerrados, dominio de tiros/yardas, PDO, BABIP, triples, perdidas, posesiones. Contra el modelo
  pasan L1 Pitagoras NCAAMB (z 2.56), L3 dominio NFL (3.54) y futbol (2.01), TL7 posesiones NCAAMB (3.80), TL4 goles por
  tiro a puerta futbol (3.24). Contra el mercado: L3 NFL z -2.97, L3 futbol -0.23, TL4 contra el cierre O2.5 z 1.92
  (en el limite). Candidatos, nada se aplica.
- Tanda 8 (10-oct-2026, `trabajo/minar/2026-10-10_tanda8.md`): A) TL7 posesiones SOBRE LA CAPA de totales pasa en NCAAMB
  (total z 4.47, O/U z 4.11) y NBA (2.97 / 2.63) (`utilidades/minar_tanda8_produccion.py`): APLICADO en la capa de
  basquet (ver capa de totales). L1 Pitagoras sobre el modelo reentrenado no pasa (NCAAMB z 1.47). B) k 16, nada pasa
  (`utilidades/minar_angulos_tanda8.py`): ponches (R1, TR1), bullpen y pitcheos del abridor LMP/NPB (R2, R3, TR2),
  triples y choque de ritmos (TR3, TR4; NCAAMB z 3.04 pero al reves: mas distintos, mas puntos), arbitro futbol
  (TR5, TR6), movimiento de Pinnacle (ML1, ML2, MLT), numero clave 3/7 y arbitro NFL (KN1, RN1).
  En produccion como contexto: `nucleo/angulos` calcula L1-L4, R1-R3, TL1-TL7 y TR1-TR4 en cada partido (box score de
  datos/<deporte>.csv; `_calendario(lg, lg)` ya no mezcla NCAAMB en NBA). Totales en vivo: `salida/historial_angulos_total.csv`
  (picks_del_dia) y `medir_angulos_vivo.py` -> angulos_vivo.json "totales". El efecto de totales tambien topa en 2 veces
  el x tipico (como el ganador).
- Tanda 9 (10-oct-2026, "pruebalo todo"; `trabajo/minar/2026-10-10_tanda9.md`, `utilidades/minar_tanda9.py`,
  `utilidades/minar_tanda9_produccion.py`): NHL equipos especiales y umpire (LMP y resto) no pasan. NBA ausencias del
  rival -> puntos del equipo PASA (z 4.44; sobre produccion, propias + rival z 4.53). Ensamble CNN 5 semillas pasa en
  NCAAMB (z 2.46). Predictor de ESPN (BPI/FPI; `colectores/recolectar_predictor_espn.py`, workflow manual
  `predictor_espn.yml`, `datos/equipos/espn_predictor.csv`) sobre el modelo PASA en NCAAMB (z 9.10), NBA (3.87) y NCAAF
  (4.66); en NFL contra el mercado va al reves. Sin señal de fuga (en NFL ESPN sola pierde contra el mercado, z -5.96);
  desde el 10-oct cuotas.yml guarda la proyeccion ANTES de cada juego en `salida/espn_predictor_vivo.csv`. Torvik: 403
  desde Actions. Sonda de fuentes: workflow manual `sonda.yml` (avisos).
  APLICADO (10-oct-2026, Alejandro: "aplicalo"):
  * Capa ESPN en el ganador de NCAAMB, NCAAF y NBA (`nucleo/capa_espn.py`, `modelos/capa_espn.json`): logit p = logit p_modelo
    + beta (logit p_ESPN - logit p_modelo), beta NCAAMB 0.838, NCAAF 0.886, NBA 0.651 (despues de K14 en NBA). p_ESPN sale de
    `salida/espn_predictor_vivo.csv` (colector --vivo ANTES de plataforma en cuotas.yml y actualizar.yml); sin foto, p = modelo.
    Se ve en modelo.capa_espn y en la nota. NFL no.
  * NBA ausencias en los puntos por equipo (`modelos/capas_ausencias_minutos.json` -> nba_puntos_ausencias: propia -1.21,
    rival +1.76 por 48 min, toda la muestra n 9,664): plataforma mueve x_home/x_away y el margen, el total queda igual;
    `nucleo/angulos.minutos_ausencias_nba`. Se ve en modelo.capa_ausencias_puntos.
  Pendiente: la red convolucional de NCAAMB (probarla sobre el modelo con ESPN; pasarla a stdlib).
- Motor de goles (10-oct-2026, `nucleo/motor_goles.py`, `utilidades/motor_goles.py`, `trabajo/minar/2026-10-10_motor_goles.md`):
  Kalman de ataque/defensa/portero + xG + segunda noche contra produccion reproducida (xG, GSAx, b2b, capa). Nada pasa en NHL,
  AHL ni Liiga (DEL y SHL sin muestra): no se aplica. Empate a 60 min: ni modelo ni motor le ganan a la tasa de la liga ->
  APLICADO en plataforma: p_60 empate = tasa de la liga (`motor_goles.tasa_empate60`, ultimos 1,500 juegos), local y visita
  con la proporcion del modelo (la AHL solo se cotiza a 3 vias).

## NHL: ganador con los jugadores de esa noche (30-dic-2026, Alejandro: "Necesito mejorar la NHL")
- `utilidades/nhl_jugadores.py` (numpy, scipy, lightgbm; antes de plataforma.py en actualizar.yml) -> `salida/nhl_jugadores.json`: valor de cada patinador y portero con
  quien esta en el hielo (NHL_DB). `nucleo/nhl_jugadores.py` da el ganador; el hándicap y los goles por equipo se mueven con el; el total no cambia.
  Contra el modelo anterior, 2018-19 a 2026-27, n 10,719: ganador z 5.98, 59.3 contra 58.8 %. `trabajo/minar/2026-12-30_nhl_jugadores.md`.
- Alineacion: la del ultimo juego sin los que ESPN da fuera. Se ve en `modelo.jugadores_nhl`. `EDGELINE_NHL_JUGADORES=0` regresa al anterior.
- Con linea de la casa sigue mandando la casa. Casa y modelo juntos (`p_con_casa`) mejoran a la casa apenas (z 2.00) y no en 2024-25 ni 2025-26: SOLO seguimiento sin
  dinero (`salida/historial_nhl_jugadores.csv`). p 55 %+ a 1.80+: 283 de 488 (58.0 %). No prometer 60 %. Con 100 juegos de esos se le lleva a Alejandro.
- Reentrenar una vez al ano, al cerrar la temporada: utilidades/externos_nhl/ (LEEME.md).

## Totales por fuerzas de equipo (29-dic-2026, Alejandro: "que dejes el mejor")
- `nucleo/totales_fuerza.py` + `utilidades/totales_fuerza.py` (numpy, antes de plataforma.py) -> `salida/totales_fuerza.json`: en NCAAMB, NBA, NCAAF y NFL el
  total sale de la capa mezclada con fuerzas de ataque y defensa por rendimiento. Error medio: NCAAMB 13.71 -> 13.43 (z 11.9), NBA 14.97 -> 14.75 (6.6),
  NCAAF 12.91 -> 12.71 (4.6), NFL 10.77 -> 10.71 (2.2, justo). Contra la linea de la casa el lado sigue cerca de 50 %: no prometer ahi.
- LMP: el total de la ficha es el del modelo bayesiano (`salida/bayes_lmp.json`, `modelo.total_bayes`), el mismo que decide los picks (3.413 -> 3.374, z 2.9).
- `EDGELINE_TOTALES_FUERZA=0` regresa a lo anterior. Medicion y lo que no paso: `trabajo/minar/2026-12-29_totales_fuerza.md`.

## NFL: motor de puntos y peso del modelo (10-oct-2026)
- `nucleo/motor_puntos.py` (ataque, defensa y QB titular con Kalman, viento, divisional; `utilidades/motor_puntos.py`,
  `trabajo/minar/2026-10-10_motor_puntos.md`): le gana a modelos/americano.py sin llegar a z 2 (ganador 1.65, total 1.41) y
  pierde contra el cierre (moneyline z -4.13, spread -3.33, total -2.79); apilado con el cierre no suma. Solo contexto en
  plataforma (modelo.motor_puntos y extra), sin peso.
- Capa QB (11-oct-2026, Alejandro: "que lo ponga como capa extra de considerar si esta el quarterback o no"): el modelo no
  ve al QB. `plataforma._capa_qb` cruza el QB titular del motor de puntos con el reporte de lesiones de ESPN; si sale
  Out/Doubtful/IR recalcula el motor con un QB de reemplazo y guarda `modelo.capa_qb` (cuanto moveria p y el total) y la
  nota. Contexto: no cambia p. decidir_v2: QB fuera en el lado del pick de ganador = minima; QB fuera en un total = baja
  un nivel; QB del rival fuera = por_que_si; Questionable = aviso en por_que_no.
- `decidir_v2.PESO_MODELO["nfl"]` 0.5 -> 0.0 (aprobado): con 0.5 la mezcla empeora al cierre (moneyline z -2.59, spread
  -2.57, total -2.13, 2023-2026). Desde el 10-oct (noche) ese peso solo vale para la sombra: p final = modelo (ver abajo).

## NFL: fuerza con quarterback (27-dic-2026, Alejandro: "afina tu analisis y predicciones de NFL")
- `nucleo/fuerza_nfl.py` + `modelos/fuerza_nfl.json`: ganador, margen y spread del modelo NFL salen de la fuerza de equipo + QB titular (lineas de
  partidos pasados, margenes y EPA). 2019-2026, n 2,179: acierta 66.0 % contra 64.0 % del ELO y 64.4 % del motor (z 4.83 contra los dos, las dos
  mitades). La casa acierta 66.5 % y sigue mandando en `publicada`. `trabajo/minar/2026-12-27_fuerza_nfl.md`.
- `modelo.fuerza_nfl` trae margen, QB usados, `p_home_elo` y `margen_elo`. `EDGELINE_FUERZA_NFL=0` regresa al ELO. El total no cambia.
- nfl_lineas.csv y el QB titular de ESPN (`salida/nfl_qb.json`) se bajan en cada `actualizar_todo.py`. De octubre a diciembre de 2026 no se bajaban y
  el motor de puntos corrio sin QB: sus lecturas NFL de esas fechas no sirven para juzgar al QB.
- Spread: 3+ puntos de diferencia con la linea cubre 52.9 % (n 401): sin ventaja demostrada, no es argumento para dinero.

## Totales por equipo: validacion y lista oficial (10-oct-2026, Alejandro: "quiero que los totales entren en validacion y prediccion")
- `validar_mercados.py` califica "Carreras local/visita O/U" (beisbol, con el motor de carreras as-of) y "Goles local/visita O/U"
  (hockey, goles esperados del modelo + prorroga) a la linea ~promedio de cada lado contra la tasa historica. Al 10-oct publicables:
  MLB local (Brier +0.8 %) y visita (+2.4 %), NPB los dos (+2.6 / +2.1 %), KBO local (+1.6 %), LMP local (+4.8 %); NHL los dos
  (+1.4 / +1.6 %), Liiga los dos (+3.9 / +2.4 %), AHL local (+2.0 %), DEL visita (+5.6 %). SHL sin muestra.
- plataforma: `modelo.totales_equipo` (prefijo Carreras/Goles, lineas, p_over por lado, cuotas team_totals); filas "Carreras
  local 4.5" con estado VALOR solo donde la validacion lo certifica (NO_PUBLICABLE por (liga, "Carreras local")...). Se
  registran en historial_predicciones y se califican.
- `picks_del_dia.py`: tercer mercado de la lista oficial (uno por partido, EV >= 2 %, cuota >= 1.70, estado valor, 1 u).
  Cuotas: solo LMP (SportsGameOdds). MLB/NHL/AHL piden el endpoint por evento de The Odds API (team_totals): pendiente.
- SHL 2024-25: id 15977 en swehockey (`SHL_IDS`); si la temporada falta en los datos, el colector la baja una vez.
  Liiga SaiPa @ Lukko del 10-oct: la liga lo movio al 25-feb-2027 (liiga.fi); The Odds API tenia la fecha vieja.

## Peso del modelo frente a Pinnacle, dinamico (10-oct-2026, Alejandro: "armalo")
- `utilidades/pesos_dinamicos.py` (cada hora en cuotas.yml, despues de clv.py) junta cada prediccion del modelo con la foto de
  Pinnacle al registrarla (clv_detalle.csv) y su resultado, y busca por (liga, Ganador|Total) el w que mejor predice:
  p = sig((1-w) logit Pinnacle + w logit modelo). Escribe `salida/pesos_dinamicos.json` (w_vivo, n, z, mitades, Brier).
- `nucleo/pesos_dinamicos.peso(liga, tipo, previo)` = (n * w_vivo + 300 * previo) / (n + 300); lo usan decidir_v2 (previo
  PESO_MODELO de la liga) y decidir.py (previo 0.25). Con poca muestra manda el previo; con mucha, lo que se mide en vivo.
  Al 10-oct: 544 predicciones; nada con z >= 2 todavia (la mayor: NHL spread z 1.71).

## Probabilidad = mezcla con Pinnacle (18-oct-2026, Alejandro: opcion 2; REEMPLAZA la seccion de abajo)
- `decidir_v2.P_DESDE` y `decidir.P_DESDE` = "mezcla" por defecto: p_final = Pinnacle sin vig movido hacia el modelo en logit
  con peso FIJO: ganador 0.35 (modelo 35 %, Pinnacle 65 %; NFL 0.0), total 0.0 (p = Pinnacle). `decidir_v2.PESO_FIJO`,
  `PESO_FIJO_LIGA`, `decidir.PESO_MODELO` 0.35. Los pesos dinamicos quedan solo como medicion. Sin Pinnacle ni consenso, p = modelo.
- Motivo: `trabajo/minar/2026-10-18_mezcla_pinnacle.md` (947 lecturas, 1-18 oct): Pinnacle predice mejor que el modelo
  (z 2.46); en totales el mejor peso del modelo es 0; modelo solo -37.32 u en 314 apuestas, mezcla 0.35 -10.82 u en 161.
- La p del modelo se sigue mostrando primero en cada partido (lectura pura); la mezcla decide EV y pick.

## Capa bayesiana de angulos (27-nov-2026, Alejandro: "si hazlo")
- `nucleo/capa_angulos.py`: despues de la mezcla, `decidir_v2.decidir_mercado` suma en logit los angulos activos:
  logit(p) = logit(p_mezcla) + sum(beta_i * x_i). Los beta salen de UNA logistica con offset logit(p mercado sin vig) y
  prior N(0, sd) por angulo (0.15-0.20 si paso el protocolo, 0.06-0.08 si no), ajustada juntos (el traslape se reparte,
  no se suma dos veces). Tope +-0.35 logit por partido. Se reajusta en cada corrida (Actions: paso "Capa bayesiana de
  angulos") y escribe `salida/capa_angulos.json`.
- Un grupo se aplica solo si en el 30 % mas reciente no empeora la log-loss del mercado (`activo`).
- Grupos v1: `lmp_ganador` (local perro, visitante perro 35-40 %, local 3+ derrotas, visita 3+ victorias; betexplorer
  2013-2026, n 3,791, prueba z +1.38: ACTIVO) y `nfl_total` (viento 10-20 mph aire libre, noche, lunes, spread <= 3,
  descanso 10+; nfl_lineas 2018-2026, n 2,253, prueba z -0.69: INACTIVO; el viento fue 48.3 % y 50.9 % under en 2024 y 2025).
- Cada lado guarda `p_sin_angulos`, `angulos_capa`, `angulos_pp`; cada angulo aparece como senal con sus pp.
- Lo que no entra todavia: MLB dia -> under (abril 2027), LMP doble cartelera y frio (muestra corta), totales LMP por linea
  (la temporada 2026-27 va 55.7 % over en lineas 8-9.5). Medicion: proyecto claude/angulos-beisbol-clima-totales-2026-11-27.md.

## Capa de totales NFL ACTIVADA (29-nov-2026, Alejandro: "si, arriba esa capa")
- `nucleo/capa_angulos.GRUPOS["nfl_total"]`: VIENTO_10_20 (prior 0.20), NOCHE y SPREAD_LE3 (0.15, pasan el protocolo: z -3.49 y
  -3.86 contra el cierre 2018-2026), LUNES (0.08), DESCANSO10 (0.06) y BASE (termino constante, 0.06). `FORZAR_ACTIVO`
  la deja activa aunque la prueba del 30 % reciente salga negativa (z -0.61); el JSON lo marca con "forzado": true.
- Walk-forward por temporada 2020-26 con estos 6 terminos: +3.87 milesimas de log loss (z 2.13, mitades +5.16/+2.58),
  ROI EV >= 3 % +12.0 % (n 421, z 2.59); 2024+ -1.72. Se mide en vivo: si en 150 totales NFL con capa el log loss
  empeora contra Pinnacle con z <= -1.5, se apaga. Medicion: proyecto claude/mineria-nfl-angulos-bayes-2026-11-29.md.
- Ganador NFL: la capa con 40 angulos empeora (z -1.21): no se activa. Pasan solo como contexto: QB suplente -2.4 pp,
  perdio cerrado el previo -4.6 pp (los dos en contra del equipo).

## Decision mixta bayesiana + Hanlon, EN SOMBRA (1-dic-2026, Alejandro: "deja armado todo listo")
No cambia la lista oficial (picks_del_dia.json). Corre en Actions despues de la capa de angulos en sombra y se mide sola.
- `nucleo/decision_mixta.py` + `utilidades/decision_mixta.py` (stdlib). Salida `salida/decision_mixta.json`, registro
  `salida/historial_decision_mixta.csv`, calificacion `--calificar` -> `historial_decision_mixta_calificado.csv` y
  `decision_mixta_resumen.json` (lista mixta contra lista oficial). Config: `modelos/decision_mixta_config.json`.
- Probabilidad: previa = mercado sin vig (Pinnacle sd 0.12 logit, consenso 0.18, sin mercado 0.40) + modelo con el
  peso medido del repo (media = mezcla de siempre; varianza + (w x 0.30)^2) + capa de angulos en sombra + filtro de
  local perro LMP + osciladores (peso medido 0). Salen p posterior, sd y P(EV > 0).
- Hanlon: puntaje = (A + 2B) x C. A = EV (10 % = 10), B = P(EV>0) (0.50 = 0, 0.95 = 10), C = eficacia de la liga y
  el mercado (validado +4 / sin validar +1, CLV hacia el modelo +3, track record positivo +2, capa activa +1,
  descalibrado = 0). PEARL (todos o nada): pertinencia, economia (cuota en rango, EV > 0), aceptabilidad (reglas del
  repo: mercados vetados, Pinnacle en ganador LMP/LIDOM/LVBP, brecha < 15 pp), recursos (sin tope desde el 1-dic),
  disponibilidad (no empezado; `casas_usuario` si se llena).
- Momento (NHL, MLB): `modelos/capa_momento.json` (entrena `utilidades/entrenar_capa_momento.py`, fuera de Actions).
  Los angulos predicen el movimiento apertura -> cierre (walk-forward NHL corr 0.25, MLB 0.16); recomienda "apostar ya"
  o "esperar al cierre" para el lado elegido. Proyecto: claude/angulos-momento-linea-2026-12-01.md.
- Filtro de local perro LMP: `modelos/filtro_perro_lmp.json` (entrena `utilidades/entrenar_filtro_perro_lmp.py`).
  Walk-forward 2016-2026 con rasgos de produccion: local perro con EV > 8 % n 329, ROI +10.2 %, z 1.73 (no pasa z 2);
  los rechazados +0.3 %. Solo corre con precio de mercado en el juego. Proyecto: claude/lmp-modelo-angulos-cuotas-2026-12-01.md.
- Rasgos as-of con una sola definicion para entrenar y predecir: `nucleo/rasgos_equipo.py`, `nucleo/abridor_asof.py`.
- Filtro neutro (1-dic-2026, Alejandro: "que no haya rango de cuotas, algo mas neutro"): sin tope de picks ni de bank, sin rango de
  cuota y sin tope de brecha; entra todo con EV > 0 y P(EV>0) >= 0.70 (`p_ev_pos_min`), ordenado por Hanlon, uno por partido.
- Sin Pinnacle no se frena (1-dic-2026, Alejandro: "no quiero que eso frene las predicciones"): el ganador de LMP/LIDOM/LVBP pasa PEARL con la cuota que se encuentre en linea (previa con sd de consenso o del modelo).
- Modelos LMP en sombra (1-dic-2026, Alejandro: "mete los modelos a la sombra"): `nucleo/lmp_sombra.py` + `utilidades/lmp_sombra.py`
  (momios de semillas/lmp_cuotas_2026.csv; Novibet con `utilidades/leer_novibet.py`) -> salida/lmp_sombra.json e historial_lmp_sombra.csv.
  Ganador con serie (modelos/lmp_ganador_serie.json): walk-forward EV > 6 % n 703, ROI +9.0 %, z 2.31; 2024+ +5.6 % (z 0.83).
  Totales residual (modelos/lmp_totales_residual.json): con rasgos de produccion EV > 6 % n 1,116, ROI +3.7 %, z 1.34; 2024+ -3.1 %;
  subestima el total de 2026-27 (como el motor): solo registro. Entrena `utilidades/entrenar_lmp_sombra.py` (numpy). claude/afinacion-lmp-2026-12-01.md.
- Para darle dinero: 4 semanas de registro, lista mixta con ROI > lista oficial en el mismo periodo y aprobacion de Alejandro.

## Montos (27-nov-2026, Alejandro: "mi stake sera de 1000", "tope diario unos 3 mil"; bank 10,000 MXN)
- Stake FIJO de 1,000 MXN por pick en todas las ligas y niveles (`picks_del_dia.STAKE_FIJO_MXN`; NHL tambien). Tope diario
  3,000 MXN (`TOPE_BANK` 0.30) = maximo 3 picks al dia. La confianza (alta/media/baja) queda como dato; 0 u sigue siendo 0.
  Reemplaza los montos 600/300/150 de la skill.

## Cuotas de todas las ligas (27-nov-2026, Alejandro: "necesito cuotas de todas las ligas, buscalas siempre y almacenalas")
- En CADA analisis, si una liga no trae cuotas en el repo, se buscan en internet (BetExplorer, Pinnacle, Caliente, Covers,
  etc.) y se GUARDAN en `semillas/cuotas_manuales_2026.csv` (liga, fecha_cdmx, local, visita, fuente, casa, captura,
  mercado ML|Total, lado, linea, cuota_decimal) con commit, ademas de usarlas para el EV.
- Pinnacle (`colectores/recolectar_cuotas_pinnacle.py`): LMP, LMB y ahora LVBP, LIDOM y ABL (id buscado por nombre en
  /sports/3/leagues). BetExplorer diario (`.github/workflows/betexplorer_diario.yml`): cierre de LMP, LVBP y LIDOM.

## Ligas de invierno validadas (27-nov-2026, Alejandro: "ya no quiero que nada este sin validar")
- `validar_mercados.py --deporte beisbol` valida tambien LVBP, LIDOM y ABL con 72 meses (`MESES_INVIERNO`), mismo criterio.
- Total (capa) PUBLICABLE: LVBP z 4.8 (n 1,839), LIDOM z 2.43 (n 720). ABL sin muestra (n 549 lineas, z 0.06).
- Ganador del modelo NO pasa (LVBP z -1.19, LIDOM -1.24, ABL +1.57 con n 183): el ganador de LMP, LVBP, LIDOM y ABL sale
  del mercado (`decidir_v2.MERCADO_BASE`, peso del modelo 0): con Pinnacle en el partido, el mercado cuenta como validado y el
  pick sale de una cuota mejor que la justa de Pinnacle + capa de angulos. Sin Pinnacle: 0 u en el ganador.

## LMP, mediciones del 27-nov-2026 (contra el cierre de BetExplorer, proyecto claude/lmp-ajustes-2026-11-27.md)
- Peso del modelo en el ganador: la mezcla 0.35 EMPEORA al mercado fuera de muestra (z -1.88, 612 juegos desde 2024-25;
  6 de 7 temporadas en contra). w libre ajusta 0.79 en muestra pero da z -1.41 fuera. APLICADO 27-nov (Alejandro: "lo que
  quiero es ganar"): `PESO_FIJO_LIGA[("lmp","Ganador")] = 0.0` y filtro de direccion (`FILTRO_DIRECCION`): si el modelo da
  al lado del pick menos que el mercado (p_modelo < p_sharp), 0 u. Se regresa el peso cuando el modelo (con abridor/lineup) le gane al cierre.
- Ganador con todos los angulos (B, Q, S + los 4 de mercado) sobre la mezcla: z +0.92 (no pasa); solo los 4: z +0.19.
- Capa de totales (doble cartelera, frio, viento adentro, calor, linea 8-9.5, base): z +0.31 y walk-forward negativo en
  9 de 11 temporadas: no se aplica. Doble cartelera queda como senal de contexto en decidir_v2 (`_senal_doble`).
- Abridores: `nucleo/abridores._buscar_latino` empareja nombres de prensa con el box (acentos, Pat/Patrick, Randall/Randy,
  apellido + inicial o equipo).

## Probabilidad = modelo, Pinnacle de referencia (10-oct-2026, Alejandro: "tengo mi modelo y angulos y todo mi poder estadistico y luego buscar en que casa paga bien")
- `decidir_v2.P_DESDE` y `decidir.P_DESDE` = "modelo" (variable `EDGELINE_P_DESDE`; "mezcla" regresa al sistema anterior): en
  todos los deportes p_final = p del modelo con sus capas; el EV es contra la mejor casa. Pinnacle se muestra como referencia
  (p_sharp, diferencia en pp). La mezcla anterior (PESO_MODELO y pesos dinamicos) se guarda como sombra: `p_mezcla`,
  `ev_mezcla` en las decisiones y `p_pinnacle`, `p_mezcla`, `ev_mezcla` en `historial_picks_dia.csv`, para medir en vivo cual rinde.
- Aviso que sigue: ganador 10+ pp arriba de Pinnacle = minima, 0 u, "revisar" (15+ "buscar la causa"); total 10-15 pp baja
  un nivel, 15+ minima. Lineas compradas con EV > 12 % se ignoran. Textos: modelo y cuota justa primero, EV al final.
- Lo medido antes del cambio: en NFL la mezcla con 0.5 predijo peor que el cierre (z -2.59); el modelo de NFL no ve QB ni bajas.

## Probabilidad publicada y linea de la casa (27-dic-2026, Alejandro: "que se validen todas las predicciones, todo alto accuracy")
- `validar_mercados.py` mide tambien en la linea REAL de la casa (`nucleo/lineas_hist.py`, 2018-2026) -> `salida/validacion_linea_casa.json`.
  En NBA, NCAAMB, NFL, NCAAF, NHL, MLB y 7 ligas de futbol la casa sin comision predice mejor que el modelo en ganador, total y spread, y sumar el
  modelo no la mejora. Mineria con 41 rasgos: nada le gana. `trabajo/minar/2026-12-27_linea_casa.md`.
- Cada partido de `proximos.json` trae `publicada`: [{mercado, lado, p, fuente, p_modelo, p_casa}]. ESA es la probabilidad que se le da a
  Alejandro; la del modelo se muestra al lado como lectura. fuente: casa / modelo / recalibrado / tasa (tasa de la liga).
- Donde manda la casa, el modelo pesa 0 en decidir_v2, decidir y picks por capas (antes 0.35 y 0.15), y su diferencia con la casa no marca VALOR: el
  pick sale de una cuota mejor que la justa. `EDGELINE_PESO_CASA=0` regresa a lo anterior.
- Sin linea historica: `nucleo/recalibrar.py` (uso modelo / recalibrado / mercado en validacion_*.json; `EDGELINE_RECAL=0` lo apaga).
- La z del validador agrupa el error por partido. Spread y total en la linea de la casa son ~50 %: nunca prometer 57-70 % ahi.
- Tenis: el ganador sale del modelo del handicap (ATP 66.2 %, WTA 66.6 %); T1 solo cuando falta historia.
- `utilidades/lineas_alternas.py`: puntos que hay que mover la linea para acertar 70 / 80 %.

## Comision del ganador con Shin (28-dic-2026, aprobado por Alejandro)
- `mercado.sin_vig_ganador`: en NCAAMB, NCAAF y las 7 ligas de futbol la probabilidad de la casa en el ganador se saca con Shin en vez de la proporcional
  (z 5.53, 3.21 y 2.75; `trabajo/minar/2026-12-28_literatura.md`). Las demas ligas, totales y spread siguen con la proporcional (LMP empeora con Shin).
  `EDGELINE_SHIN=0` lo apaga. Medir: `python utilidades/minar_literatura.py`.

## Integridad de lo que lee el modelo (11-oct-2026, Alejandro: "no quiero esos errores para los demas modelos")
- Tres errores dieron picks malos sin poner nada en rojo: a la DEL le faltaban las jornadas 1-4 (penny-del.org /spiele solo
  muestra el mes en curso; ahora `recolectar_hockey_ligas.del_links_temporada` recorre todas las vistas por mes), ESPN
  "Deportivo" se casaba con Alaves y "FC Cologne" con nadie (`nucleo/equipos.py`: ALIAS_ESPN, palabras genericas que solas no
  casan, empates ambiguos = sin dato; 31-oct: un punto cardinal que sobra en el nombre largo no casa, "Central College" ya no es "North Central College") y en tenis 17 jugadores tenian dos grafias (`completar_datos.py` paso `tenis` las unifica
  a la del partido mas reciente).
- `utilidades/revision.py` bloque 8 INTEGRIDAD (corre en cada actualizacion): nombre mal casado = ERROR; record de ESPN contra
  partidos de la temporada en tus datos (faltan 2+ = ERROR); inicio verificado de ligas sin record de ESPN (INICIO_VERIFICADO,
  DEL 18-sep-2026); tenis con dos grafias = ERROR; equipo con menos de 15 partidos = aviso.
- Picks: equipo con menos de 15 partidos en tus datos (`forma.partidos_historia`) = minima, sin pick (decidir_v2 MIN_HISTORIA y
  decidir.py).

## Actualizacion de partidos (28-dic-2026, Alejandro: "corrobora que se actualicen todos los partidos")
- `revision.py` bloque 9 MARCADORES: partidos predichos de hace 2 a 21 dias sin resultado, por liga (3 o mas y mas del 10 % = ERROR).
- `calificar_picks.py` busca primero por id del partido y luego por nombres y fecha: dobles carteleras, sede neutral y Champions (sus marcadores
  salen de datos/equipos/espn_champions_equipos.csv). Pospuesto jugado a mas de un dia de la fecha registrada = anulado.
- `utilidades/lanzar_intradia.sh`: GitHub se salta corridas; pinnacle.yml lanza cuotas.yml si lleva mas de 75 min sin salir.
- The Odds API respondio 401 del 19 al 28-dic-2026 sin que nada lo dijera: el colector imprime el motivo.
  Alejandro ya no la paga (28-dic-2026): no pedirle la llave. NFL, NBA y NHL traen momios de ESPN; AHL, SHL y Liiga quedan sin momio automatico.
- Archivos con ano (`cuotas_sharp_<ano>`, `pinnacle_beisbol_<ano>`...): leer siempre todos los anos; la temporada cruza enero.

## Diagnostico antes de cada lectura (28-dic-2026, Alejandro: "en cada corrida se tiene que hacer un diagnostico del modelo")
- `utilidades/diagnostico_lectura.py` corre en cuotas.yml y actualizar.yml ANTES de `lectura_unica.py` -> `salida/diagnostico_lectura.json` y `salida/lectura/diagnostico.md`:
  resultado que falta de un equipo, juegos faltantes de su temporada, nombre mal casado, liga o archivo del modelo atrasado, momios que no
  cuadran, dobles carteleras y mercados donde el modelo promete 10 pp mas de lo que acierta. Trae el acierto de 30 dias por liga.
- Un pick frenado sale EN REVISION: se ve igual, monto 0, no se fija ni entra a los mejores, y se libera solo cuando llega el dato. Las fallas del
  modelo no frenan un pick cuya probabilidad sale de la linea de la casa: solo se avisa. No cambia probabilidades ni elige picks.
- Al entregar la lectura, EN REVISION se dice tal cual y ese pick no se recomienda.
- Momios: `nucleo/sharp._ev_de_partido` exige que el evento empiece a menos de 8 h del partido (la LMP tomaba la linea del juego de ayer).

## Notas de lectura
- `ultimos5` de ESPN van del más viejo al más nuevo y pueden incluir la temporada anterior.
- `porteros_usados` en NHL siempre vale 2.0.
- Con menos de 5 juegos en la temporada los osciladores salen en 0: "sin señal".
- Osciladores: SIEMPRE se muestran en cada análisis y en por_que_si / por_que_no (`picks_del_dia.osciladores_txt`), sin peso en p.
  Minado 6-oct-2026: NBA z 3.2 sobre el modelo base, z 1.1 sobre las capas de producción (no pasa); NHL, MLB, KBO cero.
  Fórmula corregida el 27-dic-2026 (Alejandro: "Sí, solo como lectura"; `nucleo/forma.py`): la base son los juegos ANTERIORES a la ventana
  (antes la incluía y encogía la lectura: NFL 59 %, NHL/NBA 25 %, béisbol 17 %) y `osciladores.z` da cada uno en errores estándar;
  tendencia = z de forma ±1. Solos leen un poco mejor; sobre el modelo o la casa, 120 pruebas y ninguna pasa (combinaciones incluidas):
  `trabajo/minar/2026-12-27_osciladores_afinados.md`. Los osc por estadística (osc_L10) y los de tenis siguen con la fórmula anterior.
- Pick Premium con temporada recién iniciada (`plataforma.temporada_corta`: menos de 5 juegos en la temporada actual, NFL/NCAAFB menos de 3,
  o último juego hace más de 60 días): forma, osciladores y racha no puntúan, fuerza usa solo el ELO, nunca premium; la razón lo dice.
- NHL: ganador `publicable` desde oct-2026 (z 4.5, n 2,818) pero sin ventaja contra el cierre todavia (CLV z 0.2); no usar el total del modelo como argumento.
- El público de NHL carga el over en toda la liga (mediana 92% de boletos). No es error de lectura: la línea de totales
  se movió 5.5 → 6.0 en cinco partidos, o sea hacia el over. El dato se usa y se mide; `TOTAL_PUBLICO_VETADO` quedó vacío.
- Tenis: TML fecha con el inicio del torneo; la llave no lleva fecha.

## Capas medidas el 5-oct-2026 (manual: Actions -> "medir capas"; los .json quedan en modelos/)
- Porteros NHL (GSAx as-of, `utilidades/medir_porteros_nhl.py`): total esperado mejora z 3.0 en las dos mitades; ganador y
  O/U sin cambio. Aplicado en `modelos/hockey.py` (GSAX_BETA 0.25, K 40, ultimas 40 aperturas). El ajuste viejo por save%
  de ventana queda solo como dato. O/U de NHL sigue sin validar (p media 0.431 vs real 0.415: el modelo carga el over).
- Viajes NHL/NBA (km y husos, `utilidades/medir_viajes.py`): sin efecto medible. Contexto.
- Clima MLB (`utilidades/medir_clima_mlb.py`, MLB Stats API trae viento relativo al campo): MSE z 3.5, MAE z 0.9.
  +0.035 carreras por grado F, +0.033 por mph hacia afuera. Se muestra "Total con clima" junto al total del modelo.
- Umpire MLB: sin efecto (z negativo). Arbitros NHL (4,231 partidos): goles totales sin efecto (MSE z -2.5); minutos de
  castigo si (MAE z 13.7), sin uso en mercados de goles. Clima NFL (1,163 partidos): MAE z 2.3 pero falla una mitad: contexto
  (viento -0.50 puntos por mph arriba de 10).
- Abridores KBO (`nucleo/abridores.py`, box oficial 2021-2026, `utilidades/medir_abridores_kbo.py`): ganador pasa de z 1.67
  (sin_validar) a z 3.42 (publicable, Brier +3.1%). K 0.45 por carrera salvada; total esperado -0.25 x valor del abridor
  rival (MAE z 5.4); O/U sin mejora. Aplicado en plataforma (KBO) y en la validacion.
- Velocidad del torneo y saque por superficie en BREAKS de tenis (`nucleo/velocidad_tenis.py`, minado el 6-oct-2026,
  `trabajo/minar/2026-10-06_velocidad_tenis.md`): O/U de breaks ATP bo3 skill 11.2% -> 12.6% (z 17.3), ATP bo5 5.3% -> 8.1%
  (z 5.2), WTA bo3 4.1% -> 4.6% (z 8.4). Aplicado en plataforma y en la validacion. Torneo rapido -> menos breaks.
  El torneo de ESPN se casa con el de TML por el ultimo partido de los dos jugadores (o alias).
  Desde el 24-dic-2026 esa formula es solo el respaldo cuando a un jugador le falta historia (ver abajo).
- Modelo de BREAKS (24-dic-2026, Alejandro: "busca el mejor modelo... si mejora, implementalo"; `nucleo/breaks_tenis.py`,
  `modelos/breaks_tenis.json`, `trabajo/minar/2026-12-24_modelo_breaks.md`): distribucion completa = mezcla por numero de sets x
  COM-Poisson, con fuerzas de saque/resto ajustadas por rival, olvido de 365 dias, superficie, torneo, ELO, ranking y estatura.
  Prueba 2022-2026 contra el anterior (RPS): ATP bo3 z 10.81, ATP bo5 z 6.87, WTA z 10.67. Se ve en modelo.breaks (media,
  linea_justa, over, dist) y `utilidades/breaks.py` saca de ahi p Over/Under. Reentrenar una vez al ano, al cerrar la temporada:
  `python utilidades/entrenar_breaks_tenis.py` (numpy, fuera de Actions). Contra lineas de casa se mide en vivo (historial_breaks.csv).
- HANDICAP de tenis (27-dic-2026, Alejandro: "valida el handicap de tenis... todo alto accuracy"; `nucleo/handicap_tenis.py`,
  `modelos/handicap_tenis.json`, `trabajo/minar/2026-12-27_handicap_tenis.md`): antes tenis no traia spread. Da la distribucion de la
  diferencia de games y de sets (-1.5 / -2.5) con 9 diferencias as-of (ELO, ranking, saque/resto, games ganados, superficie, ultimos
  10, edad, descanso, carga). Prueba 2022-2026 (RPS contra lo que se deduce de modelos/tenis.py): ATP bo3 z 11.7, ATP bo5 z 8.4,
  WTA z 15.5. Contra 214 lineas de casa de oct-nov 2026 empata (Brier 0.2448 contra 0.2448; su lado cubre 50.9 %): sin ventaja
  demostrada. Se ve en modelo.spread (linea del mercado o la justa) y modelo.handicap; se registra como "Spread" y se califica
  por games. Medir: `python utilidades/medir_handicap_tenis.py`. Reentrenar una vez al ano: `python utilidades/entrenar_handicap_tenis.py`
  (los dos con numpy, fuera de Actions). Tambien da P(gana) (modelo.handicap.p_gana_home), que no reemplaza a p_home.
- tenis.csv trae partidos repetidos en 2026 (nombre de torneo de ESPN y de TML); `handicap_tenis.leer` los quita.
- Futbol forma rapida (9-oct-2026, aprobado por Alejandro): `modelos/futbol.py` ELO K 20 -> 40 y OLVIDO 0.98 en las tasas de goles
  (antes todo el historial pesaba igual). Fuera de muestra 1X2 z 1.82 (umbral 1.64), over 2.5 z 1.19; validacion oficial 80 -> 89
  publicables (MLS ganador/empate/totales, Premier y Serie A por 2 goles). La mejora viene de MLS, Liga MX y Premier; Serie A,
  Bundesliga y Ligue 1 bajan poco. Contra el cierre de Pinnacle sigue sin aportar. `trabajo/minar/2026-10-09_forma_rapida.md`.
- Metamodelo (10-oct-2026, `utilidades/metamodelo.py`, `nucleo/metamodelo.py`, `trabajo/minar/2026-10-10_metamodelo.md`):
  probabilidad apilada Pinnacle sin vig -> desacuerdo del modelo -> angulos -> publico, logistica con castigo por grupo,
  walk-forward. Futbol 1X2 (Pinnacle temprana): log-loss +1.56 milesimas vs el mercado (z 2.34; el cierre da +2.17), casi todo
  por recalibrar el mercado; peso del modelo -0.15. O/U 2.5 y NFL: nada. Apuestas EV>=4% cuota>=1.80: al mejor precio 1,177,
  ROI +3.3% (z 0.68), CLV +3.9% (z 14); Bet365 132, CLV +0.3%. Beisbol/NHL/NBA sin historia de cuotas: se medira en vivo.
  No cambia picks.
- CLV (`utilidades/clv.py`, salida/clv.json): picks contra el cierre de Pinnacle y si el cierre se mueve hacia el modelo.
  NHL/MLB: las fotos h2h a 3 vias (casas europeas, tiempo regular) se pasan a 2 vias; desde el 6-oct el colector guarda
  2 vias fuera del futbol. El CLV solo se calcula cuando el partido ya empezo.

## Completar datos (utilidades/completar_datos.py)
Corre al final de `actualizar_todo.py` (cada hora en Actions). Llena las celdas vacias de `datos/<deporte>.csv` con
`datos/equipos/` y nunca pisa un dato existente: NHL (tiros, hits, bloqueos, PP, portero abridor), NFL/NCAAF (yardas, downs,
perdidas, castigos, EPA en NFL, posesion), NCAAMB (box completo), NBA (play-in y playoffs desde ESPN, columna `tipo`),
futbol (tiros/corners/tarjetas de Liga MX y MLS; posesion, pases y demas en las 7 ligas desde ago-2023), beisbol NPB/KBO
(espejo bateo = pitcheo del rival, comprobado 100 % en MLB; tasas acumuladas como MLB). Escribe `salida/cobertura_datos.json`
(por archivo, liga y columna: % con dato y fechas). Relleno historico por ESPN: workflow manual `rellenar.yml`.

## Datos históricos (rama "datos")
Al inicio de cada sesión, antes de analizar, traer la rama de datos:
git fetch origin datos:refs/remotes/origin/datos && git worktree add trabajo/datos origin/datos
Quedan en trabajo/datos/datos/ y se pueden leer libremente para cualquier análisis.

## Angulos de abridor de Roberto (28-oct-2026, Alejandro: "que se detecten aunque no pasen")
- `utilidades/minar_angulos_rober.py` -> `trabajo/minar/2026-10-28_rober_abridores{.md,_resultados.json}`: LMP 2014-2025,
  4,130 juegos, stats del abridor as-of; base ELO y ELO + FIP regresado (coef 0.197 logit por punto de FIP). Sin cuotas
  historicas: mide acierto contra la base, no ROI. Ninguno pasa (n >= 300, |z| >= 2, mitades). El mas cercano: R10 8-14 dias
  de descanso -3.5 pp (z -1.88, mitades -3.3 / -3.6, 10 de 12 temporadas negativas).
- Codigos R4-R11 (contexto, sin peso; `nucleo/angulos._rober_x`, todas las ligas de beisbol con abridor anunciado):
  R4 contra abridor suertudo (FIP >= ERA + 1.5), R5 peor ERA y mejor FIP, R6 contra abridor caliente, R7 underdog con mejor
  FIP, R8 favorito con peor FIP, R9 primera apertura, R10 8-14 dias de descanso, R11 a favor del abridor caliente.
  "Caliente" = su equipo +3 o mas en sus aperturas (sustituto del pitcher profit en unidades). ERA/FIP con 10+ IP en la
  temporada en curso (datos/jugadores_recientes/mlb_lanzadores.csv). Se registran en salida/historial_angulos.csv para
  medirlos en vivo con cuotas reales.
- (28-oct-2026, segunda parte) Angulos de ML de Roberto (su reporte con momios de cierre de BetExplorer, LMP 2021-26) como
  contexto M1-M7 (`nucleo/angulos._rober_ml`, grupo "M" -> LMP): M1 REBOTE (underdog tras 3+ derrotas), M2 ANTI-BARRIDA
  (0-2 en el J3), M3 BARRIDA (2-0 en el J3), M4 RESACA (contra el que gano por 7+), M5 FAV INFLADO (favorito tras 3+
  victorias), M6 PAREJO (visitante con momios 1.80-2.05), M7 FAV CORTO (-143 o mas corto). Probabilidad para underdog /
  favorito: cuota sin margen si la hay; si no, la del modelo. El catalogo guarda su medicion contra ELO en LMP 2014-2025,
  el ROI de Roberto (roi_rober, n_rober, q_rober) y el efecto sin 2022-23 / 2023-24 (sin_2022_24_pp).
  Contra ELO solo pasa ANTI-BARRIDA / BARRIDA: +6.65 pp al que va 0-2 (n 619, z 3.34, mitades +5.5 / +7.6, 10 de 13
  temporadas, sin 2022-24 +6.3; encogido +3.8). Sigue sin peso hasta que Alejandro lo apruebe (regla 2).
- R4-R11 sin abridor anunciado (LMP, LVBP y LIDOM casi siempre llegan null de la MLB Stats API): se usa el proyectado por
  rotacion (`_abridor_proyectado`: turno de 5-7 dias) y el angulo lleva `abridores.proyectado`; R9 y R10 solo con anunciado.
- Juegos fantasma: pospuestos que la API marca Final entraban a datos/beisbol.csv como 0-0 sin entradas (LMP 138 filas, ABL 34,
  LIDOM 20, LVBP 14, MLB 14). `io.cargar_juegos` los descarta en beisbol y `recolectar_boxscores.schedule` ya no los baja.
- `lmp.yml` corre diario (11:17 UTC) con lanzadores de los ultimos 4 dias: lmp_lanzadores.csv tiene la temporada en curso.

## Angulos corregidos y verificados (30-dic-2026, Alejandro: "Corrige todos los angulos, no quiero errores. Nunca.")
- Un angulo solo se activa si su hecho se puede afirmar de ESE partido: con momio real los de favorito y no favorito (M1, M5-M7, R7, R8, N17, F15, F18); con los dos
  abridores confirmados R3-R11 y S9 (ya no se proyecta la rotacion); sin un juego pendiente de por medio los que hablan del ultimo resultado o de la racha
  (`DEL_ULTIMO`); fuera en sede neutral los de local y visita (`DE_SEDE`, campo `neutral` de proximos.json); fuera en playoffs de beisbol los de serie corta.
  Fechas: KBO, NPB, ABL, Liga MX y MLS se comparan en el dia de sus datos (`_fecha`), no en el de CDMX. Extra innings y sede se toman de los dos equipos y del estadio.
- Cada angulo trae `sujeto` (de quien habla), `detalle` (el hecho en una frase, lo que se muestra), `favorece` y `repite` (el mismo hecho ya cuenta con otro codigo:
  se registra, no se muestra ni se suma). Las sumas cuentan cada familia una vez.
- Totales de nivel (`NIVEL_T`, `NIVEL_E`: relevo de los dos, carga de 7 dias, castigos, dias seguidos, choque de ritmos) se cuentan contra el juego tipico; antes se contaban desde 0
  y cada juego de LMP salia con +1.2 a +2.0 carreras de mas "por el bullpen". Es contexto: el total del modelo no cambia.
- `nucleo/revisar_angulos.py`: en cada corrida vuelve a comprobar los angulos contra las filas crudas, con cuentas propias; el que no cuadra se quita y queda en
  `salida/revision_angulos.json`. Un angulo nuevo lleva su frase en `HECHOS` y, si se puede, su prueba ahi.
- `PESO_CORREGIDO = True` (30-dic-2026, Alejandro: "Corregirlos"): S4 (KBO, NPB y ABL de dia) y T1 (ATP, respaldo) entran en la probabilidad ya con la
  fecha y el nombre de torneo correctos.

## Moneyline y total, siempre los dos (30-dic-2026, Alejandro: "Recomienda siempre los 2 por partido y de ambos cual es el mejor y por que")
- La lectura da dos picks por partido, moneyline y total, y la linea "El mejor de los dos" con la razon (`nucleo/lectura_unica.py`: `elegir`, `mejor_de_los_dos`).
  Reemplaza "Pick 2 = el otro grupo si llega a 52 %" y el handicap como pick; el handicap sigue en las predicciones. Pick 1 es siempre el mejor.
- Todo pick lleva su momio minimo. Los mejores del dia siguen con sus filtros (1.80 o mas, 52 % o mas, 3 al dia): el segundo pick de un partido no entra ahi por existir.
- LMP sin linea de hoy: el total usa la ultima linea a 9 entradas de la misma serie (`picks_selectos.referencia`), lo dice y no lleva estrella hasta que salga la de hoy.
