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
NOVELTY_CODES = ('hand', 'rival', 'temporal')
SHAPE_LIMIT = 1.0        # forma: dentro del rango de los ejemplos de esa palabra
RIVAL_LIMIT = 1.6        # rival: no mucho más parecida a otra seña


def is_phrase(label):
    """¿La etiqueta son dos o más palabras? («¿Cómo estás?» sí; «Hola», «A» no)."""
    words = re.findall(r'\w+', str((label or {}).get('text', '')))
    return len(words) >= 2


def sustained(session, label, confidence, now):
    """Lleva la cuenta de cuánto tiempo sigue arriba la misma seña con confianza alta."""
    if confidence >= SUSTAIN_CONFIDENCE and getattr(session, 'sustain_id', None) == label['id']:
        return now - session.sustain_since
    if confidence >= SUSTAIN_CONFIDENCE:
        session.sustain_id, session.sustain_since = label['id'], now
    else:
        session.sustain_id, session.sustain_since = None, now
    return 0.


def accept_sustained(details, label, held_for, scores=None):
    """Acepta una palabra muy segura y sostenida si su forma de mano sí coincide.

    ``scores`` calcula (solo si hace falta) la evidencia de forma, rival y movimiento.
    """
    if not (SUSTAIN_SECONDS > 0 and not details.get('accepted') and details.get('code') in NOVELTY_CODES
            and len(str(label.get('text', ''))) >= 2 and held_for >= SUSTAIN_SECONDS):
        return details
    evidence = scores() if scores else {}
    if evidence.get('hand', 0.) <= SHAPE_LIMIT and evidence.get('rival', 0.) <= RIVAL_LIMIT:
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
