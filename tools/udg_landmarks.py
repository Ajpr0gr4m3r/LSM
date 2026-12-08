"""Restore published UDG human recordings without inventing missing landmarks.

Source: https://doi.org/10.5281/zenodo.23744039 (CC BY 4.0).
The publisher supplies the exact inverse normalization and detection masks.
"""
import re
import numpy as np

POSE_INDICES = (2, 5, 11, 12, 13, 14, 15, 16)


def clip_number(name):
    match = re.fullmatch(r'Interprete_\d+/[^/]+/[^/]+(?:_(\d+)| \((\d+)\))\.npy', name)
    return int(match[1] or match[2]) if match else None


def restore_frames(coordinates, normalization, masks, length):
    coordinates = np.asarray(coordinates, dtype=np.float32)
    normalization = np.asarray(normalization, dtype=np.float32)
    masks = np.asarray(masks)
    if coordinates.ndim != 2 or coordinates.shape[1] != 153:
        raise ValueError('Formato de coordenadas UDG incompatible.')
    n = len(coordinates)
    if normalization.shape != (n, 4) or masks.shape != (n, 3):
        raise ValueError('Normalización o máscaras incompatibles.')
    if not 1 <= length <= n or not np.isfinite(coordinates[:length]).all() or not np.isfinite(normalization[:length]).all():
        raise ValueError('Longitud o coordenadas inválidas.')
    if np.any(normalization[:length, 3] <= 0) or not np.isin(masks[:length], [0, 1]).all():
        raise ValueError('Escalas o máscaras inválidas.')
    recovered = coordinates[:length].reshape(length, 51, 3) * normalization[:length, None, 3:4] + normalization[:length, None, :3]
    output = np.zeros((length, 492), dtype=np.float32)
    for channel, source, target in ((0, slice(0, 21), slice(366, 429)), (1, slice(21, 42), slice(429, 492))):
        output[:, target] = np.where(masks[:length, channel, None, None], recovered[:, source], 0).reshape(length, 63)
    for offset, index in enumerate(POSE_INDICES):
        output[:, index*4:index*4+3] = np.where(masks[:length, 2, None], recovered[:, 42+offset], 0)
        # The publication lacks visibility scores; this is binary presence only.
        output[:, index*4+3] = masks[:length, 2]
    # Mouth midpoint cannot reconstruct a face mesh. Keep all face fields absent.
    return output


def to_sequence(frames):
    present = np.any(frames[:, 366:] != 0, axis=1)
    if not present.any():
        raise ValueError('No hay manos observadas.')
    first, last = np.flatnonzero(present)[[0, -1]]
    # Same active-span convention as Seña's video importer: discard leading and
    # trailing idle frames, retain two context frames, keep internal gaps intact.
    frames = frames[max(0, first-2):min(len(frames), last+3)]
    present = np.any(frames[:, 366:] != 0, axis=1)
    if len(frames) < 15 or present.mean() < .9:
        raise ValueError('Detecciones de manos insuficientes.')
    # Select observed frames, never interpolate through a missing hand.
    return frames[np.round(np.linspace(0, len(frames)-1, 30)).astype(int)].copy()
