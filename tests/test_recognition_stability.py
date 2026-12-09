from types import SimpleNamespace
from unittest import TestCase
from recognition_stability import update_stability

class StabilityTests(TestCase):
    def session(self):return SimpleNamespace(stable_label=None,stable_count=0,stable_misses=0)
    def test_one_ambiguous_rival_does_not_erase_verified_progress_or_gain_it(self):
        s=self.session()
        self.assertEqual(update_stability(s,'a',True,None),1)
        self.assertEqual(update_stability(s,'a',True,None),2)
        self.assertEqual(update_stability(s,'b',False,'confidence'),0)
        self.assertEqual(s.stable_label,'a');self.assertEqual(s.stable_count,2)
        self.assertEqual(update_stability(s,'a',True,None),3)
    def test_repeated_ambiguity_resets_progress(self):
        s=self.session();update_stability(s,'a',True,None)
        update_stability(s,'b',False,'confidence');update_stability(s,'b',False,'confidence')
        self.assertEqual(s.stable_count,0)
        self.assertEqual(update_stability(s,'a',True,None),1)
    def test_accepted_rival_and_geometric_rival_reset_progress(self):
        for accepted,reason in [(True,None),(False,'hand'),(False,'temporal')]:
            s=self.session();update_stability(s,'a',True,None);update_stability(s,'a',True,None)
            count=update_stability(s,'b',accepted,reason)
            self.assertEqual(count,1 if accepted else 0)
    def test_rejections_never_increment_verified_count(self):
        s=self.session()
        for _ in range(20):self.assertEqual(update_stability(s,'a',False,'confidence'),0)
