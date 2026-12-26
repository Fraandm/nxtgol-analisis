# Motor experimental 1X2

El ejecutable necesita únicamente NumPy y `sofascore/models/ensemble.json`. El artefacto instalado usa cinco modelos. Los candidatos nuevos añaden un sexto componente de fuerza relativa. El entrenamiento verifica la exportación de red, CatBoost y regresión logística frente a sus implementaciones originales. La aplicación conserva la predicción principal anterior.

## Fuerza relativa y victorias visitantes

La forma ajustada compara cada resultado con la expectativa Elo según rival y sede (±55 puntos). Usa hasta diez partidos anteriores, da doble peso a la misma condición de local o visitante, limita el margen a tres goles y reduce el peso a la mitad cada 30 días. Cuatro observaciones neutrales moderan las muestras pequeñas. La regresión logística combina las diferencias de forma, goles, tiros, rivales, descanso, Elo y plantilla.

Con las dependencias de entrenamiento, `python -m training.check_strength` compara las dos arquitecturas reentrenadas sin escribir artefactos. Se congelan los Elo al comienzo de cada bloque. Las historias incorporan partidos de días anteriores. Los bloques son retrospectivos, ya usados y sin valor de confirmación independiente.

| Periodo | Modelos | Acierto 1X2 | Aciertos / elecciones visitantes | Precisión visitante | Brier visitante |
|---|---:|---:|---:|---:|---:|
| Desarrollo, tres bloques de 2025, 4.333 partidos | 5 | 52,09 % | 619 / 1.276 | 48,51 % | 0,18728 |
| Desarrollo | 6 | 52,02 % | 622 / 1.276 | 48,75 % | 0,18648 |
| 07/12/2025 a 07/11/2026, 1.670 partidos | 5 | 54,19 % | 317 / 623 | 50,88 % | 0,18558 |
| Mismo periodo | 6 | 54,67 % | 313 / 601 | 52,08 % | 0,18493 |

Se probaron varias variantes en desarrollo, con un 80 % de las filas anteriores destinado a entrenamiento y el resto a ajuste por fechas. El último bloque reproduce los cortes del exportador para entrenamiento, ajuste y calibración. Hubo 528 victorias visitantes. La detección bajó del 60,04 % al 59,28 %. Fuerza relativa en solitario logró 55,09 % de acierto global y 291/537 elecciones visitantes correctas. El conjunto no lo superó y no se promovió. Frente al titular experimental también se exige no empeorar precisión, F1 ni Brier de visitante. Estos resultados no comparan contra el motor principal 2.1.2.

### Ensayo histórico de empate y victoria visitante en dos pasos

`python -m training.check_two_stage` compara la mezcla adaptativa de seis componentes con una que añade dos regresiones enlazadas. La primera estima el empate y la segunda estima la victoria visitante condicionada a que haya ganador. Las dos mezclas usan las mismas filas, fechas, especialistas regionales y calibración. Se excluyen los tres campos de alineaciones en ambos brazos porque los archivos históricos no demuestran cuándo se conocieron. Las valoraciones Elo se congelan al inicio de cada bloque de prueba. No se exportan modelos ni se abre la reserva prospectiva.

El desarrollo agrupa tres bloques sucesivos del 01/01 al 06/12/2025, con 4.333 partidos de 16 competiciones. El bloque del 07/12/2025 al 07/11/2026 ya se había utilizado. Una variante exploratoria posterior reajusta solo las probabilidades de empate con los días de confianza anteriores a cada bloque. Conserva la razón entre las probabilidades de victoria local y visitante.

| Bloque | Variante | Acierto | Brier | Pérdida log. | Detección visitante | Brier empate |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Desarrollo | Control | 50,15 % | 0,60415 | 1,00958 | 41,90 % | 0,18762 |
| Desarrollo | Dos pasos | 50,31 % | 0,60393 | 1,00930 | 42,30 % | 0,18770 |
| Desarrollo | Dos pasos recalibrado | 50,31 % | 0,60392 | 1,00930 | 42,30 % | 0,18771 |
| Histórico, 1.670 | Control | 53,77 % | 0,58179 | 0,97954 | 55,49 % | 0,17694 |
| Histórico, 1.670 | Dos pasos | 53,71 % | 0,58134 | 0,97896 | 54,74 % | 0,17682 |
| Histórico, 1.670 | Dos pasos recalibrado | 53,71 % | 0,58114 | 0,97854 | 54,74 % | 0,17675 |

Se descarta la promoción. Los siete aciertos netos adicionales en desarrollo tienen un intervalo del 95 % de −0,09 a +0,42 puntos porcentuales por remuestreo de días. En el último bloque se pierde un acierto. El control sumó 399,12 empates esperados frente a 391 reales, aunque nunca eligió empate como opción principal. El especialista sin recalibrar sumó 398,66 y tampoco eligió empate. Recalibrar cambió el sesgo de +0,49 a −0,69 puntos frente al control. Conviene mejorar la capacidad de distinguir partidos propensos al empate antes de ajustar su frecuencia global.

## Ponderación adaptativa y validación prospectiva

Con `python -m training.check_strength --adaptive` se comparan las tres arquitecturas con las mismas fechas. Los pesos de los seis componentes parten del especialista de cada competición y se ajustan por antecedentes disponibles, señales de plantilla, Elo, descanso, congestión y fuerza reciente. Una alineación sin bajas y con dos valores de mercado idénticos puede confundirse con una alineación desconocida. El calibrador regulariza temperatura y sesgos de empate y visitante. Se ajusta con las primeras jornadas de calibración y se reserva el resto para estimar confianza.

| Comparación retrospectiva | Acierto estático → adaptativo | Brier | Pérdida logarítmica |
|---|---:|---:|---:|
| Desarrollo, 4.333 partidos | 51,83 % → 51,72 % | 0,59290 → 0,59311 | 0,99386 → 0,99419 |
| Histórico, 1.670 partidos | 54,67 % → 54,73 % | 0,57301 → 0,57278 | 0,96705 → 0,96676 |

La opción adaptativa reserva días para calibración también en desarrollo. Se ensayaron distintas variantes. En el último bloque, la precisión visitante subió del 52,08 % al 52,64 %, pero se detectaron 309 de 528 victorias frente a 313. El sesgo de empate pasó de +0,43 a +0,40 puntos. El modelo individual de fuerza relativa mantuvo mejor acierto global. Estos resultados mixtos no justifican sustituir el artefacto vigente.

### Reserva independiente

La agenda cubre la selección «Principales» de la aplicación (hasta 45 competiciones por fecha). Cada consulta registra la fecha UTC, el número de partidos y los torneos cuya consulta falló. Los días sin ninguna consulta satisfactoria entre las registradas aparecen en `incomplete_schedule_days` y bloquean la promoción si pertenecen al periodo evaluado. Un día sin consultas, partidos omitidos por el proveedor y torneos fuera de esa selección no pueden detectarse solo con esos registros.

La captura desde el 22/12/2026 usa el código de simulación y los módulos de la 2.1.2 extraídos de Git en un directorio temporal. Ambos motores reciben el mismo análisis previo. El motor base usa 50.000 iteraciones y semilla 42. El archivo local `training/data/prospective_adaptive.db` contiene una copia del candidato, su SHA-256, la versión de referencia, las huellas del código de inferencia y de cada análisis, los pronósticos y los marcadores verificados. No incluye el historial de la aplicación. Las capturas tempranas pueden carecer de alineaciones. Se registran las competiciones principales devueltas por la agenda y se conserva la primera predicción de cada partido.

- Inicialización única con `python -m training.prospective --model RUTA_JSON`. Para consultar el estado se usa `python -m training.prospective`.
- `python -m training.prospective --capture --limit 24` verifica marcadores y captura hasta 24 encuentros durante la jornada UTC actual y las tres siguientes. Los aplazamientos y cancelaciones explícitos, y los cambios de hora confirmados al finalizar, se anotan con su motivo y quedan fuera de ambos motores. Se preservan los pronósticos originales. Un estado ambiguo o un fallo de red mantiene el partido pendiente y se vuelve a consultar.
- `./training/register_prospective_task.ps1` registra una tarea local de Windows durante 90 días a las 02:15, 08:15, 14:15 y 20:15 locales. Requiere el entorno del proyecto, Git, red y sesión disponible. El comando de registro evita sustituir una tarea existente. Se puede desactivar con `Disable-ScheduledTask -TaskName NxtGol-Prospectiva-Adaptativa`.
- Se cierra al final del primer día UTC en que se cumplen simultáneamente los mínimos de 500 pares, diez días y dos competiciones. Los partidos pendientes de ese periodo impiden el cierre. El intervalo del 95 % para la diferencia de acierto se calcula remuestreando jornadas UTC completas 2.000 veces. Se exige cobertura de la base para toda la cohorte, al menos diez días y dos competiciones, mejor acierto, Brier y pérdida logarítmica en los pares y en el conjunto con respaldo, sin deterioro de precisión, F1 ni Brier visitante ni de Brier de empate en los pares. Las métricas se mantienen ocultas antes del cierre. El umbral de 500 no demuestra por sí solo una mejora sostenida.

Mientras siga abierta la última jornada UTC, el informe devuelve `waiting_day_end` sin métricas y la promoción queda bloqueada. Se siguen capturando previas pendientes de ese día. Al cierre, `by_league` incluye incluso competiciones sin pares. Para cada liga, `actual`, `predictions`, `correct` y `expected` siguen el orden local, empate, visitante. Son diagnósticos de cobertura y calibración. No se eligen ligas retrospectivamente para mejorar el acierto.

### Control histórico separado del 17 de diciembre de 2026

El 26/12 se comprobaron la huella de `club_forward_20261217.sha256`, los horarios previos, los equipos y 39 resultados definitivos. Se usaron `read()` y `outcomes()` de `training.score_club`. Brier es la suma de los tres errores cuadráticos, promediada por partido.

| Variante congelada | Aciertos | Brier | Pérdida logarítmica |
| --- | ---: | ---: | ---: |
| v212 | 26/39 | 0,50952 | 0,87681 |
| strength | 27/39 | 0,45857 | 0,80317 |
| scores | 25/39 | 0,50703 | 0,87133 |
| history | 26/39 | 0,48502 | 0,84140 |

Hubo 20 victorias locales, 6 empates y 13 visitantes. La variante de fuerza relativa acertó un local adicional. Tanto esta variante como la referencia detectaron 7 victorias visitantes y ningún empate. Es una muestra pequeña y ya evaluada. No cuenta para los 500 partidos de la reserva adaptativa.

### Contexto previo para aprendizaje posterior

La tabla local `prematch_context` separa las variables registradas al generar la previa (`initial`) de una segunda observación (`late`). La primera captura conserva el vector usado por el modelo y verifica que reproduzca el 1X2 cuando hay candidato. Si falla la verificación queda un error en lugar del vector y se conserva el pronóstico. Las primeras 20 previas del 22 y 23 de diciembre se registraron antes de añadir esta tabla. No se rellenan retrospectivamente.

Se agregan por equipo y posición los titulares, suplentes y ausentes, con cobertura de valoraciones y concentración del valor de mercado. Las horas de descanso se calculan entre inicios de partidos observados, excluyendo el mismo día UTC y los posteriores. Los recuentos de viajes son visitas observadas durante 14 días. El historial disponible puede ser incompleto.

`./training/register_context_task.ps1` programa `python -m training.prospective --late-context --limit 24` cada 20 minutos durante 90 días. Solo consulta encuentros con pronóstico registrado entre 75 y 5 minutos antes del inicio. Hasta la última media hora espera alineaciones confirmadas. Si faltan, conserva el estado disponible en la última media hora. Se puede desactivar con `Disable-ScheduledTask -TaskName NxtGol-Contexto-Prepartido`. El informe `python -m training.prospective` muestra capturas, errores y confirmaciones por fase.

La observación tardía nunca sustituye las variables originales ni modifica la predicción evaluada. El entrenamiento no consume la reserva abierta. Tras su cierre, cualquier modelo ajustado con estos datos necesitará otra reserva posterior.

### Candidato contextual aislado

`training.context_candidate` trabaja exclusivamente con un manifiesto de aprendizaje ya cerrado. La aplicación no lo carga. Para generar un artefacto local de desarrollo después del cierre:

```powershell
python -m training.context_candidate --database training/data/prospective_adaptive.db --output "$env:TEMP\nxtgol-context-development.json"
```

El comando abre SQLite en modo de solo lectura y rechaza sobrescribir archivos. Comprueba la identidad del modelo, la composición de la cohorte, al menos 500 pares y el mínimo del 95 % de entradas iniciales verificadas. Reproduce las probabilidades originales. Elige una sola captura por partido, la tardía si está entre 5 y 75 minutos antes del inicio y después de la previa inicial, o la inicial en su ausencia. Tanto el control como el candidato reciben esa misma información.

La corrección multinomial regularizada se aplica sobre las probabilidades del motor adaptativo. Incluye diferencias en valoración de titulares y peso de bajas por posición, descanso, partidos y visitas en 14 días. Cada diferencia tiene un indicador de disponibilidad. Los valores de titulares requieren dos onces confirmados y completamente valorados. Sin variables disponibles se mantiene la distribución de referencia. La corrección máxima por clase en escala logarítmica es 0,25.

El diagnóstico usa un corte por día UTC al llegar a dos tercios de las filas. Solo se ajusta con resultados verificados antes de ese corte. Después se reajusta sobre el conjunto de desarrollo cerrado para una futura prueba. El diagnóstico interno no acredita una mejora independiente. El artefacto `development_only` no se promueve ni sustituye al candidato de recalibración. Para evaluarlo se necesita otra cohorte de al menos 500 partidos nuevos y controles simultáneos con la misma información y cobertura.

### Aprendizaje al cerrar la reserva

La tarea de captura espera al cierre de la cohorte y al final de su última jornada UTC. Registra en una transacción los identificadores elegibles, descartados y utilizados, la fecha de cierre y la huella del modelo. La hora de verificación del marcador se conserva en `verified_at`. Las filas sin hora de verificación o sin vector inicial no pueden alimentar el ajuste. Se exige que al menos el 95 % de los pares evaluados conserve estas entradas. Si la cobertura es insuficiente queda constancia en `learning` y no se genera ningún modelo.

El candidato de laboratorio reproduce primero las predicciones originales. Conserva componentes y pesos, retira el ajuste anterior y estima temperatura y sesgos sobre la mezcla sin calibrar. Las primeras dos terceras partes de las observaciones se destinan al ajuste, desplazando el día completo del corte al bloque de confianza. Se necesitan 60 observaciones de ajuste con ocho por clase y 30 de confianza. Los resultados de la reserva cerrada nunca validan este candidato.

Para la reserva predeterminada, las tareas existentes pueden iniciar una segunda evaluación en `training/data/prospective_adaptive.next.db`. Quedan fuera todos los identificadores de la reserva inicial y las jornadas hasta la fecha UTC de aprendizaje inclusive. El informe `python -m training.prospective` muestra `learning` y, al iniciar esa evaluación, `next`. La continuidad de la captura depende de la vigencia de las tareas programadas. La segunda evaluación compara simultáneamente con la 2.1.2 y con la calibración anterior. Antes del inicio registra las tres probabilidades del calibrador anterior sobre el mismo vector de entrada y con los mismos pesos. Tras el cierre exige el control completo de todos los pares, con al menos 500 partidos. Si falta un control, se mezclan versiones o su fecha difiere de la captura original, se bloquea la promoción. Se informa del intervalo de la diferencia de acierto remuestreando días UTC completos.

Para inspeccionar el artefacto tras el cierre se puede usar `python -m training.progressive --export dist/experimental/recalibrado.json`. La exportación comprueba la huella y requiere una ruta libre. No reemplaza el motor vigente ni autoriza una publicación.

### Tercera reserva contextual

Tras cerrar la segunda reserva, la próxima captura predeterminada puede inicializar `training/data/prospective_adaptive.context.db`. El modelo contextual se ajusta una vez sobre la primera reserva cerrada. La segunda solo aporta su identidad, su fecha de cierre y exclusiones. Se comprueba el vínculo entre modelos, se excluyen todos los partidos previamente registrados y se admiten únicamente jornadas UTC posteriores a la congelación. Cambiar el código contextual o las exclusiones bloquea la reanudación.

En cada captura se registran juntas las probabilidades de la 2.1.2, del control adaptativo original y del candidato contextual. El informe elige el último trío válido, dentro de los 5 a 75 minutos anteriores al inicio, o el trío inicial completo. No combina fases. La diferencia entre el control y el candidato mide el efecto del ajuste contextual sobre la misma información.

El apartado `context_trial` del informe predeterminado exige 500 pares nuevos, diez jornadas UTC, dos competiciones y cierre del último día con marcadores verificados. Para superar el ensayo se requiere cobertura completa, mejora en acierto, Brier y pérdida logarítmica frente a ambas referencias, y las salvaguardas de visitante y empate. El resultado es exclusivamente experimental. No habilita `--promote`, no publica versiones y no inicia una cuarta reserva.

## Ejecución

Actualizar primero los ficheros JSONL de clubes y alineaciones con los colectores de [datos](data/README.md). Desde la raíz del repositorio, con uv disponible, se puede ejecutar una revisión semanal mientras el proceso siga abierto.

```powershell
uv run --no-project --python 3.12 --with catboost --with scikit-learn python -m training.train_ensemble --every-days 7 --promote
```

Omitir `--every-days 7` para ejecutar una revisión única. El entrenador procesa los datos locales actualizados, sin iniciar descargas de partidos. El comando de entrenamiento descarga sus dependencias la primera vez. La ejecución dentro de una instalación compilada requiere recompilar tras seleccionar un nuevo artefacto. Para crear una copia experimental separada puede usarse `--output ruta.json`. Conservar su fichero hermano `.validation.json`, que registra la última fecha ya usada para evaluar candidatos.

El primer entrenamiento crea una alternativa de laboratorio. En actualizaciones se reservan al menos 500 partidos posteriores al último corte evaluado. Los cortes respetan días completos. Se congelan las valoraciones Elo durante la evaluación. Superar al titular experimental, la mezcla estática y cada componente en acierto, Brier y pérdida logarítmica, con las salvaguardas de visitante, genera un archivo `ensemble.pending.json`. Para ese candidato se requiere una nueva captura posterior al corte con `python -m training.prospective --model sofascore/models/ensemble.pending.json --database sofascore/models/ensemble.pending.db --capture`. Repetir con la misma base en las jornadas posteriores. La tarea de la reserva inicial solo alimenta su propia base. Al volver a ejecutar el entrenador con `--promote`, se comprueban ambas huellas, el código y la evaluación prospectiva de ese archivo exacto antes de reemplazar el titular experimental. La producción se mantiene separada.

Para registrar una revisión semanal en el Programador de tareas de Windows, ejecutar `./training/register_ensemble_task.ps1 -Day Monday -At 03:00 -Promote`. El disparador usa la hora local del equipo. La tarea valida los archivos locales disponibles.

## Primera evaluación

Se usaron `dataset_extra.jsonl`, `dataset.jsonl` y `lineups.jsonl`. Se eliminaron duplicados por identificador. Las cuatro particiones tienen 6437, 1667, 1145 y 1670 encuentros respectivamente. Hay 15 especialistas con al menos 50 encuentros de ajuste. La reserva de este entrenamiento va del 07/12/2025 al 07/11/2026. El conjunto alcanza 53,83 % de acierto, Brier 0,57475 y pérdida 0,96962. CatBoost alcanza 54,43 % de acierto. La puerta de promoción permanece cerrada. Una segunda ejecución con los mismos archivos informó cero partidos nuevos. Véanse los valores exactos en [el informe](../sofascore/models/ensemble.validation.json).

Es una reserva cronológica interna. Estos archivos se han utilizado para otros experimentos. Falta medir prospectivamente con instantáneas tomadas antes de cada inicio y comparar directamente con 2.1.2. No se debe interpretar la cifra como rendimiento futuro.

## Alcance y ausencias

- La confianza es la frecuencia histórica de aciertos para la decena de probabilidad del favorito en la partición de calibración. Sin 30 observaciones queda vacía. La calidad mide cobertura heurística de historial, especialización, Elo y alineación. La coincidencia cuenta los votos por el signo elegido.
- Se exigen tres partidos previos de cada equipo. Si el encuentro se disputó antes del corte de las valoraciones o en la misma fecha se omite la alternativa para evitar fuga temporal. El Elo se identifica por nombre y se congela entre entrenamientos. Equipos ausentes reciben el valor neutro.
- La carga de viajes se aproxima con desplazamientos como visitante durante 14 días. Se desconocen kilómetros, escalas y sedes neutrales. Los días de descanso se limitan a 14. Se consideran los últimos diez partidos disponibles.
- El impacto de un jugador es el cambio en probabilidad de victoria propia al comparar su presencia y ausencia según su valor de mercado. Sin valores o sin diez titulares valorables por alineación puede faltar esta estimación. Los valores históricos recopilados retrospectivamente pueden incorporar revisiones posteriores. No es una medida causal ni modela el sustituto.
- La importancia aproxima clasificación por los primeros cuatro puestos y riesgo de descenso desde el 16.º tras 20 encuentros. Las plazas reales dependen de cada liga. Para Champions se aproxima la ronda eliminatoria de febrero a mayo en los datos de entrenamiento. En vivo se lee el nombre de la ronda si la fuente lo facilita. Estas señales son parciales.
