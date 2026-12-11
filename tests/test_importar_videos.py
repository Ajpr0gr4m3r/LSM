"""Importador de videos del equipo: nombres de archivo y corte por repeticiones."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

import importar_videos as iv  # noqa: E402


def video(pattern):
    """Fotogramas con hombros fijos; la mano derecha arriba ('A'), abajo ('r') o fuera ('-')."""
    frames = np.zeros((len(pattern), 492), np.float32)
    hands = []
    for i, state in enumerate(pattern):
        frames[i, 11 * 4:11 * 4 + 4] = [.7, .4, 0, 1]
        frames[i, 12 * 4:12 * 4 + 4] = [.3, .4, 0, 1]
        if state == '-':
            hands.append([False, False])
            continue
        y = .35 if state == 'A' else .4 + 1.6 * .4
        frames[i, 366:429] = np.tile([.6, y, 0], 21)
        hands.append([True, False])
    return frames, hands


class ImportVideosTest(unittest.TestCase):
    def test_sign_name_from_file(self):
        self.assertEqual(iv.sign_from_filename('nosotros_1.mp4'), 'nosotros')
        self.assertEqual(iv.sign_from_filename('C:/videos/Esto-2.MOV'), 'Esto')
        self.assertEqual(iv.sign_from_filename('para (3).mp4'), 'para')
        self.assertEqual(iv.sign_from_filename('buenos_dias_2.mp4'), 'buenos dias')
        self.assertEqual(iv.key('Más'), iv.key('mas'))

    def test_repetitions_split_on_rest_and_close_short_gaps(self):
        pattern = 'r' * 10 + 'A' * 15 + 'r' * 10 + 'A' * 9 + '--' + 'A' * 9 + '-' * 10 + 'AAA' + 'r' * 5
        frames, hands = video(pattern)
        self.assertEqual(iv.segments(frames, hands), [(10, 24), (35, 54), (65, 67)])

    def test_hands_leaving_the_frame_also_separate_repetitions(self):
        frames, hands = video('-' * 8 + 'A' * 12 + '-' * 8 + 'A' * 12 + '-' * 8)
        self.assertEqual(iv.segments(frames, hands), [(8, 19), (28, 39)])

    def test_vertical_and_wide_videos_are_padded_to_camera_aspect(self):
        tall = iv.pad_to_camera(np.zeros((850, 474, 3), np.uint8))
        wide = iv.pad_to_camera(np.zeros((576, 1024, 3), np.uint8))
        same = iv.pad_to_camera(np.zeros((480, 640, 3), np.uint8))
        self.assertAlmostEqual(tall.shape[1] / tall.shape[0], 4 / 3, places=2)
        self.assertEqual(tall.shape[0], 850)
        self.assertAlmostEqual(wide.shape[1] / wide.shape[0], 4 / 3, places=2)
        self.assertEqual(wide.shape[1], 1024)
        self.assertEqual(same.shape, (480, 640, 3))

    def test_signing_hand_goes_to_right_block_and_resting_hand_is_removed(self):
        frames, _ = video('A' * 20)
        # La mano que seña está en el otro bloque y la de la derecha descansa abajo.
        frames[:, 429:492] = frames[:, 366:429]
        frames[:, 366:429] = np.tile([.6, .4 + 1.6 * .4, 0], 21)
        fixed, flipped, cleared = iv.normalize_hands(frames)
        self.assertTrue(flipped)
        self.assertEqual(cleared, 20)
        self.assertTrue(np.all(fixed[:, 366 + 1] < .4))      # muñeca arriba, en el bloque derecho
        self.assertFalse(np.any(fixed[:, 429:492]))          # la mano en reposo ya no está

    def test_right_handed_video_is_not_reflected(self):
        frames, _ = video('A' * 20)
        fixed, flipped, cleared = iv.normalize_hands(frames)
        self.assertFalse(flipped)
        self.assertEqual(cleared, 0)
        np.testing.assert_array_equal(fixed, frames)


if __name__ == '__main__':
    unittest.main()
