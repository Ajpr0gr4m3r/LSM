import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
import sign_languages as langs
import synthetic_dataset as synthetic
import vocabulary_catalog as catalog
from web_dataset import save_sequence, load_sequence
from profile_unification import migrate_legacy_phrases


class UnifiedProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = patch.object(langs, 'WEB_DATA', self.root / 'data'); self.data.start()
        self.synth = patch.object(synthetic, 'WEB_DATA', self.root / 'data'); self.synth.start()

    def tearDown(self):
        self.synth.stop(); self.data.stop(); self.temp.cleanup()

    def test_one_visible_profile_preserves_legacy_timing_contract(self):
        self.assertEqual([row['id'] for row in langs.LANGUAGES], ['lsm'])
        self.assertEqual(langs.frame_stride('lsm_frases'), 2)
        self.assertEqual(langs.frame_stride('lsm'), 1)

    def test_unified_catalog_contains_words_and_all_legacy_phrases_once(self):
        texts = [text for group in catalog.catalog_for('lsm') for text in group['entries']]
        keys = [catalog._key(text) for text in texts]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn('Hola', texts)
        self.assertIn('Hola, ¿cómo estás?', texts)
        for group in catalog.PHRASE_CATEGORIES:
            for text in group['entries']:
                self.assertIn(catalog._key(text), keys)

    def test_merge_preserves_sources_deduplicates_points_and_keeps_synthetic_separate(self):
        target = langs.register_label('lsm', 'Hola, ¿cómo estás?')
        source = langs.register_label('lsm_frases', 'Hola, ¿cómo estás?')
        points = np.full((30, langs.FEATURE_DIM), .2, np.float32)
        different = np.full((30, langs.FEATURE_DIM), .3, np.float32)
        save_sequence('lsm', target['id'], points, sample_id='a'*32)
        original = save_sequence('lsm_frases', source['id'], points, sample_id='b'*32)
        unique = save_sequence('lsm_frases', source['id'], different, sample_id='a'*32,
                               metadata={'capture_fps':5, 'session_id':'session-original'})
        synthetic.save_synthetic('lsm_frases', source['id'], different,
                                 {'source_digest':'keep-original-digest'}, sample_id='c'*32)
        report = migrate_legacy_phrases()
        self.assertEqual(report['real_added'], 1)
        self.assertEqual(report['synthetic_added'], 1)
        self.assertEqual(report['duplicates'], 1)
        self.assertEqual(report['invalid'], [])
        folder = langs.dataset_dir('lsm') / target['id']
        self.assertEqual(len(list(folder.glob('*.npz'))), 2)
        np.testing.assert_array_equal(load_sequence(folder/('a'*32+'.npz')), points)
        self.assertTrue((langs.dataset_dir('lsm_frases') / source['id'] / original).exists())
        self.assertTrue((langs.dataset_dir('lsm_frases') / source['id'] / unique).exists())
        migrated = next(p for p in folder.glob('*.npz') if p.stem != 'a'*32)
        with np.load(migrated, allow_pickle=False) as data:
            meta = json.loads(str(data['metadata'].item()))
            self.assertEqual(meta['capture_fps'], 5)
            self.assertEqual(meta['session_id'], 'session-original')
        synth = next((synthetic.synthetic_dir('lsm') / target['id']).glob('*.npz'))
        _, meta = synthetic.read_synthetic(synth)
        self.assertTrue(meta['synthetic'])
        self.assertEqual(meta['source_digest'], 'keep-original-digest')
        self.assertTrue(migrate_legacy_phrases()['cached'])
        # A later legacy import must not resurrect a sample deliberately removed from LSM.
        migrated.unlink()
        save_sequence('lsm_frases', source['id'], different+.1, sample_id='d'*32)
        again = migrate_legacy_phrases()
        self.assertEqual(again['real_added'], 1)
        self.assertFalse(migrated.exists())


if __name__ == '__main__': unittest.main()
