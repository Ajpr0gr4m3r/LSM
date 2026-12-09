import unittest
import numpy as np
from synthetic_media import sequence_from_frames, MediaError


class ShortHumanImportTests(unittest.TestCase):
    def observations(self):
        frames = np.zeros((50, 492), np.float32)
        # Una sola ejecución humana de 1.9 s entre dos tramos de reposo.
        frames[20:39, 366:] = .4
        return frames, [{} for _ in frames], [[20 <= i < 39, False] for i in range(50)]

    def test_padding_holds_observed_posture_instead_of_missing_context(self):
        frames, rigs, hands = self.observations()
        result = sequence_from_frames(frames, rigs, hands)
        self.assertEqual(result['sequence'].shape, (30, 492))
        self.assertTrue(np.all(np.any(result['sequence'][:, 366:] != 0, axis=1)))
        self.assertEqual(result['frames_read'], 50)

    def test_internal_missing_observations_are_not_fabricated(self):
        frames, rigs, hands = self.observations()
        frames[28, 366:] = 0; hands[28] = [False, False]
        result = sequence_from_frames(frames, rigs, hands)
        self.assertEqual(np.count_nonzero(~np.any(result['sequence'][:, 366:] != 0, axis=1)), 1)

    def test_too_short_observation_still_fails(self):
        frames, rigs, hands = self.observations()
        frames[20:27] = 0
        hands[20:27] = [[False, False] for _ in range(7)]
        with self.assertRaises(MediaError):
            sequence_from_frames(frames, rigs, hands)


if __name__ == '__main__':
    unittest.main()
