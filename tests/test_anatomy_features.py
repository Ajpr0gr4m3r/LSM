"""Cercanía mano–cuerpo (barbilla, mejillas, frente…) del preprocesamiento anatómico."""
import unittest
import numpy as np
from config import FACE_KEY_INDICES
from recognition_features import (ANATOMY_ANCHORS, ANATOMY_CHANNELS, ANATOMY_HAND_POINTS, ANATOMY_PREPROCESSING,
                                  ADAPTIVE_PREPROCESSING, anatomy_contacts, feature_dimension, prepare_sequence, regions)


def body(frames=30):
    raw = np.zeros((frames, 492), np.float32)
    pose, face, left, right = regions(raw)
    pose[:, 11] = [.40, .60, 0, 1]; pose[:, 12] = [.60, .60, 0, 1]; pose[:, 0] = [.50, .35, 0, 1]
    pose[:, 7] = [.44, .33, 0, 1]; pose[:, 8] = [.56, .33, 0, 1]
    for index, xy in {152: (.50, .45), 13: (.50, .41), 14: (.50, .42), 4: (.50, .37), 10: (.50, .25),
                      234: (.43, .35), 454: (.57, .35), 70: (.45, .29), 300: (.55, .29), 33: (.47, .32), 263: (.53, .32)}.items():
        face[:, FACE_KEY_INDICES.index(index)] = [*xy, 0]
    return raw, left, right


def column(side, hand_point, anchor):
    per_hand = len(ANATOMY_HAND_POINTS) * len(ANATOMY_ANCHORS) + 1
    return side * per_hand + ANATOMY_HAND_POINTS.index(hand_point) * len(ANATOMY_ANCHORS) + ANATOMY_ANCHORS.index(anchor)


class AnatomyTests(unittest.TestCase):
    def test_index_on_chin_reads_as_contact_and_far_anchor_as_neutral(self):
        raw, left, _ = body()
        left[:] = [.62, .70, 0]
        left[:, 8] = [.50, .45, 0]            # punta del índice en la barbilla
        out = anatomy_contacts(raw)
        self.assertEqual(out.shape, (30, ANATOMY_CHANNELS))
        self.assertGreater(out[0, column(0, 'índice', 'barbilla')], .95)
        self.assertLess(out[0, column(0, 'índice', 'hombro izquierdo')], out[0, column(0, 'índice', 'barbilla')])
        self.assertLess(out[0, column(0, 'palma', 'frente')], .3)

    def test_missing_hand_is_zero_and_flagged(self):
        raw, left, _ = body()
        left[:] = [.5, .45, 0]
        out = anatomy_contacts(raw)
        per_hand = len(ANATOMY_HAND_POINTS) * len(ANATOMY_ANCHORS) + 1
        self.assertEqual(out[0, per_hand - 1], 1)
        np.testing.assert_array_equal(out[:, per_hand:], 0)   # la mano derecha no está

    def test_prepare_sequence_appends_anatomy_to_adaptive(self):
        raw, left, _ = body()
        left[:] = [.5, .45, 0]
        features = prepare_sequence(raw, ANATOMY_PREPROCESSING)
        self.assertEqual(features.shape, (30, feature_dimension(ANATOMY_PREPROCESSING)))
        np.testing.assert_allclose(features[:, :feature_dimension(ADAPTIVE_PREPROCESSING)],
                                   prepare_sequence(raw, ADAPTIVE_PREPROCESSING))


if __name__ == '__main__':
    unittest.main()
