"""Recorte conservador de videos publicados que contienen UNA seña etiquetada.

No usa esta heurística para conversaciones, señas cerca de las piernas o videos
sin glosa verificada. La cadencia y el tramo original se guardan como metadatos.
"""
import numpy as np
from capture_quality import landmark_quality, sequence_quality
from config import SEQUENCE_LENGTH


def upper_body_performance(frames, sampling_fps):
    """Extrae una ejecución de torso/manos; nunca crea otra toma del mismo video."""
    frames = np.asarray(frames, np.float32)
    if frames.ndim != 2 or frames.shape[1] != 492 or not np.isfinite(frames).all():
        raise ValueError('Observaciones humanas incompatibles.')
    pose = frames[:, :132].reshape(-1, 33, 4)
    shoulders = pose[:, [11, 12], 1].mean(axis=1)
    hips = pose[:, [23, 24], 1].mean(axis=1)
    visible = np.all(pose[:, [11, 12, 23, 24], 3] >= .5, axis=1)
    torso = hips - shoulders
    raised = np.zeros(len(frames), bool)
    for region in (slice(366, 429), slice(429, 492)):
        hand = frames[:, region].reshape(-1, 21, 3)
        raised |= (np.any(hand != 0, axis=(1, 2)) & visible & (torso > .05)
                   & (hand[:, 0, 1] < hips - .1 * torso))
    indices = np.flatnonzero(raised)
    if len(indices) < max(15, int(sampling_fps * .5)):
        raise ValueError('No hay suficientes observaciones de la ejecución completa.')
    first, last = int(indices[0]), int(indices[-1])
    # El contexto humano observado conserva la subida/bajada de los brazos.
    context = max(1, round(sampling_fps * .1))
    first, last = max(0, first-context), min(len(frames)-1, last+context)
    active = frames[first:last+1]
    if np.mean([landmark_quality(frame)['usable'] for frame in active]) < .8:
        raise ValueError('Hay demasiadas detecciones defectuosas en la ejecución.')
    selected = np.round(np.linspace(0, len(active)-1, SEQUENCE_LENGTH)).astype(int)
    sequence = active[selected].copy()
    quality = sequence_quality(sequence)
    if quality['low_quality']:
        raise ValueError('La secuencia final no pasa los controles de calidad.')
    return sequence, {'source_sampling_fps': sampling_fps,
                      'source_time_seconds': [first/sampling_fps, (last+1)/sampling_fps],
                      'source_observations': len(active), 'quality': quality,
                      'temporal_normalization': 'Una ejecución humana completa, remuestreada a 30 observaciones; no es una nueva repetición del mismo video.'}
