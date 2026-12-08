"""Train letters and conversational signs without recycling historical test clips.

This is an exploratory experiment: new classes with too few recording sessions
use a frozen clip partition. Original provenance and independent ledgers remain
untouched. Low-support classes are included but must not be advertised as proven.
The normal application's 30-recording activation gate remains in force.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import uuid
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np

WORDS = ('Hola', 'Me llamo', 'Mucho gusto', 'Buenos días', 'Buenas tardes',
         'Adiós', 'Yo', 'Tú', 'Bien', 'Mal', '¿Cómo te llamas?', 'Gracias',
         'Sí', 'No', '¿Cómo estás?', 'Hola, ¿cómo estás?', 'Te quiero')
ROLES = ('train', 'validation', 'test')


def unrolled_core(core):
    """Equivalent fixed-window recurrence, avoiding TF's while-loop gradient."""
    import tensorflow as tf
    def unroll(value):
        if isinstance(value, dict):
            if value.get('class_name') == 'LSTM':
                value['config']['unroll'] = True
            for child in value.values():
                unroll(child)
        elif isinstance(value, list):
            for child in value:
                unroll(child)
    config = core.get_config()
    unroll(config)
    compatible = tf.keras.Sequential.from_config(config)
    compatible.set_weights(core.get_weights())
    # Sequence adapters trace batches with unknown dimensions. Enforce the
    # actual capture contract inside the graph before entering an unrolled RNN.
    frames, width = core.input_shape[1:]
    return tf.keras.Sequential([
        tf.keras.layers.Input((frames, width)),
        tf.keras.layers.Reshape((frames, width)),
        *compatible.layers,
    ], name=core.name)


def frozen_clip_split(y, fingerprints, historical, experiment, seed=42):
    """Extend a hash ledger; never move an already assigned recording."""
    mapping = dict(historical)
    for fingerprint, role in experiment.items():
        if fingerprint in mapping and mapping[fingerprint] != role:
            raise ValueError('El experimento contradice una reserva histórica.')
        mapping[fingerprint] = role
    if any(role not in ROLES for role in mapping.values()):
        raise ValueError('Rol de evaluación inválido.')
    if len(set(fingerprints)) != len(fingerprints):
        raise ValueError('Quita las tomas duplicadas antes de separar.')
    for label in np.unique(y):
        indices = np.flatnonzero(y == label)
        if len(indices) < 3:
            raise ValueError('Cada clase necesita tres tomas únicas como mínimo.')
        free = sorted((fingerprints[i] for i in indices if fingerprints[i] not in mapping))
        np.random.default_rng(seed).shuffle(free)
        counts = {role: sum(mapping.get(fingerprints[i]) == role for i in indices) for role in ROLES}
        target = max(1, round(.15 * len(indices)))
        # Cover every role before balancing; historical assignments are immutable.
        for role in ROLES:
            if not counts[role]:
                if not free:
                    raise ValueError('La reserva histórica no cubre todos los roles. No se modifica.')
                mapping[free.pop()] = role
                counts[role] += 1
        for role in ('validation', 'test'):
            while counts[role] < target and free:
                mapping[free.pop()] = role
                counts[role] += 1
        mapping.update({fingerprint: 'train' for fingerprint in free})
    parts = tuple(np.array([i for i, h in enumerate(fingerprints) if mapping[h] == role], int) for role in ROLES)
    assert sum(map(len, parts)) == len(y)
    assert all(not set(parts[a]) & set(parts[b]) for a, b in ((0, 1), (0, 2), (1, 2)))
    return parts, mapping


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--epochs', type=int, default=40)
    parser.add_argument('--strategy', choices=('torso', 'adaptive', 'robust'), default='adaptive')
    parser.add_argument('--synthetic-ratio', type=float, default=.75)
    parser.add_argument('--warm-start', type=Path, help='Explicit checkpoint from the same ordered 44-class experiment.')
    args = parser.parse_args()
    import web_train
    import model as architecture
    import tensorflow as tf
    from sign_languages import labels_for, model_dir
    vocabulary = labels_for('lsm')
    desired = set(WORDS) | set('ABCDEFGHIJKLMNÑOPQRSTUVWXYZ')
    labels = [r['id'] for r in vocabulary if r['text'] in desired]
    absent = desired - {r['text'] for r in vocabulary if r['id'] in labels}
    if absent:
        raise ValueError(f'Falta vocabulario: {sorted(absent)}')
    directory = model_dir('lsm')
    historical = json.loads((directory / 'evaluation_split.json').read_text())['samples']
    ledger = directory / 'joint_conversation_split.json'
    previous = json.loads(ledger.read_text())['samples'] if ledger.exists() else {}
    original_provenance = web_train.training_provenance
    original_calibration = web_train.calibration_split
    original_builder = architecture.build_web_model

    def compatible_builder(num_classes, **kwargs):
        core = original_builder(num_classes, **kwargs)
        # Fixed 30-frame windows allow an equivalent unrolled LSTM. This avoids
        # TF 2.15's intermittent empty-gradient shape in the recurrent while loop.
        compatible = unrolled_core(core)
        if args.warm_start:
            source = tf.keras.models.load_model(args.warm_start, compile=False, safe_mode=True)
            if source.output_shape[-1] != num_classes or source.input_shape[-1] != kwargs['input_dim']:
                raise ValueError('Checkpoint incompatible con las clases/características del experimento.')
            compatible.set_weights(source.get_layer('Sign_Web_Compact').get_weights())
            print('Pesos recuperados:', str(args.warm_start), flush=True)
        return compatible

    def provenance(language, raw, targets, selected):
        _, info = original_provenance(language, raw, targets, selected)
        groups = np.array(['clip:' + hashlib.sha256(row.tobytes()).hexdigest() for row in raw])
        info.update(split_unit='clip', session_independent=False, person_independent=False,
                    note='Exploratorio por tomas: reserva histórica inmutable; las clases nuevas pueden compartir sesión o persona. No demuestra generalización a personas nuevas.')
        return groups, info

    def split(targets, groups, path, seed=42, fingerprints=None, label_names=None):
        parts, mapping = frozen_clip_split(targets, fingerprints, historical, previous, seed)
        web_train.write_json(ledger, {'version': 1, 'protocol': 'frozen-historical-plus-clip-extension', 'samples': mapping})
        print('Partición:', {role: len(indices) for role, indices in zip(ROLES, parts)}, flush=True)
        return parts

    def calibration(targets, groups, validation, path, fingerprints=None):
        return original_calibration(targets, groups, validation,
                                    directory / 'joint_conversation_calibration.json', fingerprints)

    job = uuid.uuid4().hex
    (ROOT / 'web_data/cache/joint-conversation-job.txt').write_text(job)
    print('Trabajo:', job, 'Clases:', len(labels), flush=True)
    with patch.object(web_train, 'MIN_SAMPLES', 3), patch.object(web_train, 'training_provenance', provenance), \
         patch.object(web_train, 'persistent_split', split), patch.object(web_train, 'calibration_split', calibration), \
         patch.object(architecture, 'build_web_model', compatible_builder):
        web_train.train_language('lsm', args.epochs, job, labels, args.strategy, False, 'mixed', args.synthetic_ratio)


if __name__ == '__main__':
    main()
