# Paradas · 17 de diciembre de 2026

El panel experimental distingue el pronóstico directo de paradas del que se deriva de los goles simulados. Las paradas reales del portero local difieren de los remates al arco rivales menos sus goles en 1.536 de 11.663 registros locales de clubes. En directo se conservan las paradas notificadas de cada lado, incluso si valen cero. Si faltan, se reconstruyen solo las ya disputadas, con mínimo cero. Se agregan los remates no convertidos de los minutos restantes. La media de paradas ya no depende de la semilla al faltar estadísticas en vivo.

## Reserva externa

Entrenamiento sobre partidos de liga del proyecto hasta el 31/12/2025. Selección de penalización de regresión lineal con 4.101 partidos de desarrollo y 1.754 de ajuste temporal. Calibración empírica del error con 1.807 posteriores. Se incluyen los promedios del rival, localía, clasificación, paradas y remates al arco. El clasificador auxiliar 1X2 se ajustó con los 7.662 partidos y se descartó tras la prueba.

Fuente externa de estadísticas por equipo de [MLS](https://www.espn.com/soccer/league/_/name/usa.1) y [Brasileirão](https://www.espn.com/soccer/league/_/name/bra.1) de ESPN. Calendario de enero a junio de 2026, con partidos registrados hasta el 31 de mayo. De 395 partidos, 266 tenían al menos cinco antecedentes válidos por lado en la temporada y el resto aportó historial. En 127 de los 790 registros por equipo no coincidió el cálculo indirecto de paradas con el dato de ESPN. No se eliminó ningún partido por confianza. Se realizaron predicciones antes de incorporar la jornada completa a la tabla y al historial de los diez encuentros previos. El comparador de 87d3fe1 usó 10.000 simulaciones, semilla 42, identificadores de equipo locales sin Elo, sin xG y sin alineaciones. La reserva es independiente para el nuevo ajuste. El programa publicado es posterior al período evaluado.

| Medida sobre 266 partidos | 2.1.2 | Experimental |
|---|---:|---:|
| Acierto por equipo (1,5 / 2,5 / 3,5) | 63,03 % | 66,73 % |
| Acierto total (5,5 / 7,5 / 9,5) | 68,67 % | 71,18 % |
| Brier por equipo | 0,2292 | 0,2118 |
| Brier total | 0,2031 | 0,1888 |
| Error absoluto por equipo | 1,606 | 1,588 |
| Error absoluto total | 2,364 | 2,246 |
| Varianza del error por equipo | 4,076 | 3,949 |
| Varianza del error total | 8,515 | 7,960 |
| Acierto 1X2 | 49,62 % | 46,24 % |

El acierto promedia decisiones de más/menos para las tres líneas, sin seleccionar partidos. En el total, toda la ganancia de acierto se concentra en 5,5. El intervalo del 95 % de la diferencia, por 5.000 remuestreos de bloques liga-semana, es de +1,69 a +6,03 puntos por equipo y de −0,38 a +5,48 para el total. La reducción del error total proviene sobre todo de Brasil (124 encuentros). En la MLS (142) el error absoluto total subió de 2,237 a 2,248 y la varianza de 7,963 a 8,067. Los proveedores pueden registrar las paradas de distinta manera. No se ha demostrado una mejora uniforme.

## Reproducción

Ejecutar python -m training.collect_keeper y python -m training.validate_keeper. Estos módulos conservan los datos por equipo en backups/keeper_20261217. El segundo verifica la huella del archivo de pesos. El ajuste puede reproducirse con training.train_keeper en una copia y los conjuntos JSONL locales. No volver a usar esta reserva para confirmar nuevos cambios.

[Métricas e intervalos](keeper_holdout_20261217.json) · [Pronósticos por partido](keeper_holdout_20261217.jsonl) · [Pesos](../sofascore/models/keeper_20261217.json)
