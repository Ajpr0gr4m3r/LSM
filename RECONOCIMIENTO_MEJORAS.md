# Reconocimiento: integración y mediciones del 1 de diciembre de 2026

Este documento conserva la primera evaluación. La versión activa posterior y
sus resultados están en [EXACTITUD_GEOMETRICA.md](EXACTITUD_GEOMETRICA.md).

Se conserva el modelo activo `8786e67e4f4d4a4781450ad95235fece`. La versión
candidata `c7ad0120261201000000000000000001` se entrenó durante 20 épocas y se
guardó sin activar. No se eliminaron tomas ni versiones anteriores.

## Cambios disponibles

- `recognition_features.py`: representación **adaptive-articulation-v7** con
  filtrado causal adaptable al desplazamiento en unidades de palma. Conserva
  lateralidad, orientación, articulaciones, relaciones entre manos, cabeza y
  pecho. Los puntos ausentes reinician su filtro; no se rellenan con puntos
  inventados. Dataset e inferencia usan `prepare_sequence` con la versión del
  modelo. Las representaciones anteriores conservan su comportamiento.
- El descriptor geométrico evita calcular movimiento y torso cuando solo se
  necesita articulación estática. Se comprobó equivalencia exacta del descriptor
  y de los canales de articulación sobre 25 tomas reales reservadas.
- `recognition_runtime.py` y `web_app.py`: el modo nuevo compara dos ventanas
  cortas ordenadas para recuperar gestos rápidos; mantiene los reintentos de
  ventanas largas. Ambos resultados deben coincidir y pasar las comprobaciones
  de confianza, forma y trayectoria. Los reintentos se priorizan con las
  predicciones y las confusiones aprendidas en validación.
- El modo nuevo no aplica el reflejo específico de I ni rebaja el umbral al
  90 %. Usa los umbrales guardados y conserva un mínimo de observaciones
  consecutivas. Una seña móvil ya confirmada no se convierte automáticamente en
  otra clase estática mientras se conserve su postura final. Son mecanismos
  generales, sin listas de letras. Los modelos antiguos mantienen sus decisiones
  históricas para permitir una comparación compatible.
- `synthetic_dataset.py`: selección reproducible por escenario e iluminación,
  conservando límites por clase y exclusión de orígenes de validación/prueba.
  Guarda rutas en lugar de todas las secuencias descomprimidas durante la
  selección; carga las elegidas al construir el entrenamiento.
- `synthetic_generator.py`: todas las etiquetas, incluso futuras, reciben
  protección de configuración de dedos; desaparece la lista manual de letras
  confundibles. Tamaño, distancia y otros escenarios siguen variándose.
- `recognition_analysis.py`: auditoría de distribución de orientaciones,
  tamaños de palma, ausencia de manos, calidad, grupos y desequilibrio. Un
  histograma de orientación describe los datos; no significa que una seña pueda
  rotarse libremente sin cambiar de significado.
- `web_train.py`: nueva estrategia **Seguimiento adaptable y segmentación ·
  evaluación**, accesible en Entrenamiento. Aprende confusiones de la reserva de
  selección. Antes de reemplazar un modelo existente, esta estrategia exige
  superar la comparación de regresiones en validación. Se conservan los pesos
  candidatos aunque no superen esa revisión. No se cambió la arquitectura.
- `web_app.py`, `team_access.py` y `static/app.js`: tiempos de decodificación,
  seguimiento, calidad, características, inferencia, decisión y reintentos;
  estados separados de ausencia de manos, mala calidad e incertidumbre. Cada
  cámara conserva en memoria hasta 120 registros con propuestas, alternativas,
  rechazo, confirmación y etiqueta esperada. No guarda imágenes ni landmarks.
  `POST /api/recognition/diagnostics` con `session` devuelve el registro únicamente
  al administrador propietario de esa cámara, mediante los controles habituales
  de sesión y CSRF. Se descarta al cerrar la sesión o reiniciar el servidor.

## Resultados medidos

Prueba con las **mismas 782 tomas reales**, 25 clases; coinciden también las
reservas reales de entrenamiento y validación. El histórico incluye tomas sin
sesión: esta evaluación no demuestra generalización a personas nuevas.

| Métrica por secuencia | Activo | Candidato |
|---|---:|---:|
| Exactitud top-1 | 67.77 % | 71.10 % |
| Macro-F1 | 0.6038 | 0.6375 |
| Precisión de predicciones aceptadas | 92.18 % | 93.74 % |
| Cobertura de aceptación | 52.30 % | 57.16 % |

No son métricas de confirmación completa de la cámara. El candidato mejora
algunas clases, por ejemplo J (recall 49 % → 82 %), pero empeora otras:
A (100 % → 73 %), B (100 % → 70 %), K (35 % → 28 %) y N (6 % → 0 %).
**No superó la comparación de validación y no se activó.** La diferencia de F1
entre entrenamiento y validación del candidato es 0.2325, señal de una brecha
de generalización que las variantes sintéticas no resuelven por sí solas.

El activo usó 193 sintéticas; el candidato solo datos reales. Esta comparación
evalúa la combinación de cambios y no permite atribuir la diferencia a una sola
mejora. La selección y la calibración comparten validación por falta de grupos
suficientes; la prueba se mantiene aparte.

La reproducción exploratoria de una toma reservada por clase, seguida de 30
fotogramas quietos, confirmó correctamente 15/25 con el activo y 16/25 con el
candidato. Ambos tuvieron dos tomas con confirmaciones equivocadas y ninguna
repetición consecutiva. Este resultado pequeño no demuestra fiabilidad general.

El descriptor geométrico pasó de **1.499 a 1.212 ms/toma** (medianas de 11 pasadas
alternadas, 25 tomas). Es aproximadamente un 19 % menos en esa operación, con
resultados idénticos. No es una mejora del 19 % en toda la aplicación. Los
replays excluyen cámara, red y MediaPipe; no se midieron dispositivos externos.

Resultados detallados y recall por clase:
[`reports/recognition_upgrade_2026-12-01.json`](reports/recognition_upgrade_2026-12-01.json).

## Evaluación reproducible

Usar el Python del entorno del proyecto. En macOS/Linux: `.venv/bin/python`;
en Windows: `.venv\Scripts\python.exe`.

```text
.venv/bin/python tools/replay_recognition.py --split test --json replay.json
.venv/bin/python tools/replay_recognition.py --version c7ad0120261201000000000000000001 --split test --json candidato.json
.venv/bin/python tools/compare_models.py 8786e67e4f4d4a4781450ad95235fece c7ad0120261201000000000000000001
.venv/bin/python tools/ablate_recognition.py --epochs 40 --modes real mixed --json ablation.json
```

La última orden entrena cuatro candidatos de forma secuencial: torso/adaptable
con reales/mezcla. No activa ninguno y exige reservas reales idénticas. Es una
prueba adicional preparada, no cuatro entrenamientos ya ejecutados.

El replay registra también errores posteriores a la primera confirmación,
repeticiones, matriz de confusión, precisión/recall/F1 y latencias. Se corrigió
la simulación de postura sostenida: ahora repite el último fotograma; antes
recorría los últimos fotogramas hacia atrás, creando movimiento artificial.
Tampoco cambia temporalmente `current.json` para cargar otra versión y rechaza
modelos sin huellas del conjunto solicitado.

Para evaluar falsos positivos reales, aportar grabaciones nuevas NPZ de reposo,
transiciones y señas fuera del vocabulario, con el mismo formato de captura:

```text
.venv/bin/python tools/replay_recognition.py --unknown-dir /ruta/tomas_desconocidas --json desconocidas.json
```

Esas tomas no deben estar en ninguna reserva conocida ni derivarse de ella. El
evaluador rechaza coincidencias exactas. No se aportó ese conjunto y la tasa de
falsos positivos sobre señas desconocidas permanece sin medir. Para estudiar
iluminación y oclusiones se necesitan imágenes o videos reales: transformar
coordenadas no recrea errores de MediaPipe bajo esas condiciones.

## Pruebas

Pasaron **138 pruebas Python** y los **20 archivos de pruebas JavaScript**, además
de la compilación/sintaxis y `git diff --check`.

Se añadieron pruebas de ausencias, ruido frente a movimiento, orientación,
escala, ventanas temporales, confusiones futuras, selección estratificada,
conservación de umbrales, permisos y límites del registro diagnóstico. También
se ejecutaron pruebas existentes de reconocimiento, recuperación, confirmación,
generador, entrenamiento y frontend. Dos fixtures antiguos se corrigieron: uno
esperaba borrar el buffer tras un solo cuadro ausente y otro no copiaba una
dependencia al probar el supervisor en una carpeta temporal.

Las mejoras de código pueden usarse tras reiniciar Seña. La nueva representación
requiere entrenar una versión nueva; no debe aplicarse directamente a pesos V6.
La adopción del candidato sigue pendiente de resolver las regresiones señaladas
y de validar con sesiones/personas/dispositivos independientes.
