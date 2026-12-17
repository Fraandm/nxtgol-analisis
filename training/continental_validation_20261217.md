# Europa League y Conference League · 17/12/2026

La comparación experimental distingue la forma europea de los demás antecedentes en la ventana de diez partidos. Identifica la participación en las cinco principales ligas europeas, calcula diferencias y totales por ámbito y estima el 1X2 por regresión multinomial. Se activa en previas desde julio de 2026 para competiciones 679 y 17015. El pronóstico principal se conserva.

## Prueba temporal

Se usaron [resultados de ESPN](https://www.espn.com/soccer/scoreboard) de tres copas europeas y catorce ligas nacionales. Desarrollo entre 2019/20 y 2024/25, con 2.370 encuentros para 1X2 y 2.285 con estadísticas. La última temporada de desarrollo se utilizó para elegir la penalización del 1X2 y calibrar líneas con residuos de conteos. La evaluación de 2025/26 excluye Champions porque la estable se entrenó con esa competición. Se prueba el cálculo antes del filtro de fecha de la interfaz.

Se reconstruyen antecedentes desde julio, congelados al inicio de cada día UTC. Se evalúa desde septiembre. No se incluyen amistosos ni copas domésticas en la reconstrucción. La cobertura de ligas es parcial y desigual. A diferencia del historial nativo, algunos clubes solo tienen antecedentes europeos. Para vueltas con prórroga se deduce el signo reglamentario por el marcador de la ida, dado que el global al minuto 90 estaba empatado. Se omiten conteos y antecedentes con prórroga o tanda.

| Grupo | Partidos | Aciertos 2.1.2 | Aciertos experimentales |
|---|---:|---:|---:|
| Europa League | 182 | 97 | 101 |
| Conference League | 135 | 63 | 66 |
| Todos los comparables | 317 | 160 | 167 |
| Al menos cinco antecedentes por club | 217 | 112 | 117 |

En la muestra completa el cálculo experimental acertó 179 de 342. Faltaba todo el historial de algún club en 25 encuentros, lo que impide la simulación en la aplicación. En los 317 comunes, el acierto fue del 50,47 % frente al 52,68 % y el Brier pasó de 0,6322 a 0,5885. El ECE medio bajó del 9,88 % al 3,96 %. La frecuencia de empate fue 18,61 % frente a probabilidades medias de 33,39 % y 22,63 %. El intervalo del 95 % para la diferencia de acierto abarca de −4,09 a +8,47 puntos con 5.000 remuestreos por fecha. La estable corresponde a 87d3fe1 con 10.000 iteraciones y semilla 42, sin Elo nativo, tabla, xG ni alineaciones.

## Cobertura de totales

100 partidos sin proyección parcial anterior. Acierto medio de las tres líneas de más/menos por métrica. Los conteos se estimaron por regresión regularizada.

| Métrica | 2.1.2 | Candidato | Varianza anterior → nueva | Error absoluto anterior → nuevo |
|---|---:|---:|---:|---:|
| Remates | 55,33 % | 68,00 % | 33,98 → 27,86 | 5,07 → 4,28 |
| Al arco | 54,33 % | 59,67 % | 8,58 → 7,95 | 2,49 → 2,23 |
| Córners | 56,00 % | 58,33 % | 8,64 → 8,16 | 2,44 → 2,32 |
| Faltas | 70,00 % | 68,00 % | 35,48 → 39,37 | 4,68 → 5,02 |

La interfaz mantiene los cálculos anteriores cuando ya hay proyección y deja las faltas en la base. La selección de métricas y la condición de uso se decidieron tras observar estos resultados. Requieren réplica independiente. En los otros 210 con estadísticas la proyección parcial anterior acertó más en remates, al arco y faltas.

Reproducir con los módulos training.collect_continental, training.train_continental y training.validate_continental. [Resultados](continental_holdout_20261217.json). Los vectores de conteos indican tamaño, acierto, error absoluto, varianza y Brier. La validación verifica la igualdad con las funciones de la aplicación.
