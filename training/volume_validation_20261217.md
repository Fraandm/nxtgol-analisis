# Estadísticas de clubes · reserva 2026/27 del 17 de diciembre

En 1.189 partidos de 17 divisiones, las proyecciones de remates, remates al arco, faltas y córners mejoraron el acierto medio por línea y redujeron la varianza del error total. Tarjetas sigue sin una mejora clara. La vista previa muestra solo las cuatro primeras métricas en la comparación.

## Acierto de más/menos

Cada partido aporta las tres líneas fijas de la aplicación. Promedio sin selección por confianza. La referencia fija pronostica para cada línea el lado más frecuente de 2025/26. El intervalo del 95 % corresponde a la diferencia en puntos frente a 2.1.2, con 3.000 remuestreos de bloques de liga y semana que conservan juntas las tres líneas.

| Métrica | Líneas | Referencia fija | 2.1.2 | Experimental | IC de diferencia |
|---|---|---:|---:|---:|---:|
| Remates | 20,5 / 24,5 / 28,5 | 63,67 % | 73,56 % | 75,36 % | +0,61 a +2,97 |
| Al arco | 7,5 / 8,5 / 9,5 | 57,28 % | 60,19 % | 61,82 % | +0,56 a +2,69 |
| Faltas | 20,5 / 24,5 / 28,5 | 66,25 % | 67,48 % | 72,92 % | +4,09 a +6,80 |
| Córners | 8,5 / 9,5 / 10,5 | 58,79 % | 52,23 % | 60,19 % | +5,18 a +10,82 |
| Tarjetas | 3,5 / 4,5 / 5,5 | 62,18 % | 63,53 % | 63,39 % | −1,35 a +1,06 |

Estos porcentajes miden decisiones binarias por línea. El acierto exacto del conteo y la clasificación 1X2 son tareas distintas. Los remates mejoraron sobre todo en 24,5 (67,20 % a 73,42 %). En 20,5 y 28,5 bajaron 0,09 y 0,75 puntos respectivamente. No hay corrección de los intervalos por múltiples comparaciones.

## Errores del partido completo

En cada celda aparece primero 2.1.2 y después el experimental. La varianza mide la dispersión del error firmado en unidades al cuadrado. El Brier promedia las tres probabilidades de superar cada línea.

| Métrica | Error absoluto medio | Varianza | Brier |
|---|---:|---:|---:|
| Remates | 4,69 → 4,54 | 33,60 → 31,89 | 0,1871 → 0,1640 |
| Al arco | 2,52 → 2,50 | 10,11 → 10,03 | 0,2348 → 0,2298 |
| Faltas | 4,39 → 4,19 | 29,69 → 28,17 | 0,2107 → 0,1823 |
| Córners | 2,82 → 2,72 | 11,89 → 11,70 | 0,2554 → 0,2364 |
| Tarjetas | 1,74 → 1,74 | 4,70 → 4,70 | 0,2262 → 0,2236 |

En remates al arco por equipo el error absoluto aumenta ligeramente de 1,8122 a 1,8136. El intervalo de la diferencia de error cuadrático total incluye cero para esta métrica. La mejora más sólida es para el total de faltas. La predicción ajustada es determinista y conserva la incertidumbre empírica de los partidos.

## Procedimiento

- [Football-Data](https://www.football-data.co.uk/data.php), sin cuotas ni xG. Misma fuente de antecedentes para ambos modelos. Se usan de cinco a diez partidos completos por equipo en la temporada y clasificación anterior a la jornada. Se excluyen registros sin las estadísticas objetivo o con más tiros al arco que remates. Las tarjetas son amarillas más rojas según el proveedor.
- Ajuste de regresión lineal regularizada en 18.190 partidos de 2019/20 a 2021/22 y 2023/24. Elección de penalización en 4.666 de 2024/25 y reajuste en ambos conjuntos. Los errores de 4.639 de 2025/26, escalados por la raíz del total previsto, calibran las probabilidades. Las mismas líneas se aplican a todos los partidos.
- Prueba retrospectiva para estas estadísticas de 2026/27 hasta el 15 de noviembre incluido. Se excluyen las cinco ligas grandes y las fechas de las reservas recientes de noviembre y diciembre. Puede haber coincidencias con partidos de desarrollo de otros experimentos de 1X2. Se congelaron los pesos antes de medir esta reserva y no debe reutilizarse para confirmar ajustes.
- Comparador de 87d3fe1, 10.000 simulaciones y semilla 42. Identificadores locales sin Elo específico. Evidencia limitada a estas ligas con datos básicos. En otras competiciones o con alineaciones y xG hay que volver a validar. El módulo de vista previa conserva el modelo base, los gráficos y el cuaderno. La comparación requiere partido de clubes previo al inicio desde julio de 2026, datos de clasificación y estadísticas suficientes.

[Resultados por línea y errores](volume_holdout_20261217.json) · [Predicciones por partido](volume_holdout_20261217.csv) · [Modelo](../sofascore/models/volume_20261217.json)

Para reproducir, ejecutar python -m training.validate_volume desde la raíz con los CSV archivados en backups/market_20261216. El validador verifica la huella de los pesos. Para entrenar en una copia separada usar python -m training.train_volume.
