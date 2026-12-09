import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import numpy as np
import sign_languages as languages
import synthetic_dataset as store
from synthetic_batches import SyntheticBatches
from web_dataset import save_sequence
from test_synthetic import sequence


class BatchTests(TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.patches=[patch.object(languages,'WEB_DATA',self.root),patch.object(languages,'WEB_MODELS',self.root/'models'),
                      patch.object(store,'WEB_DATA',self.root),patch('synthetic_batches.WEB_DATA',self.root)]
        for p in self.patches:p.start()
        self.first=sequence(moving=True,both=True)
        self.second=sequence(moving=True,both=True);self.second[:,366:492]*=.9
        save_sequence('lsm','hola',self.first,sample_id='a'*32)
        save_sequence('lsm','gracias',self.second,sample_id='b'*32)
        self.studio=SyntheticBatches()

    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.temp.cleanup()

    def start(self,**kwargs):
        with patch('synthetic_batches.threading.Thread'):
            self.studio.start('lsm',['hola','gracias'],5,**kwargs)
        return self.studio.job

    def test_generates_in_correct_labels_with_source_provenance_and_distance(self):
        job=self.start();self.studio._run(job,None)
        self.assertEqual(job['state'],'done')
        self.assertGreater(job['saved'],0)
        for row,source in zip(job['rows'],[self.first,self.second]):
            paths=list((store.synthetic_dir('lsm')/row['id']).glob('*.npz'))
            self.assertEqual(len(paths),row['saved']);self.assertGreater(row['saved'],0)
            for path in paths:
                _,meta=store.read_synthetic(path)
                self.assertEqual(meta['label'],row['id']);self.assertEqual(meta['label_text'],row['text'])
                self.assertEqual(meta['source_digest'],store.digest(source))
                self.assertIn(meta['distance_band'],['lejos','medio_lejos','media','medio_cerca','cerca'])
                self.assertTrue(meta['synthetic'])
        self.assertEqual(len(list((languages.dataset_dir('lsm')/'hola').glob('*.npz'))),1)

    def test_cancel_does_not_generate_pending_labels(self):
        job=self.start();self.studio.cancel('lsm',job['id']);self.studio._run(job,None)
        self.assertEqual(job['state'],'cancelled');self.assertEqual(job['saved'],0)
        self.assertTrue(all(row['state']=='cancelled' for row in job['rows']))

    def test_skipped_seed_does_not_stop_other_labels(self):
        job=self.start()
        with patch.object(self.studio,'_seed',side_effect=[ValueError('Sin tomas de entrenamiento'),(1,Path('source.npz'),self.second)]):
            self.studio._run(job,None)
        self.assertEqual(job['rows'][0]['state'],'skipped')
        self.assertGreater(job['rows'][1]['saved'],0)

    def test_rejects_unknown_labels_and_excessive_batch(self):
        with self.assertRaises(ValueError):self.studio.start('lsm',['foreign'],5)
        with self.assertRaises(ValueError):self.studio.start('lsm',['hola'],10001)
        job=self.start()
        with self.assertRaises(ValueError):self.start()
        view=self.studio.state('lsm');view['batch']['rows'][0]['text']='changed'
        self.assertNotEqual(job['rows'][0]['text'],'changed')
        self.assertIsNone(self.studio.state('lsm_frases')['batch'])

    def test_repeating_same_seed_does_not_inflate_saved_counts(self):
        first=self.start();self.studio._run(first,None)
        previous=first['saved'];self.assertGreater(previous,0)
        second=self.start();self.studio._run(second,None)
        self.assertEqual(second['saved'],0)
        self.assertEqual(sum(row['existing'] for row in second['rows']),previous)
