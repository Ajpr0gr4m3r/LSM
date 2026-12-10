"""Luz y distancia con video REAL: lo que cambia cuando la cámara ve peor.

Pasa cada video por el mismo camino que la cámara del navegador (JPEG →
MediaPipe → recuperación de manos → reconocimiento) bajo condiciones distintas:
poca luz, muy poca luz, sobreexposición, luz amarilla, desenfoque, cámara de baja
calidad, lejos y muy lejos. Mide en cuántos cuadros se encontró la mano y qué
señas se confirmaron, comparado con el video original.

    python tools/lighting_check.py video1.mp4 video2.mp4 --out /tmp/luz.json

Las condiciones son transformaciones de imagen (no luz física real): sirven para
comparar antes/después de un cambio, no para prometer un resultado en un salón.
"""
import argparse
import base64
import collections
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2  # noqa: E402
import numpy as np  # noqa: E402


def far(image, share):
    """La persona más lejos: la imagen se reduce y el resto se rellena con el borde."""
    h, w = image.shape[:2]
    small = cv2.resize(image, (max(1, int(w * share)), max(1, int(h * share))), interpolation=cv2.INTER_AREA)
    top, left = (h - small.shape[0]) // 2, (w - small.shape[1]) // 2
    return cv2.copyMakeBorder(small, top, h - small.shape[0] - top, left, w - small.shape[1] - left, cv2.BORDER_REPLICATE)


def noise(image, sigma, rng):
    return np.clip(image.astype(np.float32) + rng.normal(0, sigma, image.shape), 0, 255).astype(np.uint8)


CONDITIONS = {
    'original': lambda im, rng: im,
    'poca luz': lambda im, rng: noise((im.astype(np.float32) * .35).astype(np.uint8), 5, rng),
    'muy poca luz': lambda im, rng: noise((im.astype(np.float32) * .18).astype(np.uint8), 7, rng),
    'sobreexpuesta (ventana atrás)': lambda im, rng: np.clip(im.astype(np.float32) * 1.9 + 30, 0, 255).astype(np.uint8),
    'luz amarilla': lambda im, rng: np.clip(im.astype(np.float32) * np.array([.55, .85, 1.1]), 0, 255).astype(np.uint8),
    'desenfocada': lambda im, rng: cv2.GaussianBlur(im, (11, 11), 0),
    'cámara de baja calidad': lambda im, rng: cv2.imdecode(cv2.imencode('.jpg', cv2.resize(
        cv2.resize(im, (im.shape[1] // 3, im.shape[0] // 3)), (im.shape[1], im.shape[0])),
        [cv2.IMWRITE_JPEG_QUALITY, 30])[1], cv2.IMREAD_COLOR),
    'lejos (60 %)': lambda im, rng: far(im, .6),
    'muy lejos (40 %)': lambda im, rng: far(im, .4),
}


def read_video(path, fps=12, longest=640):
    capture = cv2.VideoCapture(str(path))
    source_fps = capture.get(cv2.CAP_PROP_FPS) or 30
    frames, index = [], 0
    step = max(1., source_fps / fps)
    keep = 0.
    while True:
        ok, image = capture.read()
        if not ok:
            break
        if index >= keep:
            h, w = image.shape[:2]
            s = min(1., longest / max(h, w))
            frames.append(cv2.resize(image, (int(w * s), int(h * s))))
            keep += step
        index += 1
    return frames, min(fps, source_fps)


def run(runtime, frames, fps, condition, seed=0):
    rng = np.random.default_rng(seed)
    session = runtime.new_session('lsm', 'luz', '', False)
    clock = [1000.]
    hands = confirmed_at = 0
    confirmed, recovered = [], 0
    # Antes: 1 s sin seña (cuadro inicial); después: sostiene el final 1.5 s.
    stream = [frames[0]] * int(fps) + frames + frames[-6:] * max(1, int(1.5 * fps / 6))
    with patch('web_app.time.monotonic', side_effect=lambda: clock[0]):
        for image in stream:
            clock[0] += 1. / fps
            varied = CONDITIONS[condition](image, rng)
            encoded = base64.b64encode(cv2.imencode('.jpg', varied, [cv2.IMWRITE_JPEG_QUALITY, 82])[1]).decode()
            result = runtime.frame({'session': session, 'image': encoded, 'mode': 'test'})
            hands += bool(result.get('hands'))
            recovered += bool(result.get('tracking_recovered'))
            if result.get('confirmed') and (not confirmed or confirmed[-1] != result['confirmed']['text']):
                confirmed.append(result['confirmed']['text'])
    item = runtime.sessions.pop(session, None)
    if item is not None:
        item.close()
    return {'manos': round(hands / len(stream), 3), 'recuperadas': recovered, 'confirmadas': confirmed}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('videos', nargs='+')
    parser.add_argument('--conditions', help='Lista separada por comas (por defecto, todas)')
    parser.add_argument('--out')
    args = parser.parse_args()
    import web_app
    runtime = web_app.RUNTIME
    chosen = args.conditions.split(',') if args.conditions else list(CONDITIONS)
    rows = []
    for path in args.videos:
        frames, fps = read_video(path)
        for condition in chosen:
            result = run(runtime, frames, fps, condition)
            rows.append({'video': Path(path).name[:16], 'condicion': condition, **result})
            print(f"{Path(path).name[:16]:<17} {condition:<30} manos {result['manos']:.0%} · "
                  f"confirmadas {result['confirmadas'] or '—'}", flush=True)
    if args.out:
        Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    by = collections.defaultdict(list)
    for row in rows:
        by[row['condicion']].append(row)
    base = {row['video']: row for row in rows if row['condicion'] == 'original'}
    print('\n| Condición | manos encontradas | mismas señas que el original |')
    print('| --- | --- | --- |')
    for condition in chosen:
        items = by[condition]
        same = sum(row['confirmadas'] == base.get(row['video'], {}).get('confirmadas') for row in items)
        print(f"| {condition} | {np.mean([r['manos'] for r in items]):.0%} | {same}/{len(items)} |")


if __name__ == '__main__':
    main()
