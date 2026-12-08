"""The joint experiment must never recycle reserved recordings."""
import unittest
import numpy as np
from tools.train_joint_conversation import frozen_clip_split


class JointSplitTests(unittest.TestCase):
    def test_vocabulary_growth_preserves_all_existing_roles(self):
        hashes = [f'{i:064x}' for i in range(16)]
        y = np.repeat([0, 1], 8)
        historical = {hashes[0]: 'test', hashes[1]: 'validation', hashes[2]: 'train'}
        _, mapping = frozen_clip_split(y, hashes, historical, {})
        extended = hashes + [f'{i:064x}' for i in range(16, 19)]
        targets = np.r_[y, [2, 2, 2]]
        parts, changed = frozen_clip_split(targets, extended, historical, mapping)
        self.assertTrue(all(changed[h] == role for h, role in mapping.items()))
        self.assertEqual(sorted(np.concatenate(parts).tolist()), list(range(len(targets))))
        for part in parts:
            self.assertEqual(set(targets[part]), {0, 1, 2})

    def test_conflicting_historical_role_is_rejected(self):
        with self.assertRaises(ValueError):
            frozen_clip_split(np.zeros(3), ['a', 'b', 'c'], {'a': 'test'}, {'a': 'train'})

    def test_duplicated_clips_cannot_supply_independence(self):
        with self.assertRaises(ValueError):
            frozen_clip_split(np.zeros(3), ['a', 'a', 'b'], {}, {})

    def test_missing_role_cannot_be_repaired_by_moving_test(self):
        with self.assertRaises(ValueError):
            frozen_clip_split(np.zeros(3), ['a', 'b', 'c'],
                              {'a': 'test', 'b': 'test', 'c': 'train'}, {})


if __name__ == '__main__':
    unittest.main()
