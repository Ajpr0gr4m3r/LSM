"""Prepare and start an exploratory basic-conversation model.

Run with --start to train. Uses existing complete recordings and 250 synthetic
variants per expression. Evaluation is by distinct clip, with shared sessions
explicitly reported. Frozen session-based evaluation ledgers are preserved.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np

WORDS = ('Hola', 'Me llamo', 'Mucho gusto', 'Buenos días', 'Buenas tardes',
         'Adiós', 'Yo', 'Tú', 'Bien', 'Mal', '¿Cómo te llamas?')


def prepare():
    from sign_languages import labels_for, dataset_dir, register_label, WEB_DATA
    from web_dataset import load_sequence, save_sequence, sequence_metadata
    from synthetic_dataset import digest, save_synthetic, synthetic_dir, read_synthetic
    from synthetic_generator import generate, sample_id

    source_labels = {r['text']: r for r in labels_for('lsm')}
    labels = []
    summary = []
    for word in WORDS:
        target = register_label('lsm_frases', word)
        labels.append(target['id'])
        unique = {}
        for path in sorted((dataset_dir('lsm') / source_labels[word]['id']).glob('*.npz')):
            raw = load_sequence(path)
            unique.setdefault(digest(raw), (raw, sequence_metadata(path), path.name))
        if len(unique) < 30:
            raise ValueError(f'{word} solo tiene {len(unique)} tomas únicas.')
        items = sorted(unique.items())
        # Match the exploratory clip partition used by this command.
        rng = np.random.default_rng(42)
        order = rng.permutation(len(items))
        cutoff = max(1, round(len(items) * .15))
        fit = set(order[2 * cutoff:])
        for h, (raw, meta, name) in items:
            save_sequence('lsm_frases', target['id'], raw, sample_id=h[:32],
                          metadata={**meta, 'copied_from_profile': 'lsm',
                                    'source_label': source_labels[word]['id'], 'source_file': name})
        # Add variations only from this experiment's fitting clips.
        selected = [(h, unique[h]) for i, (h, _) in enumerate(items) if i in fit]
        generated = 0
        for attempt in range(len(selected) * 5):
            if generated >= 250:
                break
            i = attempt % len(selected)
            h, (raw, _, name) = selected[i]
            amount = (250 // len(selected) + int(i < 250 % len(selected))) if attempt < len(selected) else min(10, 250 - generated)
            if not amount:
                continue
            result = generate(raw, amount, 'conservador', seed=928177 + attempt * 9973,
                              label_text=word, scenarios=True, max_attempts_factor=12)
            for points, params in zip(result.samples, result.params):
                identifier = sample_id(h, params, 'conservador')
                file = save_synthetic('lsm_frases', target['id'], points, {
                    'origin': 'dataset', 'file': name, 'source_digest': h,
                    'label_text': word, 'level': 'conservador', 'seed': params.seed,
                    'transform': params.summary(), 'scenario': params.scenario,
                    'review': 'automatic', 'batch': 'basic-conversation-250'},
                    sample_id=identifier)
                _, meta = read_synthetic(synthetic_dir('lsm_frases') / target['id'] / file)
                assert meta['label'] == target['id']
                generated += 1
        if generated != 250:
            raise ValueError(f'{word}: {generated}/250 variantes; revisa las tomas.')
        summary.append({'text': word, 'real_unique': len(unique), 'generated': generated})
        print(summary[-1], flush=True)
    output = WEB_DATA / 'cache' / 'basic-conversation.json'
    output.write_text(json.dumps({'labels': labels, 'summary': summary}, ensure_ascii=False))
    return labels


def start(labels):
    import web_train
    from sign_languages import model_dir

    original_provenance = web_train.training_provenance
    original_read = web_train.read_dataset

    def read(language, minimum, ids):
        raw, y, vocabulary = original_read(language, minimum, ids)
        order = sorted(range(len(raw)), key=lambda i: (int(y[i]), hashlib.sha256(raw[i].tobytes()).hexdigest()))
        return raw[order], y[order], vocabulary

    def provenance(language, raw, y, vocabulary):
        _, info = original_provenance(language, raw, y, vocabulary)
        groups = np.array(['clip:' + hashlib.sha256(row.tobytes()).hexdigest() for row in raw])
        info.update(note='Evaluación exploratoria por tomas. Las sesiones y personas pueden compartirse entre conjuntos.',
                    evaluation_unit='clip', session_independent=False, person_independent=False)
        return groups, info

    def split(y, groups, path, seed=42, fingerprints=None, label_names=None):
        # Deterministic clip split. Persist separately from independent ledgers.
        parts = [[], [], []]
        for label in sorted(set(y.tolist())):
            indices = np.random.default_rng(seed).permutation(np.flatnonzero(y == label))
            n = max(1, round(len(indices) * .15))
            for part, items in zip(parts, (indices[2*n:], indices[n:2*n], indices[:n])):
                part.extend(items.tolist())
        output = model_dir('lsm_frases') / 'basic_clip_split.json'
        output.parent.mkdir(exist_ok=True, parents=True)
        output.write_text(json.dumps({'protocol': 'exploratory-shared-session',
            'samples': {str(fingerprints[i]): role for role, indices in
                        zip(('train', 'validation', 'test'), parts) for i in indices}}))
        return tuple(np.array(p, dtype=int) for p in parts)

    web_train.read_dataset = read
    web_train.training_provenance = provenance
    web_train.persistent_split = split
    job = uuid.uuid4().hex
    (ROOT / 'web_data/cache/basic-conversation-job.txt').write_text(job)
    print('Entrenamiento', job, flush=True)
    web_train.train_language('lsm_frases', 8, job, labels, 'torso', False, 'mixed', 3.)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', action='store_true')
    args = parser.parse_args()
    labels = prepare()
    if args.start:
        start(labels)
