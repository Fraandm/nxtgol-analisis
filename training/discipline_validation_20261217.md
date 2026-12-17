# Árbitros y disciplina · 17 de diciembre de 2026

En la vista previa de las cuatro primeras divisiones inglesas, el total experimental de faltas y sus tres líneas se ajustan si hay de dos a seis partidos previos del árbitro en la misma competición y temporada. El reparto por equipo mantiene la proporción del modelo de volumen. Las tarjetas y el 1X2 permanecen sin cambios.

## Reserva histórica

[Football-Data](https://www.football-data.co.uk/data.php), E0–E3. Ajuste de 12.620 partidos de 2007/08 a 2013/14 y calibración sobre 3.611 de 2014/15 y 2015/16. En 2016/17–2018/19 quedaron 5.412 partidos con cinco antecedentes válidos por equipo, 4.924 con al menos dos del árbitro. Se usan hasta diez partidos por equipo, clasificación al inicio de la jornada y seis antecedentes arbitrales previos como máximo. Los apellidos e iniciales de la fuente histórica pueden agrupar personas distintas. En la aplicación se usa el identificador del árbitro. La designación histórica procede del acta y pudo cambiar antes del inicio.

La 2.1.2 se ejecutó con 10.000 simulaciones, semilla 42 y el mismo historial disponible. No se dispone de Elo de SofaScore, xG, alineaciones o medias arbitrales de carrera. Es una comparación retrospectiva con una versión posterior. En este experimento inicial se usó el modelo nuevo incluso sin árbitro, con la contribución arbitral en cero en esos casos.

| Resultado | 2.1.2 | Ajuste sin árbitro | Ajuste con árbitro |
|---|---:|---:|---:|
| Acierto de faltas | 70,21 % | 72,28 % | 73,09 % |
| Error absoluto del total | 4,23 | 4,09 | 4,01 |
| Varianza del error de faltas | 28,31 | 26,20 | 25,34 |
| Brier de faltas | 0,1970 | 0,1832 | 0,1795 |
| Acierto de tarjetas | 70,81 % | 71,11 % | 71,26 % |
| Varianza del error de tarjetas | 3,91 | 3,84 | 3,80 |

Acierto promedio de tres líneas por partido. Con 3.000 remuestreos por liga y semana, el IC 95 % de la aportación específica del árbitro al acierto de faltas es de +0,39 a +1,22 puntos. Para tarjetas va de −0,17 a +0,49. El clasificador 1X2 auxiliar de fuerza relativa empata en 48,23 % con la 2.1.2 y su Brier pasa de 0,6146 a 0,6147. No se incorporó.

## Comprobación de la regla en la vista previa

Se comprobó la estabilidad en cuatro temporadas recientes, que incluyen datos utilizados por el modelo de volumen. Este control es descriptivo. Si falta la muestra se mantiene el modelo anterior de volumen. Los 5.795 partidos incluyen 4.989 con ajuste. El acierto de faltas agregado pasa de 73,27 % a 73,43 % y el error absoluto del total de 3,88 a 3,86.

| Temporada | N | Acierto anterior → ajustado | Varianza anterior → ajustada |
|---|---:|---:|---:|
| 2023/24 | 1.804 | 73,65 → 73,73 % | 23,61 → 23,13 |
| 2024/25 | 1.801 | 72,98 → 73,18 % | 23,95 → 23,46 |
| 2025/26 | 1.804 | 73,13 → 73,26 % | 22,96 → 23,13 |
| 2026/27 hasta el 15/11 | 386 | 73,49 → 74,01 % | 22,87 → 22,70 |

El último intervalo del 95 % de la diferencia de acierto va de −0,90 a +1,88 puntos. La mejora reciente es incierta. En 2025/26 el error y la varianza aumentaron. El candidato de tarjetas perdió acierto frente al modelo de volumen en las cuatro temporadas y se descartó. Se necesita otra validación prospectiva.

[Reserva](discipline_holdout_20261217.json) · [Partidos](discipline_holdout_20261217.csv) · [Controles de estabilidad](discipline_shift_20261217.json) · [Regla aplicada](discipline_preview_20261217.json)

Para reproducir, ejecutar desde la raíz los módulos training.validate_discipline, training.check_discipline y training.check_referee_preview con python -m. Los archivos de origen quedan en backups/market_20261216. El módulo training.train_discipline reconstruye el ajuste en una copia separada.
