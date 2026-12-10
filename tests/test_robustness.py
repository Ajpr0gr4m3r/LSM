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

    def test_two_hand_sign_follows_the_hand_of_recent_one_hand_signs(self):
        # Seña de dos manos que se mueven igual: el movimiento no dice cuál es la dominante.
        both = np.stack([body(left_hand=hand(.6, .6 - i * .005), right_hand=hand(.4, .6 - i * .005))
                         for i in range(30)])
        self.assertFalse(handedness.left_handed(both))
        self.assertTrue(handedness.two_hands(both))
        self.assertIsNone(handedness.clear_side(both))
        one_left = np.stack([body(right_hand=hand(.4, .6)) for _ in range(30)])
        one_right = np.stack([body(left_hand=hand(.6, .6)) for _ in range(30)])
        self.assertEqual(handedness.clear_side(one_left), 'left')
        self.assertEqual(handedness.clear_side(one_right), 'right')
        # Zurda: sus últimas señas de una mano fueron con la izquierda.
        self.assertTrue(handedness.remembered_left([('left', 100.), ('left', 110.)], 120.))
        # Diestra, sin historial, historial mezclado o muy viejo: no se refleja.
        self.assertFalse(handedness.remembered_left([], 120.))
        self.assertFalse(handedness.remembered_left([('right', 110.)], 120.))
        self.assertFalse(handedness.remembered_left([('left', 100.), ('right', 115.)], 120.))
        self.assertFalse(handedness.remembered_left([('left', 10.)], 120.))
        # Diestra cuya otra mano se mueve más (una toma real de «Mal»): la memoria manda.
        still = hand(.6, .7)
        other_moves = np.stack([body(left_hand=still, right_hand=hand(.4, .6 - i * .01)) for i in range(30)])
        self.assertTrue(handedness.left_handed(other_moves))
        self.assertFalse(handedness.should_mirror(other_moves, [('right', 110.)], 120.))
        self.assertTrue(handedness.should_mirror(other_moves, [], 120.))
        self.assertTrue(handedness.should_mirror(both, [('left', 110.)], 120.))
        self.assertFalse(handedness.should_mirror(both, [('left', 110.)], 120., memory=False))
        # Una sola mano: decide la mano que se ve, no la memoria.
        self.assertTrue(handedness.should_mirror(one_left, [('right', 110.)], 120.))
        self.assertFalse(handedness.should_mirror(one_right, [('left', 110.)], 120.))

    def test_server_mirrors_a_two_hand_sign_only_after_left_hand_signs(self):
        import web_app
        labels = [{'id': 'hola', 'text': 'Hola'}, {'id': 'si', 'text': 'Sí'}]
        metadata = {'labels': labels, 'version': 'prueba', 'decision_input': 'single-window-v1'}

        def run(session, frames, start):
            runtime, result = web_app.Runtime(), None
            with mock.patch.object(runtime, 'load_model', return_value=(object(), metadata)), \
                    mock.patch.object(web_app, 'model_predict', return_value=np.array([[.9, .1]], np.float32)), \
                    mock.patch.object(web_app, 'prepare_sequence', side_effect=lambda s, *_: s), \
                    mock.patch.object(web_app, 'decision_details', return_value={'accepted': True}):
                for step, frame in enumerate(frames):
                    out = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                           'rejection_reason': None, 'rejection_code': None}
                    result = runtime.recognize(session, frame, True, {'usable': True, 'message': ''}, out,
                                               start + step / 10, {'mode': 'test'})
            return result

        two = [body(left_hand=hand(.6, .6 - i * .004), right_hand=hand(.4, .6 - i * .004)) for i in range(32)]
        fresh = web_app.Session('lsm')
        self.assertFalse(run(fresh, two, 1000.).get('mirrored'))
        lefty = web_app.Session('lsm')
        lefty.hand_sides.append(('left', 999.))
        self.assertTrue(run(lefty, two, 1000.).get('mirrored'))
        righty = web_app.Session('lsm')
        righty.hand_sides.append(('right', 999.))
        self.assertFalse(run(righty, two, 1000.).get('mirrored'))
        # Una seña de una mano confirmada queda en la memoria con su mano.
        signer = web_app.Session('lsm')
        run(signer, [body(right_hand=hand(.4, .6 - i * .004)) for i in range(32)], 2000.)
        self.assertIn('left', [side for side, _ in signer.hand_sides])

    def test_x_z_no_are_tried_with_the_other_hand_only_after_a_rejection(self):
        import web_app
        labels = [{'id': 'x', 'text': 'X'}, {'id': 'a', 'text': 'A'}]
        metadata = {'labels': labels, 'version': 'prueba', 'decision_input': 'single-window-v1'}

        def run(model_says_in_other_block):
            def predict(model, batch):
                other = np.any(batch[0, :, 429:492] != 0)
                top = model_says_in_other_block if other else 1
                probs = np.full((1, 2), .1, np.float32)
                probs[0, top] = .9
                return probs

            def decide(points, probs, *_, **__):
                ok = int(np.argmax(probs)) == 0
                return {'accepted': ok, 'code': None if ok else 'rival', 'reason': None if ok else 'no'}
            runtime, session, result = web_app.Runtime(), web_app.Session('lsm'), None
            with mock.patch.object(runtime, 'load_model', return_value=(object(), metadata)), \
                    mock.patch.object(web_app, 'model_predict', side_effect=predict), \
                    mock.patch.object(web_app, 'prepare_sequence', side_effect=lambda s, *_: s), \
                    mock.patch.object(web_app, 'decision_details', side_effect=decide):
                for step in range(32):
                    out = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                           'rejection_reason': None, 'rejection_code': None}
                    frame = body(left_hand=hand(.6, .6 - step * .004))      # mano en el bloque habitual
                    result = runtime.recognize(session, frame, True, {'usable': True, 'message': ''}, out,
                                               1000. + step / 10, {'mode': 'test'})
            return result
        # Con la otra mano el modelo ve X y la acepta: se usa esa lectura.
        found = run(0)
        self.assertEqual((found.get('candidate') or {}).get('id'), 'x')
        self.assertTrue(found.get('mirrored'))
        # Con la otra mano ve una seña que no es X, Z ni No: no se acepta nada nuevo.
        other = run(1)
        self.assertIsNone(other.get('candidate'))
        self.assertFalse(other.get('mirrored'))

    def test_word_without_validation_precision_does_not_break_recognition(self):
        # Un modelo cuya validación no predijo nunca una seña guarda «precision: None».
        from recognition_decision import confident_word_policy
        policy = {'classes': {'0': {'supported': True, 'threshold': .4, 'margin': .05, 'max_hand_ratio': 1.}}}
        metadata = {'labels': [{'id': 'adios', 'text': 'Adiós'}],
                    'validation_by_class': [{'id': 'adios', 'precision': None, 'support': None}]}
        self.assertIs(confident_word_policy(policy, 0, metadata, .99), policy)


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

    def test_shoulders_below_the_image_say_how_to_fix_it(self):
        frame = body(left_hand=hand(.5, .7), shoulders=(.4, .6, 1.08))
        frame[:132].reshape(33, 4)[[11, 12], 3] = .2
        hint = framing_hint(self.pose(frame), frame[366:429].reshape(21, 3), frame[429:492].reshape(21, 3))
        self.assertIn('hombros quedan fuera', hint)
        self.assertIn('hombros quedan fuera', landmark_quality(frame)['message'])
        # Hombros no vistos por otra razón (tapados, de lado): no se inventa la causa.
        hidden = body(left_hand=hand(.5, .7))
        hidden[:132].reshape(33, 4)[[11, 12], 3] = .2
        self.assertIsNone(framing_hint(self.pose(hidden), hidden[366:429].reshape(21, 3), hidden[429:492].reshape(21, 3)))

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
