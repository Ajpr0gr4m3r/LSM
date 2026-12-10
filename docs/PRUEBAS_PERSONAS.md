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
