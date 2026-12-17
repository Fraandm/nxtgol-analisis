# Selecciones · reserva independiente del 16 de diciembre de 2026

El objetivo de 66,6 % global sigue pendiente. Esta evaluación retrospectiva se limita a selecciones. No se puede extrapolar a clubes ni combinar con las reservas anteriores para justificar una actualización.

## Comparación 1X2

| Población | N | 2.1.2 | Experimental | IC 95 % de la diferencia en puntos |
|---|---:|---:|---:|---:|
| Reserva original, marcador del archivo con posibles prórrogas | 576 | 38,54 % | 62,33 % | +18,20 a +29,48 |
| Resultado a 90 minutos comprobable | 482 | 38,59 % | 59,34 % | +14,35 a +27,16 |
| A 90 minutos y ambos identificadores conocidos | 368 | 42,93 % | 56,79 % | +8,11 a +20,71 |
| Solo 0-0 o goles con minutos completos | 246 | 48,37 % | 52,03 % | −3,18 a +8,72 |

Las filas se solapan. La última es sensible a qué competiciones documentan los goles. En la reserva original, Concacaf Nations League aporta 346 de 576 partidos. Imponer localía en cada pronóstico manteniendo las valoraciones históricas reduce el acierto del 62,33 % al 61,11 % y empeora la pérdida logarítmica de 0,882 a 0,893. Como referencia más amplia, el experimental acertó 1.657 de 2.689 oficiales desde 2023 (61,62 %, incluye esta reserva). La referencia amplia comparte partidos con el entrenamiento de la 2.1.2 y se excluye de la comparación.

## Calibración a 90 minutos

| Medida sobre 482 | 2.1.2 | Experimental |
|---|---:|---:|
| Aciertos | 186 | 286 |
| Brier multiclase | 0,6565 | 0,5338 |
| Pérdida logarítmica | 1,0856 | 0,9071 |
| ECE macro, cinco intervalos | 10,47 % | 2,22 % |
| Probabilidad media de empate | 38,94 % | 23,64 % |
| Empates como primera opción | 234 | 0 |

Hubo 112 empates (23,24 %). La frecuencia media mejora, pero el experimental sigue sin detectar empates como primera opción. El IC del 95 % de acierto es 55,31–63,92 %. Con probabilidad máxima de al menos 70 % acertó 91 de 112 (81,25 %, cobertura del 23,24 %). Es un análisis descriptivo y deja fuera 370 encuentros.

## Diseño y límites

- Fuente de [resultados y goles internacionales](https://github.com/martj42/international_results). Exclusión de amistosos. El ajuste multinomial regularizado usa 14.791 partidos entre 1980 y 2022, con elección de penalización en 3.574 de 2016–2022. Cinco valoraciones ajustan por rival, diferencia de goles limitada, inactividad y sede. Se actualizan al terminar cada día. El ajuste de coeficientes queda congelado antes de la reserva.
- Desde enero de 2023 hasta el último dato disponible del 17 de noviembre de 2026. Cinco torneos ausentes por ID del conjunto nacional de entrenamiento de 2.1.2. Copa Oro, Liga de Naciones de Concacaf, Copa Africana, Copa Asiática y Copa de Oceanía. Ambos equipos cuentan con al menos cinco antecedentes. La independencia es por competiciones y partidos, no por equipos. La versión publicada se entrenó con otras competiciones posteriores a 2022.
- Comparador del tag v2.1.2 con 10.000 simulaciones, semilla 42, hasta diez marcadores previos y sin estadísticas avanzadas, cuotas ni alineaciones. En 140 partidos faltó al menos un identificador para recuperar Elo. El experimental dispone de historia más larga y escenarios de sede. La ganancia refleja también esa información adicional. La aplicación muestra ambas sedes y depende de que el usuario identifique la correcta.
- El marcador del archivo incluye prórroga y excluye tandas. El control adicional a 90 minutos reconstruye 246 partidos y cambia cuatro signos. Se añaden, sin duplicar, grupos sin prórroga según los calendarios oficiales de [marzo de 2023](https://www.concacaf.com/competitions/nations-league/news/schedule-set-for-2022-23-cnl-group-stage-matches-in-march), septiembre y octubre de [2023](https://www.concacaf.com/competitions/nations-league/news/concacaf-confirms-details-for-2023-24-concacaf-nations-league-official-draw), [2024](https://www.concacaf.com/competitions/nations-league/news/2024-25-concacaf-nations-league-all-you-need-to-know) y [2026](https://www.concacaf.com/competitions/nations-league/news/2026-27-concacaf-nations-league-september-october-schedule-confirmed). Los 94 restantes quedan fuera del control. Los antecedentes conservan los marcadores de archivo.
- Intervalos percentiles de 3.000 remuestreos emparejados por semana ISO. No cubren toda la dependencia entre fechas de una misma selección. No reutilizar la reserva para confirmar cambios posteriores.

## Reproducción

Conservar el conjunto nacional del proyecto y los CSV originales en backups/national_20261216. El SHA-256 de results.csv figura en el JSON principal. El de goalscorers.csv es e02b25cfcad3fca9af79a5cf075c33a6875416d6d80e5ab42514535cb0d639fe. La rama pública de datos puede cambiar.

~~~powershell
python -m training.validate_international
python -m training.national_sensitivity
~~~

[Predicciones](national_holdout_20261216.csv) · [Métricas](national_holdout_20261216.json) · [Controles](national_sensitivity_20261216.json). Los códigos 0, 1 y 2 son local, empate y visitante. Para regenerar el ajuste usar training.train_international en un entorno aparte y contrastarlo con los pesos congelados. La función export() genera el archivo de la vista previa para 193 selecciones. Solo se muestra antes del inicio y durante los 180 días posteriores al corte.
