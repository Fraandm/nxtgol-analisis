# Fuerza relativa de clubes · 17 de diciembre de 2026

La comparación histórica favorece la valoración que incorpora cuotas de partidos anteriores. El control reciente con identificadores de SofaScore no confirma esa mejora. No se cambia el pronóstico de la aplicación.

## Reserva histórica

Se ajustaron dos regresiones multinomiales con 25.529 partidos, usando 2007/08 para inicializar valoraciones y 2008/09–2015/16 para entrenar. La regularización se eligió por pérdida logarítmica en las dos últimas temporadas de desarrollo. El modelo de resultados ajusta la fuerza por el nivel del rival y el margen de goles, con varias velocidades y decaimiento entre temporadas. El segundo añade valoraciones que incorporan las cuotas históricas sin conocer las del partido que se intenta pronosticar. Las actualizaciones se aplican al cerrar el día. Fuente de [resultados y cuotas](https://www.football-data.co.uk/data.php).

La reserva 2016/17–2018/19 cubre primeras divisiones de Alemania, España, Italia, Francia, Países Bajos, Portugal, Bélgica, Turquía y Grecia. El acierto en los 8.531 partidos subió de 53,41 % con resultados a 54,73 % al añadir cuotas pasadas. La diferencia de +1,32 puntos tiene un intervalo del 95 % de +0,76 a +1,87 por 5.000 remuestreos semanales. Los recién ascendidos permanecen en el total.

| Modelo sobre 8.220 con cinco antecedentes por lado | Aciertos | Acierto | Brier | ECE macro |
|---|---:|---:|---:|---:|
| 2.1.2 | 3.738 | 45,47 % | 0,6209 | 6,46 % |
| Solo resultados | 4.401 | 53,54 % | 0,5739 | 0,32 % |
| Con cuotas históricas | 4.516 | 54,94 % | 0,5647 | 0,52 % |

El comparador 87d3fe1 usa 10.000 simulaciones y semilla 42, hasta diez antecedentes, clasificación y estadísticas cuando existen. Carece de Elo individual, xG, alineaciones e historial arbitral en esta reserva. Es una comparación retrospectiva desigual. En los 8.220 encuentros se observaron 2.019 empates. El nuevo modelo estimó un 24,62 % de probabilidad de empate media pero nunca eligió el empate como resultado más probable. No se alcanzó el 66,6 %.

## Control de actualidad

En 204 partidos de las cinco grandes ligas del 21/11 al 14/12/2026 se usaron identificadores de SofaScore, Elo previo, tiros y xG disponibles en la 2.1.2. El acierto fue 48,53 % para 2.1.2, 49,51 % para la fuerza basada solo en resultados y 45,59 % para cuotas históricas. El Brier fue 0,6213, 0,6281 y 0,6273 respectivamente. Este control se solapa con pruebas anteriores y solo cubre cinco semanas. El orden de algunos antecedentes podría cambiar por aplazamientos. Rayo Vallecano–Athletic Club aparece el 10/10 en Football-Data y el 09/12 en ESPN con el mismo resultado. No se usó esa discrepancia para vincular equipos.

## Registro prospectivo

[Panel de 39 partidos](club_forward_20261217.html) de los días 18–21/12 con cuatro pronósticos 1X2 y dos series de cinco estadísticas. Las tarjetas se mantienen en estudio. Las fechas y equipos se cotejaron con el [calendario de ESPN](https://www.espn.com/soccer/scoreboard/_/date/20261219). Son todos los encuentros programados de las cinco grandes ligas en el período consultado del 17 al 24, con cuatro ligas representadas. Solo cuatro partidos presentan desacuerdos sobre el favorito. Esta muestra es insuficiente para confirmar una ventaja pequeña. Al registrar el panel aún no se habían jugado.

Las capturas guardadas en club_forward_20261217 tienen control de integridad SHA-256 y se crean en modo exclusivo. El control local permite detectar cambios y no constituye una certificación externa de fecha. Ejecutar python -m training.score_club tras las jornadas para actualizar la evaluación sin modificar las previsiones. El comando consulta marcadores definitivos desde el día siguiente UTC y compara las estadísticas solo ante coincidencia única de equipos, fecha, liga y marcador. No hay tarea automática instalada.

[Predicciones históricas](club_prior_holdout_20261217.csv) · [Métricas](club_prior_holdout_20261217.json) · [Control reciente](club_prior_recent_20261217.json) · [Registro de integridad](club_forward_20261217.sha256)

Los módulos training.collect_club_prior, training.validate_club_prior y training.check_club_prior reproducen la comparación con los archivos conservados en backups/market_20261216. Las fuentes de la temporada actual pueden cambiar. training.export_club_prior generó valoraciones de 96 clubes exclusivamente para investigación.
