# Fuerza relativa y calibración 1X2 · 16/12/2026

**Decisión.** Mantener la versión 2.1.2 en producción. En dos reservas geográficas distintas mejoró la estimación de la frecuencia de empates. Ningún candidato consiguió el 66,6 % global. Los resultados son retrospectivos. No se combinan las reservas porque emplean variables y motores diferentes.

## A. Recalibración de la vista previa

Se ajustaron 12 coeficientes regularizados sobre las probabilidades de la distribución integrada. La clasificación y el diferencial de goles se ponderan por partidos jugados. Se combinan con la forma, los remates a favor y en contra, la localía y el volumen de goles. Se estima un ajuste de empate distinto para la ruta básica y la general. Al recalibrar se mantiene la distribución de marcadores condicionada a cada signo.

El ajuste utilizó 1.240 partidos de 21 ligas entre el 01/08 y el 07/11/2026. Se seleccionó la penalización por pérdida logarítmica en los últimos 680 encuentros de desarrollo y se reajustó en el conjunto de desarrollo completo. [Pesos y resultados de selección](../sofascore/models/experimental_strength_20261216.json).

Se reservaron otras 18 competiciones de [ESPN](https://www.espn.com/soccer/scoreboard). Se consideraron partidos finalizados entre el 16/11 y el 16/12. El último elegible fue del 15/12. De 262 se excluyeron 14 por falta de cinco encuentros anteriores de ambos clubes. Se usaron los últimos diez encuentros, con la tabla congelada al inicio del día UTC y estadísticas disponibles desde julio. No se usaron alineaciones, árbitro ni xG. Los espacios de ID de ESPN y SofaScore son distintos. Solo se asignó ID nativo de competición donde había correspondencia conocida. Se comprobaron los ID frente a las reservas anteriores de ESPN.

El comparador se cargó desde el commit 87d3fe1 con 10.000 iteraciones y semilla 42. Se verificó la igualdad de los parámetros de partido antes del ajuste. ECE medio es el promedio de los errores absolutos de calibración de los tres signos en cinco intervalos de 20 puntos ponderados por frecuencia. Menos es mejor en ECE, Brier multiclase y pérdida logarítmica.

| 248 partidos | Acierto | Brier | Pérdida log. | ECE medio | Prob. media de empate |
|---|---:|---:|---:|---:|---:|
| 2.1.2 | 126 · 50,81 % | 0,60183 | 1,00089 | 8,15 % | 26,64 % |
| Integrado anterior | 128 · 51,61 % | 0,60231 | 1,00151 | 7,84 % | 26,57 % |
| Recalibrado | 133 · 53,63 % | 0,59660 | 0,99572 | 5,93 % | 21,67 % |

Se registraron 45 empates (18,15 %). El exceso medio bajó de 8,49 a 3,52 puntos. El ECE del empate bajó del 9,69 % al 4,89 %, pero el del visitante subió del 4,04 % al 5,68 %. El nuevo motor no eligió el empate como primera opción en ningún partido. Elegir siempre al local habría acertado 135, dos más que el candidato. Hubo 24 aciertos nuevos y 17 perdidos frente a 2.1.2.

Con 5.000 remuestreos pareados de los 27 días UTC, el intervalo percentil del 95 % del cambio de acierto fue de −0,79 a +6,79 puntos. El del cambio de Brier fue de −0,0250 a +0,0156 y el de ECE de −3,97 a +0,34 puntos. Los tres incluyen cero. En 95 partidos de la ruta general se pasó de 44 a 51 aciertos. En la ruta básica se mantuvieron 82 de 153, pero el Brier empeoró de 0,5827 a 0,5957.

Al exigir al menos 70 % de probabilidad máxima del candidato, hubo 18 aciertos en 25 (72 %, cobertura del 10,08 %). El motor anterior acertó esos mismos 18. La selección no demuestra superioridad ni equivale a un 72 % global.

[Detalle por encuentro](strength_guard_20261216.csv) · [Métricas, huellas y calibración](strength_guard_20261216.json)

## B. Fuerza de los rivales con varias temporadas

Ensayo independiente de la vista previa. Se utilizaron solo fechas, equipos, temporadas y resultados de [Football-Data](https://football-data.co.uk/data.php). Las cuotas de los archivos originales quedaron fuera del modelo. Se ajustaron tres escalas de valoración por equipo con actualización simultánea tras cada día. Cuentan la dificultad del oponente, el margen acotado, la forma de los últimos 16 partidos, la localía y las frecuencias históricas de cada liga. Los cambios de temporada y ausencias prolongadas reducen la influencia del pasado.

Se ajustaron los pesos con 23.017 partidos de diez países de 2015 a 2022. Entre 2023 y 2025 se usaron otros 9.544 para seleccionar el menor umbral de la lista con 150 casos como mínimo y dos tercios de aciertos. El elegido fue el 60 %, con 1.173 casos y 67,35 % de acierto en desarrollo. [Coeficientes y umbrales](ratings_coefficients.json).

Se probaron China, Finlandia, Irlanda, Polonia, Rumanía y Suiza en 2026. Estos seis campeonatos no participaron en el ajuste. Es una reserva por países y por temporada del candidato. Parte de sus fechas son anteriores al corte de entrenamiento de 2.1.2 en otras competiciones. Los partidos previos de los mismos equipos se usan para actualizar las valoraciones tras cerrar la jornada. No se reajustan coeficientes durante la evaluación.

El modelo dio 692 aciertos sobre los 1.428 partidos disponibles (48,46 %). Se excluyeron 67 con menos de cinco antecedentes de alguno de los equipos de la comparación pareada. A la versión 2.1.2 se le proporcionaron los últimos diez marcadores y la tabla de temporada, sin estadísticas de remates ni xG. No se puede extrapolar su bajo acierto en estas condiciones al uso normal con datos completos.

| Selección del modelo de fuerza | Partidos | Cobertura | 2.1.2 en los mismos partidos | Fuerza relativa |
|---|---:|---:|---:|---:|
| Todos los elegibles | 1.361 | 100 % | 410 · 30,12 % | 656 · 48,20 % |
| Probabilidad ≥ 60 % | 175 | 12,86 % | 80 · 45,71 % | 112 · 64,00 % |
| Probabilidad ≥ 70 % | 30 | 2,20 % | 17 · 56,67 % | 21 · 70,00 % |

En los 1.361 partidos, el Brier pasó de 0,67019 a 0,61907 y la pérdida de 1,10209 a 1,03133. El ECE medio pasó de 10,08 % a 0,54 %. Este indicador es sensible a los intervalos. La probabilidad media de empate bajó del 40,28 % al 25,61 % frente al 25,57 % observado. La 2.1.2 eligió 1.234 empates como primera opción, el motor de fuerza ninguno. La frecuencia agregada acertada no significa que identifique qué partidos empatarán.

Se remuestrearon 3.000 veces bloques de liga y semana. El intervalo pareado del 95 % de la mejora de acierto fue de +13,38 a +22,56 puntos. Para el acierto del candidato con umbral 60 % el intervalo fue 56,06–71,81 %. Como control temporal, entre el 08/11 y el 16/12, el modelo de fuerza acertó 56 de 111 y la 2.1.2 acertó 33. Ningún subconjunto es una muestra adicional. Las repeticiones de equipos entre bloques limitan la interpretación de los intervalos.

[Explorador de equipos](ratings_holdout_20261216.html) · [Detalle por partido](ratings_holdout_20261216.csv) · [Métricas](ratings_holdout_20261216.json)

## Reproducción

Desde la raíz del repositorio con el historial Git disponible, se ejecutan los módulos de cada bloque en este orden. Las descargas conservadas en backups permiten repetir el análisis con la misma instantánea. Para la primera auditoría de solapamiento también se requieren los archivos de referencia de recalibration_161226. Los proveedores pueden corregir resultados al actualizar sus datos.

~~~powershell
python -m training.collect_strength_guard
python -m training.train_experimental_strength
python -m training.validate_strength_guard
python -m training.collect_ratings
python -m training.train_league_ratings
python -m training.validate_league_ratings
python -m training.render_ratings
~~~

Las dos reservas quedan consumidas. Mantener el ajuste fuera del pronóstico principal y evaluar el próximo candidato en partidos posteriores al 16/12 con pronósticos registrados antes del inicio.
