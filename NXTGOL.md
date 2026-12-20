# NxtGol · Guía de la vista experimental

Para compilar desde PowerShell, ejecuta `.\build_exe.ps1 -Preview`. Genera `dist/preview/NxtGol-Preview.exe` con un perfil separado y sin actualizaciones automáticas.

## Probar la jornada

1. En **Mi jornada**, selecciona la fecha. En **Partidos** puedes elegir región y competiciones. La jornada usa la selección cargada.
2. Fija partidos con la estrella de la tabla. Las estrellas de **Partidos** guardan equipos favoritos. **Personalizar** permite ocultar o mover bloques y elegir la vista inicial.
3. **Analizar jornada** simula todos los partidos cargados con 2.000 iteraciones por partido y un máximo de tres a la vez. Los filtros de la tabla solo cambian la selección visible y exportada. Cancelar detiene los pendientes. Las operaciones ya iniciadas pueden finalizar. Cada simulación deja una entrada en el cuaderno según sus reglas de deduplicación.
4. Ordena por probabilidad máxima del motor principal o por confianza o cobertura de la alternativa. Selecciona hasta cuatro partidos para comparar las barras 1X2 y sus estadísticas. Usa **Vaciar comparación** para desmarcarlos. Guarda filtros para reutilizarlos. PDF y Excel incluyen las filas visibles y distinguen los campos sin datos.
5. Usa el icono de ventana de la barra superior para separar una vista. Las ventanas comparten el almacenamiento del perfil y se pueden mover a otros monitores.

## Radar, validación y mantenimiento

- **Radar NxtGol** clasifica las simulaciones guardadas de la jornada. Las tarjetas superiores filtran señales que pueden coincidir en un mismo encuentro. Los umbrales están en **Cómo se calculan las señales**. Un favorito sólido sigue siendo una estimación. **Analizar jornada** conduce a Mi jornada para iniciar el cálculo expresamente. La variación requiere dos simulaciones distintas guardadas desde esta actualización.
- **Validación** consulta la reserva del proyecto en modo de solo lectura. La vista experimental busca la base en `training/data/prospective_adaptive.db` desde el ejecutable de `dist/preview`. No muestra resultados, aciertos ni probabilidades individuales. Los días y las competiciones de las barras corresponden a pares verificados. La cobertura también incluye las previsiones pendientes. Sin acceso a la base se indica que no está disponible.
- **Diagnóstico** comprueba SQLite y muestra el motor de histogramas, los recuentos y las copias del perfil actual. Restaurar exige escribir **RESTAURAR** y confirmar. Se crea una copia previa y se reemplazan las tablas de historial en una transacción, conservando las preferencias y la distribución de los paneles. Las copias previas a una restauración se mantienen aparte de la rotación diaria. Cierra otras ventanas y termina los análisis antes de restaurar. Reinicia después de recuperar el historial.
- Al reabrir la ventana principal se puede recuperar la última vista, fecha y selección. La recuperación no reanuda automáticamente simulaciones interrumpidas. Las tarjetas de favoritos se consultan primero en el almacenamiento local mientras termina de cargar la jornada.

## Interpretar los datos

- En **Partidos**, al analizar un encuentro aparecen la forma y el radar. Cada eje se normaliza por separado. El mayor valor de un eje no implica necesariamente una ventaja. La forma empieza por el resultado más reciente. Las probabilidades aparecen después de simular. El modo compacto oculta la franja adicional.
- En **Simulación** se conserva el motor principal. El nuevo conjunto de cinco modelos aporta otra lectura cuando hay cobertura. La confianza se deriva del acierto observado en el intervalo de calibración correspondiente. El indicador de calidad mide cobertura y la coincidencia cuenta votos. En **Qué influye en el pronóstico** puedes comparar los tres resultados con nueve grupos de variables sustituidos de uno en uno. Son cambios de probabilidad en puntos porcentuales y no efectos causales. Consulta [la validación y los límites del modelo](training/ENSEMBLE.md).
- En el **Laboratorio de escenarios**, los tiempos se modelan de forma independiente mediante Poisson. Los controles A y B son hipótesis editables. No modifican las previsiones registradas. Los intervalos describen resultados posibles.
- En **Sala de directo**, selecciona un partido en curso. La vista consulta cada 25 segundos, conserva una observación por minuto disponible y estima presión a partir de remates y córneres. La serie empieza al iniciar el seguimiento. No se reconstruyen minutos no observados. Puedes fijar la alerta de tendencia entre 5 y 25 puntos porcentuales. Por defecto avisa al cruzar los 10 puntos.
- En **Rendimiento** solo se puntúan pronósticos previos con resultado reglamentario verificado. Los partidos simulados tras finalizar sirven para explorar, sin contar como aciertos prospectivos. Las comparaciones por versión emplean encuentros comunes. En **Error mensual de los totales** elige una variable para consultar el error absoluto medio, el sesgo y la varianza. Solo se cuentan pares con pronóstico y dato observado. La varianza requiere al menos dos partidos. La prueba archivada de 703 partidos evalúa una alternativa anterior. El nuevo conjunto tiene su propio [informe de 1.670 partidos](sofascore/models/ensemble.validation.json).
- **Tendencias** usa las observaciones disponibles en el historial local para equipos, ligas y árbitros. Una celda vacía indica que falta una medición.

## Seguimiento prospectivo

Abre **Rendimiento → Mi historial** con los filtros en **Todo**, **Todas** y **Todos**. El panel aparece cuando hay al menos una previa con candidato y base en la misma simulación. En **Cuaderno** puedes actualizar los marcadores pendientes y volver a Rendimiento.

Cada par de versiones se evalúa por separado. Se guarda la base simultánea al candidato, incluso si luego se simula el partido sin cobertura multimodelo. Los pronósticos posteriores al inicio y los partidos sin marcador reglamentario verificado quedan fuera de las métricas.

La diferencia de acierto y el sesgo de empates se expresan en puntos porcentuales. El intervalo del 95 % para la diferencia de acierto se estima con 2.000 remuestreos de días UTC completos, desde 30 partidos verificados en 10 días distintos. Estos mínimos permiten mostrar incertidumbre. Para promover un modelo se aplican los criterios independientes de entrenamiento.

En **Desglose 1X2**, compara la probabilidad media de cada resultado con su frecuencia real en los mismos partidos. Un empate puede tener una probabilidad del 30 % y no ser el favorito. «Sin elecciones» significa que el motor nunca eligió ese signo como primera opción. La tabla excluye partidos pendientes y separa cada par de versiones.

## Continuidad

La aplicación conserva el identificador de Windows y la carpeta de perfil histórica. La vista experimental aislada usa el subdirectorio SofaScorePreview del directorio local de aplicaciones. El servicio guarda hasta 60 selecciones de jornada y recupera análisis locales si se interrumpe la conexión. Las instantáneas diarias de SQLite se conservan en la subcarpeta backups del perfil durante siete días de uso. Contienen el historial local y deben protegerse como la base original. Borrar el historial activo no elimina las copias anteriores.

El [entrenamiento periódico](training/ENSEMBLE.md) se ejecuta desde el proyecto con datos locales actualizados. La tarea semanal es opcional. Los artefactos empaquetados requieren recompilar después de una promoción.
