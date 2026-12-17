# Clubes europeos · validación del 16 de diciembre de 2026

El 66,6 % sigue pendiente. La reserva completa dio 4.001 aciertos de 7.830 (51,10 %, intervalo del 95 % de 49,97 a 52,31 %). Las probabilidades medias previas normalizadas sin recalibrar acertaron 4.022. No hay evidencia de una ventaja de acierto de la recalibración sobre esa referencia.

## Comparación en condiciones comunes

7.557 partidos con cinco o más antecedentes por equipo. Los datos de [Football-Data](https://www.football-data.co.uk/data.php) abarcan 22 divisiones entre el 15/07/2022 y el 07/06/2023. Se usan las [medias anteriores al cierre](https://www.football-data.co.uk/notes.txt) como información adicional, sin columnas de cierre. Las cuotas no forman parte de la aplicación estable.

| Pronóstico | Acierto | Brier | Pérdida logarítmica | ECE macro |
|---|---:|---:|---:|---:|
| 2.1.2 | 48,74 % | 0,61089 | 1,01864 | 1,31 % |
| Fuerza histórica | 49,83 % | 0,60401 | 1,00938 | 1,14 % |
| Cuotas medias normalizadas | 51,40 % | 0,59382 | 0,99432 | 1,36 % |
| Recalibración de cuotas | 51,11 % | 0,59326 | 0,99345 | 1,21 % |
| Cuotas y fuerza histórica | 51,13 % | 0,59341 | 0,99367 | 1,06 % |

El modelo prefijado gana 179 aciertos respecto a la 2.1.2 (3.862 frente a 3.683). Diferencia de +2,37 puntos, IC 95 % de +1,48 a +3,36 por 5.000 remuestreos emparejados de semanas ISO. Frente a las cuotas normalizadas, la diferencia es −0,29 puntos, IC de −0,58 a 0,00. El menor Brier es descriptivo. No se ha probado la significación del cambio de calibración.

La probabilidad media de empate pasa del 26,76 % en la 2.1.2 al 26,05 %, frente al 25,67 % observado. Solo 55 empates fueron primera opción de los 1.940 reales. Con confianza mínima de 70 % se acertaron 578 de 728 en la reserva completa. Esto cubre apenas el 9,30 %.

## Protocolo

- Desarrollo en 2019/20 y 2020/21, elección de penalización y modelo por pérdida logarítmica en 2021/22. Ajuste definitivo de los pesos con las tres temporadas. 22.374 registros para fuerza histórica y 22.358 con cuotas. Histórico actualizado al finalizar el día, con decaimiento en el cambio de temporada. La estimación multinomial corrige las probabilidades normalizadas según la diferencia de nivel implícita y el mercado de 2,5 goles.
- Reserva independiente de 2022/23. Ante ausencia de las tres cuotas completas se usa la fuerza histórica en los cuatro candidatos (30 partidos). Los 273 partidos con pocos antecedentes se cuentan en el total y se excluyen de la comparación con el programa. Sin selección por confianza. En el CSV, y vale 0 para victoria local, 1 para empate y 2 para visitante.
- El comparador ejecuta el código de 87d3fe1 con semilla 42, 10.000 iteraciones, tabla y hasta diez actuaciones previas con estadísticas si existen, sin xG ni Elo de SofaScore. La 2.1.2 es posterior al período evaluado. Esto es una comparación retrospectiva con información diferente y no una prueba en producción. El promedio de cuotas del archivo no equivale necesariamente al disponible el día anterior. No promover cambios sobre esta reserva.

## Reproducción

~~~powershell
python -m training.collect_market
python -m training.validate_market
python -m training.forward_market
~~~

[Pesos fijados](market_coefficients.json) · [Detalle por partido](market_holdout_20261216.csv) · [Métricas e identificadores SHA-256](market_holdout_20261216.json). El ajuste se puede reconstruir con training.train_market en otra copia. El validador verifica la huella de los pesos.

El tercer comando consulta [próximos encuentros](https://www.football-data.co.uk/fixtures.csv) y resultados de liga. Guarda exclusivamente días posteriores al actual en UTC con cinco antecedentes completos de temporada por equipo y cuotas medias completas. Al repetirse evalúa fechas pasadas por identidad exacta y evita sobrescribir pronósticos en [market_forward](market_forward/). Los aplazamientos con cambio de fecha quedan pendientes. No se ha instalado ninguna tarea programada. El primer registro es Crewe–Salford del 17/12/2026. Todavía no hay resultados prospectivos.
