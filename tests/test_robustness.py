"""Zurdos, poca luz y encuadre: correcciones que salieron de la simulación de personas."""
import unittest
from unittest import mock

import cv2
import numpy as np

import handedness
import image_enhance
from capture_quality import framing_hint, landmark_quality


def body(left_hand=None, right_hand=None, shoulders=(.4, .6, .55), wrists=None):
    frame = np.zeros(492, np.float32)
    pose = frame[:132].reshape(33, 4)
    pose[0] = (.5, .35, 0, 1)
    pose[11] = (shoulders[0], shoulders[2], 0, 1)
    pose[12] = (shoulders[1], shoulders[2], 0, 1)
    for index, point in (wrists or {}).items():
        pose[index] = (*point, 0, .2)
    face = frame[132:366].reshape(78, 3)
    face[:, 0] = np.linspace(.45, .55, 78)
    face[:, 1] = .35
    if left_hand is not None:
        frame[366:429] = left_hand.reshape(-1)
    if right_hand is not None:
        frame[429:492] = right_hand.reshape(-1)
    return frame


def hand(x, y):
    points = np.zeros((21, 3), np.float32)
    points[:, 0] = x + np.linspace(-.03, .03, 21)
    points[:, 1] = y - np.linspace(0, .12, 21)
    return points


class HandednessTests(unittest.TestCase):
    def test_left_handed_window_is_mirrored_right_handed_is_not(self):
        right_handed = np.stack([body(left_hand=hand(.6, .6 - i * .005)) for i in range(30)])
        left_handed = np.stack([body(right_hand=hand(.4, .6 - i * .005)) for i in range(30)])
        self.assertFalse(handedness.left_handed(right_handed))
        self.assertTrue(handedness.left_handed(left_handed))
        mirrored, flipped = handedness.canonical(left_handed)
        self.assertTrue(flipped)
        self.assertTrue(np.any(mirrored[:, 366:429] != 0))
        self.assertFalse(np.any(mirrored[:, 429:492] != 0))
        np.testing.assert_allclose(mirrored[:, 366], 1 - left_handed[:, 429], atol=1e-6)

    def test_two_hands_mirror_only_when_the_other_hand_does_the_moving(self):
        still = hand(.6, .7)
        moving = [hand(.4, .6 - i * .01) for i in range(30)]
        both = np.stack([body(left_hand=still, right_hand=moving[i]) for i in range(30)])
        self.assertTrue(handedness.left_handed(both))
        both_normal = np.stack([body(left_hand=moving[i], right_hand=still) for i in range(30)])
        self.assertFalse(handedness.left_handed(both_normal))

    def test_mirror_twice_is_the_original(self):
        window = np.stack([body(left_hand=hand(.6, .6), right_hand=hand(.3, .7)) for _ in range(5)])
        twice = handedness.mirror(handedness.mirror(window))
        np.testing.assert_allclose(twice[:, :132], window[:, :132], atol=1e-6)
        np.testing.assert_allclose(twice[:, 366:], window[:, 366:], atol=1e-6)
        # La cara: solo el punto 93 (sin par guardado) se aproxima con 454.
        moved = np.any(np.abs(twice[:, 132:366] - window[:, 132:366]).reshape(5, 78, 3) > 1e-6, axis=(0, 2))
        self.assertLessEqual(int(moved.sum()), 1)

    def test_server_reads_a_left_handed_window_mirrored(self):
        import web_app
        runtime, session = web_app.Runtime(), web_app.Session('lsm')
        labels = [{'id': 'hola', 'text': 'Hola'}, {'id': 'si', 'text': 'Sí'}]
        metadata = {'labels': labels, 'version': 'prueba', 'decision_input': 'single-window-v1'}
        seen = []

        def predict(model, batch):
            seen.append(batch)
            return np.array([[.9, .1]], np.float32)
        with mock.patch.object(runtime, 'load_model', return_value=(object(), metadata)), \
                mock.patch.object(web_app, 'model_predict', side_effect=predict), \
                mock.patch.object(web_app, 'prepare_sequence', side_effect=lambda s, *_: s), \
                mock.patch.object(web_app, 'decision_details', return_value={'accepted': True}):
            result = None
            for step in range(32):
                out = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                       'rejection_reason': None, 'rejection_code': None}
                frame = body(right_hand=hand(.4, .6 - step * .004))
                result = runtime.recognize(session, frame, True, {'usable': True, 'message': ''}, out,
                                           1000. + step / 10, {'mode': 'test'})
        self.assertTrue(result.get('mirrored'))
        window = seen[-1][0]
        self.assertTrue(np.any(window[:, 366:429] != 0))
        self.assertFalse(np.any(window[:, 429:492] != 0))


class LightTests(unittest.TestCase):
    def test_dark_frames_are_brightened_good_light_is_untouched(self):
        rng = np.random.default_rng(0)
        good = rng.integers(60, 200, (120, 160, 3)).astype(np.uint8)
        same, action = image_enhance.enhance(good)
        self.assertIsNone(action)
        self.assertIs(same, good)
        dark = (good * .2).astype(np.uint8)
        fixed, action = image_enhance.enhance(dark)
        self.assertEqual(action, 'aclarar')
        self.assertGreater(image_enhance.measure(fixed)[0], image_enhance.measure(dark)[0] * 2)

    def test_overexposed_frames_are_not_darkened(self):
        bright = np.full((120, 160, 3), 240, np.uint8)
        self.assertIsNone(image_enhance.enhance(bright)[1])

    def test_can_be_disabled(self):
        dark = np.full((60, 80, 3), 20, np.uint8)
        with mock.patch.object(image_enhance, 'ENABLED', False):
            self.assertIsNone(image_enhance.enhance(dark)[1])


class FramingTests(unittest.TestCase):
    def pose(self, frame):
        return frame[:132].reshape(33, 4)

    def test_hands_below_the_image_say_how_to_fix_it(self):
        frame = body(wrists={15: (.45, 1.15), 16: (.55, 1.2)})
        hint = framing_hint(self.pose(frame), frame[366:429].reshape(21, 3), frame[429:492].reshape(21, 3))
        self.assertIn('se salen por abajo', hint)
        quality = landmark_quality(frame)
        self.assertIn('aléjate un paso', quality['message'])

    def test_too_close_and_too_far(self):
        close = body(left_hand=hand(.5, .6), shoulders=(.1, .9, .6))
        far = body(left_hand=hand(.5, .6), shoulders=(.47, .53, .6))
        self.assertIn('muy cerca', framing_hint(self.pose(close), close[366:429].reshape(21, 3), close[429:492].reshape(21, 3)))
        self.assertIn('lejos', framing_hint(self.pose(far), far[366:429].reshape(21, 3), far[429:492].reshape(21, 3)))

    def test_good_framing_has_no_hint(self):
        frame = body(left_hand=hand(.5, .7))
        self.assertIsNone(framing_hint(self.pose(frame), frame[366:429].reshape(21, 3), frame[429:492].reshape(21, 3)))
        self.assertEqual(landmark_quality(frame)['message'], 'Buen encuadre. Haz la seña completa.')


if __name__ == '__main__':
    unittest.main()
