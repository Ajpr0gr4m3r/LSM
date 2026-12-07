import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')

import recognition_decision  # noqa: E402
from recognition_decision import held_shape_score  # noqa: E402


# Con la mano quieta decide la forma, no la trayectoria contra otras letras.
class HeldShapeTests(unittest.TestCase):
    metadata = {'temporal_guard': {'classes': [{'rival_classes': [1]}, {}]},
                'hand_guard': {'version': 'finger-contrast-v2', 'classes': [{'references': 0}, {'references': 1}]}}

    def score(self, still=True, fraction=.6, own=.3, distances=(.6, 1.)):
        points = np.zeros((30, 492), np.float32)
        with patch.object(recognition_decision, 'held_pose_parts', return_value=(own, still, fraction)), \
             patch.object(recognition_decision, 'hand_descriptor', return_value=None), \
             patch.object(recognition_decision, 'nearest_distance', side_effect=lambda d, refs: distances[refs]):
            return held_shape_score(points, 0, self.metadata)

    def test_still_pose_clearly_closer_to_its_shape_is_accepted(self):
        self.assertEqual(self.score(), .3)

    def test_shape_as_close_to_a_rival_stays_rejected(self):
        # Como una T propuesta como A: la forma no se separa de la rival.
        self.assertIsNone(self.score(distances=(.95, 1.)))

    def test_moving_hand_or_motion_sign_does_not_change(self):
        self.assertIsNone(self.score(still=False))
        self.assertIsNone(self.score(fraction=.1))  # J, Ñ: sus ejemplos se mueven
        self.assertIsNone(self.score(own=1.3))


if __name__ == '__main__':
    unittest.main()
