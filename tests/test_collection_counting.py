import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
import sign_languages
from web_dataset import save_sequence
from tools.collect_lsm_videos import real_entries


class CollectionCountingTests(unittest.TestCase):
    def test_copies_and_synthetic_origins_never_count_as_extra_real_takes(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sign_languages, 'WEB_DATA', Path(folder)):
            a = np.ones((30, 492), np.float32)
            save_sequence('lsm', 'hola', a, metadata={})
            save_sequence('lsm', 'hola', a.copy(), metadata={})
            save_sequence('lsm', 'hola', a*2, metadata={'synthetic': True})
            save_sequence('lsm', 'hola', a*3, metadata={'origin': 'external-dataset-augmented'})
            self.assertEqual(len(real_entries('lsm', 'hola')), 1)

    def test_two_mirrors_of_same_video_cannot_count_twice(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sign_languages, 'WEB_DATA', Path(folder)):
            for i in (1,2):
                save_sequence('lsm','hola',np.ones((30,492),np.float32)*i,
                              metadata={'source_url':f'https://example.org/{i}', 'source_video_sha256':'same-video'})
            self.assertEqual(len(real_entries('lsm','hola')),1)

    def test_distinct_observed_performances_in_one_video_remain_distinct(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sign_languages, 'WEB_DATA', Path(folder)):
            for i, segment in enumerate(([1,3],[5,7]),1):
                save_sequence('lsm','hola',np.ones((30,492),np.float32)*i,
                              metadata={'source_url':'https://example.org/tutorial','source_time_seconds':segment,
                                        'source_video_sha256':'one-tutorial-video'})
            self.assertEqual(len(real_entries('lsm','hola')),2)
