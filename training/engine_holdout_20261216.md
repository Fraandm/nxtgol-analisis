# Motor integrado frente a SofaScore 2.1.2

**Decisión del 16 de diciembre de 2026.** Mantener 2.1.2 como referencia. El cálculo nuevo elimina la variación por semilla, pero la evaluación deportiva no demuestra una ventaja consistente.

## Comparación principal

La aplicación web usa 10 000 simulaciones y semilla 42. Menos es mejor en Brier multiclase, pérdida logarítmica natural y error de calibración (ECE). Las diferencias se calculan como nuevo menos publicado.

| Reserva | Motor | Aciertos | Brier | Pérdida log. | ECE medio |
|---|---|---:|---:|---:|---:|
| 16/12, 11 partidos | 2.1.2 | 6 | 0,518846 | 0,877547 | 18,36 % |
| 16/12, 11 partidos | Nuevo | 6 | 0,517472 | 0,875285 | 18,33 % |
| Externa, 169 partidos | 2.1.2 | 86 | 0,595752 | 0,993132 | 3,11 % |
| Externa, 169 partidos | Nuevo | 83 | 0,596997 | 0,995331 | 2,67 % |

La primera reserva cubre una jornada posterior a los cortes anteriores. Los 11 partidos usaron la ruta básica. Los dos motores eligieron el mismo resultado más probable en todos. La muestra es demasiado pequeña para atribuir significado al ECE.

En la segunda reserva, 123 partidos usaron Poisson y 46 la vía general. Cambió el favorito en cinco encuentros. En todos ellos las dos primeras opciones del motor nuevo estaban separadas por menos de un punto porcentual. El nuevo acertó uno, la versión anterior cuatro. Por resultado, el ECE pasó del 3,07 al 3,26 % para local, del 4,10 al 3,32 % para empate y del 2,15 al 1,45 % para visitante. El nuevo asignó al empate una media del 26,73 % frente a un 24,85 % observado.

### Incertidumbre en la reserva externa

Se remuestrearon 5 000 veces los 23 días UTC completos con reemplazo, conservando el emparejamiento entre motores y recalculando el ECE en cada réplica. Intervalos percentiles exploratorios del 95 %. Los equipos se repiten entre fechas y hay pocos bloques, por lo que los intervalos son aproximados. No se hizo ajuste por comparaciones múltiples.

| Métrica | Diferencia | Intervalo |
|---|---:|---:|
| Acierto | −1,78 pp | −4,58 a +0,61 pp |
| Brier | +0,001244 | −0,000104 a +0,002904 |
| Pérdida logarítmica | +0,002198 | +0,000209 a +0,004601 |
| ECE medio | −0,43 pp | −1,44 a +0,48 pp |

La pérdida logarítmica favorece a 2.1.2 en esta comparación. La dirección cambia con la semilla 2026. Como sensibilidad, la 2.1.2 acertó 82 y 83 con semillas 7 y 2026, y obtuvo un ECE del 2,42 % y el 2,70 %. El motor nuevo mantuvo 83 aciertos y 2,67 %. Las repeticiones no aumentan el número de partidos independientes.

## Procedencia y límites

Se reconstruyeron pronósticos retrospectivos a partir de [resultados de ESPN por fecha](https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates=20261216&limit=500). No son predicciones registradas en tiempo real. Se usaron los partidos finalizados disponibles al descargar el 16/12 y una segunda reserva de diez competiciones externas con encuentros entre el 20/11 y el 13/12. Se excluyeron Portugal y la competición argentina por posible solapamiento. Los identificadores no coinciden con las reservas previas de ESPN. Las fechas son posteriores al último ejemplo de entrenamiento local del modelo principal. No se ajustaron pesos ni se seleccionó la mejor semilla.

Se parte del 01/08/2026, con un mínimo de cinco partidos previos por equipo y un máximo de diez para la forma. La tabla se calcula con el historial disponible al inicio del día UTC. Los encuentros sin estadísticas fiables aportan marcador y clasificación. Se usan identificadores externos, sin xG, alineaciones, árbitro ni enfrentamientos directos. La mezcla de ligas y la disponibilidad de datos limitan la extrapolación. Las cifras agregadas de 180 partidos son descriptivas.

El script carga el simulador original del commit 87d3fe1, verifica que se mantienen el modelo y las dependencias de inferencia y compara las muestras de goles de cada partido con la misma semilla. Se normalizan las probabilidades redondeadas. El ECE calcula por separado los errores absolutos de cinco intervalos de 20 puntos ponderados por frecuencia y promedia local, empate y visitante. Es sensible a los límites de los intervalos.

## Reproducción

Desde la raíz, ejecutar `python -m training.collect_engine_holdout` y `python -m training.validate_engine_holdout`. La instantánea local de 138 fechas se conserva en `backups/engine_holdout_20261216/`. Una descarga posterior puede añadir encuentros o corregir datos. Contrastar la huella de entrada del [informe JSON](engine_holdout_20261216.json). El [CSV](engine_pairs_20261216.csv) contiene los 180 pronósticos emparejados y el desenlace 1X2. Ambas reservas quedan consumidas.

Guías metodológicas consultadas para el diseño y el análisis pareado. Kassis, T., Agarwal, V., He, Y., Patel, D. y Brueckner, A. M. (2026). [Scientific Agent Skills](https://arxiv.org/abs/2609.00065).
