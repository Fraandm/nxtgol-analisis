# Entrenamiento de la red neuronal

La red es una MLP multi-salida en NumPy. No requiere PyTorch ni GPU: el
entrenamiento offline tarda segundos o pocos minutos y la inferencia en la app
es una sola pasada de milisegundos.

## 1. Recopilar datos

```bash
python training/collect_dataset.py
python training/collect_extra.py
python training/collect_national.py
python training/collect_lineups.py
```

- `collect_dataset.py` descarga las cinco grandes ligas y Champions League
  2025/26 y 2026/27.
- `collect_extra.py` añade 2023/24 y 2024/25, las principales ligas
  profesionales de Sudamérica (2024 y 2025), Copa Libertadores y Copa
  Sudamericana (2024 y 2025).
- `collect_national.py` recoge competiciones oficiales de selecciones
  masculinas absolutas: Nations League, Copa América, Mundial, Eurocopa,
  Copa Oro, Copa Africana, Copa Asiática, Finalissima, clasificaciones
  continentales (Eurocopa, Copa Asiática y Copa Africana) y todas las
  eliminatorias mundialistas (UEFA, CONMEBOL, CAF, CONCACAF, AFC y OFC,
  además de la repesca intercontinental).
- `collect_lineups.py` recoge las alineaciones históricas y sus valores de
  mercado.

Los resultados se guardan en `training/data/dataset.jsonl`,
`training/data/dataset_extra.jsonl`, `training/data/dataset_national.jsonl` y
`training/data/lineups.jsonl`.

### Amistosos

Los amistosos internacionales (`851` y `852`) se excluyen explícitamente del
dataset de selecciones y el entrenador también los descarta si aparecen en
cualquier archivo. Se pueden analizar en la interfaz, pero no influyen en los
pesos de la red neuronal.

El recolector de selecciones es reanudable: si la API bloquea temporalmente las
estadísticas, vuelve a ejecutarlo y continuará sin duplicar los partidos ya
guardados.

## 2. Entrenar

```bash
python training/train_neural.py
python training/train_gbm.py   # opcional: ensamble de gradient boosting (scikit-learn)
```

El entrenador combina los tres datasets, deduplica por ID, cruza las
alineaciones y genera:

- `sofascore/models/neural_model.npz` — pesos, medias de normalización,
  historial Elo y métricas.
- `training/metrics.json` — split, MAE de la red y baseline, pesos de mezcla
  y métricas separadas para clubes y selecciones.

## Características

- Forma de los últimos 5 y 10 partidos.
- Splits local/visitante.
- xG, xG al arco, ocasiones claras, remates dentro del área, estadísticas
  concedidas, córners, tarjetas y faltas.
- Elo prepartido calculado de forma incremental.
- Clasificación, descanso y H2H anterior al partido.
- Valor de mercado y valoración media de la alineación, ausencias y
  confianza de la alineación.
- Contexto de competición mediante one-hot, con columnas propias para las
  competiciones de selecciones y un indicador genérico de partido de
  selecciones que también se activa en amistosos.
- Validación temporal: temporadas anteriores para entrenar, inicio de 2026/27
  para validar y los partidos más recientes para probar.
- Calibración de la mezcla en validación entre 0 % y 100 % para cada mercado:
  la red solo pierde peso frente a la referencia histórica cuando aporta peor
  MAE.
- Ensemble de 5 redes para reducir la varianza de los pesos.
- Datos de Europa, Sudamérica y selecciones. Las selecciones usan un mínimo
  de dos partidos previos para poder aprovechar su calendario más disperso.

## Integración

La app carga los pesos automáticamente. Si el archivo no existe, sigue
funcionando con el modelo contextual. La red solo se mezcla en las salidas
donde mejora la validación.

## Reentrenar

Basta con volver a ejecutar los comandos. La caché de simulaciones incluye la
versión del modelo, así que se invalida automáticamente cuando cambian los
pesos.

### Verificación del GBM

Entrena primero la red con los mismos datos. El script GBM selecciona el peso
en validación, verifica ambos bosques NumPy contra scikit-learn y reemplaza
el modelo local. Guarda el MAE de goles local y visitante en
`test_mae_ensemble_goals` y el desglose por clubes y selecciones en
`gbm_test_groups`. Son resultados exploratorios del conjunto reutilizado,
previos a la mezcla contextual y a Monte Carlo.

Ejecuta `python -m unittest tests.test_gbm` desde la raíz. La comparación con
scikit-learn se omite si esa dependencia opcional no está instalada.

### Comparación temporal del peso GBM

Se mantuvo el modelo publicado y solo se cambió el peso en memoria. Se evaluaron
204 partidos de 98 clubes del 16 de noviembre al 14 de diciembre de 2026.
El último partido del historial de entrenamiento es del 7 de noviembre.
La forma usa hasta diez partidos de liga, con clasificación acumulada y Elo
del modelo. Se omitieron alineaciones, árbitros, otras competiciones y H2H.
Se identificaron equipos mediante coincidencias de fecha y marcador anteriores
al corte. La evaluación no incluye selecciones.

| Peso | MAE de goles por equipo | Brier 1X2 | Pérdida logarítmica |
|---|---:|---:|---:|
| 60 % | 1,028345 | 0,620222 | 1,035378 |
| 65 % | 1,027982 | 0,620054 | 1,035550 |

El MAE compara el marcador con la media analítica del simulador. Las
probabilidades proceden de 50 000 simulaciones por partido y peso con semilla
pareada. El intervalo del 95 % para el cambio de MAE va de −0,001633 a
+0,000802. Se remuestrearon 10 000 veces 23 bloques de liga y semana.
Son pocos bloques y los mismos clubes reaparecen en varias semanas. El
intervalo es aproximado y no incluye la incertidumbre de reentrenar el modelo.
No hay una ventaja clara. Se mantiene el 60 %. Esta reserva ya se utilizó.

Para reproducirlo, guarda los CSV E0, SP1, I1, D1 y F1 de la temporada 2026/27
de [Football-Data](https://football-data.co.uk/data.php) en una carpeta.
La ruta de descarga sigue el patrón
`https://www.football-data.co.uk/mmz4281/2627/E0.csv`.
Ejecuta `python -m training.validate_weight CARPETA` en la raíz. El
[informe](validation_20261215.json) incluye las huellas SHA-256, la versión
de NumPy y los resultados por liga. El proveedor actualiza los CSV.

### Validación externa del reentrenamiento del 16 de diciembre de 2026

Se reentrenaron las cinco redes de dos capas de 64 unidades y los dos bosques
con las correcciones de calidad y simultaneidad. El peso seleccionado fue
70 %. Se compararon dos modelos completos. El efecto del peso no se puede
aislar de los demás cambios.

Los 528 encuentros de 248 clubes de 13 ligas de Football-Data corresponden
al mismo periodo de la prueba anterior, del 16 de noviembre al 14 de diciembre,
pero a competiciones distintas. El último dato de desarrollo es del 7 de
noviembre. Es una evaluación retrospectiva de transferencia a otras ligas.
Se usaron hasta diez partidos anteriores de liga, clasificación al comienzo
del día, Elo neutral y sin H2H, alineaciones ni árbitro. No cubre selecciones.

Se comparó el MAE de goles por equipo y se simularon 50 000 partidos por
modelo y encuentro para el 1X2. Se exigió que el intervalo pareado del 95 %
del cambio de MAE quedara por debajo de cero y que Brier y pérdida logarítmica
no aumentaran. El cambio fue +0,00281, con intervalo de −0,00160 a +0,00707
en 10 000 remuestreos de 55 bloques liga-semana. Ambas métricas secundarias
también subieron. Se conserva el modelo distribuido.

El [informe por liga](validation_20261216.json) identifica los dos archivos
y los CSV mediante SHA-256. Ejecuta desde la raíz
`python -m training.validate_retrained backups/candidate_20261216`.
Esta carpeta local fuera de Git conserva el candidato y los CSV. Esta reserva
ya se usó y no debe reutilizarse para confirmar otra mejora.

### Variables de forma y calibración del 16 de diciembre

El entrenamiento añade cinco variables por equipo. En los últimos diez
partidos, cada cuatro posiciones se reduce a la mitad el peso. Para goles
y xG se usa el saldo ponderado con dos partidos neutros de referencia.
La cuota de remates y la de remates a puerta se suavizan con 24 y 8 intentos
repartidos por igual. La cobertura de xG distingue datos ausentes de un
saldo nulo. Se omiten pares incompletos. El modelo publicado sigue usando
sus 150 entradas originales.

En [el informe](calibration_20261216.json) el orden de los modelos es publicado
(60 %), reentrenado anterior (70 %) y candidato de 160 variables (35 %).
La comparación incluye cambios de pesos y de entrenamiento. No permite
atribuir el resultado exclusivamente a las variables. Cada encuentro se
simuló 50 000 veces por modelo con la misma semilla, Elo neutral, forma
de liga y clasificación previa al día, sin alineaciones, árbitros ni H2H.
Se comparan probabilidades sin recalibrarlas con los resultados evaluados.
El ECE de cada opción pondera por tamaño los errores absolutos entre
frecuencia y probabilidad en cinco intervalos de 20 puntos. El macro ECE
promedia las tres opciones y es sensible al tamaño de muestra y los cortes.

| Muestra y modelo | Brier | Pérdida logarítmica | Macro ECE |
|---|---:|---:|---:|
| 98 externos, publicado | 0,63895 | 1,06155 | 9,29 % |
| 98 externos, candidato | 0,64278 | 1,06840 | 11,01 % |
| 5 posteriores, publicado | 0,64665 | 1,07313 | 14,85 % |
| 5 posteriores, candidato | 0,60867 | 1,01798 | 13,30 % |

La primera muestra cubre EC, SC1, SC2 y SC3 de [Football-Data](https://football-data.co.uk/data.php)
del 16 de noviembre al 14 de diciembre, antes excluidas de las comparaciones.
La segunda son cinco encuentros finalizados de E2, E3 y SC1 del 15 de diciembre
con historial disponible y [resultados de ESPN](https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates=20261215&limit=300).
La segunda muestra solo permite una lectura descriptiva. Ambas están consumidas.
Para reproducir la evaluación con las copias locales y las dos carpetas de
candidatos se ejecuta `python -m training.validate_calibration backups/features_161226`.

### Diagnóstico de empates y fuerza relativa

Se ajustaron tres correcciones sobre los logaritmos de las probabilidades de
la simulación publicada. Se usaron 686 encuentros de 13 competiciones de
[Football-Data](https://football-data.co.uk/data.php) del 20/09 al 07/11/2026.
Se reservaron 221 encuentros de nueve ligas de [ESPN](https://www.espn.com/soccer/scoreboard)
del 20/11 al 15/12. La reserva es posterior y de competiciones diferentes.
El ejercicio es retrospectivo. Requiere al menos cinco antecedentes por equipo.
Se usaron 20 000 simulaciones por partido sin alineaciones ni árbitro.
Se omitió xG en ambos grupos y se imputaron 2,34 tarjetas por equipo porque
el proveedor de la reserva no incluye estos campos. El resultado de referencia
corresponde al modelo publicado bajo esas condiciones de información incompleta.

| Variante | Brier | Pérdida logarítmica | ECE medio | Empate previsto |
|---|---:|---:|---:|---:|
| Publicada | 0,6462 | 1,0695 | 5,82 % | 32,83 % |
| Solo empate | 0,6437 | 1,0658 | 4,74 % | 24,38 % |
| Empate y localía | 0,6419 | 1,0636 | 4,74 % | 24,39 % |
| Empate, localía y Elo | 0,6352 | 1,0528 | 4,20 % | 24,07 % |

Se observaron 27,60 % de empates. El 0-0 se sobrestimó en 13,92 puntos
(21,61 % frente a 7,69 %), mientras que los empates con goles se
subestimaron en 8,69 puntos. El simulador produjo 1,98 goles frente a 2,90.
Al independizar las distribuciones marginales simuladas, el empate bajó
solo a 31,46 %. La dependencia entre equipos explica una parte limitada del
desajuste. La recalibración solo afecta al 1X2 y deja pendiente la distribución
de marcadores.

El Elo parte de igualdad por liga, usa ventaja local de 55 puntos y un paso de
24 ajustado por margen. Los resultados del día se incorporan al cerrar la jornada.
Se ajustaron por máxima verosimilitud penalizada los desplazamientos de empate,
localía y diferencia de Elo por cada 100 puntos. El cambio de Brier frente a la
base fue −0,0110 con intervalo del 95 % de −0,0354 a +0,0132 mediante 10 000
remuestreos de bloques liga-semana. El efecto aislado del Elo también es incierto.
Se mantiene el candidato fuera de producción. Esta reserva ya se utilizó.

Para reproducir el [informe](recalibration_20261216.json), guardar los CSV
de 2026/27 de las ligas indicadas en `training.validate_retrained.CODES`
en `backups/candidate_20261216`. Desde la raíz ejecutar

```powershell
python -m training.collect_recalibration backups/recalibration_161226
python -m training.replay_strength
python -m training.validate_recalibration
```

La descarga utiliza curl y el marcador diario de ESPN. Los proveedores pueden
corregir resultados históricos. El informe incluye las huellas de los dos
conjuntos procesados y del modelo. Los datos descargados quedan fuera de Git.

### Ataque con estadísticas básicas

Para el caso sin xG ni alineaciones, se ajustaron tres regresiones Poisson
con penalización L2 sobre 8 521 encuentros de 2023/24 y 2024/25. Se usan
las medias de los últimos diez partidos disponibles, localía y clasificación
con contracción hacia la media. Se requieren cinco filas completas por equipo
y al menos cinco partidos en la clasificación. Solo se aplica con apoyo
neuronal habilitado en torneos ajenos a las columnas del modelo y fuera de
las listas de selecciones y amistosos. Se mantienen los demás mercados.
El ritmo compartido afecta a los remates sin gol. Los goles siguen una
Poisson independiente y se suman a los tiros a puerta.

Se reservó la campaña 2025/26 de las mismas 13 ligas externas para una
comparación retrospectiva con el motor anterior, con 5 000 simulaciones por
variante y partido. Se reconstruyó la tabla antes de la jornada y se usó Elo
neutral sin H2H ni alineaciones. El modelo de referencia es posterior a esas
fechas y se entrenó en otras competiciones. La comparación no es prospectiva.

| Métrica en 4 177 encuentros | Anterior | Nuevo |
|---|---:|---:|
| Brier 1X2 | 0,6371 | 0,6145 |
| Pérdida logarítmica | 1,0562 | 1,0240 |
| Error absoluto de goles por equipo | 0,8971 | 0,8832 |
| Error absoluto de remates por equipo | 4,3398 | 3,5719 |
| Probabilidad del 0-0 | 20,77 % | 7,10 % |
| Probabilidad del empate | 32,47 % | 24,61 % |

El 7,09 % acabó 0-0 y el 26,48 % acabó en empate. El intervalo aproximado
del 95 % del cambio de Brier fue de −0,0280 a −0,0171 al remuestrear
408 bloques de liga y semana. El [informe](basic_rates_report.json)
incluye el desglose por competición. No extrapolarlo a partidos con xG.

Para reproducirlo, guardar los CSV de [Football-Data](https://www.football-data.co.uk/data.php)
de las ligas de `training.validate_retrained.CODES` en `backups/sparse_goals`,
por ejemplo `2324_E1.csv`, `2425_E1.csv` y `2526_E1.csv`.
`python -m training.train_basic_rates` imprime los coeficientes de
`sofascore/basic_rates.py` sin reemplazarlos. Ejecutar
`python -m training.validate_basic_rates` para regenerar el informe.

## Fuerza relativa y recalibración de empates

El [informe del 16/12/2026](strength_validation_20261216.md) separa el ajuste 1X2 de la vista previa y la valoración de rivales con varias temporadas. Incluye los comandos de reproducción y las limitaciones. Las dos reservas están consumidas.
