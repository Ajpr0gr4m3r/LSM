"""Preprocesamiento compartido por entrenamiento e inferencia de modelos web v2."""
import numpy as np
from config import FEATURE_DIM, POSE_DIM, FACE_KEY_DIM, FACE_FULL_DIM, USE_FULL_FACE

PREPROCESSING = 'body-relative-v1'
HAND_PREPROCESSING = 'body-hand-relative-v2'
STABLE_PREPROCESSING = 'stable-body-hand-v3'
FINGER_PREPROCESSING = 'stable-finger-geometry-v4'
DISCRIMINATIVE_PREPROCESSING = 'articulation-motion-v5'
CHEST_PREPROCESSING = 'chest-location-v6'
ADAPTIVE_PREPROCESSING = 'adaptive-articulation-v7'
# v7 + cercanía de dedos y palma a puntos anatómicos (barbilla, mejillas, frente…).
ANATOMY_PREPROCESSING = 'adaptive-anatomy-v8'
CHEST_CHANNELS = 13
ANATOMY_ANCHORS = ('barbilla', 'boca', 'nariz', 'frente', 'mejilla izquierda', 'mejilla derecha',
                   'sien izquierda', 'sien derecha', 'oreja izquierda', 'oreja derecha', 'cuello',
                   'hombro izquierdo', 'hombro derecho', 'pecho', 'otra mano')
ANATOMY_HAND_POINTS = ('pulgar', 'índice', 'palma')
ANATOMY_CHANNELS = 2 * (len(ANATOMY_HAND_POINTS) * len(ANATOMY_ANCHORS) + 1)


# Devuelve el número de canales esperado por cada versión y rechaza versiones desconocidas.

# ── Memoria de cálculos repetidos ──────────────────────────────────────────
# En cada fotograma la MISMA ventana pasa por la red, las guardas y los
# reintentos, y cada uno recalculaba suavizado, normalización y ángulos. Estas
# funciones son puras: se guarda el resultado por contenido exacto de la
# entrada (huella de los bytes) y se devuelve una copia. El resultado es
# idéntico bit a bit; solo se evita repetir trabajo.
import hashlib as _hashlib
import threading as _threading
from collections import OrderedDict as _OrderedDict
from functools import wraps as _wraps

_MEMO_LOCK = _threading.Lock()
# El entrenamiento prepara miles de secuencias distintas: ahí la huella no ahorra
# nada y web_train la desactiva. En reconocimiento en vivo queda activa.
MEMO_ENABLED = True


def _memo_by_content(maxsize=24):
    def decorate(function):
        cache = _OrderedDict()

        @_wraps(function)
        def wrapper(points, *args, **kwargs):
            if not MEMO_ENABLED:
                return function(points, *args, **kwargs)
            array = np.ascontiguousarray(points)
            if not MEMO_ENABLED or args or kwargs or array.ndim != 2 or array.dtype != np.float32:
                return function(points, *args, **kwargs)
            key = (array.shape, _hashlib.blake2b(array.view(np.uint8), digest_size=16).digest())
            with _MEMO_LOCK:
                hit = cache.get(key)
                if hit is not None:
                    cache.move_to_end(key)
                    return hit.copy()
            result = function(array)
            with _MEMO_LOCK:
                cache[key] = result.copy()
                if len(cache) > maxsize:
                    cache.popitem(last=False)
            return result
        wrapper.cache_clear = cache.clear
        return wrapper
    return decorate

def feature_dimension(preprocessing):
    if preprocessing == ANATOMY_PREPROCESSING:
        return feature_dimension(ADAPTIVE_PREPROCESSING) + ANATOMY_CHANNELS
    if preprocessing in (CHEST_PREPROCESSING, ADAPTIVE_PREPROCESSING):
        return feature_dimension(DISCRIMINATIVE_PREPROCESSING) + CHEST_CHANNELS
    if preprocessing == DISCRIMINATIVE_PREPROCESSING:
        return FEATURE_DIM + 244
    if preprocessing == FINGER_PREPROCESSING:
        return FEATURE_DIM + 158
    if preprocessing in (HAND_PREPROCESSING, STABLE_PREPROCESSING):
        return FEATURE_DIM + 128
    if preprocessing in (None, PREPROCESSING):
        return FEATURE_DIM
    raise ValueError('Preprocesamiento de modelo desconocido.')


# Expresa la forma de cada mano respecto a muñeca y palma sin intercambiar lados ni eliminar orientación.
@_memo_by_content()
def local_hands(points):
    """Forma relativa a la muñeca, escalada por la palma, sin reflejar ni rotar."""
    local, visible = [], []
    for hand in regions(np.asarray(points, dtype=np.float32))[-2:]:
        present = np.any(hand != 0, axis=(-2, -1))
        scale = np.linalg.norm(hand[..., 9, :] - hand[..., 0, :], axis=-1)
        present &= scale > 1e-4
        relative = (hand - hand[..., :1, :]) / np.maximum(scale[..., None, None], 1e-4)
        relative = np.where(present[..., None, None], relative, 0)
        local.append(relative.reshape(*hand.shape[:-2], 63))
        visible.append(present.astype(np.float32)[..., None])
    return np.concatenate(local + visible, axis=-1)


# Aplica exactamente el preprocesamiento indicado por los metadatos del modelo.
def prepare_sequence(points, preprocessing=HAND_PREPROCESSING):
    feature_dimension(preprocessing)
    if preprocessing in (DISCRIMINATIVE_PREPROCESSING, CHEST_PREPROCESSING, ADAPTIVE_PREPROCESSING, ANATOMY_PREPROCESSING):
        adaptive = preprocessing in (ADAPTIVE_PREPROCESSING, ANATOMY_PREPROCESSING)
        stable = adaptive_landmarks(points) if adaptive else smooth_landmarks(points)
        body = normalize_sequence(stable)
        normalize_face(body)
        fingers = np.concatenate([body, local_hands(stable), finger_geometry(stable)], axis=-1)
        features = [fingers, articulation_motion(stable)]
        if preprocessing in (CHEST_PREPROCESSING, ADAPTIVE_PREPROCESSING, ANATOMY_PREPROCESSING):
            features.append(chest_location(stable))
        if preprocessing == ANATOMY_PREPROCESSING:
            features.append(anatomy_contacts(stable))
        return np.concatenate(features, axis=-1)
    if preprocessing is None:
        return np.asarray(points, dtype=np.float32)
    if preprocessing in (STABLE_PREPROCESSING, FINGER_PREPROCESSING):
        points = smooth_landmarks(points)
    body = normalize_sequence(points)
    if preprocessing in (STABLE_PREPROCESSING, FINGER_PREPROCESSING):
        normalize_face(body)
    if preprocessing == FINGER_PREPROCESSING:
        return np.concatenate([body, local_hands(points), finger_geometry(points)], axis=-1)
    if preprocessing in (HAND_PREPROCESSING, STABLE_PREPROCESSING):
        return np.concatenate([body, local_hands(points)], axis=-1)
    return body


@_memo_by_content()
def anatomy_contacts(points):
    """Cercanía de pulgar, índice y palma de cada mano a puntos del cuerpo.

    El rostro normalizado se expresa respecto a los ojos y pierde dónde está la
    mano frente a la barbilla o la mejilla; estas columnas lo devuelven. Para
    cada mano: cercanía = exp(-distancia / 0.3 anchos de hombros) a barbilla,
    boca, nariz, frente, mejillas, sienes, orejas, cuello, hombros, pecho y la
    otra palma (≈1 contacto, ≈0.5 cerca, ≈0 espacio neutro o dato ausente),
    más un indicador de mano presente. La lateralidad se conserva: la mano
    izquierda y la derecha ocupan columnas distintas y cada lado del rostro
    tiene su propio punto. Las sienes se aproximan con el extremo de la ceja
    y el cuello entre hombros y nariz (MediaPipe no los marca).
    """
    from config import FACE_KEY_INDICES
    raw = np.asarray(points, dtype=np.float32)
    pose, face, left, right = regions(raw)
    frames = len(raw)

    def face_point(*indices):
        rows = [FACE_KEY_INDICES.index(i) for i in indices]
        xy = face[:, rows, :2].mean(axis=1)
        present = np.all(np.any(face[:, rows, :3] != 0, axis=-1), axis=1)
        return xy, present

    def pose_point(index):
        return pose[:, index, :2], pose[:, index, 3] >= .4

    shoulder_l, shoulder_l_ok = pose_point(11)
    shoulder_r, shoulder_r_ok = pose_point(12)
    nose_pose, nose_pose_ok = pose_point(0)
    shoulders_ok = shoulder_l_ok & shoulder_r_ok
    middle = (shoulder_l + shoulder_r) / 2
    width = np.linalg.norm(shoulder_r - shoulder_l, axis=-1)
    cheek_l, cheek_r = face_point(234), face_point(454)
    face_width = np.linalg.norm(cheek_l[0] - cheek_r[0], axis=-1)
    # Escala: ancho de hombros; si no se ven, el ancho del rostro (≈0.6 hombros).
    scale = np.where(shoulders_ok & (width > .03), width, np.where(cheek_l[1] & cheek_r[1], face_width / .6, 0))
    chest = middle + np.stack([np.zeros(frames), .45 * width], axis=-1)
    neck = middle + .35 * (nose_pose - middle)
    anchors = [face_point(152), face_point(13, 14), face_point(4), face_point(10), cheek_l, cheek_r,
               face_point(70), face_point(300), pose_point(7), pose_point(8),
               (neck, shoulders_ok & nose_pose_ok), (shoulder_l, shoulder_l_ok), (shoulder_r, shoulder_r_ok),
               (chest, shoulders_ok)]
    out = np.zeros((frames, ANATOMY_CHANNELS), np.float32)
    hands = (left, right)
    palms = [hand[:, [0, 5, 9, 13, 17], :2].mean(axis=1) for hand in hands]
    present = [np.any(hand[:, :, :3] != 0, axis=(1, 2)) for hand in hands]
    per_hand = len(ANATOMY_HAND_POINTS) * len(ANATOMY_ANCHORS) + 1
    for side, hand in enumerate(hands):
        other = 1 - side
        targets = anchors + [(palms[other], present[other])]
        points_of_hand = (hand[:, 4, :2], hand[:, 8, :2], palms[side])
        base = side * per_hand
        column = base
        for point in points_of_hand:
            for xy, ok in targets:
                valid = present[side] & ok & (scale > 0)
                distance = np.linalg.norm(point - xy, axis=-1) / np.maximum(scale, 1e-6)
                out[:, column] = np.where(valid, np.exp(-distance / .3), 0)
                column += 1
        out[:, base + per_hand - 1] = present[side]
    return out


@_memo_by_content()
def chest_location(points):
    """Posiciones 2D de muñecas y palmas en un marco basado en hombros.

    El centro estimado del pecho está debajo del punto medio entre hombros.
    Los desplazamientos se expresan en anchos de hombros y se preservan por
    lado. La distancia de las puntas es una referencia visual, no contacto.
    """
    raw = np.asarray(points, dtype=np.float32)
    pose, _, left, right = regions(raw)
    shoulders = pose[:, [11, 12]]
    across = shoulders[:, 1, :2] - shoulders[:, 0, :2]
    width = np.linalg.norm(across, axis=-1)
    visible = (shoulders[:, :, 3] >= .4).all(axis=-1) & (width >= .03)
    scale = np.maximum(width, .03)
    across = across / scale[:, None]
    across = np.where(across[:, :1] < 0, -across, across)
    down = np.stack([-across[:, 1], across[:, 0]], axis=-1)
    center = shoulders[:, :, :2].mean(axis=1) + (.45 * scale[:, None]) * down
    basis = np.stack([across, down], axis=-1)
    output = [visible[:, None].astype(np.float32)]
    for hand in (left, right):
        present = visible & (np.linalg.norm(hand[:, 9] - hand[:, 0], axis=-1) > 1e-4)
        wrist = hand[:, 0, :2]
        palm = hand[:, [0, 5, 9, 13, 17], :2].mean(axis=1)
        anchors = np.stack([wrist, palm], axis=1)
        offset = (anchors - center[:, None]) / scale[:, None, None]
        relative = np.matmul(offset, basis).reshape(len(raw), 4)
        tips = (hand[:, [4, 8, 12, 16, 20], :2] - center[:, None]) / scale[:, None, None]
        nearest = np.linalg.norm(tips, axis=-1).min(axis=1, keepdims=True)
        geometry = np.concatenate([relative, nearest], axis=-1)
        output.append(np.concatenate([
            np.where(present[:, None], np.clip(geometry, -6, 6), 0),
            present[:, None].astype(np.float32),
        ], axis=-1))
    return np.concatenate(output, axis=-1)


# Resume la forma de manos y, según la versión, la flexión y orientación de sus articulaciones.
def hand_descriptor(points, contrastive=False, descriptor_version=None):
    if descriptor_version not in (None, 'finger-articulation-v3'):
        raise ValueError('Descriptor de mano desconocido.')
    if descriptor_version == 'finger-articulation-v3':
        points = smooth_landmarks(points)
    hands = local_hands(points)
    if contrastive:
        hands = np.concatenate([hands, 2 * finger_geometry(points)], axis=-1)
    if descriptor_version == 'finger-articulation-v3':
        # The guard needs static articulation only. Computing torso-normalized
        # velocities, face and inter-hand motion here repeated unrelated work
        # for every class/decision. The same helper supplies the model channels.
        articulated = [_hand_pose_features(hand)[0] for hand in regions(points)[-2:]]
        # Static joint angles and palm orientation; velocity belongs to the
        # temporal guard. Both hands keep their own coordinate channels.
        hands = np.concatenate([hands, *articulated], axis=-1)
    return np.concatenate([np.median(hands, axis=0), np.std(hands, axis=0)])


# Promedia las distancias a las referencias más próximas para reducir el efecto de una sola muestra.
_REFERENCE_ARRAYS = {}


def _reference_array(references):
    """Las referencias llegan como listas del metadata.json; convertirlas en cada
    comparación costaba ~50 ms por ventana. Se convierten una sola vez."""
    if isinstance(references, np.ndarray):
        return references
    key = id(references)
    cached = _REFERENCE_ARRAYS.get(key)
    if cached is None or cached[0] is not references:
        if len(_REFERENCE_ARRAYS) > 20000:
            _REFERENCE_ARRAYS.clear()
        cached = (references, np.asarray(references, dtype=np.float64))
        _REFERENCE_ARRAYS[key] = cached
    return cached[1]


def nearest_distance(descriptor, references):
    distances = np.sqrt(np.mean((_reference_array(references) - descriptor) ** 2, axis=1))
    return float(np.mean(np.sort(distances)[:min(3, len(distances))]))


# Aprende referencias con entrenamiento y calibra el rechazo de forma con validación.
def fit_hand_guard(train_points, train_targets, val_points, val_targets, contrastive=False, descriptor_version=None):
    """Referencias solo de entrenamiento; tolerancia comprobada con validación."""
    train_desc = np.stack([hand_descriptor(p, contrastive, descriptor_version) for p in train_points])
    val_desc = np.stack([hand_descriptor(p, contrastive, descriptor_version) for p in val_points])
    classes = []
    for label in sorted(np.unique(train_targets)):
        refs = representative_references(train_desc[train_targets == label])
        distances = [nearest_distance(d, np.delete(refs, i, axis=0)) for i, d in enumerate(refs)]
        val_distances = [nearest_distance(d, refs) for d in val_desc[val_targets == label]]
        threshold = max(.035, float(np.quantile(distances, .95)), max(val_distances, default=0)) * 1.25
        classes.append({'references': refs.tolist(), 'max_distance': threshold})
    guard = {'version': 'finger-contrast-v2' if contrastive else 'local-hand-shape-v1', 'classes': classes}
    if descriptor_version:
        guard['descriptor_version'] = descriptor_version
    if contrastive:
        # Validation chooses rejection only; references never include validation/test.
        distances = np.array([[nearest_distance(d, c['references']) for c in classes] for d in val_desc])
        for label, item in enumerate(classes):
            own = distances[:, label]
            rival = np.min(np.delete(distances, label, axis=1), axis=1)
            eligible = []
            for ratio in (.8, .9, .98):
                accepted = (own <= item['max_distance']) & (own < ratio * rival)
                if accepted.sum() >= 3 and np.mean(val_targets[accepted] == label) >= .95:
                    eligible.append(ratio)
            item['max_rival_ratio'] = max(eligible, default=.8)
    return guard


# Comprueba distancia absoluta y separación de formas rivales con el descriptor guardado.
def hand_guard_accept(points, predicted, guard):
    if not guard:
        return True
    item = guard['classes'][int(predicted)]
    contrastive = guard.get('version') == 'finger-contrast-v2'
    descriptor = hand_descriptor(points, contrastive, guard.get('descriptor_version'))
    own = nearest_distance(descriptor, item['references'])
    if own > item['max_distance']:
        return False
    if contrastive:
        rival = min(nearest_distance(descriptor, other['references'])
                    for i, other in enumerate(guard['classes']) if i != int(predicted))
        return own < item['max_rival_ratio'] * rival
    return True


# Presenta los canales planos como vistas de pose, rostro, mano izquierda y mano derecha.
def regions(points):
    face_dim = FACE_FULL_DIM if USE_FULL_FACE else FACE_KEY_DIM
    return [points[..., :POSE_DIM].reshape(*points.shape[:-1], 33, 4),
            points[..., POSE_DIM:POSE_DIM + face_dim].reshape(*points.shape[:-1], -1, 3),
            points[..., POSE_DIM + face_dim:POSE_DIM + face_dim + 63].reshape(*points.shape[:-1], 21, 3),
            points[..., -63:].reshape(*points.shape[:-1], 21, 3)]


# Centra y escala con hombros visibles conservando movimiento y puntos ausentes.
@_memo_by_content()
def normalize_sequence(points):
    """Ancla XY al torso y escala por hombros; conserva movimiento y ausencias."""
    result = np.asarray(points, dtype=np.float32).copy()
    if result.ndim != 2 or result.shape[1] != FEATURE_DIM or not np.isfinite(result).all():
        raise ValueError('Secuencia inválida para normalizar.')
    pose = regions(result)[0]
    shoulders = pose[:, [11, 12], :]
    widths = np.linalg.norm(shoulders[:, 0, :2] - shoulders[:, 1, :2], axis=1)
    valid = np.all(shoulders[:, :, 3] >= .4, axis=1) & (widths >= .03)
    if np.count_nonzero(valid) >= len(result) // 2:
        center = np.median(shoulders[valid, :, :2].mean(axis=1), axis=0)
        scale = float(np.median(widths[valid]))
    else:
        # Si falta el torso, mantener un marco estable en vez de inventar hombros.
        center, scale = np.array([.5, .5], dtype=np.float32), 1.0
    for region in regions(result):
        present = np.any(region[..., :3] != 0, axis=-1)
        region[..., :2] = np.where(present[..., None], (region[..., :2] - center) / scale, 0)
        region[..., 2] = np.where(present, region[..., 2] / scale, 0)
    return result


# Simula pequeñas variaciones constantes de cámara por secuencia, sin reflejar manos.
def augment_viewpoints(points, targets, seed=42):
    """Variaciones XY leves de cámara sobre datos crudos, solo para entrenar.

    Cada toma usa una transformación constante para conservar su movimiento.
    No simula giros 3D ni inventa puntos ocultos; nunca refleja las manos.
    """
    raw = np.asarray(points, dtype=np.float32)
    rng = np.random.default_rng(seed)
    output = [raw.copy()]
    for direction in (-1, 1):
        varied = raw.copy()
        for sequence in varied:
            angle = np.deg2rad(direction * rng.uniform(4, 10))
            cosine, sine = np.cos(angle), np.sin(angle)
            matrix = np.array([[cosine, -sine], [sine, cosine]], dtype=np.float32)
            matrix = matrix @ np.diag([rng.uniform(.95, 1.05), 1.0])
            pose = regions(sequence)[0]
            visible = np.all(pose[:, [11, 12], 3] >= .4, axis=1)
            center = (np.median(pose[visible][:, [11, 12], :2].mean(axis=1), axis=0)
                      if np.any(visible) else np.array([.5, .5]))
            for region in regions(sequence):
                present = np.any(region[..., :3] != 0, axis=-1)
                region[..., :2] = np.where(present[..., None],
                                           (region[..., :2] - center) @ matrix.T + center, 0)
        output.append(varied)
    return np.concatenate(output), np.concatenate([targets] * 3, axis=0)


# Crea las variantes de ruido y escala del entrenamiento de referencia histórico.
def augment_training(points, targets, seed=42):
    """Originales + dos variaciones leves. No refleja, invierte ni cambia clases."""
    rng = np.random.default_rng(seed)
    output = [points.copy()]
    for _ in range(2):
        varied = points.copy()
        for sequence in varied:
            scale = rng.uniform(.95, 1.05)
            for region in regions(sequence[:, :FEATURE_DIM]):
                present = np.any(region[..., :3] != 0, axis=-1)
                noise = rng.normal(0, .005, region[..., :3].shape)
                region[..., :3] = np.where(present[..., None], region[..., :3] * scale + noise, 0)
            if sequence.shape[-1] > FEATURE_DIM:
                shapes = sequence[:, FEATURE_DIM:FEATURE_DIM + 126].reshape(len(sequence), 2, 21, 3)
                present = np.any(shapes != 0, axis=-1)
                shapes[:] = np.where(present[..., None], shapes + rng.normal(0, .005, shapes.shape), 0)
        output.append(varied)
    return np.concatenate(output), np.concatenate([targets, targets, targets], axis=0)


# Calcula aceptación, cobertura y aciertos bajo un umbral y margen determinados.
def decision_metrics(probabilities, targets, threshold=.85, margin=.15, allowed=None):
    probabilities = np.asarray(probabilities)
    order = np.sort(probabilities, axis=1)
    accepted = (order[:, -1] >= threshold) & ((order[:, -1] - order[:, -2]) >= margin)
    if allowed is not None:
        accepted &= np.asarray(allowed, dtype=bool)
    correct = np.argmax(probabilities, axis=1) == targets
    return {'threshold': threshold, 'margin': margin, 'evaluated': int(len(targets)),
            'accepted': int(accepted.sum()), 'coverage': float(np.mean(accepted)),
            'accepted_accuracy': float(np.mean(correct[accepted])) if accepted.any() else None}


# Elige un umbral con validación cuando existe soporte suficiente de predicciones aceptadas.
def validation_threshold(probabilities, targets):
    # Ajustar solo con validación. El test queda reservado para el informe final.
    candidates = [decision_metrics(probabilities, targets, threshold) for threshold in [.85, .90, .95]]
    eligible = [m for m in candidates if m['accepted'] >= 3 and m['accepted_accuracy'] >= .9]
    return max(eligible, key=lambda m: m['coverage']) if eligible else candidates[-1]


# Filtra de forma causal los puntos visibles sin rellenar manos ausentes ni mezclar tomas.
def adaptive_landmarks(points):
    """Causal, scale-relative filter: suppress jitter, follow genuine movement.

    V7 only: older saved models keep their exact preprocessing. No rotations,
    reflections, side swaps or invented landmarks. A missing observation resets
    the filter for that point. Coefficients affect smoothing, never acceptance.
    """
    result = np.asarray(points, dtype=np.float32).copy()
    if result.ndim != 2 or result.shape[1] != FEATURE_DIM or not np.isfinite(result).all():
        raise ValueError('Secuencia inválida para filtrar.')
    for region_index, region in enumerate(regions(result)):
        original = region[..., :3].copy()
        present = np.any(original != 0, axis=-1)
        if region_index >= 2:
            scale = np.linalg.norm(original[:, 9] - original[:, 0], axis=-1)
        else:
            anchors = (11, 12) if region_index == 0 else (0, -1)
            scale = np.linalg.norm(original[:, anchors[0]] - original[:, anchors[1]], axis=-1)
        for t in range(1, len(result)):
            valid = present[t] & present[t-1]
            # Compare observations, not the lagging estimate; rapid turns and
            # small moving fingertips therefore do not become a static pose.
            speed = np.linalg.norm(original[t] - original[t-1], axis=-1)
            relative = speed / max(float(scale[t]), float(scale[t-1]), 1e-4)
            alpha = np.clip(.35 + 5. * relative, .35, 1.)[:, None]
            region[t, :, :3] = np.where(valid[:, None],
                alpha * original[t] + (1-alpha) * region[t-1, :, :3], original[t])
    return result


@_memo_by_content()
def smooth_landmarks(points):
    """Filtro causal leve: sin interpolar manos ausentes ni mezclar tomas."""
    result = np.asarray(points, dtype=np.float32).copy()
    for region in regions(result):
        original = region[..., :3].copy()
        present = np.any(original != 0, axis=-1)
        for t in range(1, len(result)):
            keep = present[t] & present[t-1]
            region[t, :, :3] = np.where(keep[:,None], .7*original[t] + .3*region[t-1,:,:3], original[t])
    return result


# Normaliza el rostro con referencias oculares suficientes para preservar su expresión local.
def normalize_face(body):
    from config import FACE_KEY_INDICES
    face = regions(body)[1]
    eyes = (33,263) if USE_FULL_FACE else (FACE_KEY_INDICES.index(33), FACE_KEY_INDICES.index(263))
    for frame in face:
        present=np.any(frame != 0,axis=1)
        scale=np.linalg.norm(frame[eyes[0],:2]-frame[eyes[1],:2])
        if present.all() and scale>.02:
            center=(frame[eyes[0]]+frame[eyes[1]])/2
            frame[:]=(frame-center)/scale


# Extrae el resumen temporal correspondiente a la versión guardada en el filtro.
def temporal_descriptor(points, preprocessing=STABLE_PREPROCESSING, descriptor_version=None):
    if descriptor_version == "trajectory-v2":
        from motion_features import trajectory_descriptor
        return trajectory_descriptor(points)
    if descriptor_version is not None:
        raise ValueError("Versión de trayectoria desconocida.")
    prepared=prepare_sequence(points,preprocessing)
    hands=prepared[:, FEATURE_DIM:FEATURE_DIM+126]
    if hands.shape[1] != 126:
        hands=local_hands(points)[:,:126]
    raw_regions = regions(prepared[:, :FEATURE_DIM])
    wrists = np.concatenate([raw_regions[-2][:,0,:], raw_regions[-1][:,0,:]], axis=1)
    hands = np.concatenate([hands, wrists], axis=1)
    chunks=[np.mean(chunk,axis=0) for chunk in np.array_split(hands,3)]
    velocity=np.diff(hands,axis=0)
    return np.concatenate(chunks+[np.std(hands,axis=0),np.mean(np.abs(velocity),axis=0)])


# Aprende referencias de trayectorias y ajusta límites con secuencias de validación.
def fit_temporal_guard(points, targets, validation, val_targets, descriptor_version=None):
    train=np.stack([temporal_descriptor(p, descriptor_version=descriptor_version) for p in points])
    val=np.stack([temporal_descriptor(p, descriptor_version=descriptor_version) for p in validation])
    classes=[]
    for label in sorted(np.unique(targets)):
        refs=representative_references(train[targets==label])
        distances=[nearest_distance(d,np.delete(refs,i,axis=0)) for i,d in enumerate(refs)]
        check=[nearest_distance(d,refs) for d in val[val_targets==label]]
        threshold=max(.04,float(np.quantile(distances,.95)),float(np.quantile(check,.95)) if check else 0)*1.1
        classes.append({'references':refs.tolist(),'max_distance':threshold})
    guard = {'preprocessing':STABLE_PREPROCESSING,'classes':classes,'descriptor_version':descriptor_version}
    if descriptor_version == 'trajectory-v2':
        from motion_features import fit_motion_profile
        moving = set(fit_motion_profile(points, targets)['moving_classes'])
        distances = np.array([[nearest_distance(d, item['references']) for item in classes] for d in val])
        for i,item in enumerate(classes):
            item['motion_required'] = i in moving
            if i not in moving:
                held = [temporal_descriptor(np.repeat(p[-1:], len(p), axis=0),
                                            descriptor_version=descriptor_version)
                        for p in points[targets == i]]
                item['held_references'] = representative_references(np.stack(held)).tolist()
            # Una postura quieta compite con el movimiento; una trayectoria
            # también debe distinguirse de otras trayectorias aprendidas.
            rivals = [j for j in range(len(classes)) if j != i and (i in moving or j in moving)]
            if not rivals: continue
            own=distances[:,i];rival=distances[:,rivals].min(axis=1)
            matches = val_targets == i if i in moving else ~np.isin(val_targets, list(moving))
            eligible=[]
            for ratio in (.8,.9,.98,1.1):
                accepted=(own<=item['max_distance']) & (own<=ratio*np.maximum(rival,1e-8))
                n=int(accepted.sum())
                if n>=3 and matches[accepted].mean()>=.95:
                    eligible.append((n,ratio))
            if eligible:
                item['rival_classes']=rivals
                item['motion_rival_ratio']=max(eligible)[1]
    return guard


# Compara la trayectoria con su clase y, si corresponde, con rivales de distinto movimiento.
def temporal_guard_score(points,predicted,guard,allow_held=True):
    if not guard: return 0.
    item=guard['classes'][int(predicted)]
    descriptor=temporal_descriptor(points,guard['preprocessing'],guard.get('descriptor_version'))
    own=nearest_distance(descriptor,item['references'])
    if allow_held and not item.get('motion_required', True) and item.get('held_references') is not None:
        # El descriptor guarda desplazamientos ordenados de muñeca y cinco puntas.
        # Una postura sostenida debe ser realmente quieta en ambas manos.
        blocks = descriptor.reshape(2, 391)
        displacement = blocks[:, :192].reshape(2,16,6,2)
        # La entrada a la postura puede ocupar la primera mitad de la ventana.
        # Comprobar la parte final y exigir una mano visible evita interpretar
        # como quietud los bloques vacíos del descriptor.
        visible = blocks[:, -1] >= .8
        if visible.any():
            tail = displacement[visible, 8:]
            extent = np.max(np.linalg.norm(np.ptp(tail, axis=1), axis=-1))
            if extent <= item.get('held_motion_limit', .12):
                # La forma ya pasó su control; comparar una postura inmóvil
                # contra la trayectoria de otra letra no distingue su identidad.
                return 0.
    score=own/max(item['max_distance'],1e-8)
    if item.get('rival_classes'):
        rival=min(nearest_distance(descriptor,guard['classes'][i]['references']) for i in item['rival_classes'])
        score=max(score,own/max(item['motion_rival_ratio']*rival,1e-8))
    return score


def _tail_is_still(descriptor, limit):
    """Muñeca y puntas casi inmóviles en la segunda mitad de la ventana."""
    descriptor = np.asarray(descriptor)
    if descriptor.size != 782:
        return False
    blocks = descriptor.reshape(2, 391)
    visible = blocks[:, -1] >= .8
    if not visible.any():
        return False
    tail = blocks[:, :192].reshape(2, 16, 6, 2)[visible, 8:]
    return float(np.max(np.linalg.norm(np.ptp(tail, axis=1), axis=-1))) <= limit


_STILL_FRACTION = {}


def still_reference_fraction(item):
    """Fracción de ejemplos aprendidos de la clase que terminan con la mano quieta."""
    key = id(item)
    if key not in _STILL_FRACTION:
        limit = item.get('held_motion_limit', .12)
        refs = item.get('references')
        refs = [] if refs is None else refs
        _STILL_FRACTION[key] = (float(np.mean([_tail_is_still(r, limit) for r in refs])) if len(refs) else 0., item)
    return _STILL_FRACTION[key][0]


def held_pose_parts(points, predicted, guard):
    """(distancia propia normalizada, ventana quieta, fracción quieta de la clase)."""
    item = guard['classes'][int(predicted)]
    descriptor = temporal_descriptor(points, guard['preprocessing'], guard.get('descriptor_version'))
    own = nearest_distance(descriptor, item['references']) / max(item['max_distance'], 1e-8)
    return own, _tail_is_still(descriptor, item.get('held_motion_limit', .12)), still_reference_fraction(item)


# Acepta la trayectoria solamente cuando su puntuación permanece dentro del límite calibrado.
def temporal_guard_accept(points,predicted,guard):
    return temporal_guard_score(points,predicted,guard) <= 1.


# Busca confianza y margen en validación respetando los filtros geométricos disponibles.
def calibrate_decision(probabilities, targets, allowed=None):
    candidates=[]
    for threshold in (.85,.90,.95):
        for margin in (.15,.20,.25):
            metrics=decision_metrics(probabilities,targets,threshold,margin,allowed)
            if metrics['accepted']>=3 and metrics['accepted_accuracy']>=.95:
                candidates.append(metrics)
    return max(candidates,key=lambda m:(m['coverage'],m['accepted_accuracy'],m['margin'])) if candidates else decision_metrics(probabilities,targets,.95,.25,allowed)


# Mide extensión de dedos y separación de puntas en unidades de palma.
@_memo_by_content()
def finger_geometry(points):
    """30 scalars: extension of each finger and pairwise fingertip separation.

    Distances use palm units; extension uses endpoint / bone-chain length.
    Translation/scale invariant, no handedness swap or orientation removal from
    the original channels. Missing hands remain zero. Shared train/inference.
    """
    output = []
    tips = [4, 8, 12, 16, 20]
    for hand in regions(np.asarray(points, dtype=np.float32))[-2:]:
        scale = np.linalg.norm(hand[..., 9, :] - hand[..., 0, :], axis=-1)
        present = scale > 1e-4
        features = []
        for tip in tips:
            chain = hand[..., [0, tip-3, tip-2, tip-1, tip], :]
            length = np.linalg.norm(np.diff(chain, axis=-2), axis=-1).sum(axis=-1)
            extension = np.linalg.norm(hand[..., tip, :] - hand[..., 0, :], axis=-1)
            features.append(extension / np.maximum(length, 1e-4))
        for i, tip in enumerate(tips):
            for other in tips[i+1:]:
                distance = np.linalg.norm(hand[..., tip, :] - hand[..., other, :], axis=-1)
                features.append(distance / np.maximum(scale, 1e-4))
        output.append(np.where(present[..., None], np.stack(features, axis=-1), 0))
    return np.concatenate(output, axis=-1).astype(np.float32)


# Extrae ángulos, orientación, velocidades y relaciones entre manos preservando su lateralidad.
def _hand_pose_features(hand):
    def unit(v):
        return v/np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-5)
    palm = np.linalg.norm(hand[:,9]-hand[:,0],axis=-1)
    present = palm > 1e-4
    local = (hand-hand[:,:1])/np.maximum(palm[:,None,None],1e-4)
    bends = []
    for base in (1,5,9,13,17):
        chain = hand[:,[0,base,base+1,base+2,base+3]]
        bones = unit(np.diff(chain,axis=1))
        bends.extend([np.sum(bones[:,j]*bones[:,j+1],axis=-1) for j in range(3)])
    tips = local[:,[4,8,12,16,20]]
    up = unit(local[:,9]); across = unit(local[:,5]-local[:,17]); normal = unit(np.cross(across,up))
    descriptor = np.concatenate([np.stack(bends,axis=-1),np.linalg.norm(tips,axis=-1),up,across,normal],axis=-1)
    return np.where(present[:,None],descriptor,0), tips, present


@_memo_by_content()
def articulation_motion(points):
    """86 channels. Retain orientation and handedness; never align/reflect palms.

    Each hand: 15 bend cosines, 5 tip/palm distances, 9 palm basis components,
    2 body-relative wrist velocities, 10 local fingertip velocities. Then the
    2D inter-hand vector and face position. MediaPipe hand Z origins differ:
    cross-hand and body relationships deliberately use XY only.
    """
    raw=np.asarray(points,dtype=np.float32)
    body=normalize_sequence(raw)
    raw_hands=regions(raw)[-2:];body_hands=regions(body)[-2:]
    output=[];presence=[]
    # Calcula diferencias temporales solo entre observaciones consecutivas donde la mano está presente.
    def velocity(v, present):
        delta=np.zeros_like(v)
        delta[1:]=np.where((present[1:]&present[:-1])[:,None],v[1:]-v[:-1],0)
        return delta
    for hand,relative in zip(raw_hands,body_hands):
        pose_features,tips,present = _hand_pose_features(hand)
        presence.append(present)
        descriptor=np.concatenate([pose_features,
                                   velocity(relative[:,0,:2],present),velocity(tips[:,:,:2].reshape(len(raw),10),present)],axis=-1)
        output.append(np.where(present[:,None],descriptor,0))
    together=presence[0]&presence[1]
    output.append(np.where(together[:,None],body_hands[1][:,0,:2]-body_hands[0][:,0,:2],0))
    face=regions(body)[1]
    valid=np.any(face!=0,axis=(1,2))
    output.append(np.where(valid[:,None],np.mean(face[:,:,:2],axis=1),0))
    return np.nan_to_num(np.concatenate(output,axis=-1)).astype(np.float32)


# Añade perturbaciones pequeñas y correlacionadas en unidades de palma para simular ruido de seguimiento.
def augment_articulation(points, targets, seed=42):
    """Small temporally correlated noise in palm units; preserve finger shape."""
    rng=np.random.default_rng(seed);output=[points.copy()]
    for _ in range(2):
        varied=points.copy()
        for sequence in varied:
            for index,region in enumerate(regions(sequence)):
                present=np.any(region[...,:3]!=0,axis=-1)
                scale=float(np.median(np.linalg.norm(region[:,9,:3]-region[:,0,:3],axis=-1))) if index>=2 else .2
                noise=rng.normal(0,max(scale,1e-4)*.003,region[...,:3].shape).astype(np.float32)
                for t in range(1,len(noise)):noise[t]=.7*noise[t-1]+.3*noise[t]
                region[...,:3]=np.where(present[...,None],region[...,:3]+noise,0)
        output.append(varied)
    return np.concatenate(output),np.concatenate([targets]*3)


# Selecciona un conjunto acotado y reproducible de referencias representativas para limitar el coste en vivo.
def representative_references(references, limit=64):
    """Bound guard inference cost; deterministic farthest-point coverage."""
    refs=np.asarray(references)
    if len(refs)<=limit:return refs
    selected=[int(np.argmin(np.sum((refs-np.median(refs,axis=0))**2,axis=1)))]
    distances=np.full(len(refs),np.inf)
    for _ in range(limit-1):
        distances=np.minimum(distances,np.mean((refs-refs[selected[-1]])**2,axis=1))
        distances[selected]=-1
        selected.append(int(np.argmax(distances)))
    return refs[selected]


# Combina distancia, velocidad y ruido de seguimiento sobre puntos crudos sin aumentar el volumen habitual de variantes.
def augment_robust(points, targets, seed=42):
    """Three variants, same training volume as other strategies.

    Warp time without reversal, scale the whole signer about the shoulders,
    then add palm-scaled correlated tracking noise. Raw landmarks are the sole
    source of all derived features. Never clip fingers or synthesize missing hands.
    """
    from motion_features import augment_timing
    raw = np.asarray(points, dtype=np.float32)
    varied, labels = augment_timing(raw, targets)
    rng = np.random.default_rng(seed)
    for sequence in varied[len(raw):]:
        pose = regions(sequence)[0]
        good = np.all(pose[:, [11, 12], 3] >= .4, axis=1)
        center = np.median(pose[good][:, [11, 12], :2].mean(axis=1), axis=0) if good.any() else np.array([.5, .5])
        scale = rng.uniform(.72, 1.12)
        # If zoom would remove visible landmarks, keep the original scale.
        for region in regions(sequence):
            present = np.any(region[..., :3] != 0, axis=-1)
            xy = (region[..., :2] - center) * scale + center
            if np.any((xy[present] < 0) | (xy[present] > 1)):
                scale = min(scale, 1.)
        for region in regions(sequence):
            present = np.any(region[..., :3] != 0, axis=-1)
            region[..., :2] = np.where(present[..., None], (region[..., :2] - center) * scale + center, 0)
            region[..., 2] = np.where(present, region[..., 2] * scale, 0)
        # Use just one noisy copy per variation; do not multiply training size.
        noisy, _ = augment_articulation(sequence[None], np.array([0]), seed=int(rng.integers(2**31)))
        sequence[:] = noisy[1]
    return varied, labels
