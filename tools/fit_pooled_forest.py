"""Experto geométrico (bosque) con todas las sesiones fuera de prueba y con planos.

Base: una red entrenada con tools/train_pooled.py (entrenamiento + validación juntos).
1. El bosque usa las características de geometry_expert.features + planar_bone_summary
   (direcciones de huesos en el plano de la imagen, sin profundidad).
2. Sus umbrales se eligen con predicciones fuera de pliegue AGRUPADAS POR SESIÓN: cada
   toma se predice con un bosque que no vio su sesión. Para cada seña se busca el umbral
   más bajo con el que el bosque acierta ≥ 97 % de las veces (al menos 5 casos); si no
   lo hay, el bosque no corrige esa seña.
3. El bosque final se entrena con todo y se evalúa UNA vez en la prueba reservada,
   junto con el modelo de referencia sobre las mismas tomas.

No activa nada. python tools/fit_pooled_forest.py --base <red> --reference <activo> --json salida.json
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

PRECISION = .97
MINIMUM = 5
THRESHOLDS = (.3, .35, .4, .45, .5, .55, .6, .7, .8, .9)
MARGINS = (.05, .1, .15, .2, .3)


def fit_reliable_gates(probabilities, targets):
    winners = probabilities.argmax(1)
    ordered = np.sort(probabilities, axis=1)
    confidence, margin = ordered[:, -1], ordered[:, -1] - ordered[:, -2]
    thresholds = np.full(probabilities.shape[1], 1.01)
    margins = np.full(probabilities.shape[1], 1.01)
    chosen = {}
    for c in range(probabilities.shape[1]):
        best = None
        for t in THRESHOLDS:
            for m in MARGINS:
                hit = (winners == c) & (confidence >= t) & (margin >= m)
                count = int(hit.sum())
                if count < MINIMUM:
                    continue
                precision = float(np.mean(targets[hit] == c))
                if precision >= PRECISION and (best is None or (count, t) > (best[0], best[1])):
                    best = (count, t, m, precision)
        if best:
            thresholds[c], margins[c] = best[1], best[2]
            chosen[c] = {'oof_cases': best[0], 'oof_precision': round(best[3], 4)}
    return thresholds.tolist(), margins.tolist(), chosen


def rows_by_hash(metadata, split, language, wanted=None):
    from tools.replay_recognition import load_split
    by_id = {row['id']: i for i, row in enumerate(metadata['labels'])}
    wanted = set(metadata['split_hashes'][split]) if wanted is None else set(wanted)
    seen, points, targets = set(), [], []
    for label, raw in load_split(metadata, split, language, 0):
        digest = hashlib.sha256(raw.tobytes()).hexdigest()
        if digest in seen or digest not in wanted or label['id'] not in by_id:
            continue
        seen.add(digest); points.append(raw); targets.append(by_id[label['id']])
    return np.stack(points), np.array(targets), seen


def load_bundle(directory):
    import tensorflow as tf
    from posture_vote import load_vote
    from studio_services import load_inference_model
    metadata = json.loads((directory / 'metadata.json').read_text(encoding='utf-8'))
    metadata['posture_vote'] = load_vote(metadata.get('posture_vote'), directory)
    for guard in ('hand_guard', 'temporal_guard'):
        for row in (metadata.get(guard) or {}).get('classes', []):
            row['references'] = np.asarray(row['references'], dtype=np.float32)
    model = load_inference_model(directory / 'model.keras')
    model.call = tf.function(model.call, reduce_retracing=True)
    return model, metadata


def predict(model, metadata, raw):
    from posture_vote import apply_vote
    from recognition_analysis import temperature_probabilities
    from recognition_features import prepare_sequence
    x = np.stack([prepare_sequence(row, metadata.get('preprocessing')) for row in raw])
    values = np.concatenate([model(x[i:i + 64], training=False).numpy() for i in range(0, len(x), 64)])
    return apply_vote(x, temperature_probabilities(values, metadata.get('temperature', 1.)),
                      metadata.get('posture_vote'), raw=raw), x


def decided(probabilities, targets, raw, metadata, policy):
    from recognition_analysis import evaluate
    from recognition_decision import batch_evidence, policy_allowed
    scores = batch_evidence(raw, probabilities, metadata)
    return evaluate(probabilities, targets, metadata['labels'], policy, policy_allowed(probabilities, policy, scores))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', default='lsm')
    parser.add_argument('--base', required=True)
    parser.add_argument('--reference', required=True)
    parser.add_argument('--json', type=Path, required=True)
    parser.add_argument('--trees', type=int, default=256)
    parser.add_argument('--save', action='store_true', help='Guardar el candidato (sin activarlo)')
    parser.add_argument('--gates', choices=('pooled', 'validation'), default='pooled',
                        help='pooled: bosque con entrenamiento+validación y umbrales fuera de pliegue. '
                             'validation: bosque solo con entrenamiento; corrige una seña solo si en '
                             'validación (otras sesiones) repara ≥ 3 casos sin perder ninguno '
                             '(como improve_geometry) y recalibra la política con validación.')
    args = parser.parse_args()
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.model_selection import StratifiedGroupKFold
    from geometry_expert import (PLANAR_FEATURE_VERSION, PLANAR_VOTE_VERSION, combine, export_forest,
                                 load_forest, planar_features, predict_forest)
    from sign_languages import model_dir
    from web_dataset import dataset_dir, load_sequence, sequence_metadata

    root = model_dir(args.language)
    model, metadata = load_bundle(root / args.base)
    if (metadata.get('posture_vote') or {}).get('version', '').startswith('forest-'):
        raise ValueError('La base debe ser una red sin experto geométrico.')
    pool_parts = [rows_by_hash(metadata, split, args.language)
                  for split in (('train', 'validation') if args.gates == 'pooled' else ('train',))]
    pool = np.concatenate([p[0] for p in pool_parts]); y = np.concatenate([p[1] for p in pool_parts])
    sessions = {}
    for path in dataset_dir(args.language).glob('*/*.npz'):
        try:
            digest = hashlib.sha256(load_sequence(path).tobytes()).hexdigest()
        except Exception:
            continue
        sessions[digest] = sequence_metadata(path).get('session_id') or 'legacy:' + digest
    groups = np.array([sessions.get(hashlib.sha256(row.tobytes()).hexdigest(), 'legacy') for row in pool])
    from recognition_features import prepare_sequence
    x_pool = planar_features(np.stack([prepare_sequence(row, metadata.get('preprocessing')) for row in pool]), pool)
    print(f'Grupo de ajuste: {len(y)} tomas, {len(set(groups))} sesiones; {x_pool.shape[1]} características.', flush=True)

    def forest():
        return ExtraTreesClassifier(n_estimators=args.trees, min_samples_leaf=1, max_features=.25,
                                    class_weight='balanced', n_jobs=2, random_state=42)
    policy = metadata['decision_policy']
    if args.gates == 'pooled':
        oof = np.zeros((len(y), len(metadata['labels'])), np.float32)
        for fit, held in StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=42).split(x_pool, y, groups):
            estimator = forest().fit(x_pool[fit], y[fit])
            part = np.zeros((len(held), len(metadata['labels'])), np.float32)
            part[:, estimator.classes_] = estimator.predict_proba(x_pool[held])
            oof[held] = part
        thresholds, margins, chosen = fit_reliable_gates(oof, y)
        oof_accuracy = float(np.mean(oof.argmax(1) == y))
        final = forest().fit(x_pool, y)
    else:
        from geometry_expert import fit_gates
        from recognition_decision import batch_evidence, calibrate_joint_policy
        final = forest().fit(x_pool, y)
        val_raw, val_y, _ = rows_by_hash(metadata, 'validation', args.language)
        net_val, x_val = predict(model, metadata, val_raw)
        expert_val = final.predict_proba(planar_features(x_val, val_raw))
        thresholds, margins = fit_gates(net_val, expert_val, val_y)
        fused_val = combine(net_val, expert_val, thresholds, margins)
        chosen = {c: {'validation_repairs': int(np.sum((net_val.argmax(1) != val_y) & (fused_val.argmax(1) == val_y)
                                                       & (val_y == c)))}
                  for c in range(len(thresholds)) if thresholds[c] < 1.01}
        oof_accuracy = float(np.mean(expert_val.argmax(1) == val_y))
        policy = calibrate_joint_policy(fused_val, val_y, batch_evidence(val_raw, fused_val, metadata),
                                        metadata.get('hand_guard'), motion_guard=metadata.get('temporal_guard'))
        print(f'Validación: red {np.mean(net_val.argmax(1) == val_y):.3f}, bosque {oof_accuracy:.3f}, '
              f'juntos {np.mean(fused_val.argmax(1) == val_y):.3f}.', flush=True)
    print(f'El bosque corrige {len(chosen)} de {len(thresholds)} señas.', flush=True)
    del pool, x_pool

    # Prueba reservada: la red base sola, la red + bosque, y el modelo de referencia.
    test_raw, test_y, test_hashes = rows_by_hash(metadata, 'test', args.language)
    net_test, x_test = predict(model, metadata, test_raw)
    expert_test = final.predict_proba(planar_features(x_test, test_raw))
    fused = combine(net_test, expert_test, thresholds, margins)
    base_eval = decided(net_test, test_y, test_raw, metadata, metadata['decision_policy'])
    fused_eval = decided(fused, test_y, test_raw, metadata, policy)
    ref_model, ref_meta = load_bundle(root / args.reference)
    ref_ids = {row['id']: i for i, row in enumerate(ref_meta['labels'])}
    keep = np.array([metadata['labels'][t]['id'] in ref_ids for t in test_y])
    ref_targets = np.array([ref_ids[metadata['labels'][t]['id']] for t in test_y[keep]])
    ref_probs, _ = predict(ref_model, ref_meta, test_raw[keep])
    ref_eval = decided(ref_probs, ref_targets, test_raw[keep], ref_meta, ref_meta['decision_policy'])
    report = {'base': args.base, 'reference': args.reference, 'test_samples': int(len(test_y)),
              'gate_mode': args.gates, 'oof_accuracy': oof_accuracy, 'gates': {
                  metadata['labels'][c]['text']: value for c, value in chosen.items()},
              'base_test': base_eval, 'candidate_test': fused_eval, 'reference_test': ref_eval,
              'forest_top1_test': float(np.mean(expert_test.argmax(1) == test_y))}
    for name in ('reference_test', 'base_test', 'candidate_test'):
        e = report[name]
        print(f"{name}: exactitud {e['accuracy']:.3f}, F1 {e['macro_f1']:.3f}, confirma {e['coverage']:.3f}, "
              f"confirmadas bien {e['accepted_accuracy']:.3f}, falsas {e['false_accept_rate']:.3f}", flush=True)
    if args.save:
        version = uuid.uuid4().hex
        directory = root / version
        directory.mkdir()
        artifact = directory / 'geometry_forest.npz'
        export_forest(final, artifact, PLANAR_FEATURE_VERSION)
        forest_arrays = load_forest(artifact, final.n_features_in_, len(metadata['labels']), PLANAR_FEATURE_VERSION)
        np.testing.assert_allclose(predict_forest(planar_features(x_test[:8], test_raw[:8]), forest_arrays),
                                   final.predict_proba(planar_features(x_test[:8], test_raw[:8])), atol=1e-6)
        original = json.loads((root / args.base / 'metadata.json').read_text(encoding='utf-8'))
        candidate = copy.deepcopy(original)
        candidate.update(
            created_at=datetime.now(timezone.utc).isoformat(), strategy='pooled-planar-forest',
            posture_vote={'version': PLANAR_VOTE_VERSION, 'feature_version': PLANAR_FEATURE_VERSION,
                          'feature_count': int(final.n_features_in_), 'class_count': len(metadata['labels']),
                          'thresholds': thresholds, 'margins': margins,
                          'sha256': hashlib.sha256(artifact.read_bytes()).hexdigest(),
                          'base_vote': original.get('posture_vote')},
            geometry_expert_training={'base_version': args.base, 'gate_mode': args.gates,
                                      'selection': ('grouped-by-session out-of-fold, '
                                                    f'precision >= {PRECISION}, >= {MINIMUM} cases') if args.gates == 'pooled'
                                      else 'train-only forest; validation >=3 repairs, zero losses (improve_geometry)',
                                      'gates': report['gates'],
                                      'oof_accuracy': report['oof_accuracy'], 'feature_version': PLANAR_FEATURE_VERSION},
            decision_policy=policy, decision_threshold=policy['threshold'], decision_margin=policy['margin'],
            test_evaluation=fused_eval, test_decisions=fused_eval, test_accuracy=fused_eval['accuracy'],
            report=fused_eval['report'], confusion_matrix=fused_eval['confusion_matrix'],
            auto_activate=False, activated=False,
            evaluation_note='Red con entrenamiento+validación juntos; bosque con umbrales fuera de pliegue por sesión; '
                            'prueba reservada del modelo de referencia, evaluada una vez.')
        shutil.copy2(root / args.base / 'model.keras', directory / 'model.keras')
        for extra in (root / args.base).glob('*.npz'):
            if extra.name != 'geometry_forest.npz':
                shutil.copy2(extra, directory / extra.name)
        (directory / 'metadata.json').write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding='utf-8')
        report['candidate'] = version
        print('Candidato guardado sin activar:', version, flush=True)
    args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
