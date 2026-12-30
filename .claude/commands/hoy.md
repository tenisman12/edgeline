---
description: Entrega la lectura única de los partidos de hoy (análisis completo y moneyline y total por partido)
argument-hint: "[ligas separadas por coma]"
---

Argumentos: $ARGUMENTS  (ligas opcionales; sin ligas = todas las que juegan hoy).

Todas las personas reciben la misma lectura. Aquí no se analiza ni se decide de nuevo.

```bash
git pull -q 2>/dev/null; git log -1 --format='%ci %s'
python utilidades/lectura_unica.py --ver            # indice: mejores del dia y todos los partidos
python utilidades/lectura_unica.py --ver <liga>     # analisis completo de cada liga pedida
```

1. Entrega el texto de cada partido tal cual sale: picks, predicciones, análisis y por qué sí / por qué no.
2. Cierra con "Los mejores del día" en el orden del índice.
3. Di si cada lectura es fija o preliminar. No recalcules p ni EV, no cambies ni agregues picks, no uses otros archivos para decidir.
4. Noticias de internet: aparte, como "Novedad", con fuente y sin mover el pick.
5. Con el momio del usuario solo se dice si paga por lo menos el "conviene desde".
