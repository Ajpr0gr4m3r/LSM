"""Módulo de Matemáticas: características, variaciones, calibración y lectura en vivo."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import math_lsm


def hand(raised=True, fingers=1, wrist=(.4, .5)):
    """Mano sintética de prueba: dedos 1..n extendidos hacia arriba, los demás doblados."""
    points = np.zeros((21, 3), np.float32)
    x0, y0 = wrist
    points[0] = (x0, y0, 0)
    bases = {1: (-.03, 2, 3, 4), 2: (-.015, 5, 6, 8), 3: (0, 9, 10, 12), 4: (.015, 13, 14, 16), 5: (.03, 17, 18, 20)}
    for finger, (dx, mcp, pip, tip) in bases.items():
        points[mcp] = (x0 + dx, y0 - .1, 0)
        extended = finger - 1 < fingers if finger > 1 else fingers >= 5
        points[pip] = (x0 + dx, y0 - (.14 if extended else .12), 0)
        points[tip] = (x0 + dx, y0 - (.2 if extended else .09), 0)
        if finger == 2:
            points[7] = (x0 + dx, y0 - (.17 if extended else .1), 0)
        if finger == 3:
            points[11] = (x0 + dx, y0 - (.17 if extended else .1), 0)
        if finger == 4:
            points[15] = (x0 + dx, y0 - (.17 if extended else .1), 0)
        if finger == 5:
            points[19] = (x0 + dx, y0 - (.17 if extended else .1), 0)
    points[1] = (x0 - .02, y0 - .03, 0)
    if not raised:
        points[:, 1] += .35
    return points


def frame(left=None, right=None, shoulders=None):
    out = np.zeros(492, np.float32)
    if left is not None:
        out[366:429] = left.reshape(-1)
    if right is not None:
        out[429:492] = right.reshape(-1)
    if shoulders is not None:
        pose = out[:132].reshape(33, 4)
        pose[11] = (shoulders[0], shoulders[2], 0, 1)
        pose[12] = (shoulders[1], shoulders[2], 0, 1)
    return out


def mirrored(points):
    out = points.copy()
    out[:, 0] = 1 - out[:, 0]
    return out


class FeatureTests(unittest.TestCase):
    def test_reads_the_raised_hand_not_the_resting_one(self):
        both = frame(left=hand(raised=False, fingers=5, wrist=(.6, .5)), right=hand(fingers=2))
        only = frame(right=hand(fingers=2))
        np.testing.assert_allclose(math_lsm.frame_features(both), math_lsm.frame_features(only), atol=1e-6)

    def test_left_and_right_hand_give_the_same_reading(self):
        right = math_lsm.frame_features(frame(right=hand(fingers=3)))
        left = math_lsm.frame_features(frame(left=mirrored(hand(fingers=3))))
        np.testing.assert_allclose(right, left, atol=1e-5)

    def test_hand_at_the_waist_is_not_a_sign(self):
        shoulders = (.35, .55, .3)        # hombros a y=.3, ancho .2
        low = hand(wrist=(.45, .3 + .2 * (math_lsm.RAISED_LIMIT + .5)))
        self.assertIsNone(math_lsm.frame_features(frame(right=low, shoulders=shoulders)))
        chest = hand(wrist=(.45, .45))
        self.assertIsNotNone(math_lsm.frame_features(frame(right=chest, shoulders=shoulders)))

    def test_no_hands_means_no_reading(self):
        self.assertIsNone(math_lsm.frame_features(np.zeros(492, np.float32)))
        self.assertEqual(math_lsm.frame_features(frame(right=hand())).shape, (math_lsm.FEATURES,))


class VariationTests(unittest.TestCase):
    def test_variations_keep_the_hand_shape(self):
        rng = np.random.default_rng(0)
        take = np.repeat(frame(left=hand(raised=False, fingers=5, wrist=(.6, .5)), right=hand(fingers=2))[None], 30, 0)
        for _ in range(20):
            self.assertTrue(math_lsm.coherent(take, math_lsm.vary(take, rng)))

    def test_a_changed_finger_is_not_coherent(self):
        take = np.repeat(frame(right=hand(fingers=2))[None], 30, 0)
        other = np.repeat(frame(right=hand(fingers=4))[None], 30, 0)
        self.assertFalse(math_lsm.coherent(take, other))

    def test_generation_only_uses_training_takes(self):
        labels = [{'id': 'uno', 'text': 'Uno'}, {'id': 'dos', 'text': 'Dos'}]
        rng = np.random.default_rng(1)
        takes = []
        for fingers in (1, 2):
            items = []
            for _ in range(10):
                points = np.repeat(frame(right=hand(fingers=fingers, wrist=(.4 + rng.uniform(-.02, .02), .5)))[None], 30, 0)
                items.append((math_lsm.hashlib.sha256(points.tobytes()).hexdigest(), points))
            takes.append(items)
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(math_lsm, 'MODEL_ROOT', Path(tmp) / 'models'), \
                mock.patch.object(math_lsm, 'SYNTHETIC_ROOT', Path(tmp) / 'synthetic'), \
                mock.patch.object(math_lsm, 'real_takes', return_value=(labels, takes)):
            result = math_lsm.generate(25, log=lambda *_: None)
            split = json.loads((Path(tmp) / 'models' / 'split.json').read_text(encoding='utf-8'))
            self.assertEqual(result['generadas'], 25)
            files = list((Path(tmp) / 'synthetic').rglob('*.npz'))
            self.assertEqual(len(files), 25)
            for path in files:
                with np.load(path, allow_pickle=False) as data:
                    info = json.loads(str(data['metadata']))
                self.assertEqual(split[info['source_sha256']], 'train')
            self.assertIn('validation', split.values())
            self.assertIn('test', split.values())


class CalibrationTests(unittest.TestCase):
    def test_threshold_reaches_the_target_precision(self):
        rng = np.random.default_rng(2)
        targets = rng.integers(0, 3, 200)
        probs = np.full((200, 3), .1)
        probs[np.arange(200), targets] = .8
        wrong = rng.random(200) < .2
        probs[wrong, :] = [.45, .35, .2]
        policy = math_lsm.calibrate(probs, targets, np.zeros(200), 1.)
        self.assertGreaterEqual(policy['precision'], math_lsm.TARGET_PRECISION)
        self.assertGreater(policy['coverage'], .5)


def fake_bundle():
    """Un modelo de dos números que distingue 1 y 2 dedos (pesos a mano)."""
    one = math_lsm.frame_features(frame(right=hand(fingers=1)))
    two = math_lsm.frame_features(frame(right=hand(fingers=2)))
    mean, std = (one + two) / 2, np.ones_like(one)
    direction = (two - one) / np.linalg.norm(two - one)
    weights = np.stack([-direction, direction], axis=1).astype(np.float32) * 40
    reference = np.stack([one - mean, two - mean]).astype(np.float32)
    return {'layers': [((weights, np.zeros(2, np.float32)), 'softmax')], 'reference': reference,
            'mean': mean.astype(np.float32), 'std': std.astype(np.float32),
            'metadata': {'labels': [{'id': 'uno', 'text': 'Uno'}, {'id': 'dos', 'text': 'Dos'}],
                         'policy': {'threshold': .9, 'margin': .5, 'distance': .5}}}


class LiveReadingTests(unittest.TestCase):
    def test_confirms_after_stable_reads_and_only_once_per_gesture(self):
        bundle, reading, confirmed = fake_bundle(), math_lsm.MathReading(), []
        two = frame(right=hand(fingers=2))
        for index in range(12):
            result = reading.step(two, True, None, index / 10, bundle)
            if result.get('confirmed'):
                confirmed.append((index, result['confirmed']['text']))
        self.assertEqual([text for _, text in confirmed], ['Dos'])
        self.assertEqual(confirmed[0][0], 2 + math_lsm.STABLE_FRAMES - 1)
        # Retira la mano y vuelve a contestar: se puede confirmar otra vez.
        reading.step(np.zeros(492, np.float32), False, None, 2.5, bundle)
        again = [reading.step(two, True, None, 2.6 + i / 10, bundle).get('confirmed') for i in range(8)]
        self.assertTrue(any(again))

    def test_unknown_shape_is_not_found_never_the_nearest_number(self):
        bundle, reading = fake_bundle(), math_lsm.MathReading()
        fist = hand(fingers=0)
        fist[[8, 12, 16, 20], 0] += .05      # forma que no está en los ejemplos
        results = [reading.step(frame(right=fist), True, None, i / 10, bundle) for i in range(10)]
        self.assertFalse(any(r.get('confirmed') or r.get('candidate') for r in results))
        self.assertEqual(results[-1]['rejection_code'], 'math_not_found')
        self.assertIn('Seña no encontrada', results[-1]['rejection_reason'])


class CatalogTests(unittest.TestCase):
    def test_catalog_has_enough_signs_and_every_source_exists(self):
        data = math_lsm.catalog()
        self.assertGreaterEqual(len(data['señas']), math_lsm.MIN_SEARCH_ITEMS)
        sources = {item['id'] for item in data['fuentes']}
        for item in data['señas']:
            self.assertTrue(item['fuentes'])
            self.assertTrue(set(item['fuentes']) <= sources, item)
            # El catálogo dice dónde consultar la seña; no describe cómo se hace.
            self.assertNotIn('descripcion', item)
        self.assertTrue(all(source['url'].startswith('https://') for source in data['fuentes']))


if __name__ == '__main__':
    unittest.main()


class ServerMathModeTests(unittest.TestCase):
    """Con math: true el servidor lee solo números; sin él, el modelo general como siempre."""

    def run_frames(self, payload, count=10):
        import web_app
        runtime, session = web_app.Runtime(), web_app.Session('lsm')
        results = []
        with mock.patch.object(math_lsm, 'load_model', return_value=fake_bundle()), \
                mock.patch.object(runtime, '_recognize', side_effect=lambda *a: {'general': True, **a[4]}) as general:
            for step in range(count):
                out = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                       'rejection_reason': None, 'rejection_code': None}
                results.append(runtime.recognize(session, frame(right=hand(fingers=2)), True,
                                                 {'usable': True, 'message': ''}, out, 1000. + step / 10, payload))
        return results, general.call_count, session

    def test_math_mode_confirms_a_number_without_the_general_model(self):
        results, general_calls, session = self.run_frames({'mode': 'test', 'math': True})
        self.assertEqual(general_calls, 0)
        self.assertEqual([r['confirmed']['text'] for r in results if r.get('confirmed')], ['Dos'])
        self.assertTrue(all(r.get('math') for r in results))
        self.assertEqual(results[-1]['recognition_state'], 'accepted')

    def test_without_the_flag_the_general_model_reads(self):
        results, general_calls, _ = self.run_frames({'mode': 'test'}, 3)
        self.assertEqual(general_calls, 3)
        self.assertFalse(any(r.get('math') for r in results))
