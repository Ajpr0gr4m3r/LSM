# Entrenamiento con meta de 90 % por seña (10 dic 2026)

**Estado: la meta NO se cumplió. El modelo activo sigue siendo `f674dbaa` (no cambió).** Los modelos nuevos quedaron guardados sin activar.

Se entrenaron y midieron tres candidatos contra el modelo actual, con las mismas tomas reservadas, las mismas 22 personas simuladas y las 3 grabaciones reales del usuario. El mejor candidato (A) sube todas las métricas globales y baja las confirmaciones equivocadas, pero empeora señas concretas y, sobre todo, **en las grabaciones reales deja de confirmar «¿Cómo estás?»**. Ninguno pasa la regla de «ninguna métrica importante empeora». Por eso no se activó ninguno.

## 1. Qué se encontró en los datos (antes de entrenar)

1. **El modelo activo se entrenó con 43 tomas de «¿Cómo estás?» que ya no están en el repositorio.** Se borraron en el commit `3c277bd` («nuevo diseno y idk», 9 dic 08:23), después de entrenar `f674dbaa`. En disco quedan 4. Para entrenar de nuevo hay que recuperarlas: `git show 3c277bd^:<ruta>` (en estas pruebas se recuperaron de forma temporal y se volvieron a quitar al terminar).
2. **«Hola, ¿cómo estás?» solo tiene 3 tomas en el repositorio** (mínimo para entrenar: 30). El modelo activo la tiene porque se entrenó en una computadora con más tomas que no se subieron. Los candidatos nuevos no la incluyen; en vivo se cubre con «Hola» + «¿Cómo estás?» por separado.
3. **Las señas que fallan se grabaron en sesiones muy distintas entre sí.** Por ejemplo, las 30 tomas de prueba de Q son de una sola sesión (cámara `11accf`, tanda 8) y casi todo el entrenamiento de Q viene de otras dos cámaras. La R de prueba es de la tanda 23 y la de entrenamiento de la tanda 11. Con una sola sesión de entrenamiento, el modelo aprende la forma de esa sesión.
4. **X, Z y No se grabaron casi siempre con la otra mano** (X 18 de 28, Z 16 de 28, No 11 de 22). Ya se compensa en tiempo real (`handedness.OTHER_LAYOUT_TEXTS`).
5. **No hay identificador de persona** en casi ninguna toma: no se puede separar ni evaluar por usuario. La separación es por sesión.
6. **La prueba reservada no es nueva:** el equipo ya la consultó en intentos anteriores (82 % y 85 % por seña) y aquí se usó para comparar candidatos. Los números son un benchmark exploratorio, no una confirmación independiente.
7. Con 1 a 6 tomas de prueba (Adiós, V, Y, No, Gracias, Me llamo, Sí, X, Z…) un solo error baja la seña de 100 % a 83 % o a 0 %: **no se puede medir 90 % con tan pocas tomas.**

## 2. Qué se probó

| Candidato | Red | Experto geométrico (bosque) | Umbrales del experto |
| --- | --- | --- | --- |
| Actual `f674dbaa` | entrenamiento original | geometría 3D | validación (≥ 3 reparaciones, 0 pérdidas) |
| **A** `a662fcb0` | **entrenamiento + validación juntos** (más sesiones) | **+ direcciones de huesos en el plano de la imagen** | fuera de pliegue agrupado por sesión, precisión ≥ 97 % |
| **B** `c4e4fa2a` | la actual | + planos, con entrenamiento + validación | fuera de pliegue agrupado por sesión, precisión ≥ 97 % |
| C `34d0b1f4` | la actual | + planos, solo entrenamiento | validación (≥ 3 reparaciones, 0 pérdidas) |

Reglas: la prueba reservada nunca entró al ajuste. Las tomas sintéticas solo se usaron para entrenar, y solo las derivadas de tomas de entrenamiento. El modelo anterior se conservó en todo momento.

Herramientas nuevas (no activan nada): `tools/train_pooled.py` (red con más sesiones), `tools/fit_pooled_forest.py` (experto con planos, `--gates pooled|validation`). El código de la app ya sabe cargar este experto (`forest-geometry-planar-v1`); con el modelo actual no cambia nada (comprobado: misma salida en las grabaciones).

## 3. Métricas en la prueba reservada

Clasificación de cada toma completa (la primera parte de la tabla) y decisión de confirmar (la segunda parte).

| Métrica (prueba reservada, 921 tomas) | Meta | Actual (f674dbaa) | A (a662fcb0) | B (c4e4fa2a) | C (34d0b1f4) |
| --- | --- | --- | --- | --- | --- |
| Exactitud (accuracy) | ≥ 90 | 82.1 | 88.7 | 83.5 | 82.2 |
| Exactitud balanceada | ≥ 90 | 80.1 | 89.6 | 82.8 | 82.3 |
| Precisión macro | ≥ 90 | 80.0 | 88.1 | 81.3 | 79.5 |
| Recall macro | ≥ 90 | 80.1 | 89.6 | 82.8 | 82.3 |
| F1 macro | ≥ 90 | 77.5 | 86.5 | 79.1 | 77.8 |
| Tomas que confirma | más alto | 70.0 | 75.5 | 69.3 | 71.4 |
| Precisión de lo confirmado | más alto | 94.4 | 96.3 | 95.3 | 93.5 |
| Confirmaciones equivocadas | más bajo | 3.9 | 2.8 | 3.3 | 4.7 |

**Ninguno llega a 90 % en las cinco métricas globales.** A queda a 1.3 puntos en exactitud y a 0.4 en exactitud balanceada.

### Por seña (precisión / recall / F1, %)

«Confirma bien» = proporción de tomas que el filtro de decisión confirma correctamente (lo que ve el usuario).

| Seña | n | Actual P / R / F1 | A P / R / F1 | B P / R / F1 | Confirma bien: actual → A → B | ¿≥ 90 en todo? |
| --- | --- | --- | --- | --- | --- | --- |
| Hola | 26 | 55.3 / 100.0 / 71.2 | 83.9 / 100.0 / 91.2 | 89.7 / 100.0 / 94.5 | 65.4 → 57.7 → 65.4 | no / no / no |
| Gracias | 7 | 87.5 / 100.0 / 93.3 | 100.0 / 100.0 / 100.0 | 87.5 / 100.0 / 93.3 | 100.0 → 85.7 → 100.0 | no / sí / no |
| Me llamo | 6 | 100.0 / 100.0 / 100.0 | 85.7 / 100.0 / 92.3 | 100.0 / 100.0 / 100.0 | 100.0 → 100.0 → 100.0 | sí / no / sí |
| Mucho gusto | 13 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 0.0 → 100.0 → 0.0 | sí / sí / sí |
| Buenos días | 10 | 50.0 / 100.0 / 66.7 | 58.8 / 100.0 / 74.1 | 50.0 / 100.0 / 66.7 | 80.0 → 100.0 → 80.0 | no / no / no |
| Adiós | 1 | 0.0 / 0.0 / 0.0 | 0.0 / 0.0 / 0.0 | 0.0 / 0.0 / 0.0 | 0.0 → 0.0 → 0.0 | no / no / no |
| Sí | 6 | 75.0 / 100.0 / 85.7 | 100.0 / 100.0 / 100.0 | 85.7 / 100.0 / 92.3 | 100.0 → 66.7 → 100.0 | no / sí / no |
| No | 5 | 100.0 / 80.0 / 88.9 | 100.0 / 80.0 / 88.9 | 100.0 / 80.0 / 88.9 | 40.0 → 40.0 → 40.0 | no / no / no |
| A | 30 | 100.0 / 73.3 / 84.6 | 92.3 / 80.0 / 85.7 | 100.0 / 73.3 / 84.6 | 63.3 → 43.3 → 63.3 | no / no / no |
| B | 27 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 96.3 → 88.9 → 51.9 | sí / sí / sí |
| C | 28 | 75.0 / 64.3 / 69.2 | 100.0 / 64.3 / 78.3 | 100.0 / 64.3 / 78.3 | 50.0 → 57.1 → 50.0 | no / no / no |
| D | 32 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 → 93.8 → 100.0 | sí / sí / sí |
| E | 35 | 97.2 / 100.0 / 98.6 | 89.7 / 100.0 / 94.6 | 94.6 / 100.0 / 97.2 | 100.0 → 100.0 → 100.0 | sí / no / sí |
| F | 19 | 100.0 / 100.0 / 100.0 | 86.4 / 100.0 / 92.7 | 100.0 / 100.0 / 100.0 | 100.0 → 100.0 → 100.0 | sí / no / sí |
| G | 15 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 93.3 → 93.3 → 93.3 | sí / sí / sí |
| H | 40 | 90.9 / 100.0 / 95.2 | 100.0 / 100.0 / 100.0 | 90.9 / 100.0 / 95.2 | 40.0 → 77.5 → 40.0 | sí / sí / sí |
| I | 16 | 66.7 / 100.0 / 80.0 | 55.2 / 100.0 / 71.1 | 72.7 / 100.0 / 84.2 | 100.0 → 93.8 → 100.0 | no / no / no |
| J | 61 | 93.0 / 86.9 / 89.8 | 100.0 / 78.7 / 88.1 | 93.2 / 90.2 / 91.7 | 62.3 → 62.3 → 63.9 | no / no / sí |
| K | 60 | 89.1 / 95.0 / 91.9 | 92.3 / 100.0 / 96.0 | 89.6 / 100.0 / 94.5 | 93.3 → 98.3 → 98.3 | no / sí / no |
| L | 62 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 98.4 → 71.0 → 98.4 | sí / sí / sí |
| M | 49 | 84.4 / 77.6 / 80.9 | 95.1 / 79.6 / 86.7 | 86.4 / 77.6 / 81.7 | 0.0 → 34.7 → 0.0 | no / no / no |
| N | 18 | 78.6 / 61.1 / 68.8 | 41.2 / 38.9 / 40.0 | 75.0 / 33.3 / 46.2 | 50.0 → 5.6 → 33.3 | no / no / no |
| Ñ | 15 | 26.8 / 100.0 / 42.3 | 28.8 / 100.0 / 44.8 | 24.2 / 100.0 / 39.0 | 100.0 → 93.3 → 100.0 | no / no / no |
| O | 40 | 100.0 / 25.0 / 40.0 | 100.0 / 72.5 / 84.1 | 100.0 / 87.5 / 93.3 | 25.0 → 72.5 → 87.5 | no / no / no |
| P | 26 | 37.9 / 42.3 / 40.0 | 95.2 / 76.9 / 85.1 | 40.7 / 42.3 / 41.5 | 7.7 → 76.9 → 7.7 | no / no / no |
| Q | 30 | 0.0 / 0.0 / 0.0 | 100.0 / 3.3 / 6.5 | 0.0 / 0.0 / 0.0 | 0.0 → 3.3 → 0.0 | no / no / no |
| R | 30 | 100.0 / 10.0 / 18.2 | 100.0 / 86.7 / 92.9 | 60.0 / 10.0 / 17.1 | 0.0 → 70.0 → 0.0 | no / no / no |
| S | 30 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 86.7 → 100.0 → 93.3 | sí / sí / sí |
| T | 30 | 78.9 / 100.0 / 88.2 | 83.3 / 100.0 / 90.9 | 78.9 / 100.0 / 88.2 | 96.7 → 93.3 → 96.7 | no / no / no |
| U | 30 | 84.4 / 90.0 / 87.1 | 87.9 / 96.7 / 92.1 | 81.8 / 30.0 / 43.9 | 90.0 → 23.3 → 30.0 | no / no / no |
| V | 1 | 0.0 / 0.0 / 0.0 | 50.0 / 100.0 / 66.7 | 5.0 / 100.0 / 9.5 | 0.0 → 0.0 → 0.0 | no / no / no |
| W | 30 | 85.7 / 80.0 / 82.8 | 100.0 / 96.7 / 98.3 | 85.3 / 96.7 / 90.6 | 56.7 → 80.0 → 63.3 | no / sí / no |
| X | 6 | 100.0 / 83.3 / 90.9 | 85.7 / 100.0 / 92.3 | 100.0 / 83.3 / 90.9 | 66.7 → 100.0 → 66.7 | no / no / no |
| Y | 1 | 0.0 / 0.0 / 0.0 | 100.0 / 100.0 / 100.0 | 0.0 / 0.0 / 0.0 | 0.0 → 0.0 → 0.0 | no / sí / no |
| Z | 6 | 100.0 / 83.3 / 90.9 | 85.7 / 100.0 / 92.3 | 100.0 / 83.3 / 90.9 | 50.0 → 66.7 → 50.0 | no / no / no |
| Te quiero | 28 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 96.4 → 96.4 → 96.4 | sí / sí / sí |
| Buenas tardes | 8 | 100.0 / 100.0 / 100.0 | 88.9 / 100.0 / 94.1 | 100.0 / 100.0 / 100.0 | 100.0 → 87.5 → 100.0 | sí / no / sí |
| Yo | 6 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 → 100.0 → 100.0 | sí / sí / sí |
| Tú | 6 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 → 100.0 → 100.0 | sí / sí / sí |
| Bien | 8 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 87.5 → 75.0 → 87.5 | sí / sí / sí |
| Mal | 6 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 100.0 / 100.0 / 100.0 | 83.3 → 83.3 → 83.3 | sí / sí / sí |
| ¿Cómo estás? | 6 | 85.7 / 100.0 / 92.3 | 100.0 / 100.0 / 100.0 | 85.7 / 100.0 / 92.3 | 100.0 → 100.0 → 100.0 | no / sí / no |
| ¿Cómo te llamas? | 12 | 100.0 / 91.7 / 95.7 | 100.0 / 100.0 / 100.0 | 100.0 / 91.7 / 95.7 | 83.3 → 83.3 → 83.3 | sí / sí / sí |

## 4. Confusiones que pediste revisar

| Confusión (real → leída) | Prueba: actual / A / B | Simulación 22 personas: actual / A / B |
| --- | --- | --- |
| B → E | 0 / 0 / 0 | 0 / 0 / 0 |
| E → B | 0 / 0 / 0 | 0 / 0 / 0 |
| G → H | 0 / 0 / 0 | 0 / 0 / 0 |
| H → G | 0 / 0 / 0 | 3 / 0 / 3 |
| N → M | 1 / 0 / 1 | 0 / 0 / 0 |
| M → N | 2 / 9 / 2 | 38 / 11 / 38 |
| N → Ñ | 6 / 11 / 11 | 14 / 1 / 14 |
| Ñ → N | 0 / 0 / 0 | 13 / 0 / 1 |
| M → Ñ | 9 / 0 / 9 | 1 / 0 / 1 |
| Ñ → M | 0 / 0 / 0 | 0 / 0 / 0 |
| Q → Ñ | 26 / 26 / 27 | 41 / 24 / 41 |
| Q → N | 1 / 1 / 0 | 13 / 0 / 0 |

- **B/E y G/H no se confunden** en la prueba ni en la simulación (solo 3 casos H → G en la simulación, con el modelo actual y con B). Si en vivo se confunden, lo más probable es la forma de hacerlas frente a la cámara (orientación de la palma), no el modelo: hacen falta grabaciones de esas confusiones para revisarlo.
- **N, M, Ñ y Q sí:** la Q de prueba se lee como Ñ (26–27 de 30) con todos los modelos. En varias tomas de Q de prueba el dedo medio aparece extendido, lo que las acerca a N/Ñ (ya lo había notado el equipo). M → N en la simulación baja de 38 a 11 con A.

## 5. Simulación de 22 personas (distancia, luz, postura, complexión, zurdos)

Primera confirmación de cada toma, modo Equilibrado. Cada persona es una condición distinta (ver `docs/PRUEBAS_PERSONAS.md`).

| Persona (condición) | Actual: bien / mal | A: bien / mal | B: bien / mal |
| --- | --- | --- | --- |
| P0 Referencia (toma original) | 132/164 (80 %) / 8 | 141/163 (87 %) / 4 | 133/164 (81 %) / 9 |
| P1 Sofía · 9 años, cerca, manos altas | 121/164 (74 %) / 12 | 130/163 (80 %) / 7 | 122/164 (74 %) / 12 |
| P2 Diego · 12 años, zurdo, manos bajas | 112/164 (68 %) / 14 | 127/163 (78 %) / 12 | 118/164 (72 %) / 10 |
| P3 Mariana · adulta lejos de la cámara | 132/164 (80 %) / 7 | 140/163 (86 %) / 2 | 135/164 (82 %) / 6 |
| P4 Jorge · alto, muy cerca, manos muy bajas | 86/164 (52 %) / 9 | 103/163 (63 %) / 6 | 99/164 (60 %) / 13 |
| P5 Lucía · cuarto con poca luz | 131/164 (80 %) / 10 | 138/163 (85 %) / 4 | 130/164 (79 %) / 7 |
| P6 Pedro · seña rápida en PC lenta | 126/164 (77 %) / 5 | 129/163 (79 %) / 4 | 130/164 (79 %) / 5 |
| P7 Ana · cámara inclinada | 129/164 (79 %) / 10 | 134/163 (82 %) / 4 | 134/164 (82 %) / 6 |
| P8 Raúl · zurdo, manos grandes, lejos | 111/164 (68 %) / 21 | 122/163 (75 %) / 20 | 114/164 (70 %) / 22 |
| P9 Valeria · cuerpo girado 30° | 128/164 (78 %) / 10 | 137/163 (84 %) / 9 | 132/164 (80 %) / 9 |
| P10 Tomás · cámara alta, mirando hacia abajo | 130/164 (79 %) / 7 | 141/163 (87 %) / 4 | 131/164 (80 %) / 7 |
| P11 Camila · de pie, lejos y a un lado | 129/164 (79 %) / 14 | 138/163 (85 %) / 5 | 129/164 (79 %) / 12 |
| P12 Iván · recargado hacia un lado | 125/164 (76 %) / 11 | 139/163 (85 %) / 11 | 127/164 (77 %) / 9 |
| P13 Ruth · muy lejos (40 %) | 130/164 (79 %) / 8 | 135/163 (83 %) / 6 | 133/164 (81 %) / 9 |
| P14 Mateo · complexión robusta, hombros anchos | 128/164 (78 %) / 10 | 138/163 (85 %) / 8 | 127/164 (77 %) / 10 |
| P15 Lupita · delgada, hombros angostos | 128/164 (78 %) / 10 | 142/163 (87 %) / 4 | 131/164 (80 %) / 7 |
| P16 Leo · 7 años, cabeza grande y brazos cortos | 122/164 (74 %) / 18 | 135/163 (83 %) / 8 | 130/164 (79 %) / 15 |
| P17 Andrés · muy alto, brazos largos | 130/164 (79 %) / 9 | 140/163 (86 %) / 5 | 134/164 (82 %) / 7 |
| P18 Rosa · sentada baja (silla o escritorio alto) | 128/164 (78 %) / 11 | 137/163 (84 %) / 6 | 131/164 (80 %) / 8 |
| P19 Don Pepe · 70 años, lento y con temblor | 128/164 (78 %) / 19 | 138/163 (85 %) / 8 | 129/164 (79 %) / 19 |
| P20 Karla · 15 años, zurda y rápida | 115/164 (70 %) / 13 | 130/163 (80 %) / 9 | 120/164 (73 %) / 11 |
| P21 Héctor · robusto, de lado y lejos | 131/164 (80 %) / 9 | 140/163 (86 %) / 4 | 129/164 (79 %) / 12 |
| **Total** | **2732/3608 (75.7 %) / 245** | **2954/3586 (82.4 %) / 150** | **2798/3608 (77.5 %) / 225** |

### Por seña (22 personas, % confirmada bien; entre paréntesis, confirmadas como otra seña)

| Seña | Actual | A | B |
| --- | --- | --- | --- |
| Hola | 98 % (0 mal) | 98 % (0 mal) | 98 % (0 mal) |
| Gracias | 82 % (0 mal) | 91 % (1 mal) | 90 % (0 mal) |
| Me llamo | 100 % (0 mal) | 100 % (0 mal) | 100 % (0 mal) |
| Mucho gusto | 81 % (6 mal) | 99 % (0 mal) | 49 % (14 mal) |
| Buenos días | 100 % (0 mal) | 82 % (16 mal) | 100 % (0 mal) |
| Adiós | 0 % (2 mal) | 0 % (2 mal) | 0 % (3 mal) |
| Sí | 70 % (0 mal) | 98 % (0 mal) | 98 % (0 mal) |
| No | 67 % (0 mal) | 61 % (30 mal) | 69 % (0 mal) |
| A | 99 % (0 mal) | 99 % (0 mal) | 99 % (0 mal) |
| B | 93 % (0 mal) | 98 % (0 mal) | 97 % (0 mal) |
| C | 94 % (2 mal) | 72 % (0 mal) | 97 % (0 mal) |
| D | 97 % (0 mal) | 94 % (0 mal) | 97 % (0 mal) |
| E | 99 % (0 mal) | 99 % (0 mal) | 99 % (0 mal) |
| F | 95 % (2 mal) | 100 % (0 mal) | 98 % (2 mal) |
| G | 95 % (0 mal) | 91 % (0 mal) | 95 % (0 mal) |
| H | 49 % (3 mal) | 94 % (0 mal) | 49 % (3 mal) |
| I | 100 % (0 mal) | 98 % (0 mal) | 100 % (0 mal) |
| J | 53 % (19 mal) | 80 % (14 mal) | 34 % (41 mal) |
| K | 76 % (0 mal) | 100 % (0 mal) | 99 % (0 mal) |
| L | 92 % (0 mal) | 59 % (0 mal) | 99 % (0 mal) |
| M | 0 % (39 mal) | 39 % (14 mal) | 0 % (39 mal) |
| N | 50 % (14 mal) | 24 % (3 mal) | 47 % (14 mal) |
| Ñ | 83 % (13 mal) | 81 % (0 mal) | 97 % (1 mal) |
| O | 50 % (4 mal) | 98 % (2 mal) | 100 % (0 mal) |
| P | 20 % (0 mal) | 78 % (0 mal) | 20 % (0 mal) |
| Q | 0 % (54 mal) | 0 % (24 mal) | 0 % (41 mal) |
| R | 0 % (19 mal) | 73 % (4 mal) | 0 % (16 mal) |
| S | 100 % (0 mal) | 100 % (0 mal) | 99 % (0 mal) |
| T | 100 % (0 mal) | 90 % (0 mal) | 100 % (0 mal) |
| U | 99 % (0 mal) | 22 % (9 mal) | 38 % (1 mal) |
| V | 5 % (18 mal) | 91 % (0 mal) | 91 % (0 mal) |
| W | 76 % (0 mal) | 100 % (0 mal) | 100 % (0 mal) |
| X | 70 % (0 mal) | 100 % (0 mal) | 70 % (0 mal) |
| Y | 0 % (10 mal) | 0 % (0 mal) | 0 % (10 mal) |
| Z | 74 % (0 mal) | 78 % (0 mal) | 74 % (0 mal) |
| Te quiero | 94 % (1 mal) | 99 % (0 mal) | 99 % (0 mal) |
| Buenas tardes | 95 % (1 mal) | 93 % (2 mal) | 95 % (1 mal) |
| Yo | 94 % (2 mal) | 100 % (0 mal) | 98 % (2 mal) |
| Tú | 100 % (0 mal) | 100 % (0 mal) | 100 % (0 mal) |
| Bien | 86 % (0 mal) | 86 % (1 mal) | 86 % (1 mal) |
| Mal | 70 % (26 mal) | 74 % (23 mal) | 70 % (26 mal) |
| ¿Cómo estás? | 100 % (0 mal) | 94 % (1 mal) | 100 % (0 mal) |
| ¿Cómo te llamas? | 78 % (10 mal) | 94 % (4 mal) | 78 % (10 mal) |
| Hola, ¿cómo estás? | 82 % (0 mal) | – | 82 % (0 mal) |

## 6. Grabaciones reales del usuario (3 videos)

| Video | Actual | A | B |
| --- | --- | --- | --- |
| rec1 | I 3.3 · ¿Cómo estás? 21.3 · Q 26.5 · ¿Cómo estás? 29.4 · ¿Cómo estás? 33.9 | J 5.5 · R 14.9 · ¿Cómo estás? 21.9 · ¿Cómo estás? 36.1 · ¿Cómo te llamas? 43.8 | D 2.3 · I 3.4 · Hola 15.4 · ¿Cómo estás? 21.3 · Q 26.5 · ¿Cómo estás? 29.4 · ¿Cómo estás? 33.9 |
| rec2 | Hola 6.7 · ¿Cómo estás? 12.8 · Mucho gusto 37.8 | Hola 6.0 · Hola 28.8 (**pierde ¿Cómo estás? y Mucho gusto**) | Hola 5.4 · ¿Cómo estás? 12.8 · Mucho gusto 37.8 |
| rec3 | Hola 7.6 · ¿Cómo estás? 12.9 · Hola 34.5 · Buenas tardes 44.7 | Hola 6.4 · **Mal 18.6** · Hola 33.5 · **Buenos días 56.1** (pierde ¿Cómo estás?) | Hola 6.7 · ¿Cómo estás? 12.9 · Hola 33.9 · Buenas tardes 44.7 |

Con A, en rec2 «¿Cómo estás?» llega a 0.8–0.96 pero la segunda parte se lee como «Mucho gusto» y nunca se estabiliza.

## 7. Rendimiento

Mediana por ventana en la misma máquina (2 núcleos, con otros procesos): red + características 8.8–9.5 ms; experto actual 1.7 ms, experto con planos 4.0–4.5 ms. El bosque ocupa en memoria 51 MB (actual) y 64–65 MB (A y B). No cambia la compatibilidad (mismo Python, TensorFlow y formato de modelo; el bosque son arreglos numéricos sin pickle).

## 8. Decisión

- **A** es el mejor en números globales (exactitud 82.1 → 88.7 %, confirmaciones equivocadas 3.9 → 2.8 %, simulación 75.7 → 82.4 % y 245 → 150 errores). Pero empeora U, L, C, No (30 confirmaciones equivocadas nuevas en la simulación), Buenos días (15 → «Mal») y **las grabaciones reales**.
- **B** conserva las grabaciones reales y mejora O, W, K, Sí, Ñ y V. Pero empeora U (99 → 38 % en la simulación), J (19 → 41 errores) y Mucho gusto (6 → 14 errores).
- **C** no mejora y confirma más errores (4.7 %).

No se activa ninguno. Escoger los umbrales mirando qué falla en la prueba sería usar la prueba para elegir el modelo, y entonces sus números ya no valdrían.

## 9. Qué datos faltan para llegar a 90 % en todo

Para medir 90 % hacen falta **al menos 10 tomas de prueba por seña de una sesión que no se use para entrenar** (con menos, un error ya baja de 90). Para aprender una seña sin depender de una sola forma de hacerla hacen falta **al menos 3 sesiones de entrenamiento, idealmente de 3 personas distintas**, con el identificador de persona puesto al grabar.

| Prioridad | Señas | Qué grabar |
| --- | --- | --- |
| 1 | Q, N, M, Ñ | 3 personas × 10 tomas cada una, sesiones separadas; revisar que la Q tenga el dedo medio doblado (las de prueba parecen N/Ñ). |
| 1 | O, P, R, C, J, U | 2–3 personas nuevas × 10 tomas (hoy tienen 3–6 sesiones casi todas de una persona). |
| 2 | Adiós, V, Y, No, X, Z, Me llamo, Sí, Gracias, Yo, Tú, Mal, Bien, Buenas tardes, ¿Cómo estás? | al menos 10 tomas en una sesión nueva para la prueba (hoy tienen 1–8). Me llamo y Mal tienen una sola sesión. |
| 2 | Hola, Buenos días, T, I, Ñ | revisar la precisión: otras señas se leen como estas (Hola 55 %, Buenos días 50 %, Ñ 27 % de precisión en el modelo actual). |
| 3 | ¿Cómo estás? | recuperar las 43 tomas borradas en `3c277bd` o grabar 40 nuevas. |
| 3 | Hola, ¿cómo estás? | grabar 30+ tomas (hoy 3). |
| — | Todas | grabar con la persona identificada; hoy no se puede evaluar por usuario. |

## 10. Cómo volver al modelo anterior / probar un candidato

- El modelo activo **no cambió**: `models/lsm/current.json` → `f674dbaa240641eb89ec5f68acfb9cdc`.
- Para probar un candidato: en Estudio → Modelos, elige la versión, o cambia `version` en `models/lsm/current.json` por `a662fcb02eb143238d248ace83667366` (A) o `c4e4fa2a3c3b4ae1a0e6880a6188f2d8` (B) y reinicia el servidor.
- Para volver: pon otra vez `f674dbaa240641eb89ec5f68acfb9cdc` en `current.json` (o elígelo en Estudio) y reinicia.
- Los candidatos solo existen en la copia donde se entrenaron (no están en git). Se reproducen con:

```sh
python tools/train_pooled.py --reference f674dbaa240641eb89ec5f68acfb9cdc --epochs 8 --exclude "Hola, ¿cómo estás?"
python tools/fit_pooled_forest.py --base <red_del_paso_anterior> --reference f674dbaa240641eb89ec5f68acfb9cdc --json reports/candidato.json --save
python tools/simulate_people.py --solo general --version <candidato> --sostener 1 --bajar-manos 1.5 --out sim.json
```

Resultados completos (métricas, matrices de confusión 43×43 de cada modelo, simulación por persona y por seña): `reports/entrenamiento_90_2026-12-10.json`.
