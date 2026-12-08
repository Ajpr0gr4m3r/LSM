"""Paired camera-runtime replay without replacing the application's active model.

Measures landmark-to-decision latency; camera capture, network transport and
MediaPipe image detection are outside this measurement. Alternates model order.
"""
import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', default='lsm')
    parser.add_argument('--baseline', required=True)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--limit', type=int, default=1, help='Reserved clips per class for replay, not full accuracy evaluation.')
    parser.add_argument('--hold', type=int, default=30)
    parser.add_argument('--json', type=Path, required=True)
    args = parser.parse_args()
    if args.limit < 1 or args.hold < 0:
        parser.error('Usa un límite positivo y una duración no negativa.')
    import web_app
    from sign_languages import model_dir
    from web_dataset import validate_identifier
    from tools.replay_recognition import load_split, replay
    root = model_dir(args.language)
    active = (root / 'current.json').read_bytes()
    entries = []
    for version in (args.baseline, args.candidate):
        validate_identifier(version)
        directory = root / version
        metadata = json.loads((directory / 'metadata.json').read_text())
        runtime = web_app.Runtime()
        with patch('web_app.model_metadata', return_value=(directory, metadata)):
            bundle = runtime.load_model(args.language)
        runtime.load_model = lambda language, loaded=bundle: loaded
        entries.append((runtime, metadata))
    if entries[0][1]['labels'] != entries[1][1]['labels']:
        raise ValueError('Se necesitan las mismas clases y el mismo orden.')
    if entries[0][1]['split_hashes']['test'] != entries[1][1]['split_hashes']['test']:
        raise ValueError('Se necesitan exactamente las mismas tomas reservadas.')
    rows = load_split(entries[0][1], 'test', args.language, args.limit)
    # Compile graphs and populate shared preprocessing caches outside timing.
    for runtime, _ in entries:
        replay(runtime, web_app.Session, *rows[0], 10., args.hold, args.language)
    times = [[], []]
    traces = [[], []]
    for i, (label, points) in enumerate(rows):
        for index in ((0, 1) if i % 2 == 0 else (1, 0)):
            events = replay(entries[index][0], web_app.Session, label, points, 10., args.hold, args.language)
            times[index].extend(events['ms'])
            traces[index].append({'label': label['text'], 'confirmed': events['confirmed'],
                                  'wrong': events['wrong'], 'first_confirm_frame': events['first_confirm']})
        print(f'{i+1}/{len(rows)} {label["text"]}', flush=True)
    def summary(values):
        return {'windows': len(values), 'median_ms': float(np.median(values)),
                'p95_ms': float(np.percentile(values, 95))}
    baseline, candidate = map(summary, times)
    report = {'baseline_version': args.baseline, 'candidate_version': args.candidate,
              'clips': len(rows), 'hold_frames': args.hold, 'baseline': baseline, 'candidate': candidate,
              'median_change_percent': 100 * (candidate['median_ms'] / baseline['median_ms'] - 1),
              'p95_change_percent': 100 * (candidate['p95_ms'] / baseline['p95_ms'] - 1),
              'no_observed_slowdown': candidate['median_ms'] <= baseline['median_ms'] and candidate['p95_ms'] <= baseline['p95_ms'],
              'replays': {'baseline': traces[0], 'candidate': traces[1]},
              'note': 'Replay de puntos en este equipo; excluye cámara, red y MediaPipe. No demuestra rendimiento en otros dispositivos. La exactitud completa se evalúa aparte.'}
    assert (root / 'current.json').read_bytes() == active, 'El modelo activo cambió durante la prueba.'
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != 'replays'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
