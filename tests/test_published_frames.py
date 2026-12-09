import unittest
import numpy as np
from tools.collect_words249 import published_frames_to_sequence


class PublishedFramesTests(unittest.TestCase):
    def test_resampling_uses_only_published_observations(self):
        frames=np.ones((13,492),np.float32)
        frames[:,366:]=np.arange(1,14)[:,None]
        sequence=published_frames_to_sequence(frames)
        self.assertEqual(sequence.shape,(30,492))
        for row in sequence:
            self.assertTrue(any(np.array_equal(row,frame) for frame in frames))
        np.testing.assert_array_equal(sequence[0],frames[0])
        np.testing.assert_array_equal(sequence[-1],frames[-1])

    def test_missing_hands_are_not_reconstructed(self):
        frames=np.ones((13,492),np.float32)
        frames[6,366:]=0
        out=published_frames_to_sequence(frames)
        self.assertTrue(np.any(np.all(out[:,366:]==0,axis=1)))
        frames[7:10,366:]=0
        with self.assertRaises(ValueError):
            published_frames_to_sequence(frames)

    def test_same_missing_hand_limit_as_the_camera_importer(self):
        frames=np.ones((20,492),np.float32)
        frames[5:9,366:]=0
        out=published_frames_to_sequence(frames)
        self.assertTrue(np.any(np.all(out[:,366:]==0,axis=1)))
        frames[9,366:]=0
        with self.assertRaises(ValueError):
            published_frames_to_sequence(frames)
