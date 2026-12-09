"""Selección de tomas reales de entrenamiento como base de generación."""
import hashlib
import json

import numpy as np

from recognition_features import prepare_sequence
from recognition_analysis import temperature_probabilities
from posture_vote import apply_vote
from synthetic_dataset import digest
from sign_languages import model_dir
from web_dataset import dataset_dir, inventory, load_sequence

# Una seña (letra, palabra u oración) con al menos estas tomas reales aparece
# para generar sintéticas aunque todavía no esté en el modelo activo.
SEED_MIN_SAMPLES = 40


def seed_options(metadata, language=None):
    """Señas para generar: primero las del modelo (por precisión de validación) y
    después las que ya tienen suficientes tomas reales pero aún no se entrenan."""
    metadata = metadata or {'labels': []}
    rows = {row['id']: row for row in metadata.get('validation_by_class', [])}
    options = []
    for label in metadata['labels']:
        row = rows.get(label['id'], {})
        precision = row.get('accepted_precision')
        if precision is None:
            precision = row.get('precision')
        options.append({'id': label['id'], 'text': label['text'],
                        'precision': precision, 'accepted': row.get('accepted', 0),
                        'support': row.get('support', 0), 'in_model': True})
    options.sort(key=lambda row: row['precision'] if row['precision'] is not None else -1, reverse=True)
    if language:
        known = {row['id'] for row in options}
        extra = [{'id': item['id'], 'text': item['text'], 'precision': None, 'accepted': 0, 'support': 0,
                  'samples': item['samples'], 'in_model': False}
                 for item in inventory(language)
                 if item['id'] not in known and item['id'] != 'espacio' and item['samples'] >= SEED_MIN_SAMPLES]
        options += sorted(extra, key=lambda row: -row['samples'])
    return options


def _reserved_fingerprints(language):
    """Huellas de tomas ya reservadas para validación o prueba (nunca se usan como base)."""
    path = model_dir(language) / 'evaluation_split.json'
    try:
        stored = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    return {h for h, role in stored.get('samples', {}).items() if role != 'train'}


def representative_seed(language, label_id, reserved_extra=()):
    """Toma más representativa de una seña sin modelo: manos visibles en casi todos
    los cuadros y la más parecida, en promedio, al resto de sus tomas (medoide).

    Excluye las tomas reservadas para evaluar. Si al entrenar la toma elegida
    queda en validación o prueba, sus sintéticas se descartan automáticamente
    (``select_for_training``), así que no hay fuga hacia la evaluación.
    """
    reserved = _reserved_fingerprints(language) | set(reserved_extra)
    candidates = []
    paths = sorted((dataset_dir(language) / label_id).glob('*.npz'))
    if len(paths) > 256:
        # Subconjunto distribuido y determinista para limitar memoria en datasets grandes.
        paths = [paths[int(i)] for i in np.linspace(0,len(paths)-1,256,dtype=int)]
    for path in paths:
        try:
            sequence = load_sequence(path)
        except (OSError, ValueError, KeyError):
            continue
        if hashlib.sha256(sequence.tobytes()).hexdigest() in reserved:
            continue
        visible = np.mean(np.any(sequence[:, 366:492] != 0, axis=1))
        candidates.append((visible, path, sequence))
    if not candidates:
        raise ValueError('No hay tomas reales disponibles para esta seña.')
    best_visibility = max(c[0] for c in candidates)
    candidates = [c for c in candidates if c[0] >= min(.9, best_visibility)]
    features = np.stack([prepare_sequence(c[2]).reshape(len(c[2]), -1)[::3].ravel() for c in candidates])
    features = (features - features.mean(0)) / (features.std(0) + 1e-6)
    # Matriz N×N, sin el tensor N×N×características que agotaba RAM.
    norms = np.sum(features*features, axis=1)
    distances = np.sqrt(np.maximum(0, (norms[:,None]+norms[None,:]-2*(features@features.T))/features.shape[1]))
    mean_distance = distances.mean(1)
    index = int(np.argmin(mean_distance))
    # «Puntuación» comparable para la interfaz: 1 = la más central posible.
    score = float(np.clip(1 - (mean_distance[index] - mean_distance.min()) /
                          (mean_distance.max() - mean_distance.min() + 1e-9), 0, 1)) if len(candidates) > 1 else 1.
    return score, candidates[index][1], candidates[index][2]


def seed_probabilities(model, metadata, sequences):
    features = np.stack([prepare_sequence(x, metadata.get('preprocessing')) for x in sequences])
    probabilities = temperature_probabilities(model(features, training=False).numpy(),
                                               metadata.get('temperature', 1.))
    return apply_vote(features, probabilities, metadata.get('posture_vote'))


def select_seed(language, label_id, bundle):
    """Busca la mejor toma sin derivar datos de validación, calibración o prueba."""
    model, metadata = bundle if bundle else (None, None)
    options = {row['id']: row for row in seed_options(metadata, language)}
    if label_id not in options:
        raise ValueError(f'Elige una seña del modelo activo o con al menos {SEED_MIN_SAMPLES} tomas reales.')
    if not options[label_id]['in_model']:
        return representative_seed(language, label_id)
    splits = metadata.get('split_hashes') or {}
    training = set(splits.get('train') or [])
    reserved = set(h for name, hashes in splits.items() if name != 'train' for h in hashes)
    eligible = training - reserved
    if not eligible:
        raise ValueError('El modelo no registra tomas de entrenamiento disponibles para generar.')
    target = next(i for i, row in enumerate(metadata['labels']) if row['id'] == label_id)
    best = None
    batch = []

    def evaluate():
        nonlocal best
        probabilities = seed_probabilities(model, metadata, [sequence for _, sequence in batch])
        for (path, sequence), prediction in zip(batch, probabilities):
            confidence = float(prediction[target])
            if np.isfinite(confidence) and (best is None or confidence > best[0]):
                best = (confidence, path, sequence)
        batch.clear()

    for path in sorted((dataset_dir(language) / label_id).glob('*.npz')):
        try:
            sequence = load_sequence(path)
            if digest(sequence) not in eligible:
                continue
        except (OSError, ValueError, KeyError):
            continue
        batch.append((path, sequence))
        if len(batch) == 16:
            evaluate()
    if batch:
        evaluate()
    if best is None:
        raise ValueError('No hay tomas reales de entrenamiento disponibles para esta seña.')
    return best
