# Pruebas con personas simuladas, luz y distancia (9 dic 2026)

Simulación sobre las **tomas reales de prueba** (que el modelo no vio al entrenar): hasta 4 por seña, 149 en total para el modelo general y 64 para el de números. Cada toma se transforma como si la hiciera otra persona y se pasa por el mismo código que la cámara (`Runtime.recognize`). Se hizo con `tools/simulate_people.py`; la luz y la distancia en imagen, con `tools/lighting_check.py` sobre 3 videos reales.

**Una celda pasa** si al menos 2 de cada 3 tomas se confirman bien y ninguna se confirma como otra seña. ✓ pasa · · no confirmó (dice «Seña no encontrada») · ✗ confirmó otra seña.

## Personas

| | Persona | distancia | altura de manos | mano | zurdo | inclinación | velocidad | temblor / pérdidas (luz) | cuadros/s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P0 | Referencia (toma original) | 1× | +0 | 1× | no | 0° | 1× | 0 / 0% | 10 |
| P1 | Sofía · 9 años, cerca, manos altas | 1.2× | -0.15 | 0.85× | no | 0° | 0.85× | 0.0015 / 0% | 10 |
| P2 | Diego · 12 años, zurdo, manos bajas | 0.95× | +0.12 | 0.9× | sí | 0° | 1.1× | 0.002 / 0% | 10 |
| P3 | Mariana · adulta lejos de la cámara | 0.6× | +0 | 1× | no | 0° | 1× | 0.003 / 5% | 10 |
| P4 | Jorge · alto, muy cerca, manos muy bajas | 1.35× | +0.2 | 1.1× | no | 0° | 0.9× | 0.001 / 0% | 10 |
| P5 | Lucía · cuarto con poca luz | 1× | -0.05 | 1× | no | 0° | 1× | 0.005 / 15% | 8 |
| P6 | Pedro · seña rápida en PC lenta | 0.9× | -0.1 | 1.05× | no | 0° | 1.5× | 0.002 / 0% | 6 |
| P7 | Ana · cámara inclinada | 0.85× | +0.05 | 0.95× | no | 10° | 1.2× | 0.0015 / 0% | 10 |
| P8 | Raúl · zurdo, manos grandes, lejos | 0.7× | -0.2 | 1.15× | sí | -6° | 0.8× | 0.003 / 5% | 10 |

Altura de manos en anchos de hombros (− más arriba, + más abajo). Distancia: tamaño en la imagen (0.6× = lejos, 1.35× = muy cerca).

## Antes y después de las correcciones

| Persona | modelo | tomas bien antes | tomas bien después | señas que pasan antes → después |
| --- | --- | --- | --- | --- |
| P0 Referencia (toma original) | general | 99/149 (66%) | 100/149 (67%) | 25 → 25 de 44 |
| P1 Sofía · 9 años, cerca, manos altas | general | 79/149 (53%) | 80/149 (54%) | 17 → 18 de 44 |
| P2 Diego · 12 años, zurdo, manos bajas | general | 19/149 (13%) | 87/149 (58%) | 4 → 23 de 44 |
| P3 Mariana · adulta lejos de la cámara | general | 99/149 (66%) | 101/149 (68%) | 26 → 26 de 44 |
| P4 Jorge · alto, muy cerca, manos muy bajas | general | 34/149 (23%) | 35/149 (23%) | 5 → 5 de 44 |
| P5 Lucía · cuarto con poca luz | general | 94/149 (63%) | 96/149 (64%) | 24 → 24 de 44 |
| P6 Pedro · seña rápida en PC lenta | general | 85/149 (57%) | 86/149 (58%) | 21 → 21 de 44 |
| P7 Ana · cámara inclinada | general | 90/149 (60%) | 91/149 (61%) | 22 → 23 de 44 |
| P8 Raúl · zurdo, manos grandes, lejos | general | 21/149 (14%) | 96/149 (64%) | 6 → 26 de 44 |
| P0 Referencia (toma original) | números | 58/64 (91%) | 58/64 (91%) | 7 → 7 de 8 |
| P1 Sofía · 9 años, cerca, manos altas | números | 60/64 (94%) | 60/64 (94%) | 8 → 8 de 8 |
| P2 Diego · 12 años, zurdo, manos bajas | números | 60/64 (94%) | 60/64 (94%) | 8 → 8 de 8 |
| P3 Mariana · adulta lejos de la cámara | números | 53/64 (83%) | 53/64 (83%) | 6 → 6 de 8 |
| P4 Jorge · alto, muy cerca, manos muy bajas | números | 54/64 (84%) | 54/64 (84%) | 7 → 7 de 8 |
| P5 Lucía · cuarto con poca luz | números | 54/64 (84%) | 54/64 (84%) | 6 → 6 de 8 |
| P6 Pedro · seña rápida en PC lenta | números | 59/64 (92%) | 59/64 (92%) | 8 → 8 de 8 |
| P7 Ana · cámara inclinada | números | 54/64 (84%) | 54/64 (84%) | 7 → 7 de 8 |
| P8 Raúl · zurdo, manos grandes, lejos | números | 56/64 (88%) | 56/64 (88%) | 7 → 7 de 8 |

## Luz y distancia con video real (manos encontradas por cuadro)

| Condición | antes | después |
| --- | --- | --- |
| original | 52% | 52% |
| poca luz | 48% | 51% |
| muy poca luz | 16% | 28% |
| sobreexpuesta (ventana atrás) | 37% | 37% |
| luz amarilla | 54% | 54% |
| desenfocada | 54% | 54% |
| cámara de baja calidad | 54% | 54% |
| lejos (60 %) | 54% | 54% |
| muy lejos (40 %) | 53% | 53% |

Con buena luz las manos aparecen en ≈52 % de los cuadros porque cada prueba incluye 1 s antes de la seña y el final con las manos abajo.

## Tabla completa (después de las correcciones)

## Modelo general: 44 señas × 9 personas
| Seña | tomas | P0 | P1 | P2 | P3 | P4 | P5 | P6 | P7 | P8 | pasa |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 4 | ·2/4 | ·2/4 | ·1/4 | ·2/4 | ·1/4 | ·2/4 | ·0/4 | ·1/4 | ✓3/4 | 1/9 |
| Adiós | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | 0/9 |
| B | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 8/9 |
| Bien | 4 | ✓4/4 | ✓3/4 | ·1/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | 7/9 |
| Buenas tardes | 4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | 8/9 |
| Buenos días | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 9/9 |
| C | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | 8/9 |
| D | 4 | ✓3/4 | ✓3/4 | ✓4/4 | ✓4/4 | ·0/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | 8/9 |
| E | 4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 7/9 |
| F | 4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ·2/4 | ✓3/4 | ✓4/4 | 6/9 |
| G | 4 | ✓4/4 | ·1/4 | ✓3/4 | ✓4/4 | ·0/4 | ✓3/4 | ·0/4 | ✓4/4 | ✓4/4 | 6/9 |
| Gracias | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | 0/9 |
| H | 4 | ·2/4 | ·0/4 | ·0/4 | ·2/4 | ·0/4 | ·1/4 | ·2/4 | ·2/4 | ·2/4 | 0/9 |
| Hola | 4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 7/9 |
| Hola, ¿cómo estás? | 1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | 8/9 |
| I | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 8/9 |
| J | 4 | ·2/4 | ✗0/4 | ·0/4 | ·2/4 | ·0/4 | ·2/4 | ·0/4 | ·0/4 | ✗1/4 | 0/9 |
| K | 4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·1/4 | ✓3/4 | ·2/4 | ·2/4 | ✓3/4 | 6/9 |
| L | 4 | ✓3/4 | ·2/4 | ✓3/4 | ✓3/4 | ·1/4 | ·2/4 | ✓3/4 | ·1/4 | ✓3/4 | 5/9 |
| M | 4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | 0/9 |
| Mal | 4 | ✓3/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·0/4 | 7/9 |
| Me llamo | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 8/9 |
| Mucho gusto | 4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✗0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 7/9 |
| N | 4 | ✗1/4 | ·0/4 | ✗1/4 | ✗1/4 | ✗0/4 | ·1/4 | ✗0/4 | ✗0/4 | ✗0/4 | 0/9 |
| No | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | 0/9 |
| O | 4 | ·2/4 | ·2/4 | ✓3/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ✓3/4 | ·2/4 | 2/9 |
| P | 4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | 0/9 |
| Q | 4 | ✗0/4 | ·0/4 | ✗0/4 | ✗0/4 | ·0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | 0/9 |
| R | 4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | 0/9 |
| S | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 9/9 |
| Sí | 4 | ✓4/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·2/4 | ·0/4 | ·2/4 | ✓3/4 | 6/9 |
| T | 4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ✗0/4 | ·0/4 | 0/9 |
| Te quiero | 4 | ·1/4 | ·1/4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·2/4 | ·1/4 | ·1/4 | 0/9 |
| Tú | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 8/9 |
| U | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | 9/9 |
| V | 1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | 7/9 |
| W | 4 | ·1/4 | ·2/4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·1/4 | ·1/4 | ·2/4 | 0/9 |
| X | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | 0/9 |
| Y | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | 0/9 |
| Yo | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 8/9 |
| Z | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | 0/9 |
| ¿Cómo estás? | 1 | ·0/1 | ·0/1 | ·0/1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ·0/1 | ✓1/1 | 4/9 |
| ¿Cómo te llamas? | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 8/9 |
| Ñ | 4 | ✓3/4 | ·0/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓4/4 | 6/9 |

## Modelo números: 8 señas × 9 personas
| Seña | tomas | P0 | P1 | P2 | P3 | P4 | P5 | P6 | P7 | P8 | pasa |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cinco | 8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓6/8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | 9/9 |
| Cuatro | 8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | ·5/8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | 8/9 |
| Dos | 8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓6/8 | ✓7/8 | ✓7/8 | ✓8/8 | ✓7/8 | ✓8/8 | 9/9 |
| Ocho | 8 | ·5/8 | ✓6/8 | ✓6/8 | ·4/8 | ✓6/8 | ·5/8 | ✓6/8 | ·3/8 | ·4/8 | 4/9 |
| Seis | 8 | ✓7/8 | ✓7/8 | ✓7/8 | ·5/8 | ✓7/8 | ·5/8 | ✓6/8 | ✓6/8 | ✓6/8 | 7/9 |
| Siete | 8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓8/8 | 9/9 |
| Tres | 8 | ✓6/8 | ✓7/8 | ✓7/8 | ✓7/8 | ✓7/8 | ✓6/8 | ✓7/8 | ✓7/8 | ✓7/8 | 9/9 |
| Uno | 8 | ✓8/8 | ✓8/8 | ✓8/8 | ✓7/8 | ✓8/8 | ✓7/8 | ✓8/8 | ✓7/8 | ✓7/8 | 9/9 |

## Resumen por persona
| Persona | modelo | señas que pasan | tomas bien | mal (otra seña) | no confirmó |
| --- | --- | --- | --- | --- | --- |
| P0 Referencia (toma original) | general | 25/44 | 100/149 (67%) | 5 | 44 |
| P1 Sofía · 9 años, cerca, manos altas | general | 18/44 | 80/149 (54%) | 3 | 66 |
| P2 Diego · 12 años, zurdo, manos bajas | general | 23/44 | 87/149 (58%) | 4 | 58 |
| P3 Mariana · adulta lejos de la cámara | general | 26/44 | 101/149 (68%) | 5 | 43 |
| P4 Jorge · alto, muy cerca, manos muy bajas | general | 5/44 | 35/149 (23%) | 5 | 109 |
| P5 Lucía · cuarto con poca luz | general | 24/44 | 96/149 (64%) | 3 | 50 |
| P6 Pedro · seña rápida en PC lenta | general | 21/44 | 86/149 (58%) | 4 | 59 |
| P7 Ana · cámara inclinada | general | 23/44 | 91/149 (61%) | 4 | 54 |
| P8 Raúl · zurdo, manos grandes, lejos | general | 26/44 | 96/149 (64%) | 5 | 48 |
| P0 Referencia (toma original) | números | 7/8 | 58/64 (91%) | 0 | 6 |
| P1 Sofía · 9 años, cerca, manos altas | números | 8/8 | 60/64 (94%) | 0 | 4 |
| P2 Diego · 12 años, zurdo, manos bajas | números | 8/8 | 60/64 (94%) | 0 | 4 |
| P3 Mariana · adulta lejos de la cámara | números | 6/8 | 53/64 (83%) | 0 | 11 |
| P4 Jorge · alto, muy cerca, manos muy bajas | números | 7/8 | 54/64 (84%) | 0 | 10 |
| P5 Lucía · cuarto con poca luz | números | 6/8 | 54/64 (84%) | 0 | 10 |
| P6 Pedro · seña rápida en PC lenta | números | 8/8 | 59/64 (92%) | 0 | 5 |
| P7 Ana · cámara inclinada | números | 7/8 | 54/64 (84%) | 0 | 10 |
| P8 Raúl · zurdo, manos grandes, lejos | números | 7/8 | 56/64 (88%) | 0 | 8 |

## Segunda ronda (10 dic): modelo activo f674dbaa, más posturas y distancias

Mismo método, con el modelo que usa la app ahora (f674dbaa), todas las correcciones (zurdos, frases que esperan, Hola sostenida) y un final realista: la persona sostiene la seña 1 s y baja las manos. Se agregaron 5 personas: cuerpo girado 30°, cámara alta, de pie lejos y a un lado, recargado hacia un lado y muy lejos (40 %).

| Persona | tomas bien | se equivocó (otra seña) | precisión |
| --- | --- | --- | --- |
| P0 Referencia (toma original) | 119/160 (74%) | 8 | 94% |
| P1 Sofía · 9 años, cerca, manos altas | 93/160 (58%) | 8 | 92% |
| P2 Diego · 12 años, zurdo, manos bajas | 102/160 (64%) | 13 | 89% |
| P3 Mariana · adulta lejos de la cámara | 122/160 (76%) | 9 | 93% |
| P4 Jorge · alto, muy cerca, manos muy bajas | 44/160 (28%) | 8 | 85% |
| P5 Lucía · cuarto con poca luz | 115/160 (72%) | 11 | 91% |
| P6 Pedro · seña rápida en PC lenta | 116/160 (72%) | 6 | 95% |
| P7 Ana · cámara inclinada | 118/160 (74%) | 9 | 93% |
| P8 Raúl · zurdo, manos grandes, lejos | 100/160 (62%) | 21 | 83% |
| P9 Valeria · cuerpo girado 30° | 115/160 (72%) | 12 | 91% |
| P10 Tomás · cámara alta, mirando hacia abajo | 120/160 (75%) | 6 | 95% |
| P11 Camila · de pie, lejos y a un lado | 121/160 (76%) | 14 | 90% |
| P12 Iván · recargado hacia un lado | 114/160 (71%) | 11 | 91% |
| P13 Ruth · muy lejos (40 %) | 125/160 (78%) | 7 | 95% |

**Qué se ve:** la distancia (hasta 40 %), el cuerpo girado, la cámara alta y la luz baja casi no afectan. Lo que más baja es estar muy cerca: las manos salen de la imagen (la app ahora avisa). Las confusiones que quedan son del modelo y aparecen aun con la toma original: M/N/Ñ/Q, V/U, J→I cuando el movimiento de la J se pierde, «¿Cómo te llamas?» → «¿Cómo estás?» con algunas personas. Se corrigen con más tomas y reentrenando, no con reglas.

### Sensible contra Equilibrado

| Persona | Equilibrado: bien / mal | Sensible: bien / mal |
| --- | --- | --- |
| P0 Referencia (toma original) | 119 / 8 | 121 / 14 |
| P1 Sofía · 9 años, cerca, manos altas | 93 / 8 | 97 / 13 |
| P2 Diego · 12 años, zurdo, manos bajas | 102 / 13 | 105 / 17 |
| P5 Lucía · cuarto con poca luz | 115 / 11 | 118 / 15 |
| P9 Valeria · cuerpo girado 30° | 115 / 12 | 118 / 17 |
| P11 Camila · de pie, lejos y a un lado | 121 / 14 | 126 / 14 |

Sensible confirma 2–5 señas más pero se equivoca en 4–6 más (precisión con la toma original: 94 % → 90 %). En las 3 grabaciones reales, Sensible solo agregó 3 «D» equivocadas y no recuperó ninguna seña correcta. Por eso Equilibrado vuelve a ser el modo por omisión; Sensible sigue en Configuración → Reconocimiento.

### Tabla completa (Equilibrado)

## Modelo general: 43 señas × 14 personas
| Seña | tomas | P0 | P1 | P2 | P3 | P4 | P5 | P6 | P7 | P8 | P9 | P10 | P11 | P12 | P13 | pasa |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 13/14 |
| Adiós | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ✗0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | 0/14 |
| B | 4 | ✓4/4 | ✓3/4 | ✓3/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 13/14 |
| Bien | 4 | ✓4/4 | ✓3/4 | ·2/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | 12/14 |
| Buenas tardes | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 12/14 |
| Buenos días | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 14/14 |
| C | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | 10/14 |
| D | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 13/14 |
| E | 4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 12/14 |
| F | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 12/14 |
| G | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 13/14 |
| Gracias | 4 | ✓3/4 | ✓3/4 | ·1/4 | ✓4/4 | ·2/4 | ✓3/4 | ✓4/4 | ✓3/4 | ·0/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | 11/14 |
| H | 4 | ·2/4 | ✗0/4 | ·1/4 | ·2/4 | ·0/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·0/4 | ·2/4 | ·2/4 | ·2/4 | 0/14 |
| Hola | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ·0/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 13/14 |
| Hola, ¿cómo estás? | 1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | 12/14 |
| I | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 13/14 |
| J | 4 | ✓3/4 | ✗0/4 | ✓3/4 | ✓3/4 | ·0/4 | ✗2/4 | ·1/4 | ✓3/4 | ✗0/4 | ✓3/4 | ✓3/4 | ✗2/4 | ✓3/4 | ✓3/4 | 8/14 |
| K | 4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·0/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | 13/14 |
| L | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 14/14 |
| M | 4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | 0/14 |
| Mal | 4 | ✗3/4 | ✓4/4 | ✗0/4 | ✗3/4 | ✗0/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✗0/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✓4/4 | 2/14 |
| Me llamo | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 13/14 |
| Mucho gusto | 4 | ✓4/4 | ✓3/4 | ✗0/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 11/14 |
| N | 4 | ✗2/4 | ·0/4 | ✓3/4 | ✗2/4 | ✗1/4 | ·2/4 | ·2/4 | ·2/4 | ✗2/4 | ✗2/4 | ·2/4 | ✗2/4 | ✗2/4 | ✗2/4 | 1/14 |
| No | 4 | ·2/4 | ·1/4 | ·1/4 | ✓3/4 | ·1/4 | ✓3/4 | ·1/4 | ✓3/4 | ·1/4 | ·2/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | 6/14 |
| O | 4 | ·2/4 | ·2/4 | ✗2/4 | ✗2/4 | ✗2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ✗2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | 0/14 |
| P | 4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·0/4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·0/4 | ·2/4 | 0/14 |
| Q | 4 | ✗0/4 | ·0/4 | ✗0/4 | ✗0/4 | ·0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗1/4 | ✗0/4 | 0/14 |
| R | 4 | ·0/4 | ·0/4 | ✗0/4 | ·0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ·0/4 | ✗0/4 | ·0/4 | ·0/4 | ✗0/4 | ·0/4 | ·0/4 | 0/14 |
| S | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 14/14 |
| Sí | 4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓4/4 | ·2/4 | ·2/4 | ✓3/4 | ✓3/4 | ✓3/4 | 10/14 |
| T | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | 14/14 |
| Te quiero | 4 | ·1/4 | ·1/4 | ✓4/4 | ✓4/4 | ·0/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗1/4 | ✓4/4 | ✓4/4 | ✗1/4 | ✓4/4 | 8/14 |
| Tú | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 13/14 |
| U | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | 14/14 |
| V | 1 | ✗0/1 | ·0/1 | ✗0/1 | ✗0/1 | ·0/1 | ✗0/1 | ·0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ✓1/1 | ✗0/1 | ✗0/1 | ✗0/1 | 1/14 |
| W | 4 | ✓3/4 | ·1/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓4/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | 12/14 |
| X | 4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·1/4 | ·0/4 | ·0/4 | ·1/4 | ·0/4 | ·1/4 | ·1/4 | ·1/4 | ·1/4 | ·1/4 | 0/14 |
| Y | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ✗0/1 | ✗0/1 | ·0/1 | ✗0/1 | ·0/1 | ✗0/1 | ·0/1 | ·0/1 | ✗0/1 | 0/14 |
| Yo | 4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | 10/14 |
| Z | 4 | ·1/4 | ·0/4 | ·0/4 | ·0/4 | ·0/4 | ·1/4 | ·0/4 | ·0/4 | ·0/4 | ·1/4 | ·1/4 | ·1/4 | ·1/4 | ·1/4 | 0/14 |
| ¿Cómo te llamas? | 4 | ✓4/4 | ✓4/4 | ✗2/4 | ✓4/4 | ✗0/4 | ✓3/4 | ✓4/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✗3/4 | ✓4/4 | 8/14 |
| Ñ | 4 | ✓4/4 | ·0/4 | ✗3/4 | ✗3/4 | ·1/4 | ✗3/4 | ✓3/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✗3/4 | ✗3/4 | ✓4/4 | 4/14 |

## Resumen por persona
| Persona | modelo | señas que pasan | tomas bien | mal (otra seña) | no confirmó |
| --- | --- | --- | --- | --- | --- |
| P0 Referencia (toma original) | general | 28/43 | 119/160 (74%) | 8 | 33 |
| P1 Sofía · 9 años, cerca, manos altas | general | 24/43 | 93/160 (58%) | 8 | 59 |
| P2 Diego · 12 años, zurdo, manos bajas | general | 24/43 | 102/160 (64%) | 13 | 45 |
| P3 Mariana · adulta lejos de la cámara | general | 29/43 | 122/160 (76%) | 9 | 29 |
| P4 Jorge · alto, muy cerca, manos muy bajas | general | 6/43 | 44/160 (28%) | 8 | 108 |
| P5 Lucía · cuarto con poca luz | general | 27/43 | 115/160 (72%) | 11 | 34 |
| P6 Pedro · seña rápida en PC lenta | general | 27/43 | 116/160 (72%) | 6 | 38 |
| P7 Ana · cámara inclinada | general | 27/43 | 118/160 (74%) | 9 | 33 |
| P8 Raúl · zurdo, manos grandes, lejos | general | 19/43 | 100/160 (62%) | 21 | 39 |
| P9 Valeria · cuerpo girado 30° | general | 26/43 | 115/160 (72%) | 12 | 33 |
| P10 Tomás · cámara alta, mirando hacia abajo | general | 29/43 | 120/160 (75%) | 6 | 34 |
| P11 Camila · de pie, lejos y a un lado | general | 27/43 | 121/160 (76%) | 14 | 25 |
| P12 Iván · recargado hacia un lado | general | 25/43 | 114/160 (71%) | 11 | 35 |
| P13 Ruth · muy lejos (40 %) | general | 31/43 | 125/160 (78%) | 7 | 28 |


## Tercera ronda (10 dic): 22 personas de distintas estaturas y complexiones

Se agregaron 8 personas con otra complexión (además de distancia, postura y luz): hombros anchos o angostos, brazos largos o cortos y cabeza más grande respecto al cuerpo (niños).

| | Persona | qué cambia |
| --- | --- | --- |
| P14 | Mateo · complexión robusta | hombros 25 % más anchos, manos más grandes |
| P15 | Lupita · delgada | hombros 20 % más angostos, manos chicas |
| P16 | Leo · 7 años | cabeza 25 % más grande, brazos 15 % más cortos, hombros angostos, más abajo en la imagen |
| P17 | Andrés · muy alto | brazos 15 % más largos, más arriba en la imagen, manos más bajas |
| P18 | Rosa · sentada baja | todo el cuerpo 12 % más abajo en la imagen, manos más altas |
| P19 | Don Pepe · 70 años | 30 % más lento, con temblor, hombros anchos |
| P20 | Karla · 15 años | zurda, 30 % más rápida, hombros angostos |
| P21 | Héctor · robusto | hombros anchos, de lado (20°) y lejos |

**El simulador se calibró con las tomas reales.** Antes, un punto que salía de la imagen desaparecía de golpe. En las tomas reales MediaPipe sigue viendo una mano con algunos dedos fuera (hasta ~0.17), y la visibilidad de hombros y codos baja poco a poco (0.70 a 0.1 fuera de la imagen, 0.15 a 0.3 fuera). Con eso, Rosa (sentada baja) pasó de 94 a 119 tomas bien y Leo de 99 a 114. Esas pérdidas eran del simulador, no de la app. Las cifras de «antes» de esta ronda ya usan el simulador calibrado y el modo ligero apagado (`SENA_LIGHT_MS=0`), para que las corridas sean reproducibles.

### Errores encontrados y qué se corrigió

1. **X, Z y No casi nunca se confirmaban (X y Z: 0 de 22 personas).** En los datos de entrenamiento esas tres señas se grabaron casi siempre con la mano en el otro bloque del vector (X: 18 de 28 tomas, Z: 16 de 28, No: 11 de 22). La corrección para zurdos las reflejaba y el modelo ya no las reconocía. Ahora, si una ventana de una sola mano se rechaza, se prueba con la otra mano. Esa lectura solo se acepta si el modelo ve X, Z o No y pasan los mismos filtros (`retry_other_layout`, `handedness.OTHER_LAYOUT_TEXTS`). Resultado en las 22 personas: **+102 tomas bien (Z +50, X +45, No +7), 0 perdidas y 0 errores nuevos.**
2. **Zurdos con señas de dos manos («Mal» se leía como «Buenas tardes»).** Con las dos manos, el movimiento no siempre dice cuál es la dominante. Una toma real de «Mal» de una persona diestra también se reflejaba por error. Ahora la sesión recuerda con qué mano se hicieron las últimas señas de una sola mano confirmadas (hasta 3, de los últimos 45 s). Con dos manos manda esa memoria. Sin memoria, sigue la regla de movimiento de antes (`handedness.should_mirror`). Solo cambia algo cuando ya hubo señas antes, así que se midió con una sesión continua: antes de cada toma la persona hace una «A» y baja las manos (`--contexto`):

| Persona (sesión continua) | antes: bien / mal | ahora: bien / mal |
| --- | --- | --- |
| P0 Referencia (diestra) | 123 / 8 | 129 / 7 |
| P2 Diego · zurdo | 103 / 16 | 115 / 12 |
| P8 Raúl · zurdo | 105 / 20 | 120 / 18 |
| P16 Leo · 7 años | 113 / 20 | 118 / 19 |
| P20 Karla · zurda | 106 / 16 | 119 / 11 |

   Los «Mal → Buenas tardes» de los zurdos desaparecen y también el de la toma diestra. Con Raúl aparecen 2 «Mucho gusto → Gracias» nuevos; a cambio desaparecen 5 errores.
3. **Hombros fuera de la imagen por abajo** (persona sentada muy baja o muy cerca). Sin hombros, el modelo pierde la referencia del cuerpo y confunde letras (E se leía como X). La app ya pedía «incluye los hombros». Ahora dice qué hacer: «Tus hombros quedan fuera de la imagen, por abajo: aléjate un paso o inclina la cámara un poco hacia abajo».

**Comprobación:** las 3 grabaciones reales del usuario dan exactamente las mismas confirmaciones antes y después (Hola, ¿Cómo estás?, Mucho gusto, Buenas tardes…). La suite de Python tiene las mismas 25 fallas previas que HEAD (de entorno), con 4 pruebas nuevas que pasan. Las pruebas JS pasan.

### Resultado por persona (sin sesión continua, Equilibrado)

| Persona | antes: bien / mal | ahora: bien / mal | precisión ahora |
| --- | --- | --- | --- |
| P0 Referencia (toma original) | 123/160 / 8 | 128/160 / 8 | 94% |
| P1 Sofía · 9 años, cerca, manos altas | 112/160 / 13 | 116/160 / 13 | 90% |
| P2 Diego · 12 años, zurdo, manos bajas | 103/160 / 15 | 107/160 / 15 | 88% |
| P3 Mariana · adulta lejos de la cámara | 122/160 / 9 | 127/160 / 9 | 93% |
| P4 Jorge · alto, muy cerca, manos muy bajas | 78/160 / 9 | 82/160 / 9 | 90% |
| P5 Lucía · cuarto con poca luz | 119/160 / 11 | 124/160 / 11 | 92% |
| P6 Pedro · seña rápida en PC lenta | 116/160 / 4 | 122/160 / 4 | 97% |
| P7 Ana · cámara inclinada | 120/160 / 10 | 125/160 / 10 | 93% |
| P8 Raúl · zurdo, manos grandes, lejos | 100/160 / 22 | 105/160 / 22 | 83% |
| P9 Valeria · cuerpo girado 30° | 120/160 / 10 | 124/160 / 10 | 93% |
| P10 Tomás · cámara alta, mirando hacia abajo | 122/160 / 7 | 126/160 / 7 | 95% |
| P11 Camila · de pie, lejos y a un lado | 121/160 / 14 | 125/160 / 14 | 90% |
| P12 Iván · recargado hacia un lado | 116/160 / 11 | 121/160 / 11 | 92% |
| P13 Ruth · muy lejos (40 %) | 125/160 / 7 | 129/160 / 7 | 95% |
| P14 Mateo · complexión robusta, hombros anchos | 119/160 / 10 | 124/160 / 10 | 93% |
| P15 Lupita · delgada, hombros angostos | 119/160 / 10 | 124/160 / 10 | 93% |
| P16 Leo · 7 años, cabeza grande y brazos cortos | 114/160 / 19 | 118/160 / 19 | 86% |
| P17 Andrés · muy alto, brazos largos | 121/160 / 9 | 125/160 / 9 | 93% |
| P18 Rosa · sentada baja (silla o escritorio alto) | 119/160 / 11 | 124/160 / 11 | 92% |
| P19 Don Pepe · 70 años, lento y con temblor | 119/160 / 18 | 124/160 / 18 | 87% |
| P20 Karla · 15 años, zurda y rápida | 106/160 / 13 | 111/160 / 13 | 90% |
| P21 Héctor · robusto, de lado y lejos | 120/160 / 10 | 125/160 / 10 | 93% |
| **Total (22 personas)** | **2534/3520 / 250** | **2636/3520 / 250** | **91%** |

**Lo que queda es del modelo:** la mitad de los errores (122 de 250) son del grupo M/N/Ñ/Q: Q→Ñ 41, M→N 39, N↔Ñ 29 y Q→N 13. Le siguen J→I 19, V→U 18 y «¿Cómo te llamas?» → «¿Cómo estás?» 10. H, P, R e Y no pasan con nadie. No se pueden separar con una regla: el modelo da a los errores la misma confianza que a los aciertos (N leída como Ñ con 0.94; las Ñ reales, 0.78–0.93). Se corrigen grabando más tomas de esas señas con varias personas y reentrenando. La complexión casi no afecta: hombros anchos o angostos, brazos largos y estatura quedan dentro de ±1 toma de la referencia. Lo que más baja es estar muy cerca con las manos muy bajas (P4, salen de la imagen), ser zurdo con señas de dos manos sin señas previas (P2, P8, P20) y los niños (P16, por J→I y R→U).

### Tabla completa (tercera ronda)


#### Modelo general: 43 señas × 22 personas
| Seña | tomas | P0 | P1 | P2 | P3 | P4 | P5 | P6 | P7 | P8 | P9 | P10 | P11 | P12 | P13 | P14 | P15 | P16 | P17 | P18 | P19 | P20 | P21 | pasa |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 22/22 |
| Adiós | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ✗0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ✗0/1 | ·0/1 | ·0/1 | 0/22 |
| B | 4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 21/22 |
| Bien | 4 | ✓4/4 | ✓3/4 | ·2/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓3/4 | ✓4/4 | 19/22 |
| Buenas tardes | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | 21/22 |
| Buenos días | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 22/22 |
| C | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 18/22 |
| D | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 21/22 |
| E | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 22/22 |
| F | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | 19/22 |
| G | 4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 21/22 |
| Gracias | 4 | ✓4/4 | ✓3/4 | ·1/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·0/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓4/4 | 19/22 |
| H | 4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·0/4 | ·2/4 | ·2/4 | ✓3/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ✗2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ✗2/4 | ·2/4 | ✗2/4 | 1/22 |
| Hola | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 21/22 |
| Hola, ¿cómo estás? | 1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ✓1/1 | ·0/1 | ✓1/1 | ✓1/1 | ✓1/1 | 18/22 |
| I | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 22/22 |
| J | 4 | ✓3/4 | ✗1/4 | ✓3/4 | ✓3/4 | ·0/4 | ✗2/4 | ·1/4 | ✓3/4 | ✗0/4 | ✓3/4 | ✓3/4 | ✗2/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✗0/4 | ✓3/4 | ✗1/4 | ✗2/4 | ✓3/4 | ✓3/4 | 12/22 |
| K | 4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓4/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | 22/22 |
| L | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | 20/22 |
| M | 4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | 0/22 |
| Mal | 4 | ✗3/4 | ✓4/4 | ✗0/4 | ✗3/4 | ✓4/4 | ✗3/4 | ✓3/4 | ✗3/4 | ✗0/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✗0/4 | ✗3/4 | 6/22 |
| Me llamo | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 22/22 |
| Mucho gusto | 4 | ✓4/4 | ✗2/4 | ✗0/4 | ✓4/4 | ·0/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗2/4 | ✗0/4 | ✓4/4 | 16/22 |
| N | 4 | ✗2/4 | ·2/4 | ✓3/4 | ✗2/4 | ✗1/4 | ·2/4 | ·2/4 | ·2/4 | ✗2/4 | ✗2/4 | ·2/4 | ✗2/4 | ✗2/4 | ✗2/4 | ·2/4 | ✗2/4 | ✗2/4 | ✗2/4 | ✗2/4 | ✗2/4 | ✗2/4 | ✗2/4 | 1/22 |
| No | 4 | ✓3/4 | ✓3/4 | ·1/4 | ✓3/4 | ·2/4 | ✓3/4 | ·2/4 | ✓3/4 | ·1/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | 17/22 |
| O | 4 | ·2/4 | ·2/4 | ✗2/4 | ✗2/4 | ✗2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ·2/4 | ✗2/4 | ·2/4 | ✗2/4 | ·2/4 | ·2/4 | 0/22 |
| P | 4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·0/4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·1/4 | ·0/4 | ·1/4 | ·0/4 | ·2/4 | ·0/4 | ·1/4 | ·1/4 | ·2/4 | ·2/4 | ·1/4 | ·1/4 | ·0/4 | 0/22 |
| Q | 4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ·0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | 0/22 |
| R | 4 | ·0/4 | ✗0/4 | ✗0/4 | ·0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ·0/4 | ✗0/4 | ·0/4 | ·0/4 | ✗0/4 | ·0/4 | ·0/4 | ✗0/4 | ·0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ✗0/4 | ·0/4 | ✗0/4 | 0/22 |
| S | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 22/22 |
| Sí | 4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓4/4 | ·2/4 | ·2/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓4/4 | ·2/4 | ✓3/4 | 16/22 |
| T | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 22/22 |
| Te quiero | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗2/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 20/22 |
| Tú | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 22/22 |
| U | 4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓3/4 | 22/22 |
| V | 1 | ✗0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ·0/1 | ✗0/1 | ·0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ✓1/1 | ✗0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ·0/1 | ✗0/1 | 1/22 |
| W | 4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓4/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | 22/22 |
| X | 4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | 18/22 |
| Y | 1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ·0/1 | ✗0/1 | ✗0/1 | ✗0/1 | ·0/1 | ✗0/1 | ·0/1 | ·0/1 | ✗0/1 | ·0/1 | ✗0/1 | ✗0/1 | ·0/1 | ·0/1 | ✗0/1 | ✗0/1 | ✗0/1 | 0/22 |
| Yo | 4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ·1/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | ✓4/4 | 17/22 |
| Z | 4 | ✓3/4 | ✓3/4 | ·2/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | ✓3/4 | 21/22 |
| ¿Cómo te llamas? | 4 | ✓4/4 | ✓3/4 | ✗2/4 | ✓4/4 | ✗0/4 | ✓3/4 | ✓4/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✗2/4 | ✓4/4 | ✗3/4 | ✓3/4 | ✓4/4 | ✓3/4 | ✓4/4 | ✓4/4 | ✗2/4 | ✓3/4 | 14/22 |
| Ñ | 4 | ✓4/4 | ✗2/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✓3/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✗3/4 | ✗3/4 | ✗3/4 | ✓4/4 | ✓4/4 | ✗3/4 | ✓4/4 | ✓4/4 | 8/22 |

#### Resumen por persona
| Persona | modelo | señas que pasan | tomas bien | mal (otra seña) | no confirmó |
| --- | --- | --- | --- | --- | --- |
| P0 Referencia (toma original) | general | 32/43 | 128/160 (80%) | 8 | 24 |
| P1 Sofía · 9 años, cerca, manos altas | general | 28/43 | 116/160 (72%) | 13 | 31 |
| P2 Diego · 12 años, zurdo, manos bajas | general | 24/43 | 107/160 (67%) | 15 | 38 |
| P3 Mariana · adulta lejos de la cámara | general | 31/43 | 127/160 (79%) | 9 | 24 |
| P4 Jorge · alto, muy cerca, manos muy bajas | general | 18/43 | 82/160 (51%) | 9 | 69 |
| P5 Lucía · cuarto con poca luz | general | 30/43 | 124/160 (78%) | 11 | 25 |
| P6 Pedro · seña rápida en PC lenta | general | 29/43 | 122/160 (76%) | 4 | 34 |
| P7 Ana · cámara inclinada | general | 30/43 | 125/160 (78%) | 10 | 25 |
| P8 Raúl · zurdo, manos grandes, lejos | general | 20/43 | 105/160 (66%) | 22 | 33 |
| P9 Valeria · cuerpo girado 30° | general | 30/43 | 124/160 (78%) | 10 | 26 |
| P10 Tomás · cámara alta, mirando hacia abajo | general | 31/43 | 126/160 (79%) | 7 | 27 |
| P11 Camila · de pie, lejos y a un lado | general | 29/43 | 125/160 (78%) | 14 | 21 |
| P12 Iván · recargado hacia un lado | general | 29/43 | 121/160 (76%) | 11 | 28 |
| P13 Ruth · muy lejos (40 %) | general | 33/43 | 129/160 (81%) | 7 | 24 |
| P14 Mateo · complexión robusta, hombros anchos | general | 29/43 | 124/160 (78%) | 10 | 26 |
| P15 Lupita · delgada, hombros angostos | general | 30/43 | 124/160 (78%) | 10 | 26 |
| P16 Leo · 7 años, cabeza grande y brazos cortos | general | 27/43 | 118/160 (74%) | 19 | 23 |
| P17 Andrés · muy alto, brazos largos | general | 31/43 | 125/160 (78%) | 9 | 26 |
| P18 Rosa · sentada baja (silla o escritorio alto) | general | 30/43 | 124/160 (78%) | 11 | 25 |
| P19 Don Pepe · 70 años, lento y con temblor | general | 29/43 | 124/160 (78%) | 18 | 18 |
| P20 Karla · 15 años, zurda y rápida | general | 26/43 | 111/160 (69%) | 13 | 36 |
| P21 Héctor · robusto, de lado y lejos | general | 32/43 | 125/160 (78%) | 10 | 25 |

## Cuarta ronda (10 dic, tarde): frases que tardaban o se perdían

**Síntomas reportados:** tarda mucho en confirmar; las señas con movimiento o de varias señas («¿Cómo estás?», «Buenos días») no se detectan; aparece «esperando confirmación», no habla y luego se borra.

**Causa (vista cuadro por cuadro en las 3 grabaciones reales):** la espera de las frases. Una frase solo se confirmaba de dos formas:

- tras 2.4 s estable;
- al bajar las manos, pero solo si pasaba más de 1 s sin manos.

En la grabación 2, el segundo «¿Cómo estás?» duró 1.6 s y la persona empezó otra seña a los 0.8 s. La frase se quedó en «Frase en curso» y se perdió sin leerse.

Al repetir la misma frase (sin otra seña en medio), el tiempo se contaba desde la vez anterior y se confirmaba a medias. En la grabación 1 pasó a los 0.8 s.

**Cambios:**

- Bajar las manos 0.4 s confirma la frase pendiente (`phrase_gate.hands_released`). En las grabaciones, la cámara pierde la mano 1–3 cuadros a mitad de seña en 52 de 61 huecos, así que esos cortes no la confirman antes de tiempo.
- La misma frase se puede repetir.
- La racha de cada frase empieza de cero en cada repetición.
- Mientras espera, la pantalla dice «¿Cómo estás?» en curso… en vez de «Confirmando…», para que no parezca confirmada.

| Grabación | Antes | Después |
| --- | --- | --- |
| rec1 | … ¿Cómo estás? 29.4 · ¿Cómo estás? **33.9** (0.8 s después de empezar) | … ¿Cómo estás? 29.4 · ¿Cómo estás? **35.7** (al terminar) |
| rec2 | Hola 6.7 · ¿Cómo estás? 12.8 · Mucho gusto 37.8 | Hola 6.7 · ¿Cómo estás? 12.8 · **¿Cómo estás? 34.7** (antes se perdía) · Mucho gusto **37.2** |
| rec3 | Hola 7.6 · ¿Cómo estás? 12.9 · Hola 34.5 · Buenas tardes 44.7 | igual |

**Simulación (22 personas, frases y palabras):**

- Mismos aciertos: 777 de 880 frente a 779.
- Un error menos.
- Las frases se confirman 0.5 s antes al bajar las manos (mediana: de 5.0 a 4.5 s desde que empieza la toma).

Las tomas de prueba de «¿Cómo estás?» ya no están en el repositorio (se borraron en `3c277bd`); esa frase se comprobó con las grabaciones reales.

Si se sostiene la frase sin bajar las manos, se sigue confirmando a los 2.4 s.
