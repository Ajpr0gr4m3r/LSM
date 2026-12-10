"""Frases de varias señas y palabras sostenidas: dos reglas de confirmación.

1. Frases (¿Cómo estás?, ¿Cómo te llamas?, Buenos días…): son dos o más señas
   seguidas y varias empiezan igual («CÓMO»). El modelo podía confirmar
   «¿Cómo estás?» con solo la primera parte. Ahora una frase se confirma cuando
   lleva PHRASE_SECONDS como lectura aceptada y estable (las tomas de frase duran
   3 s; en una grabación real «¿Cómo estás?» duró ≈3.5 s y el modelo la proponía
   desde el primer segundo), o cuando la persona baja las manos después de al
   menos PHRASE_RELEASE_SECONDS. «Bajar las manos» = PHRASE_RELEASE_GAP sin manos
   útiles: antes se esperaba a que terminara el hueco de seguimiento (1 s) y, si la
   persona hacía otra seña antes (en las grabaciones reales, 0.8 s después), la
   frase se perdía sin confirmarse ni leerse. 0.4 s: en las grabaciones, a mitad de
   una seña la cámara pierde la mano 1–3 cuadros casi siempre (52 de 61 huecos). Si a mitad de la frase el modelo cambia a otra
   (p. ej. a «¿Cómo te llamas?»), la cuenta vuelve a empezar con la nueva. No se
   usa «las manos se quedaron quietas» como final: la segunda parte de
   «¿Cómo estás?» es un movimiento pequeño y se confundía con el final.

2. Palabras sostenidas (Hola, Gracias…): los filtros de forma y movimiento se
   calibraron con pocas personas, así que la mano de alguien nuevo (otra
   cámara, otro ángulo) puede quedar «fuera de los ejemplos» aunque el modelo
   esté seguro. En una grabación real, Hola salió con 91–97 % durante 4 s y los
   filtros la bloquearon todo el tiempo. Si la MISMA palabra sigue arriba con
   ≥ SUSTAIN_CONFIDENCE durante SUSTAIN_SECONDS seguidos, solo se relaja el filtro
   de MOVIMIENTO; la forma de la mano tiene que seguir dentro de los ejemplos de esa
   palabra (distancia ≤ 1) y no parecerse mucho más a otra seña (rival ≤ 1.6; la mano
   abierta de Hola se parece a la de otras señas abiertas). Medido en 3 grabaciones
   reales: el Hola de la persona queda en forma ≤ 0.97 y rival ≤ 1.44; una «O» que el
   modelo leía como Hola con 97 % tenía forma 1.48 y rival 4.3, y sigue rechazada.
   No aplica a letras (una sola letra), a clases sin soporte ni a lecturas con poca
   confianza. Ese segundo seguro ya cuenta como estabilidad: no se espera otra vez.
"""
import os
import re

PHRASE_SECONDS = float(os.environ.get('SENA_PHRASE_SECONDS', '2.4'))
PHRASE_RELEASE_SECONDS = float(os.environ.get('SENA_PHRASE_RELEASE', '0.8'))
PHRASE_RELEASE_GAP = float(os.environ.get('SENA_PHRASE_RELEASE_GAP', '0.4'))
SUSTAIN_SECONDS = float(os.environ.get('SENA_SUSTAIN_SECONDS', '1.0'))
SUSTAIN_CONFIDENCE = float(os.environ.get('SENA_SUSTAIN_CONFIDENCE', '0.90'))
# «Hola» abre la presentación y la persona la hace rápido. En sus grabaciones el
# modelo ya decía Hola con 0.81–0.97 mientras el filtro de forma o de movimiento la
# frenaba 1.7–1.9 s (Hola tardaba 2.6–3.5 s desde que aparecía la mano). Para Hola
# basta 0.5 s con ≥ 0.80. La forma se medía sobre una ventana que todavía incluía
# la mano subiendo: 4.95 → 2.0 → 1.45 y solo bajó de 1.0 a los 1.7 s; para Hola se
# acepta hasta 2.0. El rival sigue en ≤ 1.6: es lo que separa a Hola de una «O»
# leída como Hola (rival 4.3); la Hola real tuvo rival 0.93–1.0.
# En vivo (otra luz, otro ángulo) la forma de la mano de quien presenta puede quedar
# aún más lejos de los ejemplos: para Hola no se limita la forma y el rival se acepta
# hasta 3.0 (la «O» leída como Hola tuvo 4.3). Lo que se exige es que la RED diga
# Hola con ≥ 0.80 durante 0.4 s seguidos.
FAST_SUSTAIN = {'hola': (float(os.environ.get('SENA_HOLA_SUSTAIN_SECONDS', '0.4')),
                         float(os.environ.get('SENA_HOLA_SUSTAIN_CONFIDENCE', '0.80')),
                         float(os.environ.get('SENA_HOLA_SHAPE_LIMIT', '99')),
                         float(os.environ.get('SENA_HOLA_RIVAL_LIMIT', '3.0')))}


def sustain_rule(label):
    """(segundos, confianza mínima, límite de forma) para aceptar esta palabra sostenida."""
    return FAST_SUSTAIN.get(str((label or {}).get('text', '')).casefold().strip('¡!¿? '),
                            (SUSTAIN_SECONDS, SUSTAIN_CONFIDENCE, SHAPE_LIMIT, RIVAL_LIMIT))
NOVELTY_CODES = ('hand', 'rival', 'temporal')
SHAPE_LIMIT = 1.0        # forma: dentro del rango de los ejemplos de esa palabra
RIVAL_LIMIT = 1.6        # rival: no mucho más parecida a otra seña


def is_phrase(label):
    """¿La etiqueta son dos o más palabras? («¿Cómo estás?» sí; «Hola», «A» no)."""
    words = re.findall(r'\w+', str((label or {}).get('text', '')))
    return len(words) >= 2


def sustained(session, label, confidence, now):
    """Lleva la cuenta de cuánto tiempo sigue arriba la misma seña con confianza alta."""
    minimum = sustain_rule(label)[1]
    if confidence >= minimum and getattr(session, 'sustain_id', None) == label['id']:
        return now - session.sustain_since
    if confidence >= minimum:
        session.sustain_id, session.sustain_since = label['id'], now
    else:
        session.sustain_id, session.sustain_since = None, now
    return 0.


def accept_sustained(details, label, held_for, scores=None):
    """Acepta una palabra muy segura y sostenida si su forma de mano sí coincide.

    ``scores`` calcula (solo si hace falta) la evidencia de forma, rival y movimiento.
    """
    seconds, _, shape_limit, rival_limit = sustain_rule(label)
    if not (SUSTAIN_SECONDS > 0 and not details.get('accepted') and details.get('code') in NOVELTY_CODES
            and len(str(label.get('text', ''))) >= 2 and held_for >= seconds):
        return details
    evidence = scores() if scores else {}
    if evidence.get('hand', 0.) <= shape_limit and evidence.get('rival', 0.) <= rival_limit:
        return {'accepted': True, 'code': None, 'reason': None, 'sustained': True}
    return details


def stable_since(session, now):
    """Momento en que empezó la racha estable actual (la lleva update_stability).

    También empieza de nuevo cuando la racha vuelve a 1 aunque sea la misma seña:
    si no, al repetir una frase (sin otra seña en medio) se contaba el tiempo desde
    la vez anterior y se confirmaba a medias (grabación real: 0.8 s)."""
    if (not hasattr(session, 'stable_since') or getattr(session, 'stable_since_label', None) != session.stable_label
            or getattr(session, 'stable_count', 0) <= 1):
        session.stable_since_label, session.stable_since = session.stable_label, now
    return session.stable_since


def phrase_ready(session, label, now):
    """(lista, segundos que faltan) para confirmar una frase estable."""
    if PHRASE_SECONDS <= 0 or not is_phrase(label):
        return True, 0.
    elapsed = now - stable_since(session, now)
    return elapsed >= PHRASE_SECONDS, max(0., PHRASE_SECONDS - elapsed)


def hands_released(session, now, tracking_phase):
    """¿La persona bajó las manos? (PHRASE_RELEASE_GAP sin manos útiles, o el hueco ya terminó)."""
    start = getattr(session, 'tracking_gap_start', None)
    return tracking_phase != 'tracking-gap' or (start is not None and now - start >= PHRASE_RELEASE_GAP)


def released_phrase(session, now):
    """Frase pendiente que se confirma porque la persona bajó las manos al terminarla.

    Repetir la misma frase sí se confirma: solo se evita confirmar dos veces el MISMO
    gesto (ya confirmado y sin haber bajado las manos)."""
    pending = getattr(session, 'pending_phrase', None)
    session.pending_phrase = None
    if not pending or now - pending['since'] < PHRASE_RELEASE_SECONDS:
        return None
    if getattr(session, 'gesture_confirmed', False) and pending['label']['id'] == getattr(session, 'last_confirmed', None):
        return None
    return pending['label']
