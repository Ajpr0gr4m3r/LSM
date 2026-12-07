"""Reproduce tomas grabadas como si llegaran de la cámara y mide la confirmación.

Usa exactamente ``Runtime.recognize`` (el mismo código que la cámara, después de
MediaPipe). Para cada toma del conjunto de prueba del modelo activo simula:
la seña completa y luego la misma seña sostenida otros ``--hold`` fotogramas.

Ejemplo:
    python tools/replay_recognition.py --fps 10 --hold 30
    python tools/replay_recognition.py --split validation --json reporte.json
"""
import argparse
import collections
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402


def load_split(metadata, split, language, limit):
    from dataset_tools import digest
    from web_dataset import dataset_dir, load_sequence
    wanted = set((metadata.get('split_hashes') or {}).get(split) or [])
    if not wanted:
        raise ValueError('El modelo no documenta ese conjunto reservado. No se evaluará con todo el dataset.')
    by_id = {label['id']: label for label in metadata['labels']}
    rows = []
    for path in sorted(dataset_dir(language).glob('*/*.npz')):
        label = by_id.get(path.parent.name)
        if label is None:
            continue
        try:
            points = load_sequence(path)
        except ValueError:
            continue
        if wanted and digest(points) not in wanted:
            continue
        rows.append((label, points))
    if limit:
        per = collections.defaultdict(list)
        for row in rows:
            per[row[0]['id']].append(row)
        rows = [r for items in per.values() for r in items[:limit]]
    return rows


def replay(runtime, session_class, label, points, fps, hold, language='lsm'):
    session = session_class(language)
    stream = list(points) + [points[-1]] * hold  # hold must not invent a reversed looping trajectory
    # Perfil de frases: cada fotograma guardado representa «stride» fotogramas de cámara.
    stream = [frame for frame in stream for _ in range(session.stride)]
    clock = 1000.0
    events = {'first_confirm': None, 'confirmed': None, 'wrong': None, 'codes': collections.Counter(),
              'accepted_windows': 0, 'windows': 0, 'ms': [], 'confirmations': [],
              'timings_ms': collections.defaultdict(list), 'trace': []}
    for index, frame in enumerate(stream):
        clock += 1 / fps
        output = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                  'rejection_reason': None, 'rejection_code': None}
        hands = bool(np.any(frame[-126:]))
        started = time.perf_counter()
        result = runtime.recognize(session, frame, hands, {'usable': True, 'message': ''}, output, clock,
                                   {'mode': 'test'})
        elapsed = (time.perf_counter() - started) * 1000
        for key, value in result.get('timings_ms', {}).items():
            events['timings_ms'][key].append(value)
        if result.get('confirmed'):
            events['confirmations'].append({'frame': index+1, 'label': result['confirmed']['id']})
        if result.get('rejection_code') or result.get('candidate'):
            events['trace'].append(session.recognition_trace[-1])
        if result.get('inference_skipped') or result.get('candidate') is None and not result.get('rejection_code'):
            continue
        events['windows'] += 1
        events['ms'].append(elapsed)
        if result.get('rejection_code') and not result.get('candidate'):
            events['codes'][result['rejection_code']] += 1
        if result.get('candidate'):
            events['accepted_windows'] += 1
        if result.get('confirmed') and events['first_confirm'] is None:
            events['first_confirm'] = index + 1
            events['confirmed'] = result['confirmed']['id']
            events['wrong'] = result['confirmed']['id'] != label['id']
    return events


def main():
    global runtime_language
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--language', default='lsm')
    parser.add_argument('--split', default='test', choices=['train', 'validation', 'test'])
    parser.add_argument('--fps', type=float, default=10.0, help='Fotogramas procesados por segundo simulados')
    parser.add_argument('--hold', type=int, default=30, help='Fotogramas extra con la seña sostenida')
    parser.add_argument('--limit', type=int, default=0, help='Máximo de tomas por clase (0 = todas)')
    parser.add_argument('--json', help='Guarda el reporte detallado en este archivo')
    parser.add_argument('--version', help='Versión a probar (por defecto, la activa). No cambia el modelo activo.')
    parser.add_argument('--runtime-policy', choices=['saved', 'general'], default='saved',
                        help='Comparación experimental del runtime; no cambia el modelo ni sus umbrales.')
    parser.add_argument('--unknown-dir', type=Path, help='Tomas reales desconocidas en NPZ, excluidas de todos los splits.')
    args = parser.parse_args()
    if args.fps <= 0 or args.hold < 0 or args.limit < 0:
        parser.error('FPS debe ser positivo; hold y limit no pueden ser negativos.')
    runtime_language = args.language

    import web_app
    from studio_services import model_dir
    runtime = web_app.RUNTIME
    manifest = model_dir(args.language) / 'current.json'
    original = manifest.read_text(encoding='utf-8')
    version = args.version or json.loads(original).get('version')
    if args.version:
        from unittest.mock import patch
        from web_dataset import validate_identifier
        from sign_languages import pipeline_spec
        validate_identifier(args.version)
        directory = model_dir(args.language) / args.version
        meta = json.loads((directory / 'metadata.json').read_text(encoding='utf-8'))
        if meta.get('language') != args.language or meta.get('pipeline') != pipeline_spec():
            raise ValueError('La versión no corresponde a esta captura/lengua.')
        # Never write current.json: even a temporary replacement races the live server.
        with patch('web_app.model_metadata', return_value=(directory, meta)):
            bundle = runtime.load_model(args.language)
    else:
        bundle = runtime.load_model(args.language)
    # Fijar el modelo cargado: si no, recognize() volvería a leer current.json.
    runtime.load_model = lambda language: bundle
    if not bundle:
        sys.exit('No hay modelo activo.')
    _, metadata = bundle
    if args.runtime_policy == 'general':
        metadata['recognition_runtime'] = 'general-temporal-v1'
    rows = load_split(metadata, args.split, args.language, args.limit)
    print(f'Modelo {version} · {len(rows)} tomas de {args.split} · {args.fps:g} fps · '
          f'{args.hold} fotogramas sostenidos\n')

    per_class = collections.defaultdict(lambda: {'n': 0, 'ok': 0, 'wrong': 0, 'none': 0, 'frames': [],
        'codes': collections.Counter(), 'acc': 0, 'win': 0, 'any_error': 0,
        'confirmation_events': 0, 'wrong_events': 0, 'duplicate_events': 0})
    all_ms = []
    attempts, confusion, stage_times = [], collections.Counter(), collections.defaultdict(list)
    for label, points in rows:
        events = replay(runtime, web_app.Session, label, points, args.fps, args.hold, args.language)
        attempts.append({'expected': label['id'], **events})
        confusion[(label['id'], events['confirmed'] or 'unconfirmed')] += 1
        for key, values in events['timings_ms'].items():
            stage_times[key].extend(values)
        row = per_class[label['text']]
        row['n'] += 1
        row['codes'].update(events['codes'])
        row['acc'] += events['accepted_windows']
        row['win'] += events['windows']
        confirmed_ids = [event['label'] for event in events['confirmations']]
        wrong_events = sum(identifier != label['id'] for identifier in confirmed_ids)
        row['any_error'] += bool(wrong_events)
        row['confirmation_events'] += len(confirmed_ids)
        row['wrong_events'] += wrong_events
        row['duplicate_events'] += sum(a == b for a, b in zip(confirmed_ids, confirmed_ids[1:]))
        all_ms.extend(events['ms'])
        if events['confirmed'] is None:
            row['none'] += 1
        elif events['wrong']:
            row['wrong'] += 1
        else:
            row['ok'] += 1
            row['frames'].append(events['first_confirm'])

    print(f'{"Seña":<10} {"tomas":>5} {"bien":>5} {"mal":>4} {"nunca":>5} {"seg. a confirmar":>17}  '
          f'{"ventanas aceptadas":>18}  rechazo más común')
    report = {}
    totals = collections.Counter()
    for text in sorted(per_class):
        row = per_class[text]
        seconds = np.median(row['frames']) / args.fps if row['frames'] else float('nan')
        common = row['codes'].most_common(1)
        accepted = row['acc'] / row['win'] if row['win'] else 0
        print(f'{text:<10} {row["n"]:>5} {row["ok"]:>5} {row["wrong"]:>4} {row["none"]:>5} {seconds:>17.1f}  '
              f'{accepted:>17.0%}  {common[0][0] + " (" + str(common[0][1]) + ")" if common else "—"}')
        totals.update({key: row[key] for key in ('n', 'ok', 'wrong', 'none', 'any_error',
                                               'confirmation_events', 'wrong_events', 'duplicate_events')})
        report[text] = {**{k: v for k, v in row.items() if k != 'codes'}, 'codes': dict(row['codes']),
                        'median_seconds': None if np.isnan(seconds) else seconds}
    n = totals['n'] or 1
    print(f'\nTotal: {totals["ok"]}/{totals["n"]} confirmadas bien ({totals["ok"] / n:.0%}), '
          f'{totals["wrong"]} mal ({totals["wrong"] / n:.0%}), {totals["none"]} nunca ({totals["none"] / n:.0%}).')
    if all_ms:
        print(f'Tiempo de cómputo por fotograma (sin MediaPipe): mediana {np.median(all_ms):.0f} ms, '
              f'p90 {np.percentile(all_ms, 90):.0f} ms.')
    unknown = None
    if args.unknown_dir:
        from dataset_tools import digest
        from web_dataset import load_sequence
        excluded = {h for values in metadata.get('split_hashes', {}).values() for h in values}
        unknown = {'trials': 0, 'false_confirmations': 0, 'events': []}
        for path in sorted(args.unknown_dir.rglob('*.npz')):
            points = load_sequence(path)
            if digest(points) in excluded:
                raise ValueError('Una toma desconocida también pertenece al dataset conocido: ' + str(path))
            events = replay(runtime, web_app.Session, {'id': '__unknown__'}, points,
                            args.fps, args.hold, args.language)
            unknown['trials'] += 1
            unknown['false_confirmations'] += bool(events['confirmations'])
            unknown['events'].append({'file': path.name, **events})
        unknown['false_confirmation_rate'] = (unknown['false_confirmations']/unknown['trials']
                                             if unknown['trials'] else None)
    latency = {k: {'median': float(np.median(v)), 'p90': float(np.percentile(v, 90))}
               for k, v in stage_times.items() if v}
    ids = [label['id'] for label in metadata['labels']]
    per_label_metrics = []
    for identifier in ids:
        tp = confusion[identifier, identifier]
        fn = sum(n for (a,b),n in confusion.items() if a == identifier and b != identifier)
        fp = sum(n for (a,b),n in confusion.items() if a != identifier and b == identifier)
        precision = tp/(tp+fp) if tp+fp else 0.
        recall = tp/(tp+fn) if tp+fn else 0.
        per_label_metrics.append({'id': identifier, 'precision': precision, 'recall': recall,
            'f1': 2*precision*recall/(precision+recall) if precision+recall else 0., 'support':tp+fn})
    metrics = {'first_confirmation_accuracy':totals['ok']/n,
        'macro_f1':float(np.mean([row['f1'] for row in per_label_metrics])),
        'known_trial_any_error_rate':totals['any_error']/n, 'by_class':per_label_metrics}
    print(f"Tomas con algún error (incluidos los posteriores): {totals['any_error']}/{totals['n']}; "
          f"confirmaciones equivocadas: {totals['wrong_events']}; repeticiones: {totals['duplicate_events']}.")
    if args.json:
        Path(args.json).write_text(json.dumps({'args': vars(args), 'version': version,
            'classes': report, 'totals': dict(totals), 'attempts': attempts,
            'latency_ms': latency, 'unknown': unknown, 'metrics':metrics,
            'confusion': [{'expected': a, 'confirmed': b, 'n': n} for (a, b), n in confusion.items()],
            'scope': 'Landmarks reservados; no mide cámara, iluminación, red ni MediaPipe.'},
            ensure_ascii=False, indent=1, default=str), encoding='utf-8')


runtime_language = 'lsm'
if __name__ == '__main__':
    main()
