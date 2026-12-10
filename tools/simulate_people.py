"""Personas simuladas: prueba todas las señas con gente distinta sin grabar a nadie nuevo.

Toma las tomas REALES de prueba (las que el modelo nunca vio al entrenar) y las
transforma como si las hiciera otra persona: más cerca o más lejos de la cámara,
en otra parte de la imagen, con las manos más arriba o más abajo, con manos más
grandes o más chicas, zurda (todo en espejo), con la cámara inclinada, más rápido
o más lento, con temblor y pérdidas de la mano (poca luz) y en una computadora que
procesa menos cuadros por segundo. Luego pasa cada toma por ``Runtime.recognize``
(el mismo código que la cámara, después de MediaPipe) y anota qué se confirmó.

    python tools/simulate_people.py --out /tmp/personas.json            # todo
    python tools/simulate_people.py --personas 1,2 --out /tmp/a.json     # algunas
    python tools/simulate_people.py --report /tmp/a.json /tmp/b.json     # tabla

Límites: es una simulación sobre puntos ya detectados. No sustituye probar con
personas reales; la luz y la distancia también afectan a MediaPipe (si encuentra
la mano o no), y eso se mide aparte con video real (tools/lighting_check.py).
"""
import argparse
import collections
import json
import os
import sys
from pathlib import Path

os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

import numpy as np  # noqa: E402

# Cada persona es distinta en todo: distancia, lugar en la imagen, altura de las
# manos, tamaño de mano, lateralidad, inclinación, velocidad, luz y computadora.
#   scale: tamaño en la imagen (1 = como en la toma; <1 más lejos; >1 más cerca)
#   shift: desplazamiento en la imagen (fracción del ancho/alto)
#   hand_height: manos más arriba (−) o más abajo (+), en anchos de hombros
#   hand_size: tamaño de la mano respecto a la toma
#   mirror: zurda/o (toda la persona en espejo)
#   roll: cámara inclinada, en grados
#   speed: 1 = velocidad de la toma; 1.5 = 50 % más rápido
#   jitter: temblor de los puntos (fracción de la imagen); poca luz = más temblor
#   dropout: fracción aproximada de cuadros donde se pierde la mano
#   fps: cuadros por segundo que procesa la computadora
PEOPLE = [
    {'name': 'Referencia (toma original)', 'scale': 1, 'shift': (0, 0), 'hand_height': 0, 'hand_size': 1,
     'mirror': False, 'roll': 0, 'speed': 1, 'jitter': 0, 'dropout': 0, 'fps': 10},
    {'name': 'Sofía · 9 años, cerca, manos altas', 'scale': 1.2, 'shift': (0, .08), 'hand_height': -.15,
     'hand_size': .85, 'mirror': False, 'roll': 0, 'speed': .85, 'jitter': .0015, 'dropout': 0, 'fps': 10},
    {'name': 'Diego · 12 años, zurdo, manos bajas', 'scale': .95, 'shift': (-.06, .03), 'hand_height': .12,
     'hand_size': .9, 'mirror': True, 'roll': 0, 'speed': 1.1, 'jitter': .002, 'dropout': 0, 'fps': 10},
    {'name': 'Mariana · adulta lejos de la cámara', 'scale': .6, 'shift': (.05, -.05), 'hand_height': 0,
     'hand_size': 1, 'mirror': False, 'roll': 0, 'speed': 1, 'jitter': .003, 'dropout': .05, 'fps': 10},
    {'name': 'Jorge · alto, muy cerca, manos muy bajas', 'scale': 1.35, 'shift': (0, -.06), 'hand_height': .2,
     'hand_size': 1.1, 'mirror': False, 'roll': 0, 'speed': .9, 'jitter': .001, 'dropout': 0, 'fps': 10},
    {'name': 'Lucía · cuarto con poca luz', 'scale': 1, 'shift': (0, 0), 'hand_height': -.05,
     'hand_size': 1, 'mirror': False, 'roll': 0, 'speed': 1, 'jitter': .005, 'dropout': .15, 'fps': 8},
    {'name': 'Pedro · seña rápida en PC lenta', 'scale': .9, 'shift': (-.03, 0), 'hand_height': -.1,
     'hand_size': 1.05, 'mirror': False, 'roll': 0, 'speed': 1.5, 'jitter': .002, 'dropout': 0, 'fps': 6},
    {'name': 'Ana · cámara inclinada', 'scale': .85, 'shift': (.08, 0), 'hand_height': .05,
     'hand_size': .95, 'mirror': False, 'roll': 10, 'speed': 1.2, 'jitter': .0015, 'dropout': 0, 'fps': 10},
    {'name': 'Raúl · zurdo, manos grandes, lejos', 'scale': .7, 'shift': (-.04, .04), 'hand_height': -.2,
     'hand_size': 1.15, 'mirror': True, 'roll': -6, 'speed': .8, 'jitter': .003, 'dropout': .05, 'fps': 10},
    # Posturas y distancias extremas (agregadas el 10 dic).
    {'name': 'Valeria · cuerpo girado 30°', 'scale': 1, 'shift': (.03, 0), 'hand_height': .08, 'hand_size': 1,
     'mirror': False, 'roll': 0, 'speed': 1, 'jitter': .0015, 'dropout': 0, 'fps': 10, 'yaw': 30},
    {'name': 'Tomás · cámara alta, mirando hacia abajo', 'scale': .9, 'shift': (0, .05), 'hand_height': -.08,
     'hand_size': .95, 'mirror': False, 'roll': 0, 'speed': 1.1, 'jitter': .0015, 'dropout': 0, 'fps': 10, 'pitch': 25},
    {'name': 'Camila · de pie, lejos y a un lado', 'scale': .5, 'shift': (.18, -.08), 'hand_height': -.05,
     'hand_size': 1, 'mirror': False, 'roll': 0, 'speed': .9, 'jitter': .002, 'dropout': .03, 'fps': 10},
    {'name': 'Iván · recargado hacia un lado', 'scale': 1.05, 'shift': (-.05, .02), 'hand_height': .03,
     'hand_size': 1.05, 'mirror': False, 'roll': 4, 'speed': 1, 'jitter': .0015, 'dropout': 0, 'fps': 10, 'lean': .25},
    {'name': 'Ruth · muy lejos (40 %)', 'scale': .4, 'shift': (0, -.1), 'hand_height': 0,
     'hand_size': 1, 'mirror': False, 'roll': 0, 'speed': 1, 'jitter': .003, 'dropout': .08, 'fps': 10},
    # Complexiones y estaturas (agregadas el 10 dic).
    {'name': 'Mateo · complexión robusta, hombros anchos', 'scale': 1, 'shift': (0, .02), 'hand_height': .05,
     'hand_size': 1.1, 'mirror': False, 'roll': 0, 'speed': 1, 'jitter': .0015, 'dropout': 0, 'fps': 10,
     'shoulders': 1.25, 'head': .95},
    {'name': 'Lupita · delgada, hombros angostos', 'scale': 1, 'shift': (.02, 0), 'hand_height': -.05,
     'hand_size': .9, 'mirror': False, 'roll': 0, 'speed': 1.05, 'jitter': .0015, 'dropout': 0, 'fps': 10,
     'shoulders': .8},
    {'name': 'Leo · 7 años, cabeza grande y brazos cortos', 'scale': .9, 'shift': (0, .1), 'hand_height': -.05,
     'hand_size': .8, 'mirror': False, 'roll': 0, 'speed': .9, 'jitter': .002, 'dropout': 0, 'fps': 10,
     'shoulders': .85, 'reach': .85, 'head': 1.25},
    {'name': 'Andrés · muy alto, brazos largos', 'scale': .95, 'shift': (0, -.08), 'hand_height': .1,
     'hand_size': 1.12, 'mirror': False, 'roll': 0, 'speed': 1, 'jitter': .0015, 'dropout': 0, 'fps': 10,
     'reach': 1.15, 'head': .92},
    {'name': 'Rosa · sentada baja (silla o escritorio alto)', 'scale': 1.05, 'shift': (0, .12), 'hand_height': -.12,
     'hand_size': 1, 'mirror': False, 'roll': 0, 'speed': 1, 'jitter': .0015, 'dropout': 0, 'fps': 10},
    {'name': 'Don Pepe · 70 años, lento y con temblor', 'scale': .95, 'shift': (.03, .02), 'hand_height': .05,
     'hand_size': 1.05, 'mirror': False, 'roll': 0, 'speed': .7, 'jitter': .0035, 'dropout': .03, 'fps': 10,
     'shoulders': 1.1},
    {'name': 'Karla · 15 años, zurda y rápida', 'scale': .9, 'shift': (-.04, 0), 'hand_height': 0,
     'hand_size': .92, 'mirror': True, 'roll': 0, 'speed': 1.3, 'jitter': .002, 'dropout': 0, 'fps': 10,
     'shoulders': .9},
    {'name': 'Héctor · robusto, de lado y lejos', 'scale': .65, 'shift': (.08, -.03), 'hand_height': .05,
     'hand_size': 1.1, 'mirror': False, 'roll': 0, 'speed': 1, 'jitter': .0025, 'dropout': .03, 'fps': 10,
     'shoulders': 1.2, 'yaw': 20},
]

# Pares izquierda/derecha de la pose de MediaPipe (0 = nariz no tiene par).
POSE_PAIRS = [(1, 4), (2, 5), (3, 6), (7, 8), (9, 10)] + [(a, a + 1) for a in range(11, 33, 2)]
ARM = {13: .5, 14: .5, 15: 1, 16: 1, 17: 1, 18: 1, 19: 1, 20: 1, 21: 1, 22: 1}   # cuánto sube con la mano
# Pares simétricos de la malla de la cara (índices de MediaPipe) para el espejo.
FACE_PAIRS = [(61, 291), (185, 409), (40, 270), (39, 269), (37, 267), (146, 375), (91, 321), (181, 405),
              (84, 314), (78, 308), (191, 415), (80, 310), (81, 311), (82, 312), (95, 324), (88, 318),
              (178, 402), (87, 317), (70, 300), (63, 293), (105, 334), (66, 296), (107, 336), (55, 285),
              (65, 295), (52, 282), (53, 283), (46, 276), (33, 263), (133, 362), (159, 386), (145, 374),
              (234, 454), (93, 454)]


def face_mirror_order():
    import config
    index = {key: i for i, key in enumerate(config.FACE_KEY_INDICES)}
    order = list(range(len(index)))
    for a, b in FACE_PAIRS:
        if a in index and b in index:
            order[index[a]] = index[b]
            if order[index[b]] == index[b]:      # 93 no tiene par en la lista: no pisa 454 ↔ 234
                order[index[b]] = index[a]
    return np.array(order)


def present(region):
    return np.any(region[..., :3] != 0, axis=-1)


def transform(points, person, rng):
    """La misma toma como la haría `person` (transformación constante en toda la toma)."""
    points = np.asarray(points, np.float32).copy()
    pose = points[:, :132].reshape(-1, 33, 4)
    face = points[:, 132:366].reshape(-1, 78, 3)
    left = points[:, 366:429].reshape(-1, 21, 3)
    right = points[:, 429:492].reshape(-1, 21, 3)
    pose_seen = pose[..., 3] > 0
    outside_before = beyond(pose[..., :2])
    visible = np.all(pose[:, [11, 12], 3] >= .4, axis=1)
    if visible.any():
        shoulders = pose[visible][:, [11, 12], :2]
        center = np.median(shoulders.mean(axis=1), axis=0)
        width = float(np.median(np.linalg.norm(shoulders[:, 0] - shoulders[:, 1], axis=1)))
    else:   # tomas de solo manos
        hands = np.concatenate([left[present(left)], right[present(right)]])[:, :2]
        center = hands.mean(axis=0) if len(hands) else np.array([.5, .5])
        width = .25
    # 1. Zurda/o: la persona completa en espejo (como la vería la cámara).
    if person['mirror']:
        for region, seen in ((pose, pose_seen), (face, present(face)), (left, present(left)), (right, present(right))):
            region[..., 0] = np.where(seen, 1 - region[..., 0], 0)
        left[:], right[:] = right.copy(), left.copy()
        for a, b in POSE_PAIRS:
            pose[:, [a, b]] = pose[:, [b, a]]
        face[:] = face[:, face_mirror_order()]
        center = np.array([1 - center[0], center[1]])
        pose_seen = pose[..., 3] > 0
        outside_before = beyond(pose[..., :2])
    # 2. Altura de las manos (los brazos acompañan) y tamaño de la mano.
    lift = person['hand_height'] * width
    for hand in (left, right):
        seen = present(hand)
        wrist = hand[:, :1, :2]
        hand[..., :2] = np.where(seen[..., None], wrist + (hand[..., :2] - wrist) * person['hand_size'], 0)
        hand[..., 1] = np.where(seen, hand[..., 1] + lift, 0)
    for joint, share in ARM.items():
        pose[:, joint, 1] = np.where(pose_seen[:, joint], pose[:, joint, 1] + lift * share, 0)
    # 2a. Complexión: hombros más anchos o angostos (con codos y caderas), brazos más
    # largos o cortos (las manos se alejan o acercan al centro del pecho) y cabeza más
    # grande o chica respecto al cuerpo (niños: cabeza grande y brazos cortos).
    shoulders_factor = person.get('shoulders', 1)
    if shoulders_factor != 1:
        for joint in (11, 12, 13, 14, 23, 24):
            pose[:, joint, 0] = np.where(pose_seen[:, joint], center[0] + (pose[:, joint, 0] - center[0]) * shoulders_factor, 0)
    reach = person.get('reach', 1)
    if reach != 1:
        for hand in (left, right):
            seen = present(hand)
            wrist = hand[:, :1, :2]
            moved = center + (wrist - center) * reach
            hand[..., :2] = np.where(seen[..., None], hand[..., :2] - wrist + moved, 0)
        for joint, share in ARM.items():
            factor = 1 + (reach - 1) * share
            pose[:, joint, :2] = np.where(pose_seen[:, joint, None], center + (pose[:, joint, :2] - center) * factor, 0)
    head = person.get('head', 1)
    if head != 1:
        nose = pose[:, 0, :2].copy()
        seen_face = present(face)
        face[..., :2] = np.where(seen_face[..., None], nose[:, None] + (face[..., :2] - nose[:, None]) * head, 0)
        for joint in range(1, 11):
            pose[:, joint, :2] = np.where(pose_seen[:, joint, None], nose + (pose[:, joint, :2] - nose) * head, 0)
    # 2b. Postura: cuerpo girado (yaw: lo ancho se encoge), cámara alta o baja (pitch: lo
    # alto se encoge) y cuerpo recargado a un lado (lean: cabeza y hombros se desplazan).
    yaw, pitch = np.deg2rad(person.get('yaw', 0)), np.deg2rad(person.get('pitch', 0))
    for region, seen in ((pose, pose_seen), (face, present(face)), (left, present(left)), (right, present(right))):
        region[..., 0] = np.where(seen, center[0] + (region[..., 0] - center[0]) * np.cos(yaw), 0)
        region[..., 1] = np.where(seen, center[1] + (region[..., 1] - center[1]) * np.cos(pitch), 0)
    lean = person.get('lean', 0) * width
    if lean:
        head = list(range(0, 11))                      # nariz, ojos, orejas, boca
        pose[:, head, 0] = np.where(pose_seen[:, head], pose[:, head, 0] + lean, 0)
        pose[:, [11, 12], 0] = np.where(pose_seen[:, [11, 12]], pose[:, [11, 12], 0] + lean * .5, 0)   # hombros, la mitad
        seen_face = present(face)
        face[..., 0] = np.where(seen_face, face[..., 0] + lean, 0)
    # 3. Distancia, inclinación y lugar en la imagen (respecto al centro de los hombros).
    angle = np.deg2rad(person['roll'])
    rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]], np.float32)
    target = center + np.asarray(person['shift'], np.float32)
    for region, seen in ((pose, pose_seen), (face, present(face)), (left, present(left)), (right, present(right))):
        moved = (region[..., :2] - center) @ rotation.T * person['scale'] + target
        region[..., :2] = np.where(seen[..., None], moved, 0)
        region[..., 2] = np.where(seen, region[..., 2] * person['scale'], 0)
    # 4. Fuera de la imagen. Calibrado con las tomas reales (MediaPipe): una mano o una
    # cara con algunos puntos apenas fuera se sigue detectando (hasta ~0.17 fuera), pero
    # no si la muñeca o el centro de la palma salen; la pose no desaparece de golpe: la
    # visibilidad baja poco a poco según qué tan fuera queda el punto (codos y caderas
    # reales: 0.94 dentro, 0.70 a 0.1 fuera, 0.55 a 0.2, 0.15 a 0.3, 0 a 0.4+).
    for hand in (left, right):
        palm = hand[:, [0, 5, 9, 13, 17], :2].mean(axis=1)
        lost = (beyond(hand[:, :1, :2])[:, 0] > 0) | (beyond(palm[:, None])[:, 0] > 0) | \
            (beyond(hand[..., :2]).max(axis=1) > HAND_OUT_LIMIT)
        hand[lost] = 0
    seen_face = present(face)
    face_center = np.where(seen_face.any(axis=1)[:, None],
                           face[..., :2].sum(axis=1) / np.maximum(seen_face.sum(axis=1), 1)[:, None], .5)
    face_lost = (beyond(face_center[:, None])[:, 0] > 0) | (beyond(face[..., :2]).max(axis=1) > HAND_OUT_LIMIT)
    face[face_lost] = 0
    before = np.interp(outside_before, OUT_DISTANCE, OUT_VISIBILITY)
    after = np.interp(beyond(pose[..., :2]), OUT_DISTANCE, OUT_VISIBILITY)
    fade = np.where(before > 0, np.minimum(after / np.maximum(before, 1e-6), 1), 1)
    pose[..., 3] = np.where(pose_seen, pose[..., 3] * fade, pose[..., 3])
    return points


# Qué tan fuera de la imagen queda cada punto (0 = dentro), y la visibilidad relativa
# que da MediaPipe a un punto de la pose según esa distancia (medido en las tomas reales).
OUT_DISTANCE = [0, .1, .2, .3, .45]
OUT_VISIBILITY = [1, .75, .6, .2, 0]
HAND_OUT_LIMIT = .1


def beyond(xy):
    return np.maximum(np.maximum(-xy, xy - 1), 0).max(axis=-1)


def noisy(stream, person, rng):
    """Temblor por cuadro (incluye los cuadros sostenidos: nadie se queda inmóvil)."""
    if not person['jitter']:
        return [np.asarray(f, np.float32) for f in stream]
    out = []
    for frame in stream:
        frame = np.asarray(frame, np.float32).copy()
        for start, stop, step, sigma in ((366, 492, 3, person['jitter']), (0, 132, 4, person['jitter'] / 2),
                                         (132, 366, 3, person['jitter'] / 2)):
            block = frame[start:stop].reshape(-1, step)
            seen = np.any(block[:, :3] != 0, axis=1)
            block[seen, :2] += rng.normal(0, sigma, (int(seen.sum()), 2))
            frame[start:stop] = block.reshape(-1)
        out.append(frame)
    return out


def first_confirmation(runtime, session_class, stream, fps, sensitive=False, start_after=0.):
    from record_decisions import camera
    session = session_class('lsm')
    for t, frame in camera(stream, fps):
        output = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                  'rejection_reason': None, 'rejection_code': None}
        result = runtime.recognize(session, frame, bool(np.any(frame[-126:])), {'usable': True, 'message': ''},
                                   output, 1000. + t, {'mode': 'test', 'sensitive': sensitive})
        if result.get('confirmed') and t >= start_after:
            alternatives = result.get('alternatives') or []
            first_confirmation.detail = {
                'confianza': round(float(result.get('confidence', 0)), 3),
                'segunda': [alternatives[1]['text'], round(alternatives[1]['confidence'], 3)] if len(alternatives) > 1 else None,
                'por': result.get('accepted_by'), 'espejo': bool(result.get('mirrored'))}
            return result['confirmed']['id'], t
    first_confirmation.detail = {}
    return None, None


def simulate_general(people, limit, version=None, log=print, hold_seconds=2.5, rest_seconds=0., sensitive=False,
                     context=False, only=None):
    import web_app
    from replay_recognition import load_split
    from record_decisions import natural, hold
    runtime = web_app.RUNTIME
    if version:
        from studio_services import model_dir
        web_app.model_metadata = lambda language, **_: (model_dir(language) / version, json.loads(
            (model_dir(language) / version / 'metadata.json').read_text(encoding='utf-8')))
    bundle = runtime.load_model('lsm')
    runtime.load_model = lambda language: bundle
    metadata = bundle[1]
    rows = load_split(metadata, 'test', 'lsm', limit)
    # Sesión continua: antes de cada toma la persona hace una «A» (una sola mano) y baja
    # las manos, como en el uso real; solo cuenta lo que se confirme después.
    prime = next(points for label, points in rows if label['text'] == 'A') if context else None
    results = []
    for p_index, person in people:
        rng = np.random.default_rng(100 + p_index)
        for number, (label, points) in enumerate(rows):
            varied = transform(points, person, rng)
            stream, offset = natural(varied, person['speed'], person['dropout'], seed=number + 1000 * p_index)
            tail = []
            if rest_seconds > 0:   # al terminar, la persona baja las manos (como en la vida real)
                rest = np.asarray(varied[-1], np.float32).copy()
                rest[366:492] = 0
                tail = [rest] * int(round(rest_seconds * 10))
            before = []
            if context:
                primed = transform(prime, person, np.random.default_rng(7 + p_index))
                first, _ = natural(primed, person['speed'], 0., seed=1)
                down = np.asarray(primed[-1], np.float32).copy()
                down[366:492] = 0
                before = first + hold(primed, 10) + [down] * 15
            start = len(before) / 10.
            stream = noisy(before + stream + hold(varied, int(round(hold_seconds * 10))) + tail, person, rng)
            if only and label['text'] not in only:
                continue      # (el ruido ya se generó: las demás tomas quedan iguales que sin filtro)
            confirmed, at = first_confirmation(runtime, web_app.Session, stream, person['fps'], sensitive, start)
            if at is not None:
                at -= start
            results.append({'modelo': 'general', 'persona': p_index, 'seña': label['text'], 'id': label['id'],
                            'confirmada': confirmed and next(l['text'] for l in metadata['labels'] if l['id'] == confirmed),
                            'segundos': None if at is None else round(at - offset, 2),
                            **first_confirmation.detail})
        log(f"{person['name']}: listo ({len(rows)} tomas)")
    return results


def simulate_math(people, log=print):
    import math_lsm
    bundle = math_lsm.load_model()
    if bundle is None:
        return []
    labels, takes = math_lsm.real_takes()
    split = math_lsm.fixed_split(labels, takes)
    results = []
    for p_index, person in people:
        rng = np.random.default_rng(200 + p_index)
        for label, items in zip(labels, takes):
            for h, points in items:
                if split[h] != 'test':
                    continue
                varied = transform(points, person, rng)
                frames = noisy(list(varied) + list(varied[:20]), person, rng)
                reading, confirmed = math_lsm.MathReading(), None
                step = 10 / person['fps']
                for index in np.arange(0, len(frames), step):
                    frame = frames[int(index)]
                    if person['dropout'] and rng.random() < person['dropout']:
                        frame = frame.copy(); frame[366:492] = 0
                    out = reading.step(frame, bool(np.any(frame[366:492])), None, index / 10, bundle)
                    if out.get('confirmed'):
                        confirmed = out['confirmed']['text']
                        break
                results.append({'modelo': 'números', 'persona': p_index, 'seña': label['text'], 'id': label['id'],
                                'confirmada': confirmed, 'segundos': None})
        log(f"{person['name']}: números listos")
    return results


def report(results, people=PEOPLE):
    """Celda (seña, persona) PASA si ≥ 2/3 de sus tomas se confirman bien y ninguna se confirma mal."""
    cells = collections.defaultdict(list)
    for row in results:
        cells[(row['modelo'], row['seña'], row['persona'])].append(row)
    lines, summary = [], {}
    for model in ('general', 'números'):
        signs = sorted({k[1] for k in cells if k[0] == model})
        persons = sorted({k[2] for k in cells if k[0] == model})
        if not signs:
            continue
        lines.append(f'\n## Modelo {model}: {len(signs)} señas × {len(persons)} personas')
        lines.append('| Seña | tomas | ' + ' | '.join(f'P{p}' for p in persons) + ' | pasa |')
        lines.append('|' + ' --- |' * (len(persons) + 3))
        passed_by_person = collections.Counter()
        for sign in signs:
            marks, passes = [], 0
            for p in persons:
                rows = cells[(model, sign, p)]
                good = sum(r['confirmada'] == r['seña'] for r in rows)
                bad = sum(bool(r['confirmada']) and r['confirmada'] != r['seña'] for r in rows)
                ok = good * 3 >= 2 * len(rows) and bad == 0
                passes += ok
                passed_by_person[p] += ok
                marks.append(('✓' if ok else '✗' if bad else '·') + f'{good}/{len(rows)}')
            lines.append(f'| {sign} | {len(cells[(model, sign, persons[0])])} | ' + ' | '.join(marks) + f' | {passes}/{len(persons)} |')
        for p in persons:
            rows = [r for k, v in cells.items() if k[0] == model and k[2] == p for r in v]
            good = sum(r['confirmada'] == r['seña'] for r in rows)
            bad = sum(bool(r['confirmada']) and r['confirmada'] != r['seña'] for r in rows)
            summary[(model, p)] = {'tomas': len(rows), 'bien': good, 'mal': bad, 'nunca': len(rows) - good - bad,
                                   'señas_que_pasan': passed_by_person[p], 'señas': len(signs)}
    lines.append('\n## Resumen por persona')
    lines.append('| Persona | modelo | señas que pasan | tomas bien | mal (otra seña) | no confirmó |')
    lines.append('| --- | --- | --- | --- | --- | --- |')
    for (model, p), s in sorted(summary.items(), key=lambda item: (item[0][0], item[0][1])):
        lines.append(f"| P{p} {people[p]['name']} | {model} | {s['señas_que_pasan']}/{s['señas']} | "
                     f"{s['bien']}/{s['tomas']} ({s['bien'] / max(s['tomas'], 1):.0%}) | {s['mal']} | {s['nunca']} |")
    return '\n'.join(lines), summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--personas', help='Índices separados por coma (por defecto, todas)')
    parser.add_argument('--limit', type=int, default=4, help='Tomas de prueba por seña')
    parser.add_argument('--version', help='Versión del modelo general (por defecto, la activa)')
    parser.add_argument('--solo', choices=['general', 'números'])
    parser.add_argument('--sostener', type=float, default=2.5, help='Segundos que se sostiene el final de la seña')
    parser.add_argument('--bajar-manos', type=float, default=0., help='Segundos con las manos abajo al terminar')
    parser.add_argument('--sensible', action='store_true', help='Modo de confirmación «Sensible» (el predeterminado de la app)')
    parser.add_argument('--contexto', action='store_true',
                        help='Sesión continua: antes de cada toma se hace una «A» con la misma mano')
    parser.add_argument('--senas', help='Solo estas señas (texto, separadas por coma)')
    parser.add_argument('--out')
    parser.add_argument('--report', nargs='+')
    args = parser.parse_args()
    if args.report:
        results = [row for path in args.report for row in json.loads(Path(path).read_text(encoding='utf-8'))]
        print(report(results)[0])
        return
    chosen = [int(x) for x in args.personas.split(',')] if args.personas else range(len(PEOPLE))
    people = [(i, PEOPLE[i]) for i in chosen]
    results = []
    if args.solo != 'general':
        results += simulate_math(people)
    if args.solo != 'números':
        results += simulate_general(people, args.limit, args.version, hold_seconds=args.sostener, rest_seconds=args.bajar_manos, sensitive=args.sensible,
                                   context=args.contexto, only=args.senas and set(args.senas.split(',')))
    if args.out:
        Path(args.out).write_text(json.dumps(results, ensure_ascii=False), encoding='utf-8')
    print(report(results)[0])


if __name__ == '__main__':
    main()
