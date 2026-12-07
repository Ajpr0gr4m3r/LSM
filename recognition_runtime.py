"""General temporal helpers; no letter names or changes to acceptance thresholds."""
from __future__ import annotations

import numpy as np


def motion_retry_needed(probabilities, metadata):
    """Route expensive temporal retries using predictions and learned rivals."""
    moving = set((metadata.get('motion_profile') or {}).get('moving_classes', []))
    if not moving:
        return False
    likely = set(np.argsort(probabilities)[-3:].tolist())
    labels = metadata.get('labels', [])
    winner = labels[int(np.argmax(probabilities))]['id']
    by_id = {row['id']: i for i, row in enumerate(labels)}
    for pair in (metadata.get('learned_confusions') or {}).get('pairs', []):
        if winner in pair['labels']:
            likely.update(by_id[label] for label in pair['labels'] if label in by_id)
    return bool(moving & likely)


def segment_windows(history, length=30):
    """Two complete ordered views of a shorter gesture ending now.

    Resampling changes speed, never direction. Both views must independently
    pass the model's calibrated shape, motion and confidence checks. This is
    a retry, not a claim that an arbitrary partial gesture is complete.
    """
    history = np.asarray(history, dtype=np.float32)
    return [history[-size:][np.rint(np.linspace(0, size-1, length)).astype(int)]
            for size in (18, 24) if len(history) >= size]


def held_motion(points, reference, class_index, metadata):
    """A completed moving sign cannot become a static rival while still held.

    Use learned class geometry and tail speed, retain both hands/orientation.
    Rejecting a switch never confirms a class or synthesizes missing points.
    """
    from motion_features import motion_summary
    from recognition_features import hand_descriptor
    profile = metadata.get('motion_profile') or {}
    classes = (metadata.get('hand_guard') or {}).get('classes') or []
    if reference is None or class_index not in profile.get('moving_classes', []) or class_index >= len(classes):
        return False
    tail = np.asarray(points)[-8:]
    # Losing a hand must reset tracking, not preserve an artificial held pose.
    from recognition_features import regions
    for a, b in zip(regions(tail)[-2:], regions(reference)[-2:]):
        if not np.array_equal(np.any(a != 0, axis=(1, 2)), np.any(b != 0, axis=(1, 2))):
            return False
    guard = metadata['hand_guard']
    current = hand_descriptor(tail, True, guard.get('descriptor_version'))
    previous = hand_descriptor(reference, True, guard.get('descriptor_version'))
    distance = float(np.sqrt(np.mean((current - previous)**2)))
    radius = float(classes[class_index].get('max_distance', 0))
    return (radius > 0 and distance < .35 * radius and
            motion_summary(tail)['tail_speed'] <= profile.get('tail_speed_reference', 0))


def confusion_summary(probabilities, targets, labels):
    """Discover rivals from validation only, including future vocabulary."""
    probabilities, targets = np.asarray(probabilities), np.asarray(targets, dtype=int)
    winners = probabilities.argmax(axis=1)
    matrix = np.zeros((len(labels), len(labels)), dtype=int)
    np.add.at(matrix, (targets, winners), 1)
    pairs = []
    for i in range(len(labels)):
        for j in range(i+1, len(labels)):
            count = int(matrix[i, j] + matrix[j, i])
            if count:
                pairs.append({'labels': [labels[i]['id'], labels[j]['id']], 'errors': count})
    return {'source': 'validation-selection-only', 'matrix': matrix.tolist(),
            'label_ids': [row['id'] for row in labels],
            'pairs': sorted(pairs, key=lambda row: -row['errors'])}
