import unittest
from tools.audit_vocabulary_target import audit


class VocabularyTargetTests(unittest.TestCase):
    vocabulary = [{'id': 'a', 'text': 'A'}, {'id': 'b', 'text': 'Hola'}]

    def test_missing_catalog_entry_cannot_be_hidden_by_perfect_average(self):
        meta = {'test_accuracy': 1., 'labels': self.vocabulary[:1], 'test_evaluation': {'by_class': [
            {'id': 'a', 'support': 30, 'precision': 1., 'recall': 1., 'accepted_recall': 1.}]}}
        report = audit(self.vocabulary, {'a': 100}, meta)
        self.assertFalse(report['all_catalog_passes'])
        self.assertEqual(report['classes_without_recordings'], 1)

    def test_one_successful_clip_is_insufficient(self):
        meta = {'labels': self.vocabulary, 'test_evaluation': {'by_class': [
            {'id': x, 'support': 1, 'precision': 1., 'recall': 1., 'accepted_recall': 1.} for x in ('a', 'b')]}}
        self.assertFalse(audit(self.vocabulary, {'a': 3, 'b': 3}, meta)['all_catalog_passes'])

    def test_rejecting_most_signs_is_not_85_percent_recognition(self):
        meta = {'labels': self.vocabulary, 'test_evaluation': {'by_class': [
            {'id': x, 'support': 30, 'precision': 1., 'recall': 1., 'accepted_recall': .5} for x in ('a', 'b')]}}
        self.assertFalse(audit(self.vocabulary, {'a': 100, 'b': 100}, meta)['all_catalog_passes'])

    def test_every_class_meets_all_criteria(self):
        meta = {'labels': self.vocabulary, 'test_evaluation': {'by_class': [
            {'id': x, 'support': 30, 'precision': .9, 'recall': .9, 'accepted_recall': .9} for x in ('a', 'b')]}}
        self.assertTrue(audit(self.vocabulary, {'a': 100, 'b': 100}, meta)['all_catalog_passes'])


if __name__ == '__main__':
    unittest.main()
