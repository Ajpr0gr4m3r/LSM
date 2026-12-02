"""Train comparable candidates without activating them or altering reserved data.

Example: python tools/ablate_recognition.py --epochs 40 --modes real mixed
Creates one candidate per strategy/data-mode and checks identical test hashes.
The real unknown-gesture experiment is separate: replay_recognition --unknown-dir.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', default='lsm')
    parser.add_argument('--epochs', type=int, default=40)
    parser.add_argument('--strategies', nargs='+', choices=['torso', 'adaptive'], default=['torso', 'adaptive'])
    parser.add_argument('--modes', nargs='+', choices=['real', 'mixed'], default=['real', 'mixed'])
    parser.add_argument('--json', type=Path, required=True)
    args = parser.parse_args()
    if not 5 <= args.epochs <= 200:
        parser.error('Épocas entre 5 y 200.')
    from sign_languages import WEB_DATA, model_dir
    from web_train import write_json
    report = {'language': args.language, 'activated': False, 'runs': []}
    reference = None
    for strategy in dict.fromkeys(args.strategies):
        for mode in dict.fromkeys(args.modes):
            version = uuid.uuid4().hex
            subprocess.run([sys.executable, '-u', str(ROOT/'web_train.py'), '--language', args.language,
                '--epochs', str(args.epochs), '--strategy', strategy, '--synthetic-mode', mode,
                '--job-id', version, '--no-activate'], cwd=ROOT, check=True)
            status = json.loads((WEB_DATA/'jobs'/f'{version}.json').read_text(encoding='utf-8'))
            if status['state'] != 'completed':
                raise RuntimeError(status.get('error') or status.get('message') or 'Entrenamiento incompleto.')
            meta = json.loads((model_dir(args.language)/version/'metadata.json').read_text(encoding='utf-8'))
            hashes = {key: sorted(meta['split_hashes'][key]) for key in ('train','validation','test')}
            reference = hashes if reference is None else reference
            report['runs'].append({'version': version, 'strategy': strategy, 'mode': mode,
                'same_real_splits': hashes == reference, 'synthetic': meta.get('synthetic'),
                'test': meta['test_evaluation'], 'validation_protocol': meta.get('validation_protocol')})
            write_json(args.json, report)
            if hashes != reference:
                raise RuntimeError('Cambió la reserva: no comparar estas métricas.')


if __name__ == '__main__':
    main()
