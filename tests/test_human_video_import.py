import unittest
import numpy as np
from test_synthetic import sequence
from human_video_import import upper_body_performance


class PublishedPerformanceTests(unittest.TestCase):
    def frames(self):
        frame = sequence()[0]
        result = np.repeat(frame[None], 90, axis=0)
        pose = result[:, :132].reshape(-1, 33, 4)
        pose[:, [23, 24], 1] = .85
        result[:30, 429:492].reshape(-1, 21, 3)[:, :, 1] += .3
        result[60:, 429:492].reshape(-1, 21, 3)[:, :, 1] += .3
        result[:, 132] = np.arange(90) / 1000
        return result

    def test_removes_outer_rest_and_keeps_only_observed_coordinates(self):
        frames = self.frames()
        result, metadata = upper_body_performance(frames, 30)
        self.assertEqual(result.shape, (30, 492))
        self.assertEqual(metadata['source_time_seconds'], [.9, 2.1])
        self.assertTrue(all(any(np.array_equal(sample, original) for original in frames) for sample in result))
        self.assertFalse(metadata['quality']['low_quality'])

    def test_missing_torso_never_silently_selects_a_gesture(self):
        frames = self.frames()
        frames[:, :132].reshape(-1, 33, 4)[:, [23, 24], 3] = 0
        with self.assertRaises(ValueError):
            upper_body_performance(frames, 30)

    def test_large_internal_detection_gap_still_rejects_the_performance(self):
        frames = self.frames()
        frames[39:51, 366:] = 0
        with self.assertRaisesRegex(ValueError, 'detecciones defectuosas'):
            upper_body_performance(frames, 30)


if __name__ == '__main__':
    unittest.main()
