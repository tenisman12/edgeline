# Osciladores afinados y modelo solo de osciladores (27-dic-2026, Alejandro: "Mídelo, ¿se puede afinar lo que ya está?")

## Hipótesis y protocolo (escritos antes de ver resultados)
Ligas: LMP y NFL (principales); NBA, NHL y MLB como réplica con más muestra. Mercados: ganador y total.

Versiones de los osciladores, por equipo, solo con juegos de fechas anteriores:
- A `actual`: fórmulas de `nucleo/forma.py` (L10 y L5 contra la base de BASE_N juegos QUE INCLUYE esos 10, cocientes, sin encoger).
- B `afinado`: la base son los BASE_N juegos ANTERIORES a la ventana; cada diferencia va en errores estándar (z, tope 3), así 10 juegos
  ruidosos pesan poco. NFL usa ventanas de 5 y 3 (juega 17).
- C `rival`: igual que B, sobre anotado/permitido/ganado MENOS lo esperado contra ese rival (ataque y defensa as-of).
- B* `sintonizado`: B con ventana {3, 5, 10, 15} y base {20, 40, 60} elegidas en el 70 % más antiguo y probadas en el 30 % reciente, una vez.

Modelos: lineal (logística / ridge con castigo) y combinaciones (árboles potenciados poco profundos con los osciladores de cada equipo por
separado, que pueden aprender "RSI alto con defensa cayendo"). Entrenados temporada por temporada, siempre con el pasado.
Tres preguntas: (1) solos contra la tasa de la liga; (2) sumados al modelo; (3) sumados a la casa (cierre sin comisión).
Base "modelo": LMP = bayesiano jerárquico con parque, abridor, bullpen y clima (sin osciladores); NFL = fuerza_nfl (ganador) y
motor_puntos (total); NBA, NHL y MLB = ELO + ataque/defensa as-of (más simple que producción: si ahí no suman, menos en producción).
Criterio de la casa: n >= 300, z >= 2, las dos mitades a favor, calibración <= 0.04. k se reporta.
Dirección esperada: ninguna fija.

## Resultados (hasta el 26-dic-2026)
Agregado después de ver la primera corrida: en NFL la ventana de 5 de la versión B salió igual o peor que la actual, así que se repitió B
con ventanas de 8 y 10. Los números de NFL "afinado" de la tabla usan 10.

### Solos (lineal), en los mismos juegos: acierto del ganador y log-loss
| Liga | n | Osciladores hoy | Afinados | Modelo base | Casa |
|---|---|---|---|---|---|
| LMP | 3,168 | 54.7 % / 0.6886 | 55.1 % / 0.6877 | 56.1 % / 0.6825 | 55.7 % / 0.6843 |
| NFL | 2,713 | 64.1 % / 0.6378 | 64.0 % / 0.6362 | 65.6 % / 0.6196 | 66.9 % / 0.6076 |
| NBA | 2,643 | 66.6 % / 0.6152 | 66.9 % / 0.6133 | - | 68.9 % / 0.5812 |
| NHL | 6,948 | 57.7 % / 0.6740 | 58.3 % / 0.6719 | - | 60.8 % / 0.6585 |
| MLB | 8,529 | 55.2 % / 0.6844 | 55.5 % / 0.6839 | - | 57.7 % / 0.6744 |

En LMP ir siempre con el local acierta 55.0 %: los osciladores solos no le ganan a la tasa (z 0.32 hoy, 0.90 afinados).

### Afinado menos actual, solos (milésimas de log-loss)
NHL +1.99 (z 3.24), LMP +1.08 (z 2.44), NBA +2.30 (z 1.99), NFL ventana 10 +1.54 (z 1.48), MLB +0.47 (z 1.36). La fórmula corregida
lee un poco mejor en las cinco ligas. La versión C (contra lo esperado del rival) pierde sola en las cinco.

### Sumados al modelo y a la casa
120 pruebas (5 ligas x 2 mercados x 2 bases x 3 versiones x 2 métodos): ninguna pasa (z máxima 1.02; 113 de 120 empeoran). Las 60 de combinaciones (árboles) empeoran todas. El detalle está
en el .json. Sintonizar ventana y base (12 combinaciones por celda, 20 celdas): ninguna sirve; NFL ganador sobre el modelo marca z 2.08 en
la prueba con todas las configuraciones en negativo en el tramo de exploración (-1.70 la mejor), y sobre la casa z 0.58: azar.

### Por qué el arreglo cambia poco
Con la base completa, L10 - base = (1 - 10/N) x (L10 - base sin esos 10): incluir la ventana solo encoge la lectura. Béisbol 17 %, NHL y
NBA 25 %, NFL 59 % (10 de 17 juegos). El orden entre equipos casi no cambia (correlación 0.94 a 0.98; en NFL se nota en el tamaño).

### En vivo
Puntaje de osciladores del Pick Premium contra lo que falla el mercado: n 300, correlación -0.075 (z -1.31). No separa aciertos.

## Veredicto
Predicción: NO PASA, sigue con peso 0. Lectura: la fórmula corregida (base sin la ventana, en errores estándar, ventana 10) describe
mejor; propuesta para `nucleo/forma.py`, APLICADA el 27-dic-2026 (aprobada por Alejandro, solo lectura).
Comprobación con los 183 partidos por equipos de proximos.json: p_final y confianza de decidir.py iguales en los 36 de béisbol; decidir_v2 no
usa osciladores; el puntaje de Pick Premium se mueve 1.3 puntos en promedio y 21 de 549 lecturas cruzan un corte de puntaje.
En producción NFL usa ventana 10, y las cifras visibles siguen en sus unidades; la versión en errores estándar va en `osciladores.z`.
LMP necesita `utilidades/minar_bayes_lmp.py`, que está en la rama bayes-jerarquico-lmp.
