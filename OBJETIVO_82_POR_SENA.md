# Evaluación del objetivo: 82 % por seña

**Estado: pendiente. No se ha activado un modelo nuevo durante estos experimentos.**

Se trabajó exclusivamente con las tomas de puntos existentes. El objetivo se interpreta como recall por clase: proporción de tomas de una seña que se clasifican correctamente. El porcentaje mostrado por el clasificador no sustituye esta medición.

## Protocolo

- 25 señas entrenadas; 782 tomas de prueba originales excluidas del ajuste.
- 2351 tomas originales de entrenamiento y 807 de validación forman un nuevo conjunto experimental de ajuste de 3158 tomas. La selección utiliza dos particiones agrupadas por sesión; las tomas históricas sin sesión se agrupan por su hash. No se modificaron las reservas persistentes.
- La reserva de prueba se ha consultado durante varias iteraciones. Estos resultados son un benchmark exploratorio, no una confirmación independiente nueva ni una garantía para otras personas.
- No se eliminaron ni reetiquetaron errores y no se utilizaron tomas de prueba para ajustar pesos.

## Resultado experimental más alto observado

La combinación de geometría tridimensional, relaciones planas y un corrector de densidad alcanzó 96.29 % global y F1 macro de 0.9512. Pasaron 24 de 25 clases; Q obtuvo 13/30 (43.33 %). Este corrector no incluyó la opción de no corregir en su búsqueda inicial; tampoco mejora el mínimo de validación agrupada frente a su base. Por ello es una ablación experimental y no una versión aprobada para producción.

| Seña | Tomas de prueba | Recall experimental | Confirmación correcta del modelo activo |
|---|---:|---:|---:|
| A | 30 | 100.00 % | 30.00 % |
| B | 27 | 100.00 % | 100.00 % |
| C | 28 | 100.00 % | 64.29 % |
| D | 32 | 100.00 % | 100.00 % |
| E | 35 | 100.00 % | 100.00 % |
| F | 19 | 100.00 % | 94.74 % |
| G | 15 | 100.00 % | 93.33 % |
| H | 40 | 100.00 % | 85.00 % |
| I | 16 | 100.00 % | 93.75 % |
| J | 61 | 91.80 % | 55.74 % |
| K | 60 | 100.00 % | 71.67 % |
| L | 62 | 100.00 % | 87.10 % |
| M | 49 | 97.96 % | 0.00 % |
| N | 18 | 83.33 % | 5.56 % |
| Ñ | 15 | 100.00 % | 86.67 % |
| O | 40 | 95.00 % | 67.50 % |
| P | 26 | 100.00 % | 0.00 % |
| Q | 30 | 43.33 % | 0.00 % |
| R | 30 | 100.00 % | 0.00 % |
| S | 30 | 100.00 % | 100.00 % |
| T | 30 | 100.00 % | 0.00 % |
| U | 30 | 100.00 % | 0.00 % |
| V | 1 | 100.00 % | 100.00 % |
| W | 30 | 96.67 % | 73.33 % |
| Te quiero | 28 | 100.00 % | 92.86 % |

La clase V solo tiene una toma de prueba; un acierto no demuestra generalización. Varias otras clases también tienen reservas pequeñas.

## Comprobación del funcionamiento completo

Se reprodujeron las 782 tomas a través de la lógica real del modelo activo, a 10 fotogramas por segundo y con 30 fotogramas adicionales de postura mantenida. Hubo 453 primeras confirmaciones correctas, 52 incorrectas y 277 sin confirmación. En total se observaron 54 eventos incorrectos, incluyendo eventos posteriores, y ningún evento duplicado. Esta reproducción usa puntos guardados; no mide cámara, red ni MediaPipe.

La clasificación y la confirmación son resultados distintos. Los filtros de forma, movimiento, soporte de clase y estabilidad todavía impiden confirmar muchas tomas. Desactivarlos para aumentar artificialmente la tasa de confirmación permitiría errores.

## Hallazgos y límites

- Las relaciones planas entre huesos y dedos reducen la dependencia de la profundidad estimada. Se conserva la dirección por separado para distinguir orientaciones con significado.
- En Q cambian sustancialmente la proyección de la palma y el alcance relativo de los dedos entre sesiones. En varias tomas de prueba el dedo medio aparece extendido en los puntos, acercándolos a N/Ñ. Sin videos no se puede atribuir esa diferencia a una detección incorrecta ni a la ejecución del gesto.
- Se probaron normalizaciones intrínsecas, relaciones entre articulaciones, rayos de dedos, alcance relativo, contexto del brazo, compensación afín, modelos de árboles, márgenes, densidad, redes y combinaciones. Ninguno demostró al menos 82 % en todas las clases.
- El objetivo permanece pendiente con las restricciones actuales. No existe evidencia para afirmar que esté resuelto.

## Reproducción

```sh
.venv/bin/python tools/research_class_target.py --version 67a0e578372f473d833baa4270fd71c9 --json reports/reproducible_class_target.json
.venv/bin/python tools/check_class_target.py --json reports/class_target_82.json
```

El primer comando reconstruye el experimento de bosque con geometría plana y tridimensional desde el Dataset, selecciona por validación agrupada y evalúa todas las clases. No activa modelos ni escribe en las reservas. Ambos comandos terminan con código 1 si no se cumple el objetivo. Para Windows, utiliza el ejecutable Python del entorno virtual correspondiente.

Archivos principales añadidos: `class_accuracy_target.py`, `tools/check_class_target.py`, `tools/research_class_target.py`, `tools/research_hand_representation.py`, `tests/test_class_accuracy_target.py` y `tests/test_research_representation.py`. Los informes JSON conservan los resultados por clase.

Verificación reproducible ejecutada: 95.65 % global, F1 macro 0.9396503; Q sigue por debajo del objetivo. El informe exacto está en `reports/reproducible_class_target.json`. Las 12 pruebas unitarias de criterio por clase, contratos de representación y exportación/inferencia geométrica pasaron.
