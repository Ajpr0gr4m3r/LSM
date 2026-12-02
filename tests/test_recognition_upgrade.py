import collections
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from config import FEATURE_DIM
from recognition_features import (ADAPTIVE_PREPROCESSING, CHEST_PREPROCESSING,
    adaptive_landmarks, feature_dimension, prepare_sequence, regions)
from recognition_runtime import confusion_summary, segment_windows, held_motion
import synthetic_dataset
from test_synthetic import sequence


class AdaptiveFeaturesTests(unittest.TestCase):
    def test_missing_points_reset_filter_without_fabricating_motion(self):
        raw = sequence(moving=True)
        regions(raw)[-1][10:14] = 0
        filtered = adaptive_landmarks(raw)
        self.assertFalse(np.any(regions(filtered)[-1][10:14]))
        np.testing.assert_array_equal(regions(filtered)[-1][14], regions(raw)[-1][14])
        np.testing.assert_array_equal(raw, raw.copy())

    def test_fast_motion_is_preserved_but_static_jitter_is_reduced(self):
        raw = sequence()
        noisy = raw.copy()
        rng = np.random.default_rng(4)
        regions(noisy)[-1][:, 8, :2] += rng.normal(0, .0003, (30, 2))
        filtered = adaptive_landmarks(noisy)
        self.assertLess(np.var(regions(filtered)[-1][:, 8, :2] - regions(raw)[-1][:, 8, :2]),
                        np.var(regions(noisy)[-1][:, 8, :2] - regions(raw)[-1][:, 8, :2]))
        moving = raw.copy()
        regions(moving)[-1][15:, :, 0] += .1
        np.testing.assert_allclose(regions(adaptive_landmarks(moving))[-1][15], regions(moving)[-1][15])

    def test_versioned_orientation_translation_scale_and_shared_representation(self):
        raw = sequence(moving=True)
        untouched = raw.copy()
        features = prepare_sequence(raw, ADAPTIVE_PREPROCESSING)
        self.assertEqual(features.shape, (30, feature_dimension(ADAPTIVE_PREPROCESSING)))
        self.assertTrue(np.isfinite(features).all())
        np.testing.assert_array_equal(raw, untouched)
        np.testing.assert_array_equal(features, prepare_sequence(raw, ADAPTIVE_PREPROCESSING))
        translated = raw.copy()
        for region in regions(translated):
            mask = np.any(region[..., :3] != 0, axis=-1)
            region[..., :3] = np.where(mask[..., None], region[..., :3]*.8 + [.02, .03, 0], 0)
        # Local hand geometry is invariant to camera distance/position.
        varied = prepare_sequence(translated, ADAPTIVE_PREPROCESSING)
        np.testing.assert_allclose(features[:, FEATURE_DIM:FEATURE_DIM+128],
                                   varied[:, FEATURE_DIM:FEATURE_DIM+128], atol=1e-5)
        rotated = raw.copy()
        hand = regions(rotated)[-1]
        hand[..., :2] = hand[:, :1, :2] - (hand[..., :2]-hand[:, :1, :2])
        self.assertFalse(np.allclose(features, prepare_sequence(rotated, ADAPTIVE_PREPROCESSING)))
        # V6 remains a separate representation; never silently refilter old weights.
        self.assertEqual(prepare_sequence(raw, CHEST_PREPROCESSING).shape, features.shape)

    def test_segments_preserve_direction_and_endpoints(self):
        raw = sequence(moving=True)
        windows = segment_windows(raw)
        self.assertEqual([x.shape for x in windows], [(30, FEATURE_DIM)]*2)
        for view in windows:
            np.testing.assert_array_equal(view[-1], raw[-1])
            self.assertTrue(np.all(np.diff(regions(view)[-1][:, 0, 0]) >= 0))

    def test_confusions_are_learned_for_arbitrary_labels(self):
        summary = confusion_summary([[.9,.1], [.6,.4], [.1,.9]], [0,1,1], [{'id':'foo'}, {'id':'bar'}])
        self.assertEqual(summary['pairs'], [{'labels':['foo','bar'], 'errors':1}])
        self.assertEqual(summary['matrix'], [[1,0],[1,1]])

    def test_completed_motion_hold_never_applies_without_evidence(self):
        raw = sequence()
        self.assertFalse(held_motion(raw, raw[-8:], 0, {}))
        meta = {'motion_profile': {'moving_classes':[0], 'tail_speed_reference': .02},
                'hand_guard': {'classes':[{'max_distance':.1}]}}
        self.assertTrue(held_motion(raw, raw[-8:], 0, meta))
        changed = raw.copy()
        regions(changed)[-1][:, 20, 0] += .2
        self.assertFalse(held_motion(changed, raw[-8:], 0, meta))


class ScenarioSelectionTests(unittest.TestCase):
    def test_rare_scenarios_survive_with_limits_and_provenance(self):
        raw = sequence()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch('synthetic_dataset.synthetic_dir', return_value=root), \
                 patch('synthetic_dataset.validate_label'):
                for i in range(32):
                    varied = raw.copy(); varied[0, 0] = i/1000
                    synthetic_dataset.save_synthetic('lsm', 'foo', varied,
                        {'origin':'dataset', 'source_digest':'train',
                         'scenario': 'cerca' if i < 30 else 'lejos', 'illumination':'original'})
                synthetic_dataset.save_synthetic('lsm', 'foo', raw,
                    {'origin':'dataset', 'source_digest':'test', 'scenario':'prohibido'})
                a, y, summary = synthetic_dataset.select_for_training('lsm', ['foo'], {'train'}, {'test'}, [6])
                b, _, repeat = synthetic_dataset.select_for_training('lsm', ['foo'], {'train'}, {'test'}, [6])
                self.assertEqual(a.shape, (6, 30, FEATURE_DIM))
                self.assertEqual(summary['excluded_leak'], 1)
                self.assertEqual(summary['scenarios']['foo']['lejos / original'], 2)
                self.assertEqual(summary, repeat)
                np.testing.assert_array_equal(a, b)


class ReplayProtocolTests(unittest.TestCase):
    def test_hold_does_not_replay_the_end_backwards_and_records_later_errors(self):
        spec = importlib.util.spec_from_file_location('replay', Path(__file__).resolve().parents[1]/'tools/replay_recognition.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        class Session:
            stride = 1
            recognition_trace = collections.deque([{}])
            def __init__(self, language): pass
        frames = []
        class Runtime:
            def recognize(self, session, frame, *args):
                frames.append(frame.copy())
                return {'candidate': {'id':'a'}, 'confirmed': {'id':'a' if len(frames)==30 else 'b'}
                        if len(frames) in (30, 35) else None}
        raw = sequence(moving=True)
        result = module.replay(Runtime(), Session, {'id':'a'}, raw, 10, 10)
        np.testing.assert_array_equal(frames[-1], raw[-1])
        self.assertEqual([r['label'] for r in result['confirmations']], ['a', 'b'])

    def test_new_runtime_keeps_calibrated_thresholds_and_never_reflects_a_letter(self):
        import types
        import web_app
        metadata = {'labels':[{'id':'i','text':'I'},{'id':'j','text':'J'}],
                    'preprocessing':ADAPTIVE_PREPROCESSING, 'created_at':'test',
                    'recognition_runtime':'general-temporal-v1', 'decision_input':'single-window-v1',
                    'decision_policy':{'threshold':.98,'margin':.1}, 'stability_frames':5}
        class Model:
            def __call__(self, *args, **kwargs):
                return types.SimpleNamespace(numpy=lambda:np.array([[.91,.09]],np.float32))
        runtime = web_app.Runtime(); session = web_app.Session('lsm'); raw = sequence()[0]
        with patch.object(runtime,'load_model',return_value=(Model(),metadata)), \
             patch.object(runtime,'retry_viewpoint',return_value=None), \
             patch.object(runtime,'retry_i_with_other_hand',side_effect=AssertionError('Letter-specific retry')):
            for i in range(170):
                result = runtime.recognize(session,raw,True,{'usable':True,'message':''},
                    {'confirmed':None},1000+i*.2,{'mode':'test','expected_label':'i'})
        self.assertIsNone(result['confirmed'])
        self.assertEqual(result['rejection_code'],'confidence')
        self.assertEqual(len(session.recognition_trace),120)
        self.assertEqual(session.recognition_trace[-1]['expected'],'i')
        self.assertIn('inference',result['timings_ms'])

    def test_diagnostics_are_admin_only_and_bound_to_the_camera_owner(self):
        import types
        import team_access
        runtime = types.SimpleNamespace(session=lambda identifier: types.SimpleNamespace(owner_id='owner'))
        with self.assertRaises(PermissionError):
            team_access.authorize(runtime, {'id':'owner'}, '/api/recognition/diagnostics', {'session':'a'})
        with self.assertRaises(PermissionError):
            team_access.authorize(runtime, {'id':'other','studio_admin':True}, '/api/recognition/diagnostics', {'session':'a'})
        team_access.authorize(runtime, {'id':'owner','studio_admin':True}, '/api/recognition/diagnostics', {'session':'a'})


if __name__ == '__main__':
    unittest.main()
