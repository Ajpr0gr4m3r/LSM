import unittest
from class_accuracy_target import assess


class ClassTargetTests(unittest.TestCase):
    labels=[{'id':'a','text':'Uno'},{'id':'b','text':'Dos'}]

    def test_high_global_accuracy_does_not_pass_a_failing_class(self):
        result=assess(self.labels,{'accuracy':.99,'by_class':[
            {'id':'a','recall':1.,'support':1000},{'id':'b','recall':.81,'support':100}]})
        self.assertFalse(result['all_classes_pass']);self.assertEqual(result['failing'],['Dos'])

    def test_missing_duplicate_and_unevaluated_classes_never_pass(self):
        for rows in ([{'id':'a','recall':1.,'support':3}],
                     [{'id':'a','recall':1.,'support':3}]*2):
            with self.assertRaises(ValueError):assess(self.labels,{'by_class':rows})
        result=assess(self.labels,{'by_class':[{'id':x,'recall':1.,'support':0} for x in ('a','b')]})
        self.assertFalse(result['all_classes_pass'])

    def test_exact_boundary_and_acceptance_are_separate(self):
        rows=[{'id':x,'recall':.82,'accepted_recall':.7,'support':100} for x in ('a','b')]
        self.assertTrue(assess(self.labels,{'by_class':rows})['all_classes_pass'])
        self.assertFalse(assess(self.labels,{'by_class':rows},metric='accepted_recall')['all_classes_pass'])

    def test_nan_or_invalid_target_does_not_create_success(self):
        with self.assertRaises(ValueError):assess(self.labels,{},float('nan'))
        rows=[{'id':x,'recall':float('nan'),'support':20} for x in ('a','b')]
        self.assertFalse(assess(self.labels,{'by_class':rows})['all_classes_pass'])
