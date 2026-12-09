import unittest
import numpy as np
from tools.collect_human_numbers import hands_to_sequence


class HumanNumberTests(unittest.TestCase):
    def test_one_static_observation_preserves_exact_hand_points(self):
        hand=np.arange(126,dtype=np.float32).reshape(1,126)/200
        out=hands_to_sequence(hand)
        self.assertEqual(out.shape,(30,492))
        self.assertFalse(out[:,:366].any())
        np.testing.assert_array_equal(out[:,366:],np.repeat(hand,30,axis=0))

    def test_movement_and_missing_hand_are_not_invented(self):
        raw=np.arange(30*126,dtype=np.float32).reshape(30,126)/5000
        raw[4,:63]=0
        out=hands_to_sequence(raw)
        np.testing.assert_array_equal(out[:,366:],raw)
        self.assertFalse(out[4,366:429].any())
        with self.assertRaises(ValueError):hands_to_sequence(np.zeros((30,201)))
