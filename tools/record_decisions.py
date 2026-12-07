"""Graba la decisión por ventana del reconocimiento para ajustar la confirmación sin cámara.

Pasa tomas reales por ``Runtime.recognize`` (el mismo código que la cámara,
después de MediaPipe) y guarda, por cada ventana: la propuesta del modelo, si
pasó los filtros, el motivo de rechazo y las 5 probabilidades más altas.

Escenarios:
  · seña sostenida: la toma completa y luego la postura final ~2 s;
  · transición: una seña seguida de otra distinta sin bajar las manos.

    python tools/record_decisions.py --split validation --out /tmp/val.pkl
    python tools/record_decisions.py --split test --fps 3.3 --hold 6 --out /tmp/lenta.pkl

``--fps`` simula una computadora que procesa menos cuadros por segundo (por
ejemplo cuando el seguimiento de manos está batallando): la cámara solo ve el
instante en que llega cada cuadro. Al final imprime el resumen en segundos.
"""
import argparse
import os
import pickle
import random
import sys
from pathlib import Path

os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

import numpy as np  # noqa: E402


def hold(points, frames):
    """Sostener la postura final: vaivén continuo sobre los últimos 10 fotogramas
    (sin el salto artificial de repetirlos en bucle, que parece un movimiento)."""
    cycle = list(range(len(points) - 1, len(points) - 11, -1)) + list(range(len(points) - 10, len(points)))
    return [points[cycle[i % len(cycle)]] for i in range(frames)]


def camera(stream, fps):
    """Lo que ve una cámara a ``fps`` de una escena grabada a 10 fps."""
    duration = len(stream) / 10.
    times = np.arange(0., duration, 1. / fps)
    return [(t, stream[min(int(t * 10 + 1e-6), len(stream) - 1)]) for t in times]


def run(runtime, session_class, language, stream, fps=10.):
    session = session_class(language)
    rows = []
    for t, frame in camera(stream, fps):
        clock = 1000. + t
        output = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                  'rejection_reason': None, 'rejection_code': None}
        result = runtime.recognize(session, frame, bool(np.any(frame[-126:])), {'usable': True, 'message': ''},
                                   output, clock, {'mode': 'test'})
        if result.get('inference_skipped') or (result.get('candidate') is None and not result.get('rejection_code')):
            rows.append(None)  # aún llenando la ventana
            continue
        proposal = result.get('candidate') or result.get('proposed_candidate')
        rows.append({'t': t, 'label': proposal['id'] if proposal else None, 'accepted': result.get('candidate') is not None,
                     'code': result.get('rejection_code'), 'confidence': float(result.get('confidence') or 0),
                     'top': [(a['id'], float(a['confidence'])) for a in result.get('alternatives', [])],
                     'confirmed': (result.get('confirmed') or {}).get('id')})
    return rows


def summarize(data):
    """Resumen de lo que confirmó la app: aciertos, errores y tiempo hasta confirmar."""
    held = [x for x in data['takes'] if x['kind'] == 'sostenida']
    pairs = [x for x in data['takes'] if x['kind'] == 'transicion']
    good = bad = 0; delays = []
    for take in held:
        confirmed = [(w['t'], w['confirmed']) for w in take['windows'] if w and w['confirmed']]
        if confirmed and confirmed[0][1] == take['labels'][0]:
            good += 1; delays.append(confirmed[0][0])
        elif confirmed:
            bad += 1
    reached = false = 0
    for take in pairs:
        labels = [w['confirmed'] for w in take['windows'] if w and w['confirmed']]
        reached += bool(labels) and labels[-1] == take['labels'][1]
        false += sum(label not in take['labels'] for label in labels)
    delays.sort(); n = len(held) or 1; m = len(pairs) or 1
    return {'bien': good / n, 'mal': bad / n, 'nunca': 1 - (good + bad) / n,
            'segundos_mediana': delays[len(delays) // 2] if delays else None,
            'en_3s': sum(d <= 3.05 for d in delays) / n, 'en_5s': sum(d <= 5.05 for d in delays) / n,
            'transicion_b': reached / m, 'falsas_por_transicion': false / m}


def describe(summary):
    s = summary
    seconds = f"{s['segundos_mediana']:.1f} s" if s['segundos_mediana'] is not None else '—'
    return (f"bien {s['bien']:.1%} · mal {s['mal']:.1%} · nunca {s['nunca']:.1%} · mediana {seconds} · "
            f"en ≤3 s {s['en_3s']:.1%} · en ≤5 s {s['en_5s']:.1%} · "
            f"transición→B {s['transicion_b']:.1%} · falsas/trans {s['falsas_por_transicion']:.2f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--language', default='lsm')
    parser.add_argument('--split', default='validation', choices=['train', 'validation', 'test'])
    parser.add_argument('--limit', type=int, default=12, help='Tomas por seña')
    parser.add_argument('--transitions', type=int, default=150, help='Pares de señas encadenadas')
    parser.add_argument('--version', help='Versión a evaluar (por defecto, la activa)')
    parser.add_argument('--fps', type=float, default=10., help='Cuadros por segundo que procesa la computadora')
    parser.add_argument('--hold', type=float, default=2.5, help='Segundos que se sostiene la postura final')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()

    import json
    import web_app
    from replay_recognition import load_split
    from studio_services import model_dir
    runtime = web_app.RUNTIME
    manifest = model_dir(args.language) / 'current.json'
    original = manifest.read_text()
    if args.version:
        manifest.write_text(json.dumps({**json.loads(original), 'version': args.version}))
    try:
        bundle = runtime.load_model(args.language)
    finally:
        manifest.write_text(original)
    runtime.load_model = lambda language: bundle
    _, metadata = bundle
    rows = load_split(metadata, args.split, args.language, args.limit)
    takes = []
    for number, (label, points) in enumerate(rows):
        takes.append({'kind': 'sostenida', 'labels': [label['id']], 'boundaries': [0],
                      'windows': run(runtime, web_app.Session, args.language,
                                     list(points) + hold(points, int(args.hold * 10)), args.fps)})
        if number % 25 == 0:
            print(f'{number}/{len(rows)} tomas', flush=True)
    rng = random.Random(7)
    for number in range(args.transitions):
        (a, pa), (b, pb) = rng.sample(rows, 2)
        if a['id'] == b['id']:
            continue
        stream = list(pa) + hold(pa, 10) + list(pb) + hold(pb, int(args.hold * 10))
        takes.append({'kind': 'transicion', 'labels': [a['id'], b['id']], 'boundaries': [0, len(pa) + 10],
                      'windows': run(runtime, web_app.Session, args.language, stream, args.fps)})
    data = {'version': metadata.get('version'), 'split': args.split, 'fps': args.fps,
                     'labels': [l['id'] for l in metadata['labels']],
            'texts': {l['id']: l['text'] for l in metadata['labels']}, 'takes': takes}
    with open(args.out, 'wb') as handle:
        pickle.dump(data, handle)
    print(f'Guardado {len(takes)} escenarios en {args.out}')
    print(f'{args.fps:g} fps · ' + describe(summarize(data)))


if __name__ == '__main__':
    main()
