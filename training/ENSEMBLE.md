# Motor experimental 1X2

El ejecutable necesita únicamente NumPy y `sofascore/models/ensemble.json`. La inferencia usa cinco modelos. El entrenamiento comprueba que la red y CatBoost exportados reproducen sus probabilidades originales con tolerancia absoluta 1e-6. La aplicación conserva la predicción principal anterior.

## Ejecución

Actualizar primero los ficheros JSONL de clubes y alineaciones con los colectores de [datos](data/README.md). Desde la raíz del repositorio, con uv disponible, se puede ejecutar una revisión semanal mientras el proceso siga abierto.

```powershell
uv run --no-project --python 3.12 --with catboost --with scikit-learn python -m training.train_ensemble --every-days 7 --promote
```

Omitir `--every-days 7` para ejecutar una revisión única. El entrenador procesa los datos locales actualizados, sin iniciar descargas de partidos. El comando de entrenamiento descarga sus dependencias la primera vez. La ejecución dentro de una instalación compilada requiere recompilar tras seleccionar un nuevo artefacto. Para crear una copia experimental separada puede usarse `--output ruta.json`. Conservar su fichero hermano `.validation.json`, que registra la última fecha ya usada para evaluar candidatos.

El primer entrenamiento crea una alternativa de laboratorio. En actualizaciones se reservan al menos 500 partidos posteriores al último corte evaluado. Ningún partido del mismo día aparece en dos particiones. El ajuste de pesos y correcciones por competición se hace en un segundo bloque temporal y la estimación de fiabilidad en un tercero. Solo se reemplaza la alternativa existente con `--promote` cuando aumenta el acierto y bajan tanto Brier como pérdida logarítmica frente al titular experimental y los cinco componentes en la misma reserva. La comparación con el titular usa sus valoraciones Elo congeladas, como en la aplicación. El motor de producción se mantiene separado.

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
