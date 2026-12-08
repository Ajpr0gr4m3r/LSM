import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')

import synthetic_seeds  # noqa: E402


def take(value):
    points = np.zeros((30, 492), np.float32)
    points[:, :132] = .5
    base = np.random.default_rng(0).uniform(.3, .7, 63)
    bend = np.random.default_rng(1).uniform(-.05, .05, 63)
    points[:, 366:429] = base + value * bend  # tomas sobre una línea: la central es el medoide
    return points


# Una seña con ≥40 tomas reales se puede usar para generar aunque no esté en el modelo.
class SeedOptionsTests(unittest.TestCase):
    metadata = {'labels': [{'id': 'a', 'text': 'A'}],
                'validation_by_class': [{'id': 'a', 'precision': .9, 'accepted': 9, 'support': 10}]}
    stock = [{'id': 'a', 'text': 'A', 'samples': 60}, {'id': 'hola', 'text': 'Hola', 'samples': 45},
             {'id': 'si', 'text': 'Sí', 'samples': 39}, {'id': 'espacio', 'text': 'Espacio', 'samples': 90}]

    def options(self, metadata):
        with patch.object(synthetic_seeds, 'inventory', return_value=self.stock):
            return synthetic_seeds.seed_options(metadata, 'lsm')

    def test_words_with_forty_takes_appear_after_model_signs(self):
        rows = self.options(self.metadata)
        self.assertEqual([r['id'] for r in rows], ['a', 'hola'])
        self.assertTrue(rows[0]['in_model'])
        self.assertFalse(rows[1]['in_model'])
        self.assertEqual(rows[1]['samples'], 45)

    def test_available_without_any_trained_model(self):
        self.assertEqual([r['id'] for r in self.options(None)], ['a', 'hola'])

    def test_representative_take_skips_reserved_and_picks_the_central_one(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / 'hola'
            folder.mkdir()
            values = {'uno': .0, 'b': .1, 'centro': .15, 'dos': .2, 'raro': 3.}
            for name, value in values.items():
                np.savez_compressed(folder / f'{name}.npz', points=take(value))
            reserved = {__import__('hashlib').sha256(take(.15).tobytes()).hexdigest()}
            loader = lambda path: np.load(path)['points']
            with patch.object(synthetic_seeds, 'dataset_dir', return_value=Path(root)), \
                 patch.object(synthetic_seeds, 'load_sequence', side_effect=loader), \
                 patch.object(synthetic_seeds, '_reserved_fingerprints', return_value=set()):
                _, path, _ = synthetic_seeds.representative_seed('lsm', 'hola')
                self.assertEqual(path.stem, 'centro')
            with patch.object(synthetic_seeds, 'dataset_dir', return_value=Path(root)), \
                 patch.object(synthetic_seeds, 'load_sequence', side_effect=loader), \
                 patch.object(synthetic_seeds, '_reserved_fingerprints', return_value=reserved):
                _, path, _ = synthetic_seeds.representative_seed('lsm', 'hola')
                self.assertNotEqual(path.stem, 'centro')  # reservada para evaluar
                self.assertNotEqual(path.stem, 'raro')


if __name__ == '__main__':
    unittest.main()
