# Estabilidad de las líneas y percentiles · 17/12/2026

Con entradas idénticas, la vista previa calcula las probabilidades de más/menos y los percentiles sin depender de la semilla ni del número de simulaciones. Los histogramas continúan representando las frecuencias de la muestra. El cambio reduce el ruido numérico, sin reducir artificialmente la dispersión esperable de los partidos.

## Comprobación numérica

Se eligieron seis análisis de cada una de dos fuentes de la validación anterior. Cada uno se ejecutó como previa y con un estado sintético en el minuto 53. En 24 escenarios se evaluaron 18 líneas de totales y 6 de paradas por equipo. Se incluyeron el modelo básico de Poisson y la cadena de remates con binomial negativa y dos probabilidades beta. La comprobación reutiliza datos conocidos para contrastar cálculos.

- Al cambiar de 1.000 muestras con semilla 987 a 250.000 con otra semilla, se mantuvieron los resultados de probabilidades, totales y equipos en los 24 escenarios.
- Los 576 valores de probabilidad coincidieron a cuatro decimales al aumentar los nodos de integración de 24 a 40 para el ritmo y de 8 a 12 para las probabilidades beta. Los percentiles de los conteos coincidieron también.
- Frente a seis millones de simulaciones, la diferencia absoluta media entre probabilidad y frecuencia fue 0,073 puntos porcentuales y la máxima 0,323 puntos. En lotes de 10.000 la desviación estándar media de la frecuencia fue 0,434 puntos.

## Repetición sobre marcadores observados

Auditoría de las mismas 15 líneas de remates, remates al arco, faltas, córners y tarjetas en los [1.189 partidos de volumen](volume_validation_20261217.md). Se mantiene el mismo modelo base y se compara el método de cálculo. No mide el rendimiento del panel experimental por separado. La decisión es superar la línea cuando la probabilidad es al menos 0,5.

| Métrica | Semilla 42 | Semilla 7 | Integración | Cambios entre semillas |
|---|---:|---:|---:|---:|
| Remates | 73,56 % | 73,62 % | 73,56 % | 24 |
| Al arco | 60,19 % | 60,72 % | 60,64 % | 59 |
| Faltas | 67,48 % | 67,54 % | 67,31 % | 30 |
| Córners | 52,23 % | 52,03 % | 52,31 % | 37 |
| Tarjetas | 63,53 % | 63,41 % | 63,61 % | 32 |
| Total | 63,40 % | 63,47 % | 63,49 % | 182 |

Los 182 cambios representan el 1,02 % de las 17.835 decisiones. El Brier medio pasó de 0,222863 y 0,222614 en las dos semillas a 0,222648 al integrar. La diferencia deportiva es pequeña y esta muestra no permite atribuirle una mejora general. El 1X2 conserva su cálculo anterior.

## Método y reproducción

sofascore/count_distribution.py integra el ritmo y la intensidad de cada equipo, condicionados al factor común. Combina las distribuciones de ambos rivales antes de promediar el factor común. Para las paradas usa la probabilidad de remate al arco sin gol, asignada al guardameta rival. Las distribuciones se desplazan por los eventos observados en vivo. Con cero tiempo restante se conserva el estado observado. El simulador continúa generando muestras para los histogramas.

Ejecutar python -m training.validate_count_precision y python -m training.replay_count_lines con los datos de las pruebas de paradas y volumen. [Auditoría por escenario](count_precision_20261217.json) · [Aciertos y Brier](count_replay_20261217.json).
