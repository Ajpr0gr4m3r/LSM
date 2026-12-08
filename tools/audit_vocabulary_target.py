"""Audit EVERY catalog entry, including untrained and unevaluated signs.

Confidence is not accuracy. Missing classes and tiny test sets never constitute
evidence that the full vocabulary meets the requested recognition target.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def audit(vocabulary, counts, metadata, target=.85, minimum_test_samples=10):
    if not 0 < target <= 1 or minimum_test_samples < 1:
        raise ValueError('Meta o soporte mínimo inválidos.')
    evaluated = {row['id']: row for row in metadata.get('test_evaluation', {}).get('by_class', [])}
    rows = []
    for label in vocabulary:
        result = evaluated.get(label['id'], {})
        support = int(result.get('support', 0))
        reasons = []
        if not counts.get(label['id'], 0):
            reasons.append('sin_tomas_reales')
        if not result:
            reasons.append('sin_evaluacion_en_este_modelo')
        if support < minimum_test_samples:
            reasons.append('prueba_insuficiente')
        for metric in ('precision', 'recall', 'accepted_recall'):
            value = result.get(metric)
            if value is None or not isinstance(value, (int, float)) or not target <= value <= 1:
                reasons.append(metric + '_bajo_meta')
        rows.append({**label, 'recordings': counts.get(label['id'], 0),
                     'test_samples': support, 'precision': result.get('precision'),
                     'recall': result.get('recall'), 'accepted_recall': result.get('accepted_recall'),
                     'accepted_precision': result.get('accepted_precision'),
                     'passed': not reasons, 'reasons': reasons})
    return {'target': target, 'minimum_test_samples': minimum_test_samples,
            'all_catalog_passes': all(row['passed'] for row in rows) and bool(rows),
            'catalog_classes': len(rows), 'model_classes': len(metadata.get('labels', [])),
            'classes_passing': sum(row['passed'] for row in rows),
            'classes_without_recordings': sum(row['recordings'] == 0 for row in rows),
            'classes_without_evaluation': sum(row['test_samples'] == 0 for row in rows),
            'overall_accuracy': metadata.get('test_accuracy'), 'by_class': rows,
            'note': 'Resultados observados, no garantía. Se exige precisión, recall y recall confirmado por clase; las limitaciones de sesiones/personas de la evaluación original permanecen.',
            'provenance': metadata.get('provenance', {})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', default='lsm')
    parser.add_argument('--version', required=True)
    parser.add_argument('--target', type=float, default=.85)
    parser.add_argument('--minimum-test-samples', type=int, default=10)
    parser.add_argument('--json', type=Path, required=True)
    args = parser.parse_args()
    from sign_languages import labels_for, model_dir
    from web_dataset import inventory, validate_identifier
    validate_identifier(args.version)
    metadata = json.loads((model_dir(args.language) / args.version / 'metadata.json').read_text())
    counts = {row['id']: row['samples'] for row in inventory(args.language)}
    report = audit(labels_for(args.language), counts, metadata, args.target, args.minimum_test_samples)
    report['version'] = args.version
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k not in ('by_class', 'provenance')}, ensure_ascii=False))
    return 0 if report['all_catalog_passes'] else 1


if __name__ == '__main__':
    sys.exit(main())
