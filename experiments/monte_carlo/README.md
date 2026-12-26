# Laboratorio Monte Carlo

Ejecutable independiente de NxtGol. No se enlaza con la biblioteca de producción ni se incluye en el instalador. El comparador solo usa dos equipos ficticios y ejecuta la referencia NumPy en un proceso de prueba con el modelo sustituido en memoria. No consulta resultados, historial, API ni reservas.

Desde la raíz del repositorio, con Rust estable y el entorno Python del proyecto activo:

```powershell
cargo test --release --locked --manifest-path experiments/monte_carlo/Cargo.toml
cargo build --release --locked --manifest-path experiments/monte_carlo/Cargo.toml
python -m experiments.monte_carlo.compare
python -m experiments.monte_carlo.compare --count 100000 --json
```

La entrada del ejecutable es un objeto JSON por stdin. La función `fixture` de [compare.py](compare.py) ilustra el formato. La salida binaria contiene filas de 21 enteros u32 little-endian. Cada bloque de siete campos representa local, visitante y total, en ese orden. Los campos son remates, remates a puerta, goles, córneres, tarjetas, faltas y paradas. Stderr informa del tiempo de cálculo en nanosegundos.

## Qué se comprueba

- Muestreo gamma, Poisson, binomial, binomial negativa mediante mezcla gamma-Poisson y beta-binomial. Ritmo e intensidad compartidos entre equipos. Se suman los valores observados en directo.
- ChaCha8 con una secuencia por bloque de 2048 muestras. Con el mismo binario y semilla, cambiar de uno a tres trabajadores conserva las filas y ampliar la muestra conserva el prefijo. Las secuencias de NumPy son diferentes.
- Dos modelos de ataque en los minutos 0, 60 y 90. Por escenario se revisan 21 medias, 21 varianzas, 21 distribuciones acumuladas, tres frecuencias 1X2 y siete correlaciones. Al final del partido las correlaciones constantes quedan sin definir. Se verifican además los totales y las paradas del rival.
- El umbral familiar nominal del 1 % aplica Bonferroni a los seis escenarios. Los contrastes de momentos y correlaciones usan aproximaciones asintóticas. Las distancias acumuladas usan cotas DKW. El proceso devuelve un código de error si detecta discrepancias. Pasar estas pruebas no demuestra equivalencia para todos los equipos ni precisión predictiva.
- Los tiempos son medianas de siete ejecuciones prepartido. NumPy incluye la generación y agrupación de muestras. Rust incluye la creación del grupo de hilos. La columna con proceso incluye además arranque, serialización y transferencia. Ninguna mide el análisis completo de NxtGol.

Antes de considerar la integración conviene ampliar los escenarios y semillas, medir varias simulaciones concurrentes con un presupuesto compartido de CPU y versionar el generador en cachés y registros. La referencia de la validación independiente permanece congelada.
