"""Plan de épocas: mínimo de ciclos, meta de error y paro temprano."""
import importlib
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def load(**env):
    saved = {k: os.environ.get(k) for k in env}
    os.environ.update({k: str(v) for k, v in env.items()})
    try:
        import web_train
        return importlib.reload(web_train)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class EpochPlanTest(unittest.TestCase):
    def tearDown(self):
        load()

    def test_defaults_train_at_least_100_and_can_continue_to_200(self):
        web_train = load()
        self.assertEqual(web_train.MIN_EPOCHS, 100)
        self.assertEqual(web_train.MAX_ERROR_RATE, 0.02)
        self.assertEqual(web_train.epoch_plan(40), (200, 100))
        self.assertEqual(web_train.epoch_plan(250), (250, 100))

    def test_zero_minimum_keeps_requested_epochs(self):
        web_train = load(SENA_MIN_EPOCHS=0)
        self.assertEqual(web_train.epoch_plan(40), (40, 0))

    def test_target_needs_minimum_epochs_and_low_error(self):
        web_train = load()
        self.assertFalse(web_train.target_reached(10, {'val_accuracy': 1.0}))
        self.assertFalse(web_train.target_reached(99, {'val_accuracy': 0.97}))
        self.assertTrue(web_train.target_reached(99, {'val_accuracy': 0.98}))
        self.assertFalse(web_train.target_reached(120, {}))


if __name__ == '__main__':
    unittest.main()
