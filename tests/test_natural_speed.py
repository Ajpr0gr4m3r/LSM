import os
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')

from motion_features import augment_speed  # noqa: E402
from recognition_features import _reference_array, nearest_distance  # noqa: E402
from web_app import fill_hand_gaps  # noqa: E402


# Señar a velocidad natural: manos perdidas por desenfoque y señas más rápidas.
class NaturalSpeedTests(unittest.TestCase):
    def test_short_hand_loss_is_rebuilt_between_seen_frames(self):
        frames = np.ones((6, 492), np.float32)
        frames[:, 366:429] = np.arange(6)[:, None]
        frames[0, 366:429] = 10
        frames[2:4, 366:429] = 0  # la mano se perdió dos cuadros
        times = np.arange(6) * .1
        filled = fill_hand_gaps(frames, times)
        np.testing.assert_allclose(filled[2, 366:429], 2, rtol=1e-5)
        np.testing.assert_allclose(filled[3, 366:429], 3, rtol=1e-5)
        np.testing.assert_array_equal(filled[:, 429:492], frames[:, 429:492])  # la otra mano no cambia

    def test_long_or_unclosed_gaps_are_never_invented(self):
        frames = np.ones((25, 492), np.float32)
        frames[1:20, 366:429] = 0   # 1.9 s sin mano: demasiado largo
        frames[22:, 429:492] = 0    # al final: aún no reaparece
        filled = fill_hand_gaps(frames, np.arange(25) * .1, max_gap=1.)
        self.assertFalse(np.any(filled[1:20, 366:429]))
        self.assertFalse(np.any(filled[22:, 429:492]))

    def test_fast_variant_keeps_order_and_ends_in_the_window(self):
        points = np.zeros((2, 30, 492), np.float32)
        points[:, :, 0] = np.arange(30)
        points[:, :, 366:429] = 1
        targets = np.eye(2, dtype=np.float32)
        fast, y = augment_speed(points, targets, seed=1)
        self.assertEqual(fast.shape, points.shape)
        np.testing.assert_array_equal(y, targets)
        for sequence in fast[:, :, 0]:
            self.assertTrue(np.all(np.diff(sequence) >= 0))  # nunca invierte el recorrido
            self.assertEqual(sequence[0], 0)                 # empieza sosteniendo la postura inicial
            self.assertEqual(sequence[-1], 29)               # termina al final de la seña
            self.assertGreater(np.sum(sequence == 0), 5)     # la seña ocupa menos tiempo

    def test_references_are_converted_once_with_the_same_result(self):
        references = np.random.default_rng(0).random((5, 8)).tolist()
        descriptor = np.full(8, .5)
        first = nearest_distance(descriptor, references)
        self.assertIs(_reference_array(references), _reference_array(references))
        expected = np.mean(np.sort(np.sqrt(np.mean((np.asarray(references) - descriptor) ** 2, axis=1)))[:3])
        self.assertAlmostEqual(first, float(expected))


if __name__ == '__main__':
    unittest.main()


# Modo rápido: en una computadora lenta se omite lo no indispensable.
class LightModeTests(unittest.TestCase):
    def test_slow_processing_turns_light_mode_on_and_fast_turns_it_off(self):
        import web_app
        from unittest.mock import patch
        runtime = web_app.Runtime()
        sid = runtime.new_session('lsm')
        session = runtime.session(sid)
        slow = {'timings_ms': {}}
        with patch.object(runtime, '_process_frame', return_value=slow), \
             patch('web_app.time.perf_counter', side_effect=[0., .4, 1., 1.4, 2., 2.4]):
            for _ in range(3):
                result = runtime._frame({'session': sid})
        self.assertTrue(session.light_mode)
        self.assertTrue(result['light_mode'])
        ticks = [x for i in range(30) for x in (i * 1., i * 1. + .01)]
        with patch.object(runtime, '_process_frame', return_value={'timings_ms': {}}), \
             patch('web_app.time.perf_counter', side_effect=ticks):
            for _ in range(30):
                runtime._frame({'session': sid})
        self.assertFalse(session.light_mode)

    def test_light_mode_keeps_holistic_hands_without_extra_detectors(self):
        import types
        import web_app
        from unittest.mock import patch
        runtime = web_app.Runtime()
        session = web_app.Session('lsm')
        session.light_mode = True
        result = types.SimpleNamespace()
        with patch('utils.hands_detected', return_value=True), \
             patch('utils.extract_keypoints', return_value=np.zeros(492, np.float32)), \
             patch('web_app.landmark_quality', return_value={'usable': True}), \
             patch.object(runtime, 'refine_downward_hand', side_effect=AssertionError('no debe afinar')):
            self.assertEqual(runtime.recover_hand_tracking(session, None, result, 10.), (result, False))


# Señas dentro de una frase: la ventana empieza con el final de otra seña.
class SentenceContextTests(unittest.TestCase):
    def test_sign_ends_the_window_after_another_signs_tail(self):
        from motion_features import augment_context
        points = np.zeros((2, 30, 492), np.float32)
        points[0, :, 0] = 100 + np.arange(30)   # seña A
        points[1, :, 0] = 200 + np.arange(30)   # seña B
        points[:, :, 366:429] = 1
        targets = np.eye(2, dtype=np.float32)
        mixed, y = augment_context(points, targets, seed=3)
        np.testing.assert_array_equal(y, targets)
        self.assertEqual(mixed[0, -1, 0], 129)          # termina en el final de A
        self.assertTrue(np.any(mixed[0, :5, 0] >= 200))  # empieza con el final de B
        self.assertEqual(mixed[1, -1, 0], 229)
        self.assertTrue(np.any(mixed[1, :5, 0] < 200))


# Celulares: el navegador manda los puntos y el servidor solo reconoce.
class DevicePointsTests(unittest.TestCase):
    def test_points_skip_images_and_invalid_points_are_rejected(self):
        import web_app
        from unittest.mock import patch
        runtime = web_app.Runtime()
        sid = runtime.new_session('lsm')
        points = np.zeros(492, np.float32)
        points[366:429] = .5
        with patch.object(runtime, 'training', return_value=False), \
             patch.object(runtime, 'recognize', side_effect=lambda s, p, h, q, out, now, payload: out) as recognize:
            result = runtime.frame({'session': sid, 'points': points.tolist(), 'mode': 'test', 'show_hand_rig': True})
        self.assertTrue(result['local_tracking'])
        self.assertTrue(result['hands'])
        self.assertEqual(len(result['hand_rig']), 1)
        np.testing.assert_allclose(recognize.call_args.args[1], points)
        with patch.object(runtime, 'training', return_value=False):
            for bad in ([0.] * 10, [float('nan')] * 492, [99.] * 492, 'texto'):
                with self.assertRaises(ValueError):
                    runtime.frame({'session': sid, 'points': bad, 'mode': 'test'})


class WordEarlyWindowTests(unittest.TestCase):
    """Modelos sin variantes rápidas: palabras desde 1 s de manos; letras, ventana completa."""

    def run_frames(self, predicted, seconds):
        import web_app
        from unittest.mock import patch
        runtime = web_app.Runtime()
        session = web_app.Session('lsm')
        labels = [{'id': 'a', 'text': 'A'}, {'id': 'hola', 'text': 'Hola'}]
        metadata = {'labels': labels, 'version': 'prueba', 'decision_input': 'single-window-v1'}
        probs = np.array([.95, .05] if predicted == 'A' else [.05, .95], np.float32)
        frame = np.zeros(492, np.float32)
        frame[:132] = .5
        frame[366:429] = .4
        seen = []
        with patch.object(runtime, 'load_model', return_value=(object(), metadata)), \
             patch.object(web_app, 'model_predict', return_value=probs[None]), \
             patch.object(web_app, 'decision_details', return_value={'accepted': True}):
            for step in range(int(seconds * 10)):
                out = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                       'rejection_reason': None, 'rejection_code': None}
                result = runtime.recognize(session, frame, True, {'usable': True, 'message': ''}, out,
                                           1000. + step / 10, {'mode': 'test'})
                if result.get('candidate'):
                    seen.append(round(step / 10, 1))
        return seen

    def test_word_is_read_before_the_full_window(self):
        seen = self.run_frames('Hola', 1.6)
        self.assertTrue(seen)
        self.assertLess(seen[0], 1.5)

    def test_letter_waits_for_the_full_window(self):
        self.assertEqual(self.run_frames('A', 2.5), [])
        self.assertTrue(self.run_frames('A', 3.3))
