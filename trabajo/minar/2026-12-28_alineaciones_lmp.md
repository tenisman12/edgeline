# Alineacion titular de LMP en los totales (28-dic-2026)

Pedido de Alejandro: guardar alineaciones y cuota de apertura ("si, arma todo"). Script: `utilidades/minar_alineaciones_lmp.py`; datos: `semillas/lmp_bateadores.csv`
(4,453 juegos 2014-2026, 95,815 renglones, los nueve titulares en todos).

Rasgos as-of por equipo: valor ofensivo de los nueve, diferencia contra sus ultimas 10 alineaciones y cuantos no tienen historia en LMP.

| prueba (2016-2026, sobre base + parque) | milesimas | z | mitades |
|---|---|---|---|
| carreras | +0.17 | +0.40 | -0.23 / +0.56 |
| ganador | +0.25 | +0.98 | -0.41 / +0.91 |
| total (CRPS) | +0.52 | +0.68 | +0.59 / +0.46 |

Mezcla con el mercado, n 2,940: +0.21 milesimas (z 0.72). Lista p >= 0.60: 2023-2026 140 de 230 (60.9 %) contra 143 de 229 (62.4 %) de hoy;
2017-2022 166 de 247 contra 164 de 245.

**No pasa: no entra al modelo.** La alineacion historica es la real; la que se ve antes del juego se guarda desde hoy. Queda por medir con la cuota de
apertura: si la linea se mueve cuando sale la alineacion, el valor puede estar en apostar antes.
