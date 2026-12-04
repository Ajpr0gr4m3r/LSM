import os
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')

from web_app import timed_history  # noqa: E402


# La ventana por tiempo debe cubrir siempre 3 s aunque lleguen menos cuadros.
class TimedWindowTests(unittest.TestCase):
    def test_frames_at_ten_fps_are_returned_unchanged(self):
        frames = np.random.default_rng(1).random((40, 492), dtype=np.float32)
        times = 100 + np.arange(40) * .1
        np.testing.assert_array_equal(timed_history(frames, times, .1), frames)

    def test_slow_camera_is_resampled_to_the_trained_rate(self):
        frames = np.random.default_rng(2).random((40, 492), dtype=np.float32)
        times = 100 + np.arange(40) * .1
        slow = timed_history(frames[::3], times[::3], .1)
        # 14 cuadros a ~3.3 fps cubren 3.9 s: 40 posiciones a 10 fps.
        self.assertEqual(len(slow), 40)
        np.testing.assert_allclose(slow[-1], frames[39])
        np.testing.assert_allclose(slow[-2], (frames[36] + 2 * frames[39]) / 3, rtol=1e-5)

    def test_missing_hand_is_never_interpolated_into_existence(self):
        frames = np.ones((3, 492), dtype=np.float32)
        frames[1, 366:429] = 0
        window = timed_history(frames, np.array([0., .3, .6]), .1)
        left = [bool(np.any(row[366:429])) for row in window]
        self.assertEqual(left, [True, True, False, False, False, True, True])


if __name__ == '__main__':
    unittest.main()
