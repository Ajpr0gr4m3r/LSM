# Mejora de exactitud: experto geométrico, 1 de diciembre de 2026

Modelo activo nuevo: **67a0e578372f473d833baa4270fd71c9**.
Base conservada: **8786e67e4f4d4a4781450ad95235fece**.

## Qué cambió

La red temporal se conserva. Se añadió un clasificador complementario que usa
resúmenes ordenados de geometría, orientación, variación de articulaciones y
trayectorias. La combinación modifica una propuesta de la red solo cuando el
experto supera los requisitos aprendidos en validación para esa clase.

Se compararon tres alternativas: ExtraTrees con hojas de 1 o 3 ejemplos y
RandomForest con hojas de 2 ejemplos, todas con 256 árboles. Se eligió
**ExtraTrees con hojas de 3** según el F1 de la combinación en validación.
Las correcciones de cada clase debían reparar al menos tres errores y no perder
aciertos observados en esa reserva. No hay reglas con nombres de letras.

Se emplearon **2,351 tomas de entrenamiento** y **807 de validación**. El candidato
quedó fijado antes de abrir las **782 tomas de prueba**. No se cambiaron las
reservas, etiquetas ni grabaciones. La selección/calibración comparte validación;
el histórico carece en parte de sesiones identificadas, por lo que la evaluación
no demuestra generalización a personas nuevas.

Los controles de forma de mano y trayectoria se conservan. Los umbrales de la
combinación se recalibran en validación; no se fuerzan confirmaciones por mostrar
un porcentaje alto. Las nuevas versiones entrenadas tampoco sustituyen
automáticamente al modelo activo si no superan su comparación de validación.

## Resultados reales sobre las mismas 782 tomas

| Métrica | Base | Nuevo activo |
|---|---:|---:|
| Exactitud top-1 | 67.77 % | **75.06 %** |
| Macro-F1 | 0.6038 | **0.6892** |
| Precisión de predicciones aceptadas | 92.18 % | **92.69 %** |
| Cobertura de aceptación | 52.30 % | **56.01 %** |
| Predicciones equivocadas aceptadas | 32 | **32** |

Son **57 clasificaciones correctas adicionales**, no 57 confirmaciones nuevas
de cámara. Ninguna clase perdió recall en esta prueba. Entre las mejoras de
recall están G (60 → 100 %), K (35 → 61.7 %) y W (56.7 → 83.3 %).

Esto no resuelve todo el vocabulario: por ejemplo, M sigue sin soporte suficiente
para confirmación y N mantiene un recall bajo en prueba. U y V mejoran su
clasificación, pero todavía no tienen evidencia suficiente para aceptarse con
fiabilidad. El soporte de prueba de V es de una sola toma. No se evaluaron señas
desconocidas reales ni cámaras/dispositivos nuevos; su tasa de falsos positivos
permanece sin medir.

El paso añadido de resumen, bosque y combinación tarda una mediana de
**0.661 ms**, p90 **0.693 ms**, en 25 tomas reservadas y tres pasadas después de
calentamiento en este equipo. No es una medición de cámara, MediaPipe o red.

## Archivos y compatibilidad

- `geometry_expert.py`: características, correcciones aprendidas e inferencia
  numérica del bosque.
- `posture_vote.py`: combinación compatible con los modelos anteriores y carga
  del archivo auxiliar con verificación SHA-256.
- `web_app.py`: carga del experto y actualización de caché si cambia su archivo.
- `studio_services.py`: valida el experto antes de activar una versión.
- `web_train.py`: conserva la comparación con modelos que incluyen el experto
  y evita reemplazos automáticos que fallen la comparación de validación.
- `tools/improve_geometry.py`: entrenamiento, selección, evaluación y activación
  condicional reproducibles, sin sobrescribir las versiones anteriores.
- `tests/test_geometry_expert.py`: equivalencia con sklearn, lotes frente a una
  ventana, integridad de archivo, dirección temporal y selección de correcciones.
- `.gitignore`: permite compartir `geometry_forest.npz` junto al modelo.

Para usar esta versión en otro equipo deben conservarse juntos **model.keras,
metadata.json y geometry_forest.npz** dentro de su carpeta. El bosque se guarda
como arrays NPZ con `allow_pickle=False`; no se distribuyen objetos ejecutables
pickle/joblib. Su inferencia usa NumPy y no requiere sklearn en la cámara.
No se realizó una prueba física en Windows o móvil durante esta tarea.

Reinicia el servidor de Seña para cargar el código actualizado y vuelve a abrir
la cámara. El manifiesto ya selecciona la nueva versión, que también está
habilitada para mantenerse activa al arrancar. No se inició un despliegue remoto.

## Evidencia y reproducción

- `reports/geometry_accuracy_2026-12-01.json`: comparación completa, selección,
  regresiones y métricas por clase.
- `reports/geometry_expert_latency.json`: medición del paso añadido.
- `reports/geometry_live_replay.json`: reproducción exploratoria de una toma por
  clase más una postura sostenida; no equivale a una prueba de cámara real.

```text
.venv/bin/python tools/improve_geometry.py --base-version 8786e67e4f4d4a4781450ad95235fece --json reports/nueva_comparacion.json
.venv/bin/python tools/replay_recognition.py --json reports/replay_completo.json
```

La primera orden guarda un candidato sin activarlo. Con `--activate` solo lo
activa si supera las comprobaciones de validación y prueba, mejora exactitud y
F1 globales y el modelo base sigue activo. Para Windows, sustituir el ejecutable
por `.venv\Scripts\python.exe`. Repetir ajustes guiándose por la prueba la
convertiría en validación; futuras mejoras requieren una reserva independiente
nueva para mantener una evaluación honesta.
