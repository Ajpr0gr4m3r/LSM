"""Mano dominante: la misma seña de una persona zurda se lee como la de una diestra.

En los datos de Seña (cámara en espejo), la mano que hace la seña de una persona
diestra queda en el bloque «izquierdo» del vector (puntos 366–428) en casi todas
las tomas de entrenamiento. Una persona zurda la hace con la otra mano, que llega al
bloque «derecho» (429–491): el modelo nunca la vio así y fallaba (simulación de
personas: 13 % de aciertos con zurdos contra 66 % con diestros).

`canonical` refleja la ventana completa (cuerpo, cara y manos) cuando la mano que
señala es la del bloque derecho. En LSM la mano dominante no cambia el significado
de la seña, así que reflejar a una persona zurda no inventa nada: solo la pone como
las tomas con las que se entrenó.
"""
import os

import numpy as np

import config

# Pares izquierda/derecha de la pose de MediaPipe (0 = nariz no tiene par).
POSE_PAIRS = [(1, 4), (2, 5), (3, 6), (7, 8), (9, 10)] + [(a, a + 1) for a in range(11, 33, 2)]
# Pares simétricos de la malla de la cara (índices de MediaPipe). 93 no tiene su par
# (323) entre los puntos guardados: se usa 454, el punto equivalente más cercano.
FACE_PAIRS = [(61, 291), (185, 409), (40, 270), (39, 269), (37, 267), (146, 375), (91, 321), (181, 405),
              (84, 314), (78, 308), (191, 415), (80, 310), (81, 311), (82, 312), (95, 324), (88, 318),
              (178, 402), (87, 317), (70, 300), (63, 293), (105, 334), (66, 296), (107, 336), (55, 285),
              (65, 295), (52, 282), (53, 283), (46, 276), (33, 263), (133, 362), (159, 386), (145, 374),
              (234, 454), (93, 454)]

DOMINANT_START = 366      # bloque donde está la mano que señala en los datos de entrenamiento
OTHER_START = 429
ONE_HAND_SHARE = .6       # la mano que señala aparece en ≥ 60 % de la ventana …
OTHER_HAND_SHARE = .2     # … y la otra en ≤ 20 %
MOTION_RATIO = float(os.environ.get('SENA_HAND_MOTION_RATIO', '2.0'))   # con las dos manos: la del bloque derecho se mueve ≥ 2× más (0 = no usar)


def _face_order():
    index = {key: i for i, key in enumerate(config.FACE_KEY_INDICES)}
    order = list(range(len(index)))
    for a, b in FACE_PAIRS:
        if a in index and b in index:
            order[index[a]] = index[b]
            if order[index[b]] == index[b]:
                order[index[b]] = index[a]
    return np.array(order)


FACE_ORDER = _face_order()


def mirror(points):
    """Refleja una secuencia (T, 492): x → 1 − x, cambia de lado manos, pose y cara."""
    points = np.asarray(points, np.float32).copy()
    pose = points[:, :132].reshape(-1, 33, 4)
    face = points[:, 132:366].reshape(-1, 78, 3)
    left = points[:, 366:429].reshape(-1, 21, 3)
    right = points[:, 429:492].reshape(-1, 21, 3)
    seen_pose = np.any(pose[..., :3] != 0, axis=-1)
    pose[..., 0] = np.where(seen_pose, 1 - pose[..., 0], 0)
    for region in (face, left, right):
        seen = np.any(region != 0, axis=-1)
        region[..., 0] = np.where(seen, 1 - region[..., 0], 0)
    left[:], right[:] = right.copy(), left.copy()
    for a, b in POSE_PAIRS:
        pose[:, [a, b]] = pose[:, [b, a]]
    face[:] = face[:, FACE_ORDER]
    return points


def _path(points, start):
    present = np.any(points[:, start:start + 63] != 0, axis=1)
    if present.sum() < 2:
        return 0.
    wrist = points[present, start:start + 2]
    return float(np.linalg.norm(np.diff(wrist, axis=0), axis=1).sum())


def left_handed(points):
    """¿La mano que señala en esta ventana es la del bloque derecho (persona zurda)?"""
    points = np.asarray(points, np.float32)
    if not len(points):
        return False
    dominant = float(np.mean(np.any(points[:, DOMINANT_START:DOMINANT_START + 63] != 0, axis=1)))
    other = float(np.mean(np.any(points[:, OTHER_START:OTHER_START + 63] != 0, axis=1)))
    if other >= ONE_HAND_SHARE and dominant <= OTHER_HAND_SHARE:
        return True
    if other >= ONE_HAND_SHARE and dominant >= ONE_HAND_SHARE and MOTION_RATIO > 0:
        return _path(points, OTHER_START) >= MOTION_RATIO * max(_path(points, DOMINANT_START), 1e-3)
    return False


def clear_side(points):
    """'left' (zurda) o 'right' (diestra) si la ventana muestra una sola mano; si no, None."""
    points = np.asarray(points, np.float32)
    if not len(points):
        return None
    dominant = float(np.mean(np.any(points[:, DOMINANT_START:DOMINANT_START + 63] != 0, axis=1)))
    other = float(np.mean(np.any(points[:, OTHER_START:OTHER_START + 63] != 0, axis=1)))
    if other >= ONE_HAND_SHARE and dominant <= OTHER_HAND_SHARE:
        return 'left'
    if dominant >= ONE_HAND_SHARE and other <= OTHER_HAND_SHARE:
        return 'right'
    return None


# Señas que en los datos de entrenamiento se grabaron casi siempre con la mano en el
# otro bloque (429–491): X 18 de 28 tomas, Z 16 de 28, No 11 de 22 (contra 3, 3 y 1 en
# el bloque habitual). Al reflejar a quien las hace así (o al no reflejar a quien las
# hace con la otra mano) el modelo no las reconocía: en la simulación de 22 personas
# X y Z no pasaron con nadie. Si una ventana de una sola mano se rechaza, se prueba la
# otra mano y solo se acepta si el modelo ve una de estas señas y pasa los filtros.
OTHER_LAYOUT_TEXTS = frozenset({'x', 'z', 'no'})


# Con las dos manos no se sabe qué mano es la dominante; se usa la de las últimas señas
# de una sola mano que se confirmaron (persona zurda: se refleja igual que esas).
SIDE_MEMORY_SECONDS = 45.
SIDE_MEMORY_SIGNS = 3


def remembered_side(sides, now):
    """'left' o 'right' si las últimas señas de una mano confirmadas (recientes) fueron
    todas con esa mano; None si no hay o no coinciden."""
    recent = [side for side, at in sides if now - at <= SIDE_MEMORY_SECONDS][-SIDE_MEMORY_SIGNS:]
    recent = set(recent)
    return recent.pop() if len(recent) == 1 else None


def remembered_left(sides, now):
    """¿Las últimas señas de una mano confirmadas (recientes) fueron todas con la izquierda?"""
    return remembered_side(sides, now) == 'left'


def two_hands(points):
    points = np.asarray(points, np.float32)
    if not len(points):
        return False
    dominant = float(np.mean(np.any(points[:, DOMINANT_START:DOMINANT_START + 63] != 0, axis=1)))
    other = float(np.mean(np.any(points[:, OTHER_START:OTHER_START + 63] != 0, axis=1)))
    return dominant >= ONE_HAND_SHARE and other >= ONE_HAND_SHARE


def should_mirror(window, sides, now, memory=True):
    """¿Reflejar esta ventana para leerla como la de una persona diestra?

    Una sola mano en el otro bloque: sí (zurda). Dos manos: si hace poco se confirmaron
    señas de una mano, se usa esa mano (una persona diestra no se refleja aunque su otra
    mano se mueva más; una zurda sí, aunque las dos se muevan igual); si no hay memoria,
    decide el movimiento (left_handed)."""
    if memory and two_hands(window):
        side = remembered_side(sides, now)
        if side == 'right':
            return False
        if side == 'left':
            return True
    return left_handed(window)


def canonical(points):
    """(secuencia como la de una persona diestra, si se reflejó)."""
    if left_handed(points):
        return mirror(points), True
    return np.asarray(points, np.float32), False
