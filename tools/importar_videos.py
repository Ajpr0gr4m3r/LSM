"""Importa videos del equipo (una seña repetida varias veces) como tomas reales.

Uso (Windows, macOS o Linux, desde la carpeta del proyecto):

    python tools/importar_videos.py nosotros_1.mp4 nosotros_2.mp4 ...           # solo revisa
    python tools/importar_videos.py nosotros_1.mp4 ... --guardar                # guarda las tomas
    python tools/importar_videos.py video.mov --sena "Esto" --guardar           # nombre explícito

- La seña sale del nombre del archivo («nosotros_1.mp4» → Nosotros) o de --sena.
- Cada video es una sesión de grabación; cada repetición (las manos suben, hacen
  la seña y bajan) es una toma. Si repitió la seña sin bajar las manos, ese tramo
  se corta en ventanas seguidas de 3 s (como las ve el reconocimiento en vivo).
  Así la prueba puede reservar un video completo.
- Usa el mismo detector que la cámara de Seña: MediaPipe Holistic sobre la imagen
  en espejo, 10 fotogramas por segundo y tomas de 30 fotogramas.
- Si la mano que seña cae en el otro lado (video que el teléfono ya guardó en
  espejo, o persona zurda), refleja las tomas completas como hace la app en vivo
  (handedness.py), para que queden como las demás tomas del Dataset.
- Nunca inventa puntos: una repetición sin manos o con mala detección se descarta.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')

# ── Ajustes ─────────────────────────────────────────────────────────────────
REST_HEIGHT = 1.35      # muñeca más abajo que esto (anchos de hombros bajo los hombros) = reposo
REST_CLEAR = 1.3        # una mano más abajo que esto (en las piernas) está en reposo; Ustedes se hace a ≈1.0
GAP_FRAMES = 3          # huecos de hasta 0.3 s dentro de una repetición se cierran
MIN_FRAMES = 5          # repeticiones de menos de 0.5 s se descartan
MAX_FRAMES = 45         # más de 4.5 s sin bajar las manos: repeticiones seguidas
WINDOW = 30             # esas repeticiones seguidas se cortan en ventanas de 3 s (30 fotogramas),
                        # sin traslape, como las que ve el reconocimiento en vivo
CONTEXT_FRAMES = 2      # reposo que se conserva antes y después, como en la grabación en vivo
ORIGIN = 'video-equipo'
CAMERA_ASPECT = 4 / 3   # la cámara de Seña pide 640×480: los puntos se normalizan a ese formato


def key(text):
    text = unicodedata.normalize('NFD', str(text).casefold().replace('ñ', '\0'))
    return ''.join(c for c in text if unicodedata.category(c) != 'Mn').replace('\0', 'ñ').strip()


def sign_from_filename(path):
    """«nosotros_1.mp4» → «nosotros»; «Para (2).mov» → «para»."""
    stem = Path(path).stem
    stem = re.sub(r'[\s_\-.]*(\(\d+\)|\d+)$', '', stem)
    return re.sub(r'[_\-]+', ' ', stem).strip()


def resolve_label(name, create):
    """Etiqueta del Dataset con ese nombre (sin acentos ni mayúsculas); la crea si se pide."""
    from sign_languages import labels_for, register_label
    from vocabulary_catalog import CATEGORIES
    wanted = key(name)
    for label in labels_for('lsm'):
        if key(label['text']) == wanted:
            return label
    if not create:
        return None
    # Usa la ortografía del catálogo cuando existe («para» → «Para»).
    proper = next((t for c in CATEGORIES for t in c['entries'] if key(t) == wanted), name.strip().capitalize())
    return register_label('lsm', proper)


def pad_to_camera(image):
    """Agrega bordes negros para que el cuadro tenga el formato 4:3 de la cámara de Seña.

    MediaPipe da coordenadas divididas entre el ancho y el alto de la imagen: un video
    vertical de teléfono (9:16) estiraría las formas respecto a la cámara en vivo. Con
    bordes (sin recortar ni deformar) una mano mide lo mismo en x y en y que en vivo."""
    import cv2
    height, width = image.shape[:2]
    if abs(width / height - CAMERA_ASPECT) < .01:
        return image
    if width / height < CAMERA_ASPECT:
        extra = int(round(height * CAMERA_ASPECT)) - width
        return cv2.copyMakeBorder(image, 0, 0, extra // 2, extra - extra // 2, cv2.BORDER_CONSTANT, value=0)
    extra = int(round(width / CAMERA_ASPECT)) - height
    return cv2.copyMakeBorder(image, extra // 2, extra - extra // 2, 0, 0, cv2.BORDER_CONSTANT, value=0)


def read_video(path):
    """Todos los fotogramas a 10 fps con el detector de la cámara (en espejo)."""
    import cv2
    from sign_languages import CAPTURE_FPS
    from synthetic_media import Detector, _fit
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError('No se pudo abrir el video. Usa MP4 (H.264), MOV o WEBM.')
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.
    step, next_time, index = fps / CAPTURE_FPS, 0., 0
    detector = Detector('lsm', static=False)
    frames, rigs, hands = [], [], []
    try:
        while True:
            ok, image = capture.read()
            if not ok:
                break
            if index + 1e-6 >= next_time:
                next_time += step
                found = detector(_fit(pad_to_camera(image)), True)
                frames.append(found['points'])
                rigs.append(found['rig'])
                hands.append(found['hands'])
            index += 1
    finally:
        capture.release()
        detector.close()
    if not frames:
        raise ValueError('El video no tiene fotogramas legibles.')
    return np.stack(frames), rigs, hands, fps


def rest_threshold(heights):
    """Altura que separa «manos haciendo la seña» de «manos en reposo» en este video.

    Si el video tiene dos grupos claros de alturas (seña arriba, reposo abajo), usa el
    punto medio; si no (las manos salen de cuadro al bajar), usa REST_HEIGHT."""
    if len(heights) < 20:
        return REST_HEIGHT
    low, high = np.percentile(heights, [10, 90])
    for _ in range(20):
        cut = (low + high) / 2
        a, b = heights[heights < cut], heights[heights >= cut]
        if not len(a) or not len(b):
            return REST_HEIGHT
        low, high = float(a.mean()), float(b.mean())
    # El reposo tiene que estar claramente abajo (cintura), no a la altura del pecho:
    # así una seña que se hace frente al pecho nunca se toma por reposo.
    if high >= 1. and high - low >= .6 and len(b) >= .1 * len(heights):
        return float(np.clip((low + high) / 2, .8, REST_HEIGHT))
    return REST_HEIGHT


def hand_heights(frames, width, shoulder_y):
    """Altura de la muñeca de cada bloque de mano (anchos de hombros bajo los hombros)."""
    heights = np.full((len(frames), 2), np.nan)
    for j, start in enumerate((366, 429)):
        seen = np.any(frames[:, start:start + 63] != 0, axis=1)
        heights[seen, j] = (frames[seen, start + 1] - shoulder_y[seen]) / width
    return heights


def body_scale(frames):
    pose = frames[:, :132].reshape(-1, 33, 4)
    width = np.abs(pose[:, 11, 0] - pose[:, 12, 0])
    w = float(np.median(width[width > .02])) if np.any(width > .02) else None
    return w, pose[:, [11, 12], 1].mean(axis=1)


def normalize_hands(frames):
    """Deja la mano que seña en el bloque de la mano derecha y quita la mano en reposo.

    La mano que seña es la que pasa más tiempo arriba durante el video (la otra
    descansa en las piernas). Si cae en el otro bloque (video guardado en espejo o persona zurda)
    se refleja todo el video, como hace la app en vivo con handedness.mirror. Una mano
    en reposo (abajo, a menudo cortada por el borde) se quita: en las tomas de la
    cámara de Seña esa mano queda fuera del encuadre."""
    from handedness import mirror
    w, shoulder_y = body_scale(frames)
    if w is None:
        return frames, False, 0
    heights = hand_heights(frames, w, shoulder_y)
    # La que más tiempo pasa arriba (sobre la cintura) es la que seña; la mediana de la
    # altura no sirve cuando las dos manos descansan entre repeticiones.
    raised = [int(np.sum(np.isfinite(heights[:, j]) & (heights[:, j] < REST_CLEAR))) for j in (0, 1)]
    flip = raised[1] > raised[0]
    if flip:
        frames = mirror(frames)
        heights = heights[:, ::-1]
    frames = frames.copy()
    # Cualquier mano en reposo (en las piernas, a menudo cortada por el borde) se quita:
    # con la cámara de Seña esa mano queda fuera del encuadre.
    rest = np.isfinite(heights) & (heights > REST_CLEAR)
    frames[rest[:, 0], 366:429] = 0
    frames[rest[:, 1], 429:492] = 0
    return frames, bool(flip), int(rest.sum())


def segments(frames, hands):
    """Tramos [inicio, fin] en que las manos están arriba, separados por reposo."""
    pose = frames[:, :132].reshape(-1, 33, 4)
    width = np.abs(pose[:, 11, 0] - pose[:, 12, 0])
    width = np.where(width > .02, width, np.nan)
    shoulder_y = pose[:, [11, 12], 1].mean(axis=1)
    w = float(np.nanmedian(width)) if np.isfinite(width).any() else None
    active = np.zeros(len(frames), bool)
    height = np.full(len(frames), np.nan)
    for i, seen in enumerate(hands):
        if not any(seen):
            continue
        if w is None or not np.isfinite(shoulder_y[i]):
            active[i] = True
            continue
        wrists = [frames[i, start + 1] for start, ok in ((366, seen[0]), (429, seen[1])) if ok]
        height[i] = (min(wrists) - shoulder_y[i]) / w
    threshold = rest_threshold(height[np.isfinite(height)])
    active |= np.isfinite(height) & (height < threshold)
    # Cierra huecos cortos dentro de una repetición.
    idx = np.flatnonzero(active)
    runs = []
    for i in idx:
        if runs and i - runs[-1][1] <= GAP_FRAMES + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    return [(a, b) for a, b in runs]


def import_video(path, label, participant, save, flip_policy='auto', cache=None):
    from capture_quality import sequence_quality
    from handedness import mirror
    from synthetic_dataset import digest
    from synthetic_media import MediaError, sequence_from_frames
    from web_dataset import save_sequence
    data = Path(path).read_bytes()
    video_hash = hashlib.sha256(data).hexdigest()
    cached = Path(cache) / f'{video_hash}.npz' if cache else None
    if cached and cached.is_file():
        with np.load(cached) as stored:
            frames, fps = stored['frames'], float(stored['fps'])
    else:
        frames, _, _, fps = read_video(path)
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(cached, frames=frames, fps=fps)
    if flip_policy == 'auto':
        frames, flip, cleared = normalize_hands(frames)
    else:
        flip, cleared = flip_policy == 'siempre', 0
        if flip:
            frames = mirror(frames)
    hands = [[bool(np.any(f[366:429] != 0)), bool(np.any(f[429:492] != 0))] for f in frames]
    rigs = [None] * len(frames)  # la vista previa no se usa al importar
    report = {'file': Path(path).name, 'seconds': round(len(frames) / 10, 1), 'reps': 0, 'windows': 0, 'saved': 0,
              'skipped': [], 'flipped': False, 'session': f'video-{video_hash[:16]}'}
    takes = []
    for a, b in segments(frames, hands):
        length = b - a + 1
        when = f'{a / 10:.1f}–{b / 10:.1f} s'
        if length < MIN_FRAMES:
            continue  # movimiento suelto, no una repetición
        if length > MAX_FRAMES:
            # Repitió la seña sin bajar las manos: ventanas de 3 s seguidas.
            pieces = [(w, w + WINDOW - 1) for w in range(a, b - WINDOW + 2, WINDOW)]
            report['windows'] += len(pieces)
        else:
            report['reps'] += 1
            pieces = [(max(0, a - CONTEXT_FRAMES), min(len(frames) - 1, b + CONTEXT_FRAMES))]
        for lo, hi in pieces:
            when = f'{lo / 10:.1f}–{hi / 10:.1f} s'
            try:
                result = sequence_from_frames(frames[lo:hi + 1], rigs[lo:hi + 1], hands[lo:hi + 1], 1)
            except MediaError as error:
                report['skipped'].append(f'{when}: {error}')
                continue
            takes.append((when, result['sequence'], (lo / 10, hi / 10)))
    report['flipped'] = bool(flip)
    report['rest_cleared'] = cleared
    for when, seq, (start, end) in takes:
        quality = sequence_quality(seq)
        if quality.get('low_quality'):
            report['skipped'].append(f'{when}: detección insuficiente')
            continue
        h = digest(seq)
        meta = {'origin': ORIGIN, 'synthetic': False, 'session_id': report['session'],
                'participant': participant, 'source_file': report['file'], 'source_video_sha256': video_hash,
                'segment_seconds': [round(start, 1), round(end, 1)], 'source_fps': round(float(fps), 2),
                'capture_fps': 10, 'mirrored': True, 'reflected_to_right_hand': bool(flip),
                'resting_hand_removed': True,
                'padded_to_aspect': '4:3',
                'import_pipeline': 'synthetic_media.Detector+segmentos-v1', 'quality': quality,
                'captured_at': time.time()}
        if save:
            save_sequence('lsm', label['id'], seq, sample_id=h[:32], metadata=meta)
        report['saved'] += 1
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('videos', nargs='+')
    parser.add_argument('--sena', help='Nombre de la seña para todos los videos (si no, sale del nombre del archivo).')
    parser.add_argument('--participante', default='presentador', help='Código de quien seña (sin nombres reales).')
    parser.add_argument('--reflejar', choices=['auto', 'nunca', 'siempre'], default='auto')
    parser.add_argument('--guardar', action='store_true', help='Guardar las tomas (sin esto solo se revisa).')
    parser.add_argument('--cache', help='Carpeta donde guardar la detección de cada video para no repetirla.')
    args = parser.parse_args()
    total = 0
    for video in args.videos:
        name = args.sena or sign_from_filename(video)
        label = resolve_label(name, create=args.guardar)
        shown = label['text'] if label else f'{name} (nueva)'
        try:
            report = import_video(video, label, args.participante, args.guardar and label is not None, args.reflejar,
                                  args.cache)
        except Exception as error:  # un video malo no detiene los demás
            print(f'✗ {Path(video).name} → {shown}: {error}', flush=True)
            continue
        total += report['saved']
        verb = 'guardadas' if args.guardar else 'listas para guardar'
        print(f'✓ {report["file"]} → {shown}: {report["seconds"]} s, {report["reps"]} repeticiones sueltas, '
              f'{report["windows"]} ventanas de 3 s seguidas, '
              f'{report["saved"]} tomas {verb}' + (', reflejadas a mano derecha' if report['flipped'] else '')
              + (f', mano en reposo quitada en {report["rest_cleared"]} fotogramas' if report.get('rest_cleared') else ''), flush=True)
        for reason in report['skipped']:
            print(f'    descartada {reason}', flush=True)
    print(f'Total: {total} tomas' + ('' if args.guardar else ' (no se guardó nada: agrega --guardar)'))


if __name__ == '__main__':
    main()
