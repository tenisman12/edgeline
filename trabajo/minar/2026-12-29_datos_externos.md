# Datos externos: descarga masiva y primera medición (29-dic-2026)

Pedido de Alejandro: "Busque si hay mejores datos disponibles para que los descargues y hagas una descarga masiva."
Bajar: `python utilidades/descarga_masiva.py --destino <carpeta>`; limpiar: `python utilidades/limpiar_externos.py --origen <carpeta>`.
Los datos NO van en git (repo público, licencias). Nada de esto cambia probabilidades ni picks.

## Qué se bajó
| Grupo | Qué trae | Años |
|---|---|---|
| tenis | momios por partido de Bet365, Pinnacle, máximo y promedio (ATP y WTA); 2025 con apertura y cierre sin comisión; resultados Challenger, qualy e ITF | 2000-2025; 2010-2026 |
| sbr | MLB apertura y cierre de 6 casas; NBA, NHL y NFL apertura y cierre | 2021-2025; 2011-2021 |
| nfl | jugada por jugada, lesiones, snaps, participación, Next Gen Stats, líneas | 1999-2026 (según tabla) |
| nba, ncaamb | box por jugador y equipo, jugada por jugada | 2010-2027 |
| pinnacle | 38 ligas con apertura y cierre | 2024-2026 |

## Problemas encontrados en las fuentes
- MLB 2011-2021 de SportsbookReview (flancast90): solo 35 % de los momios de cierre cuadra entre los dos equipos y hay juegos con el mismo equipo
  de los dos lados. DESCARTADO.
- MLB 2021-2025: el "cierre" de DraftKings y FanDuel predice mucho mejor que las demás casas (Brier 0.236 contra 0.240) y pagaba +7.1 % (z 4.36). Es lo que
  se espera de momios tomados con el juego empezado. Sin DraftKings, FanDuel y BetRivers queda +1.5 % (z 0.48). Columna `cierre_confiable`.
- NBA y NFL 2011-2021: a veces el total trae el spread; se borran los fuera de rango (952 y 271).

## Tenis contra la casa (lo que no se había podido medir)
Modelo del hándicap (P gana, coeficientes de cada año) emparejado con Pinnacle, 2017 a jul-2024. Mezcla logística con ajuste por año anterior.
| | n | acierta el modelo | acierta Pinnacle | z casa mejor | peso del modelo en la mezcla | z mezcla sobre casa recalibrada |
|---|---|---|---|---|---|---|
| ATP | 12,371 | 66.2 % | 67.5 % | 10.6 | -0.013 | -0.33 |
| WTA | 10,306 | 66.5 % | 67.1 % | 8.2 | 0.073 | -0.28 |

Picks del modelo con p >= 60 % pagando 1.75+ en Bet365: ATP 43.1 % de 248 (ROI -13.8 %), WTA 45.7 % de 188 (ROI -8.0 %).
Bet365 pagando más que la justa de Pinnacle, 1.75+: ATP n 5,519 ROI -4.6 %; WTA n 4,343 ROI -4.8 %. No hay regla de 60 %.

## MLB: una casa que paga más que la justa de las otras
Apertura, 1.75+: ganador n 6,527 ROI -0.4 % (z -0.25); totales n 1,519 ROI -0.5 % (z -0.19). No pasa.

## Pendiente
- `datos/beisbol.csv` tiene solo 70 filas de MLB 2023 (las demás temporadas completas, unas 4,900): hueco por rellenar con statsapi.
- LMP: lanzamiento por lanzamiento y verano (LMB, ligas menores) de los mismos jugadores, en statsapi. No hay copia pública encontrada.
- Statcast y NHL jugada por jugada: Hugging Face los sirve desde us.aws.cdn.hf.co.
