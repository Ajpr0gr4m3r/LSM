"""Reproduce a current-recordings-only refit without activating any model.

Former train+validation become an experimental fitting pool. Selection uses
grouped out-of-fold predictions; original test recordings never enter fitting.
This is an iterative benchmark, not a fresh independent test after prior work.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from class_accuracy_target import assess


def summarize(y, pred, labels):
    from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, recall_score
    ids = np.arange(len(labels))
    recall = recall_score(y, pred, labels=ids, average=None, zero_division=0)
    return {
        'accuracy': float(accuracy_score(y, pred)),
        'macro_f1': float(f1_score(y, pred, labels=ids, average='macro', zero_division=0)),
        'confusion_matrix': confusion_matrix(y, pred, labels=ids).tolist(),
        'by_class': [dict(id=label['id'], text=label['text'], recall=float(value),
                          support=int(np.sum(y == i)))
                     for i, (label, value) in enumerate(zip(labels, recall))],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', default='lsm')
    parser.add_argument('--version', required=True, help='Immutable split manifest to benchmark')
    parser.add_argument('--json', required=True, type=Path)
    parser.add_argument('--trees', type=int, default=384)
    args = parser.parse_args()
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.model_selection import StratifiedGroupKFold
    from geometry_expert import features
    from recognition_features import prepare_sequence
    from sign_languages import model_dir
    from tools.improve_geometry import read_rows
    from tools.research_hand_representation import planar_bone_summary
    from web_dataset import dataset_dir, load_sequence, sequence_metadata, validate_identifier

    validate_identifier(args.version)
    if not 1 <= args.trees <= 512:
        parser.error('--trees debe estar entre 1 y 512')
    metadata = json.loads((model_dir(args.language) / args.version / 'metadata.json').read_text())
    splits = metadata['split_hashes']
    if any(set(splits[a]) & set(splits[b]) for a, b in
           [('train', 'validation'), ('train', 'test'), ('validation', 'test')]):
        raise ValueError('Los conjuntos de origen comparten tomas.')

    def encode(raw):
        prepared = np.stack([prepare_sequence(row, metadata['preprocessing']) for row in raw])
        return np.c_[features(prepared), np.stack([planar_bone_summary(row) for row in raw])]

    train, yt = read_rows(metadata, 'train', args.language)
    validation, yv = read_rows(metadata, 'validation', args.language)
    pool = np.concatenate([train, validation])
    y = np.r_[yt, yv]
    hashes = [hashlib.sha256(row.tobytes()).hexdigest() for row in pool]
    lookup = {}
    for path in dataset_dir(args.language).glob('*/*.npz'):
        digest = hashlib.sha256(load_sequence(path).tobytes()).hexdigest()
        if digest in splits['train'] or digest in splits['validation']:
            lookup[digest] = sequence_metadata(path).get('session_id') or 'legacy:' + digest
    groups = np.array([lookup[digest] for digest in hashes])
    x = encode(pool)
    del pool, train, validation
    folds = list(StratifiedGroupKFold(n_splits=2, shuffle=True, random_state=42)
                 .split(x, y, groups))
    for fit, held in folds:
        if set(groups[fit]) & set(groups[held]) or len(np.unique(y[fit])) != len(metadata['labels']):
            raise ValueError('La partición agrupada no permite evaluar todas las clases.')

    def estimator(leaf):
        return ExtraTreesClassifier(n_estimators=args.trees, min_samples_leaf=leaf,
                                    max_features=.25, class_weight='balanced',
                                    n_jobs=2, random_state=42)

    trials = []
    for leaf in (1, 3):
        pred = np.full(len(y), -1)
        for fit, held in folds:
            pred[held] = estimator(leaf).fit(x[fit], y[fit]).predict(x[held])
        scores = summarize(y, pred, metadata['labels'])
        recalls = np.array([row['recall'] for row in scores['by_class']])
        rank = [float(recalls.min()), -float(np.maximum(.82 - recalls, 0).sum()), scores['macro_f1']]
        trials.append(dict(leaf=leaf, rank=rank, evaluation=scores))
        print(f'OOF leaf={leaf}: {scores["accuracy"]:.3%}; mínimo={recalls.min():.3%}', flush=True)
    selected = max(trials, key=lambda row: row['rank'])
    model = estimator(selected['leaf']).fit(x, y)
    raw_test, target = read_rows(metadata, 'test', args.language)
    evaluation = summarize(target, model.predict(encode(raw_test)), metadata['labels'])
    report = dict(protocol=__doc__, version=args.version, training_samples=len(y),
                  test_samples=len(target), test_used_for_fitting=False, activated=False,
                  trials=trials, selected_leaf=selected['leaf'], evaluation=evaluation,
                  target=assess(metadata['labels'], evaluation))
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print('OBJETIVO ALCANZADO EN BENCHMARK' if report['target']['all_classes_pass']
          else 'OBJETIVO PENDIENTE: ' + ', '.join(report['target']['failing']))
    return 0 if report['target']['all_classes_pass'] else 1


if __name__ == '__main__':
    sys.exit(main())
