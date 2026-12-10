"""Frases de varias señas esperan a terminar; palabras muy seguras no las frenan los filtros de novedad."""
import unittest
from unittest import mock

import numpy as np

import phrase_gate
import web_app


def frame(hand=True):
    points = np.zeros(492, np.float32)
    pose = points[:132].reshape(33, 4)
    pose[11] = (.4, .6, 0, 1)
    pose[12] = (.6, .6, 0, 1)
    if hand:
        points[366:429] = np.tile([.5, .5, 0.], 21) + np.linspace(0, .05, 63)
    return points


class PhraseGateTests(unittest.TestCase):
    def run_stream(self, label_text, details, seconds, confidence=.95, hands_until=None, scores=None):
        runtime, session = web_app.Runtime(), web_app.Session('lsm')
        labels = [{'id': 'x', 'text': label_text}, {'id': 'otra', 'text': 'B'}]
        metadata = {'labels': labels, 'version': 'prueba', 'decision_input': 'single-window-v1'}
        confirmed = []
        with mock.patch.object(runtime, 'load_model', return_value=(object(), metadata)), \
                mock.patch.object(web_app, 'model_predict', return_value=np.array([[confidence, 1 - confidence]], np.float32)), \
                mock.patch.object(web_app, 'prepare_sequence', side_effect=lambda s, *_: s), \
                mock.patch.object(web_app, 'decision_details', return_value=dict(details)), \
                mock.patch('recognition_decision.evidence', return_value=dict(scores or {'hand': .8, 'rival': .7, 'temporal': 2.})):
            for step in range(int(seconds * 10)):
                t = step / 10
                hand = hands_until is None or t < hands_until
                out = {'confidence': 0, 'stability': 0, 'candidate': None, 'confirmed': None,
                       'rejection_reason': None, 'rejection_code': None}
                result = runtime.recognize(session, frame(hand), hand, {'usable': hand, 'message': ''}, out,
                                           1000. + t, {'mode': 'test'})
                if result.get('confirmed'):
                    confirmed.append((round(t, 1), result['confirmed']['text']))
        return confirmed

    def test_two_part_phrase_waits_for_the_whole_sign(self):
        confirmed = self.run_stream('¿Cómo estás?', {'accepted': True, 'code': None}, 6)
        self.assertEqual([text for _, text in confirmed], ['¿Cómo estás?'])
        word = self.run_stream('Hola', {'accepted': True, 'code': None}, 6)
        # La frase tarda al menos PHRASE_SECONDS más que una palabra.
        self.assertGreaterEqual(confirmed[0][0] - word[0][0], phrase_gate.PHRASE_SECONDS - .15)

    def test_lowering_the_hands_confirms_a_phrase_that_was_almost_done(self):
        confirmed = self.run_stream('¿Cómo estás?', {'accepted': True, 'code': None}, 6, hands_until=1.6)
        self.assertEqual([text for _, text in confirmed], ['¿Cómo estás?'])
        self.assertGreater(confirmed[0][0], 1.6)

    def test_a_brief_flash_of_a_phrase_is_never_confirmed(self):
        confirmed = self.run_stream('¿Cómo estás?', {'accepted': True, 'code': None}, 4, hands_until=.6)
        self.assertEqual(confirmed, [])

    def test_sustained_word_passes_novelty_filters_but_not_unsupported_classes(self):
        novelty = self.run_stream('Hola', {'accepted': False, 'code': 'hand', 'reason': 'forma'}, 4)
        self.assertEqual([text for _, text in novelty], ['Hola'])
        self.assertGreaterEqual(novelty[0][0], phrase_gate.SUSTAIN_SECONDS)
        unsupported = self.run_stream('Hola', {'accepted': False, 'code': 'unsupported_class', 'reason': 'x'}, 4)
        self.assertEqual(unsupported, [])
        letter = self.run_stream('M', {'accepted': False, 'code': 'hand', 'reason': 'forma'}, 4)
        self.assertEqual(letter, [], 'las letras siguen con sus filtros de forma')
        unsure = self.run_stream('Hola', {'accepted': False, 'code': 'hand', 'reason': 'forma'}, 4, confidence=.8)
        self.assertEqual(unsure, [], 'sin confianza alta sigue siendo «Seña no encontrada»')
        # Una «O» que el modelo lee como Hola con 97 %: su mano no se parece a Hola → nunca.
        other_shape = self.run_stream('Hola', {'accepted': False, 'code': 'hand', 'reason': 'forma'}, 4,
                                      scores={'hand': 1.48, 'rival': 4.3, 'temporal': 8.})
        self.assertEqual(other_shape, [])

    def test_phrase_detection(self):
        self.assertTrue(phrase_gate.is_phrase({'text': '¿Cómo estás?'}))
        self.assertTrue(phrase_gate.is_phrase({'text': 'Hola, ¿cómo estás?'}))
        self.assertFalse(phrase_gate.is_phrase({'text': 'Hola'}))
        self.assertFalse(phrase_gate.is_phrase({'text': 'Ñ'}))


if __name__ == '__main__':
    unittest.main()
