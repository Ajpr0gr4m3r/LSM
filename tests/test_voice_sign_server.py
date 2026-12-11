"""Voz a seña: el servidor da tomas REALES para dibujar cada seña y nunca inventa una."""
import unittest

import sign_media


class VoiceSignServerTests(unittest.TestCase):
    def test_recorded_signs_include_numbers_and_math_words(self):
        recorded = sign_media.recorded_signs()
        for text in ('Dos', 'Cinco', 'Más', 'Hola'):
            self.assertIn(text, recorded)
        self.assertIn('recorded', sign_media.public_catalog())

    def test_landmarks_of_a_real_take_without_accents_or_case(self):
        data = sign_media.sign_landmarks('dos')
        self.assertEqual(data['text'], 'Dos')
        self.assertGreaterEqual(len(data['frames']), 10)
        frame = data['frames'][len(data['frames']) // 2]
        hand = frame['left'] or frame['right']
        self.assertEqual(len(hand), 21)
        self.assertTrue(all(0 <= x <= 1.5 and 0 <= y <= 1.5 for x, y in hand))
        self.assertEqual(sign_media.sign_landmarks('MAS')['text'], 'Más')

    def test_missing_sign_is_reported_not_invented(self):
        for text in ('Igual', 'palabra-que-no-existe'):
            with self.assertRaises(ValueError):
                sign_media.sign_landmarks(text)


if __name__ == '__main__':
    unittest.main()
