# Combinación de modelos y fuerza entre temporadas

17/12/2026. Se mantienen los modelos de la vista previa. Dos experimentos retrospectivos con [marcadores de ESPN](https://www.espn.com/soccer/scoreboard). Las reservas no se suman. Los historiales se actualizan después de cada fecha UTC y excluyen prórrogas y tandas. Sin cuotas, alineaciones, Elo nativo ni xG.

## Estadísticas de partidos con información parcial

Se ajustaron pesos independientes para el error cuadrático de los conteos y el Brier de tres líneas por estadística con 2.489 encuentros de 2025 en diez competiciones. Otras dos no aportaron datos suficientes. Se probaron en 388 encuentros de enero a junio de 2026 con datos suficientes en cinco ligas femeninas, Estados Unidos (51), Inglaterra (66), España (128), Francia (69) y Australia (74). Se llama directamente al cálculo parcial para medirlo antes del filtro de fecha de la interfaz.

| Métrica | Acierto base | Historial parcial | Mezcla | Varianza base → parcial → mezcla |
|---|---:|---:|---:|---:|
| Remates | 70,70 % | 71,48 % | 71,56 % | 31,82 → 30,34 → 30,49 |
| Al arco | 62,97 % | 62,63 % | 62,71 % | 10,90 → 11,08 → 10,90 |
| Faltas | 81,70 % | 81,62 % | 81,79 % | 26,79 → 24,69 → 24,67 |
| Córners | 60,14 % | 59,36 % | 59,11 % | 12,50 → 11,99 → 12,00 |

Las cuatro diferencias de varianza frente al modelo parcial tienen intervalos del 95 % que incluyen cero. Frente al base, la mezcla redujo la varianza en tres métricas y conservó íntegramente la media base para remates al arco. No hay ventaja consistente para reemplazar la proyección de historial parcial.

En estos mismos partidos la nueva recalibración 1X2 obtuvo 58,51 % con Brier 0,5323 frente al 59,54 % y 0,5245 de la base. El ajuste anterior obtuvo 58,25 % y 0,5325. Este último utiliza coeficientes entrenados en otras fechas posteriores de 2026 y solo es una referencia descriptiva.

[Pesos](blend_20261217.json) · [Resultados](blend_holdout_20261217.json). Los vectores de conteos contienen acierto, error absoluto medio, varianza y Brier. Intervalos de diferencias para acierto, Brier y varianza mediante 5.000 remuestreos de fechas.

## Fuerza 1X2 en las mismas cinco competiciones

Dos regresiones multinomiales entrenadas en 2.805 encuentros de 2019 a 2024. La regularización se eligió en 2024 antes del reajuste conjunto. Una usa forma y tabla, la otra añade valoraciones por resultados y nivel de los rivales con decaimiento entre temporadas. La disponibilidad de estadísticas históricas varía por competición. Se compararon en el año civil 2025, sin usar los resultados de 2026 para ajustar los parámetros.

| Liga | Partidos comparables | 2.1.2 | Forma y tabla | Con valoraciones |
|---|---:|---:|---:|---:|
| Estados Unidos | 186 | 76 | 86 | 87 |
| Inglaterra | 137 | 81 | 75 | 76 |
| España | 249 | 136 | 136 | 139 |
| Francia | 133 | 81 | 85 | 84 |
| Australia | 136 | 79 | 73 | 74 |
| Aciertos totales | 841 | 453 | 455 | 460 |
| Acierto | | 53,86 % | 54,10 % | 54,70 % |
| Brier | | 0,5762 | 0,5647 | 0,5593 |
| ECE medio | | 3,50 % | 2,88 % | 3,40 % |

Los cinco encuentros sin antecedentes para la versión 87d3fe1 se mantienen en el resultado completo del candidato, 462 de 846 (54,61 %). En los 841 comunes, la mejora frente a la estable (10.000 simulaciones, semilla 42) es de 0,83 puntos, IC 95 % de −1,54 a +3,11 por 5.000 remuestreos de fechas. Empates reales 22,59 %, previstos por el candidato 18,65 % y por la estable 23,88 %. El efecto varía por liga.

[Pesos](women_20261217.json) · [Resultados](women_holdout_20261217.json). Reproducción desde la raíz con Python y los módulos training.train_blend, training.validate_blend, training.train_women y training.validate_women, en ese orden.
