"""Numerical contracts for experimental geometry; these are not accuracy tests."""
import unittest

import numpy as np

from test_synthetic import sequence
from tools.research_hand_representation import (
    dominant_summary, relational_summary, planar_bone_summary,
    finger_ray_summary, finger_reach_summary, arm_context_summary,
    affine_hand_summary,
)


class ResearchRepresentationTests(unittest.TestCase):
    def test_all_descriptors_are_finite_and_do_not_mutate_capture(self):
        for descriptor in (dominant_summary, relational_summary,
                           planar_bone_summary, finger_ray_summary,
                           finger_reach_summary, arm_context_summary,
                           affine_hand_summary):
            for raw in (sequence(moving=True), np.zeros_like(sequence())):
                before = raw.copy()
                with self.subTest(descriptor=descriptor.__name__):
                    actual = descriptor(raw)
                    self.assertEqual(actual.ndim, 1)
                    self.assertTrue(np.isfinite(actual).all())
                    np.testing.assert_array_equal(raw, before)

    def test_planar_descriptor_does_not_depend_on_sensor_depth(self):
        raw = sequence()
        changed = raw.copy()
        hand = changed[:, 429:492].reshape(-1, 21, 3)
        hand[:, :, 2] = np.random.default_rng(4).normal(size=hand[:, :, 2].shape)
        np.testing.assert_allclose(planar_bone_summary(raw),
                                   planar_bone_summary(changed), atol=1e-6)

    def test_relative_geometry_survives_hand_translation_and_uniform_scale(self):
        raw = sequence()
        changed = raw.copy()
        hand = changed[:, 429:492].reshape(-1, 21, 3)
        hand[:] = hand * 1.4 + np.array([.1, -.2, .02])
        for descriptor in (planar_bone_summary, finger_ray_summary,
                           finger_reach_summary):
            with self.subTest(descriptor=descriptor.__name__):
                np.testing.assert_allclose(descriptor(raw), descriptor(changed),
                                           atol=2e-5, rtol=2e-5)

    def test_pointing_direction_is_not_erased_by_normalization(self):
        raw = sequence()
        changed = raw.copy()
        hand = changed[:, 429:492].reshape(-1, 21, 3)
        local = hand[:, :, :2] - hand[:, :1, :2]
        hand[:, :, :2] = local @ np.array([[0., -1.], [1., 0.]]) + hand[:, :1, :2]
        for descriptor in (planar_bone_summary, finger_ray_summary,
                           finger_reach_summary):
            with self.subTest(descriptor=descriptor.__name__):
                self.assertFalse(np.allclose(descriptor(raw), descriptor(changed)))


if __name__ == '__main__':
    unittest.main()
