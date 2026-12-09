"""Matemáticas en LSM: inventario, fuentes, datos generados y modelo de números.

Flujo (cada paso se puede correr por separado; nada corre en el hilo de la cámara):

  python math_lsm.py --inventario   1. Qué señas de matemáticas hay en el catálogo, el
                                       dataset, el modelo general y el de números.
  python math_lsm.py --fuentes      2. Catálogo de ≥ MIN_SEARCH_ITEMS señas con sus fuentes
                                       (web_data/vocabulary/matematicas_lsm.json). Se armó con
                                       búsquedas en internet; NO describe cómo se hace ninguna
                                       seña: dice dónde consultarla y si ya hay tomas grabadas.
  python math_lsm.py --generar      3. GENERATED_SAMPLES variaciones de las tomas REALES de
                                       entrenamiento (nunca de validación ni de prueba).
  python math_lsm.py --entrenar     4. Clasificador de forma de manos en ciclos de
                                       TRAINING_CYCLE_SIZE épocas, con parada temprana, un
                                       punto de control por ciclo y umbrales calibrados.
  python math_lsm.py --comparar     Entrena con y sin las variaciones generadas y activa el
                                       que mejor sale en validación (la prueba solo se reporta).

Por qué un modelo aparte: las señas de números del dataset son posturas estáticas de manos
(sin cuerpo ni cara) y varias formas coinciden con letras del alfabeto (p. ej. «Dos» y «V»).
Mezclarlas con el modelo general empeoraría los dos. Este modelo solo se usa mientras un
ejercicio de Matemáticas espera una respuesta con señas.

Regla anti-alucinación: si la lectura no supera el umbral y el margen calibrados con tomas
reales de validación, la respuesta es «Seña no encontrada»; nunca el número más parecido.

Funciona igual en Windows, macOS y Linux: solo usa pathlib, UTF-8 explícito y el mismo
intérprete de Python (sys.executable) cuando el servidor lo lanza en segundo plano.
"""
from __future__ import annotations

import argparse
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import unicodedata
import uuid

import numpy as np

# ── Parámetros editables ──────────────────────────────────────────────────────
MIN_SEARCH_ITEMS = 30          # Mínimo de señas de matemáticas en el catálogo de fuentes.
GENERATED_SAMPLES = 250        # Variaciones generadas por corrida de --generar.
TRAINING_CYCLE_SIZE = 100      # Épocas por ciclo de entrenamiento.
MAX_CYCLES = 3                 # Ciclos como máximo; se detiene antes si la validación no mejora.
PATIENCE = 15                  # Épocas sin mejorar la validación antes de cortar un ciclo.
CYCLE_LR_DECAY = .3            # Cada ciclo nuevo continúa con la tasa de aprendizaje × este factor.
MIN_REAL_SAMPLES = 10          # Tomas reales mínimas para que una seña entre al modelo.
TARGET_PRECISION = .95         # Precisión mínima en validación para aceptar una lectura.
DISTANCE_PERCENTILE = 90       # Forma desconocida si queda más lejos de los ejemplos reales de
                               # entrenamiento que este percentil de las tomas de validación.
                               # Medido: 80 → acepta 88 % de números reales y 2.8 % de otras señas;
                               # 90 → 92 % y 9.8 %; 95 → 94 % y 17.9 %; 99 → 100 % y 47 %.
STABLE_FRAMES = 4              # Lecturas seguidas iguales para confirmar un número.
READ_FRAMES = 5                # Cuadros recientes (con manos) que se combinan en cada lectura.
RELEASE_SECONDS = .8           # Sin manos este tiempo = el gesto terminó (se puede repetir el número).
SPLIT = (.6, .2, .2)           # Entrenamiento / validación / prueba (solo tomas reales).
SEED = 7
LANGUAGE = 'lsm'
# Señas de número que lee el modelo. Según el artículo del dataset (Rodríguez et al., 2025,
# Electronics 14(7):1423) del 1 al 8 son señas estáticas de UNA mano, con la otra en reposo a
# la altura de la cintura; 9 y 10 llevan movimiento y una postura fija no basta para leerlas.
NUMBER_WORDS = ('Uno', 'Dos', 'Tres', 'Cuatro', 'Cinco', 'Seis', 'Siete', 'Ocho')
MOVEMENT_NUMBERS = ('Nueve', 'Diez')      # Necesitan un modelo con movimiento: no se leen aquí.
RAISED_LIMIT = 1.0             # Con hombros visibles, la mano que señala debe estar a menos de
                               # este número de anchos de hombros por debajo de ellos (no en reposo).

# Variaciones: cuánto puede moverse una toma sin dejar de ser la misma seña.
VARY_ROTATION_DEG = 12         # Giro de cada mano en el plano de la imagen.
VARY_SCALE = .10               # Distancia a la cámara (±10 %).
VARY_SHIFT = .04               # Desplazamiento en la imagen (fracción del ancho/alto).
VARY_JITTER = .015             # Temblor por punto, en fracción del tamaño de la palma.
COHERENCE_FINGER = .12         # Cambio máximo de la extensión de un dedo (en palmas).
COHERENCE_BONE = .08           # Cambio máximo relativo de la longitud de un hueso (los que se ven
                               # más cortos que ¼ de palma, por escorzo, se miden en palmas).

ROOT = Path(__file__).resolve().parent
CATALOG_PATH = ROOT / 'web_data' / 'vocabulary' / 'matematicas_lsm.json'
MODEL_ROOT = ROOT / 'models' / 'lsm_matematicas'
SYNTHETIC_ROOT = ROOT / 'web_data' / 'synthetic' / 'matematicas'   # no se sube a GitHub
LOG_PATH = ROOT / 'web_data' / 'jobs' / 'matematicas.log'

HANDS = (366, 429)             # Inicio de la mano izquierda y derecha en el vector de 492.
FINGERS = ((4, 3, 2), (8, 6, 5), (12, 10, 9), (16, 14, 13), (20, 18, 17))   # punta, PIP, MCP
TIP_PAIRS = ((4, 8), (8, 12), (12, 16), (16, 20), (4, 20))
BONES = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (9, 10), (10, 11), (11, 12),
         (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20))
FEATURES = 21 * 2 * 2 + 15 + 5 + 1
STD_FLOOR, CLIP = .05, 8.      # Normalización: desviación mínima y recorte (evita valores extremos).


def key(text):
    text = unicodedata.normalize('NFD', str(text).lower())
    return ''.join(c for c in text if unicodedata.category(c) != 'Mn').strip('¿?¡! .')


# ── Características: forma de las manos (solo x, y; sin cuerpo ni cara) ──────
def _local(hand, side):
    """Mano respecto a la muñeca, en palmas; la izquierda reflejada para verse como derecha."""
    local = hand[:, :2] - hand[0, :2]
    local = local / max(float(np.linalg.norm(local[9])), 1e-4)
    if side == 0:
        local[:, 0] = -local[:, 0]
    return local


def _hand_vector(local):
    """Forma de una mano: puntos (girados a «dedos arriba» y sin girar), extensión y
    curvatura de cada dedo, distancias entre puntas y el giro de la mano."""
    angle = float(np.arctan2(local[9, 0], -local[9, 1]))   # 0 = dedos hacia arriba
    c, s = np.cos(-angle), np.sin(-angle)
    upright = local @ np.array([[c, -s], [s, c]], np.float32).T
    fingers = []
    for tip, pip, mcp in FINGERS:
        a, b = local[pip] - local[mcp], local[tip] - local[pip]
        fingers += [np.linalg.norm(local[tip]), np.linalg.norm(local[tip] - local[mcp]),
                    float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-6))]
    tips = [np.linalg.norm(local[i] - local[j]) for i, j in TIP_PAIRS]
    return np.concatenate([upright.reshape(-1), local.reshape(-1), fingers, tips, [angle]]).astype(np.float32)


def signing_hand(frame):
    """(lado, puntos) de la mano que señala: la más alta de la imagen; la otra está en reposo.

    Si el cuerpo es visible y la mano está a la altura de la cintura, no hay seña (None):
    así una mano en reposo no se lee como «Cinco».
    """
    frame = np.asarray(frame, np.float32)
    hands = [(side, frame[start:start + 63].reshape(21, 3)) for side, start in enumerate(HANDS)
             if np.any(frame[start:start + 63] != 0)]
    if not hands:
        return None
    side, hand = min(hands, key=lambda item: item[1][0, 1])
    pose = frame[:132].reshape(33, 4)
    left, right = pose[11], pose[12]
    if left[3] > .5 and right[3] > .5:
        width = float(np.linalg.norm(left[:2] - right[:2]))
        if width > 1e-3 and hand[0, 1] > (left[1] + right[1]) / 2 + RAISED_LIMIT * width:
            return None
    return side, hand


def frame_features(frame):
    """FEATURES valores de la mano que señala, o None si no hay una mano levantada.

    La mano izquierda se refleja para verse como derecha: la lectura es igual para
    diestros y zurdos, y con la cámara en espejo o sin espejo.
    """
    chosen = signing_hand(frame)
    return None if chosen is None else _hand_vector(_local(chosen[1], chosen[0]))


def take_features(points):
    """Una toma = la mediana de sus cuadros con manos (las tomas de números son estáticas)."""
    rows = [f for f in (frame_features(frame) for frame in points) if f is not None]
    return np.median(np.stack(rows), axis=0) if rows else None


# ── 1. Inventario ─────────────────────────────────────────────────────────────
def catalog():
    return json.loads(CATALOG_PATH.read_text(encoding='utf-8'))


def summary():
    """Datos del modelo de números para la interfaz, sin cargar TensorFlow."""
    try:
        version = json.loads((MODEL_ROOT / 'current.json').read_text(encoding='utf-8')).get('version', '')
        directory = MODEL_ROOT / version
        if not (directory / 'model.keras').is_file():
            return None
        metadata = json.loads((directory / 'metadata.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return {k: metadata.get(k) for k in ('version', 'labels', 'policy', 'test', 'otras_senas', 'data', 'history', 'created_at')}


def inventory(language=LANGUAGE):
    """Por seña del catálogo: tomas reales, y si está en el modelo general o en el de números."""
    from web_dataset import stored_sample_counts
    counts = {key(r['text']): r for r in stored_sample_counts(language)}
    try:
        from web_app import model_metadata
        active = model_metadata(language)
    except Exception:                       # sin modelo general válido: se reporta como vacío
        active = None
    in_model = {key(l['text']) for l in active[1]['labels']} if active else set()
    math = summary()
    in_math = {key(l['text']) for l in math['labels']} if math else set()
    rows = []
    for item in catalog()['señas']:
        row = counts.get(key(item['glosa']))
        rows.append({'glosa': item['glosa'], 'categoria': item['categoria'],
                     'tomas_reales': row['samples'] if row else 0, 'id': row['id'] if row else None,
                     'modelo_general': key(item['glosa']) in in_model,
                     'modelo_matematicas': key(item['glosa']) in in_math})
    return rows


# ── Datos reales y partición fija ────────────────────────────────────────────
def real_takes(language=LANGUAGE, words=NUMBER_WORDS):
    """Etiquetas con ≥ MIN_REAL_SAMPLES tomas reales y sus tomas como (huella, puntos)."""
    from web_dataset import stored_sample_counts
    from sign_languages import dataset_dir
    rows = {key(r['text']): r for r in stored_sample_counts(language)}
    labels, takes = [], []
    for word in words:
        row = rows.get(key(word))
        if not row or row['samples'] < MIN_REAL_SAMPLES:
            continue
        loaded = []
        for path in sorted((dataset_dir(language) / row['id']).glob('*.npz')):
            with np.load(path, allow_pickle=False) as data:
                points = np.asarray(data['points'], np.float32)
            loaded.append((hashlib.sha256(points.tobytes()).hexdigest(), points))
        labels.append({'id': row['id'], 'text': row['text']})
        takes.append(loaded)
    return labels, takes


def fixed_split(labels, takes):
    """Partición persistente por toma: una toma nunca cambia de papel entre corridas.

    Las tomas nuevas (p. ej. grabadas por el equipo) se reparten sin mover las anteriores.
    """
    path = MODEL_ROOT / 'split.json'
    saved = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    rng = np.random.default_rng(SEED)
    for items in takes:
        new = [h for h, _ in items if h not in saved]
        rng.shuffle(new)
        cut1, cut2 = int(round(len(new) * SPLIT[0])), int(round(len(new) * (SPLIT[0] + SPLIT[1])))
        for i, h in enumerate(new):
            saved[h] = 'train' if i < cut1 else 'validation' if i < cut2 else 'test'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved, indent=0), encoding='utf-8')
    return saved


# ── 3. Generación de variaciones (solo desde tomas de entrenamiento) ──────────
def mirror(frame):
    """Espejo horizontal: cambia de lado las manos (diestros/zurdos, cámara en espejo)."""
    out = np.asarray(frame, np.float32).copy()
    left, right = out[366:429].reshape(21, 3).copy(), out[429:492].reshape(21, 3).copy()
    for hand in (left, right):
        present = np.any(hand != 0, axis=1)
        hand[present, 0] = 1 - hand[present, 0]
    out[366:429], out[429:492] = right.reshape(-1), left.reshape(-1)
    return out


def vary(points, rng):
    """Una variación: giro, escala y desplazamiento de cada mano como cuerpo rígido,
    temblor leve por punto y, la mitad de las veces, espejo.

    Los dedos conservan su forma (lo que distingue un número); coherent() lo comprueba.
    """
    out = np.asarray(points, np.float32).copy()
    angle = np.deg2rad(rng.uniform(-VARY_ROTATION_DEG, VARY_ROTATION_DEG))
    scale = rng.uniform(1 - VARY_SCALE, 1 + VARY_SCALE)
    shift = rng.uniform(-VARY_SHIFT, VARY_SHIFT, 2)
    rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]], np.float32)
    for start in HANDS:
        hand = out[:, start:start + 63].reshape(len(out), 21, 3)
        present = np.any(hand != 0, axis=2)
        if not present.any():
            continue
        wrist = hand[:, :1, :2]
        palm = float(np.linalg.norm(hand[:, 9, :2] - hand[:, 0, :2], axis=1).mean())
        xy = (hand[:, :, :2] - wrist) @ rotation.T * scale + wrist + shift
        xy += rng.normal(0, VARY_JITTER * max(palm, 1e-3), xy.shape)
        hand[:, :, :2] = np.where(present[..., None], xy, 0)
        hand[:, :, 2] = np.where(present, hand[:, :, 2] * scale, 0)
        out[:, start:start + 63] = hand.reshape(len(out), 63)
    if rng.random() < .5:
        out = np.stack([mirror(f) for f in out])
    return out


def _profile(points):
    """Extensión de cada dedo y longitud relativa de cada hueso, por mano (ordenadas)."""
    frame = np.median(np.asarray(points, np.float32), axis=0)
    hands = []
    for side, start in enumerate(HANDS):
        hand = frame[start:start + 63].reshape(21, 3)
        if not np.any(hand != 0):
            continue
        local = _local(hand, side)
        fingers = np.array([np.linalg.norm(local[tip]) for tip, _, _ in FINGERS])
        bones = np.array([np.linalg.norm(local[a] - local[b]) for a, b in BONES])
        hands.append((fingers.mean(), fingers, bones))
    hands.sort(key=lambda item: item[0])
    return [(f, b) for _, f, b in hands]


def coherent(source, variant):
    """Coherencia geométrica y anatómica: mismas manos, mismos dedos extendidos/doblados
    y huesos de la misma longitud relativa que la toma real de origen."""
    a, b = _profile(source), _profile(variant)
    if len(a) != len(b):
        return False

    def same(pairs):
        return all(np.max(np.abs(fa - fb)) <= COHERENCE_FINGER
                   and np.max(np.abs(bb - ba) / np.maximum(ba, .25)) <= COHERENCE_BONE
                   for (fa, ba), (fb, bb) in pairs)
    # Con dos manos igual de abiertas («Cinco») el orden puede invertirse: vale cualquiera.
    return same(zip(a, b)) or (len(a) == 2 and same(zip(a, b[::-1])))


def generate(total=GENERATED_SAMPLES, language=LANGUAGE, seed=SEED, log=print):
    """Reemplaza las variaciones anteriores por `total` nuevas, repartidas por igual."""
    labels, takes = real_takes(language)
    if not labels:
        raise SystemExit('No hay señas de matemáticas con tomas reales suficientes para generar variaciones.')
    split = fixed_split(labels, takes)
    if SYNTHETIC_ROOT.exists():
        shutil.rmtree(SYNTHETIC_ROOT)
    rng = np.random.default_rng(seed)
    made, rejected = 0, 0
    for index, (label, items) in enumerate(zip(labels, takes)):
        quota = total // len(labels) + (1 if index < total % len(labels) else 0)
        train = [(h, p) for h, p in items if split[h] == 'train']
        folder = SYNTHETIC_ROOT / label['id']
        folder.mkdir(parents=True, exist_ok=True)
        for _ in range(quota * 10):
            if not quota:
                break
            source_index = int(rng.integers(len(train)))
            source_hash, source = train[source_index]
            candidate = vary(source, rng)
            if not coherent(source, candidate):
                rejected += 1
                continue
            # La huella de la toma de origen permite auditar que nada sale de validación/prueba.
            np.savez_compressed(folder / f'{uuid.uuid4().hex}.npz', points=candidate,
                                metadata=json.dumps({'synthetic': True, 'source': 'math_lsm.vary', 'label': label['id'],
                                                     'from_split': 'train', 'source_sha256': source_hash}))
            quota -= 1
            made += 1
    result = {'generadas': made, 'descartadas_por_incoherentes': rejected, 'señas': [l['text'] for l in labels]}
    log(f'Variaciones: {made} generadas, {rejected} descartadas por no conservar la forma de la mano.')
    return result


def synthetic_takes(labels, split):
    out = []
    for label in labels:
        items = []
        for path in sorted((SYNTHETIC_ROOT / label['id']).glob('*.npz')):
            with np.load(path, allow_pickle=False) as data:
                info = json.loads(str(data['metadata']))
                # Defensa extra: solo variaciones de tomas que siguen en entrenamiento.
                if info.get('from_split') == 'train' and split.get(info.get('source_sha256')) == 'train':
                    items.append(np.asarray(data['points'], np.float32))
        out.append(items)
    return out


# ── 4. Entrenamiento en ciclos ───────────────────────────────────────────────
def nearest_distance(x, reference):
    """Distancia de cada fila de x al ejemplo real de entrenamiento más cercano."""
    x = np.atleast_2d(np.asarray(x, np.float32))
    reference = np.asarray(reference, np.float32)
    squared = (x ** 2).sum(1)[:, None] + (reference ** 2).sum(1)[None] - 2 * x @ reference.T
    return np.sqrt(np.maximum(squared.min(axis=1), 0))


def calibrate(probabilities, targets, distances, limit):
    """Umbral de confianza y margen con precisión ≥ TARGET_PRECISION y máxima cobertura
    (las formas más lejanas que `limit` ya cuentan como no encontradas)."""
    best = {'threshold': .99, 'margin': .5, 'coverage': 0., 'precision': None, 'distance': limit}
    order = np.sort(probabilities, axis=1)
    top, second = order[:, -1], order[:, -2]
    predicted = probabilities.argmax(axis=1)
    known = distances <= limit
    for threshold in np.arange(.5, .995, .01):
        for margin in (.1, .2, .3, .4, .5):
            accepted = known & (top >= threshold) & (top - second >= margin)
            if accepted.sum() < max(3, .2 * len(targets)):
                continue
            precision = float(np.mean(predicted[accepted] == targets[accepted]))
            coverage = float(accepted.mean())
            if precision >= TARGET_PRECISION and coverage > best['coverage']:
                best = {'threshold': round(float(threshold), 3), 'margin': margin, 'distance': limit,
                        'coverage': round(coverage, 4), 'precision': round(precision, 4)}
    return best


def _evaluate(probabilities, targets, policy, labels, distances):
    order = np.sort(probabilities, axis=1)
    accepted = ((distances <= policy['distance']) & (order[:, -1] >= policy['threshold'])
                & (order[:, -1] - order[:, -2] >= policy['margin']))
    predicted = probabilities.argmax(axis=1)
    per_label = {}
    for index, label in enumerate(labels):
        mask = targets == index
        per_label[label['text']] = {'tomas': int(mask.sum()), 'aciertos': int(np.sum(predicted[mask] == index)),
                                    'confirmadas_bien': int(np.sum(accepted[mask] & (predicted[mask] == index))),
                                    'no_encontrada': int(np.sum(~accepted[mask]))}
    return {'tomas': int(len(targets)), 'exactitud': round(float(np.mean(predicted == targets)), 4),
            'aceptadas': int(accepted.sum()), 'cobertura': round(float(accepted.mean()), 4),
            'exactitud_aceptadas': round(float(np.mean(predicted[accepted] == targets[accepted])), 4) if accepted.any() else None,
            'falsas_aceptadas': int(np.sum(accepted & (predicted != targets))), 'por_seña': per_label}


def _fit(x_train, y_train, x_val, y_val, classes, cycles, cycle_size, directory, log):
    import tensorflow as tf
    tf.keras.utils.set_random_seed(SEED)
    model = tf.keras.Sequential([
        tf.keras.layers.Input((FEATURES,)),
        tf.keras.layers.Dense(128, activation='relu', kernel_regularizer=tf.keras.regularizers.l2(1e-4)),
        tf.keras.layers.Dropout(.3),
        tf.keras.layers.Dense(64, activation='relu', kernel_regularizer=tf.keras.regularizers.l2(1e-4)),
        tf.keras.layers.Dropout(.2),
        tf.keras.layers.Dense(classes, activation='softmax')])
    rate = 1e-3
    history, best_loss, epoch = [], np.inf, 0
    for cycle in range(1, cycles + 1):
        model.compile(optimizer=tf.keras.optimizers.Adam(rate), loss='sparse_categorical_crossentropy', metrics=['accuracy'])
        stop = tf.keras.callbacks.EarlyStopping(monitor='val_loss', patience=PATIENCE, restore_best_weights=True)
        result = model.fit(x_train, y_train, validation_data=(x_val, y_val), epochs=epoch + cycle_size,
                           initial_epoch=epoch, batch_size=32, verbose=0, callbacks=[stop])
        ran = len(result.history['loss'])
        epoch += ran
        best = int(np.argmin(result.history['val_loss']))
        cycle_loss = float(result.history['val_loss'][best])
        row = {'ciclo': cycle, 'epocas_totales': epoch, 'epocas_del_ciclo': ran, 'tasa_aprendizaje': round(rate, 7),
               'perdida_entrenamiento': round(float(result.history['loss'][best]), 4),
               'exactitud_entrenamiento': round(float(result.history['accuracy'][best]), 4),
               'perdida_validacion': round(cycle_loss, 4),
               'exactitud_validacion': round(float(result.history['val_accuracy'][best]), 4),
               'parada_temprana': ran < cycle_size}
        history.append(row)
        if directory:
            model.save(directory / f'ciclo_{cycle}.keras')
        log(f"Ciclo {cycle}: {ran} épocas (total {epoch}) · pérdida entr. {row['perdida_entrenamiento']} / val. "
            f"{row['perdida_validacion']} · exactitud entr. {row['exactitud_entrenamiento']} / val. {row['exactitud_validacion']}")
        if cycle_loss >= best_loss - 1e-3:
            log('La validación ya no mejora: se detienen los ciclos para no sobreajustar.')
            break
        best_loss = cycle_loss
        rate *= CYCLE_LR_DECAY
    return model, history


def train(cycles=MAX_CYCLES, cycle_size=TRAINING_CYCLE_SIZE, language=LANGUAGE, use_synthetic=True, activate=True, log=print):
    labels, takes = real_takes(language)
    if len(labels) < 2:
        raise SystemExit('Se necesitan al menos 2 señas de matemáticas con tomas reales.')
    split = fixed_split(labels, takes)

    def collect(role):
        x, y = [], []
        for index, items in enumerate(takes):
            for h, points in items:
                features = take_features(points)
                if split[h] == role and features is not None:
                    x.append(features); y.append(index)
        return np.asarray(x, np.float32).reshape(-1, FEATURES), np.asarray(y, int)

    x_train, y_train = collect('train')
    x_val, y_val = collect('validation')
    x_test, y_test = collect('test')
    synthetic = synthetic_takes(labels, split) if use_synthetic else [[] for _ in labels]
    synthetic_count = sum(len(s) for s in synthetic)
    if synthetic_count:
        rows = [(take_features(p), i) for i, items in enumerate(synthetic) for p in items]
        x_train = np.concatenate([x_train, np.stack([f for f, _ in rows if f is not None])])
        y_train = np.concatenate([y_train, [i for f, i in rows if f is not None]])
    log(f'Tomas: {len(y_train)} de entrenamiento ({synthetic_count} generadas) · {len(y_val)} de validación y '
        f'{len(y_test)} de prueba (solo reales).')
    mean, std = x_train.mean(axis=0), np.maximum(x_train.std(axis=0), STD_FLOOR)
    norm = lambda x: np.clip((x - mean) / std, -CLIP, CLIP)
    reference = norm(x_train[:len(y_train) - synthetic_count])       # solo tomas reales
    version = uuid.uuid4().hex
    directory = MODEL_ROOT / version
    directory.mkdir(parents=True)
    model, history = _fit(norm(x_train), y_train, norm(x_val), y_val, len(labels), cycles, cycle_size, directory, log)
    model.save(directory / 'model.keras')
    np.savez_compressed(directory / 'reference.npz', features=reference.astype(np.float16))
    val_probs = model.predict(norm(x_val), verbose=0)
    val_distance = nearest_distance(norm(x_val), reference)
    limit = round(float(np.percentile(val_distance, DISTANCE_PERCENTILE)), 3)
    policy = calibrate(val_probs, y_val, val_distance, limit)
    validation = _evaluate(val_probs, y_val, policy, labels, val_distance)
    test = _evaluate(model.predict(norm(x_test), verbose=0), y_test, policy, labels,
                     nearest_distance(norm(x_test), reference))
    log(f"Umbral calibrado: confianza ≥ {policy['threshold']}, margen ≥ {policy['margin']} y distancia ≤ {policy['distance']} "
        f"(precisión en validación {policy['precision']}, cobertura {policy['coverage']}).")
    log(f"Prueba (tomas reales nunca vistas): exactitud {test['exactitud']} · confirmadas {test['aceptadas']} de "
        f"{test['tomas']} · confirmadas mal {test['falsas_aceptadas']}.")
    bundle = {'layers': [(layer.get_weights(), layer.activation.__name__) for layer in model.layers if layer.get_weights()],
              'metadata': {'labels': labels, 'policy': policy}, 'mean': mean, 'std': std, 'reference': reference}
    unknown = out_of_vocabulary(bundle, language)
    log(f"Otras señas del dataset (no números): {unknown['confirmadas']} de {unknown['tomas']} tomas confirmaron "
        f"un número por error ({unknown['tasa']:.1%}).")
    metadata = {'version': version, 'language': language, 'labels': labels, 'features': 'math-signing-hand-v1',
                'mean': mean.tolist(), 'std': std.tolist(), 'clip': CLIP, 'policy': policy, 'stable_frames': STABLE_FRAMES,
                'history': history, 'validation': validation, 'test': test, 'otras_senas': unknown,
                'created_at': time.strftime('%Y-%m-%dT%H:%M:%S'),
                'data': {'reales_entrenamiento': int(len(y_train) - synthetic_count), 'reales_validacion': int(len(y_val)),
                         'reales_prueba': int(len(y_test)), 'generadas_en_entrenamiento': synthetic_count,
                         'nota': ('Validación y prueba solo con tomas reales. Las tomas públicas no identifican '
                                  'persona ni sesión, así que la partición es por toma y el resultado puede ser '
                                  'optimista: confirmar en vivo con tomas propias.')}}
    (directory / 'metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=1), encoding='utf-8')
    if activate:
        (MODEL_ROOT / 'current.json').write_text(json.dumps({'version': version}), encoding='utf-8')
        _CACHE.clear()
    return metadata


def out_of_vocabulary(bundle, language=LANGUAGE, per_label=8):
    """Anti-alucinación: tomas reales de OTRAS señas (no números) leídas como en vivo, cuadro
    a cuadro. Cuenta cuántas terminan confirmando un número por error."""
    from web_dataset import stored_sample_counts
    from sign_languages import dataset_dir
    skip = {key(w) for w in NUMBER_WORDS + MOVEMENT_NUMBERS}
    total, wrong, offenders = 0, 0, {}
    for row in stored_sample_counts(language):
        if key(row['text']) in skip or not row['samples']:
            continue
        for path in sorted((dataset_dir(language) / row['id']).glob('*.npz'))[:per_label]:
            with np.load(path, allow_pickle=False) as data:
                points = np.asarray(data['points'], np.float32)
            reading, confirmed = MathReading(), None
            for index, frame in enumerate(points):
                step = reading.step(frame, True, None, index / 10, bundle)
                confirmed = confirmed or step.get('confirmed')
            total += 1
            if confirmed:
                wrong += 1
                name = f"{row['text']} → {confirmed['text']}"
                offenders[name] = offenders.get(name, 0) + 1
    worst = dict(sorted(offenders.items(), key=lambda item: -item[1])[:12])
    return {'tomas': total, 'confirmadas': wrong, 'tasa': round(wrong / max(total, 1), 4), 'principales': worst}


def compare(cycles=MAX_CYCLES, cycle_size=TRAINING_CYCLE_SIZE, log=print):
    """Con y sin variaciones generadas; se activa el mejor en VALIDACIÓN (la prueba solo se reporta)."""
    log('— Sin variaciones generadas —')
    real = train(cycles, cycle_size, use_synthetic=False, activate=False, log=log)
    log('— Con variaciones generadas —')
    mixed = train(cycles, cycle_size, use_synthetic=True, activate=False, log=log)
    score = lambda m: (m['policy']['coverage'], m['validation']['exactitud'])
    chosen = mixed if score(mixed) >= score(real) else real
    (MODEL_ROOT / 'current.json').write_text(json.dumps({'version': chosen['version']}), encoding='utf-8')
    # La versión que perdió nunca estuvo activa: se borra para no acumular modelos.
    shutil.rmtree(MODEL_ROOT / (real if chosen is mixed else mixed)['version'], ignore_errors=True)
    _CACHE.clear()
    log(f"Activado: {'con' if chosen is mixed else 'sin'} variaciones (elegido por validación).")
    return {'sin_generadas': real['test'], 'con_generadas': mixed['test'], 'activado': chosen['version']}


# ── Lectura en vivo (la usa el servidor) ─────────────────────────────────────
_CACHE = {}


def load_model():
    """Pesos como matrices de NumPy: la lectura cuesta < 1 ms y no toca TensorFlow."""
    info = summary()
    if not info:
        return None
    if _CACHE.get('version') == info['version']:
        return _CACHE['bundle']
    import tensorflow as tf
    directory = MODEL_ROOT / info['version']
    metadata = json.loads((directory / 'metadata.json').read_text(encoding='utf-8'))
    model = tf.keras.models.load_model(directory / 'model.keras', compile=False)
    layers = [(layer.get_weights(), layer.activation.__name__) for layer in model.layers
              if isinstance(layer, tf.keras.layers.Dense)]
    with np.load(directory / 'reference.npz', allow_pickle=False) as data:
        reference = np.asarray(data['features'], np.float32)
    bundle = {'layers': layers, 'metadata': metadata, 'reference': reference,
              'mean': np.asarray(metadata['mean'], np.float32), 'std': np.asarray(metadata['std'], np.float32)}
    _CACHE.update(version=info['version'], bundle=bundle)
    return bundle


def normalize(features, bundle):
    return np.clip((np.asarray(features, np.float32) - bundle['mean']) / bundle['std'], -CLIP, CLIP)


def probabilities(features, bundle):
    x = normalize(features, bundle)
    for (weights, bias), activation in bundle['layers']:
        x = x @ weights + bias
        if activation == 'relu':
            x = np.maximum(x, 0)
        elif activation == 'softmax':
            x = np.exp(x - x.max())
            x = x / x.sum()
    return x


def read(features, bundle):
    """(etiqueta, confianza, más_parecida, motivo). etiqueta None = «Seña no encontrada».

    Tres filtros, todos calibrados con tomas reales de validación:
      · forma conocida: no más lejos de los ejemplos reales que DISTANCE_PERCENTILE;
      · confianza ≥ umbral;  · ventaja sobre el segundo número ≥ margen.
    """
    probs = probabilities(features, bundle)
    order = np.argsort(probs)
    top = float(probs[order[-1]])
    second = float(probs[order[-2]]) if len(probs) > 1 else 0.
    policy = bundle['metadata']['policy']
    nearest = bundle['metadata']['labels'][int(order[-1])]
    if float(nearest_distance(normalize(features, bundle), bundle['reference'])[0]) > policy['distance']:
        return None, top, nearest, 'shape'
    if top < policy['threshold'] or top - second < policy['margin']:
        return None, top, nearest, 'ambiguous'
    return nearest, top, nearest, None


class MathReading:
    """Estado por cámara: confirma un número tras STABLE_FRAMES lecturas iguales y aceptadas."""

    def __init__(self):
        self.recent = deque(maxlen=READ_FRAMES)
        self.label = None
        self.count = 0
        self.confirmed = None
        self.last_hands = 0.

    def step(self, points, usable, quality_message, now, bundle):
        output = {'math': True, 'stability_required': STABLE_FRAMES, 'stability': 0}
        features = frame_features(points) if usable else None
        if features is None:
            if now - self.last_hands > RELEASE_SECONDS:
                # El gesto terminó: el mismo número se puede volver a contestar.
                self.recent.clear(); self.label = None; self.count = 0; self.confirmed = None
            output.update(phase='observing', rejection_code='capture_quality',
                          rejection_reason=(quality_message if not usable and quality_message else
                                            'Levanta la mano que hace el número a la altura del pecho.'))
            return output
        self.last_hands = now
        self.recent.append(features)
        output['buffer'] = len(self.recent)
        if len(self.recent) < 3:
            output['phase'] = 'observing'
            return output
        label, confidence, nearest, why = read(np.median(np.stack(self.recent), axis=0), bundle)
        output['confidence'] = confidence
        if label is None:
            self.count = max(0, self.count - 1)
            words = [l['text'].lower() for l in bundle['metadata']['labels']]
            output.update(phase='uncertain', candidate=None, proposed_candidate=nearest,
                          rejection_code='math_not_found',
                          rejection_reason=(f'Seña no encontrada entre los números que conozco ({words[0]} a {words[-1]}).'
                                            + (' La forma de la mano no se parece a ningún ejemplo.' if why == 'shape' else '')))
            return output
        if label['id'] == self.label:
            self.count += 1
        else:
            self.label, self.count = label['id'], 1
        output.update(candidate=label, phase='observing', stability=min(self.count, STABLE_FRAMES))
        if self.confirmed == label['id']:
            output['phase'] = 'held'
        elif self.count >= STABLE_FRAMES:
            self.confirmed = label['id']
            output.update(phase='confirmed', confirmed=label)
        return output


def log_to(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open('a', encoding='utf-8')

    def log(message):
        line = f"{time.strftime('%H:%M:%S')} {message}"
        print(line, flush=True)
        handle.write(line + '\n'); handle.flush()
    return log


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--inventario', action='store_true')
    parser.add_argument('--fuentes', action='store_true')
    parser.add_argument('--generar', type=int, nargs='?', const=GENERATED_SAMPLES)
    parser.add_argument('--entrenar', action='store_true')
    parser.add_argument('--comparar', action='store_true')
    parser.add_argument('--ciclos', type=int, default=MAX_CYCLES)
    parser.add_argument('--epocas-por-ciclo', type=int, default=TRAINING_CYCLE_SIZE)
    parser.add_argument('--semilla', type=int, default=SEED)
    parser.add_argument('--registro', help='Archivo donde también se escribe el avance (lo usa el servidor).')
    args = parser.parse_args()
    log = log_to(Path(args.registro)) if args.registro else print
    if args.inventario:
        rows = inventory()
        ready = [r for r in rows if r['tomas_reales'] >= MIN_REAL_SAMPLES]
        print(f'Catálogo: {len(rows)} señas · con ≥{MIN_REAL_SAMPLES} tomas reales: {len(ready)} · en el modelo general: '
              f'{sum(r["modelo_general"] for r in rows)} · en el modelo de matemáticas: {sum(r["modelo_matematicas"] for r in rows)}')
        for r in rows:
            print(f"  {r['glosa']:<16} {r['categoria']:<10} tomas {r['tomas_reales']:>3}"
                  f"{'  · modelo general' if r['modelo_general'] else ''}{'  · modelo de matemáticas' if r['modelo_matematicas'] else ''}")
    if args.fuentes:
        data = catalog()
        print(f"{len(data['señas'])} señas (mínimo {MIN_SEARCH_ITEMS}) · {len(data['fuentes'])} fuentes")
        for source in data['fuentes']:
            print(f"  [{source['id']}] {source['titulo']} — {source['url']}")
    if args.generar:
        generate(args.generar, seed=args.semilla, log=log)
    if args.comparar:
        print(json.dumps(compare(args.ciclos, args.epocas_por_ciclo, log=log), ensure_ascii=False))
    elif args.entrenar:
        metadata = train(args.ciclos, args.epocas_por_ciclo, log=log)
        log(f"Modelo de números activo: {metadata['version']}")


if __name__ == '__main__':
    os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '2')
    main()
