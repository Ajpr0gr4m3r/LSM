import unittest
from unittest.mock import patch
from recognition_decision import decision_details


class LiveSensitive(unittest.TestCase):
    def setUp(self):
        self.row = dict(threshold=.4, margin=.05, supported=True)
        self.meta = dict(decision_policy=dict(version=2, classes={'0': self.row}))

    def check_vote(self, p, **options):
        with patch('recognition_decision.evidence', return_value=dict(hand=.8, temporal=.8, rival=.8)):
            return decision_details(None, p, self.meta, **options)

    def test_live_only(self):
        p = [.36, .25, .22, .17]
        self.assertFalse(self.check_vote(p)['accepted'])
        self.meta['live_sensitive'] = True
        self.assertTrue(self.check_vote(p)['accepted'])
        self.assertEqual(self.row['threshold'], .4)
        self.assertFalse(self.check_vote(p, strict=True)['accepted'])
        self.assertFalse(self.check_vote([.34, .25, .23, .18])['accepted'])

    def test_guards(self):
        self.meta['live_sensitive'] = True
        self.assertFalse(self.check_vote([.37, .36, .27])['accepted'])
        self.row['max_hand_ratio'] = .7
        self.assertEqual(self.check_vote([.36, .25, .22, .17])['code'], 'hand')
        self.row['supported'] = False
        self.assertEqual(self.check_vote([.99, .01])['code'], 'unsupported_class')
