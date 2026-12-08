import unittest
import numpy as np
from tools.udg_landmarks import restore_frames, to_sequence, clip_number


class UdgLandmarksTests(unittest.TestCase):
    def test_both_published_filename_conventions_exclude_auxiliary_arrays(self):
        self.assertEqual(clip_number('Interprete_01/ahora/ahora (1).npy'),1)
        self.assertEqual(clip_number('Interprete_04/ahora/ahora_003.npy'),3)
        self.assertIsNone(clip_number('Interprete_01/ahora/ahora (1)_mask.npy'))
        self.assertIsNone(clip_number('Interprete_04/ahora/ahora_003_norm.npy'))

    def test_inverse_preserves_observations_and_missing_regions(self):
        rng = np.random.default_rng(4)
        original = rng.normal(size=(20, 51, 3)).astype(np.float32)
        norm = np.tile([.45, .4, -.1, .2], (20, 1)).astype(np.float32)
        normalized = (original - norm[:, None, :3]) / norm[:, None, 3:4]
        mask = np.ones((20, 3), bool)
        mask[5, 0] = False
        mask[6, 2] = False
        out = restore_frames(normalized.reshape(20, 153), norm, mask, 18)
        self.assertEqual(out.shape, (18, 492))
        np.testing.assert_allclose(out[0, 366:429], original[0, :21].ravel(), atol=1e-6)
        np.testing.assert_allclose(out[0, 11*4:11*4+3], original[0, 44], atol=1e-6)
        self.assertFalse(out[5, 366:429].any())
        self.assertFalse(out[6, :132].any())
        self.assertFalse(out[:, 132:366].any())
        self.assertFalse(out[:, :8].any())

    def test_length_discards_padding_and_never_creates_new_observations(self):
        raw = np.ones((150, 153), np.float32)
        norm = np.tile([0, 0, 0, 1], (150, 1))
        mask = np.ones((150, 3))
        frames = restore_frames(raw, norm, mask, 60)
        self.assertEqual(len(frames), 60)
        self.assertEqual(to_sequence(frames).shape, (30, 492))
        frames[20, 366:] = 0
        out = to_sequence(frames)
        self.assertTrue(all(any(np.array_equal(row, f) for f in frames) for row in out))
        mask[1, 0] = 2
        with self.assertRaises(ValueError):
            restore_frames(raw, norm, mask, 60)


if __name__ == '__main__':
    unittest.main()
