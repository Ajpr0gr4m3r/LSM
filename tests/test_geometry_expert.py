import hashlib
import tempfile
import unittest
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier

from geometry_expert import (features,export_forest,load_forest,predict_forest,
                              combine,fit_gates,FEATURE_VERSION,VOTE_VERSION)
from posture_vote import apply_vote, load_vote
from recognition_features import prepare_sequence,CHEST_PREPROCESSING
from test_synthetic import sequence


class GeometryExpertTests(unittest.TestCase):
    def test_shared_summary_retains_path_order_and_missing_hand(self):
        raw=sequence(moving=True)
        prepared=prepare_sequence(raw,CHEST_PREPROCESSING)
        before=prepared.copy()
        batch=features(np.stack([prepared,prepared[::-1]]))
        np.testing.assert_array_equal(batch[0],features(prepared)[0])
        self.assertFalse(np.allclose(batch[0],batch[1]))
        np.testing.assert_array_equal(prepared,before)
        self.assertTrue(np.isfinite(features(np.zeros_like(prepared))).all())
        with self.assertRaises(ValueError):features(prepared[:15])

    def test_numeric_export_matches_sklearn_multiclass_batch_and_single(self):
        rng=np.random.default_rng(7);x=rng.normal(size=(100,12)).astype(np.float32)
        y=np.where(x[:,0] < -.2,0,np.where(x[:,1] > .1,1,2))
        probe=np.concatenate([x,rng.normal(size=(15,12))]).astype(np.float32)
        for algorithm in (ExtraTreesClassifier,RandomForestClassifier):
            model=algorithm(n_estimators=13,max_depth=6,random_state=8).fit(x,y)
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'forest.npz';export_forest(model,path)
                forest=load_forest(path,12,3)
                np.testing.assert_allclose(predict_forest(probe,forest),model.predict_proba(probe),atol=1e-7)
                for row in probe[:3]:
                    np.testing.assert_array_equal(predict_forest(row[None],forest)[0],predict_forest(probe,forest)[list(probe[:,0]).index(row[0])])
                with self.assertRaises(ValueError):load_forest(path,13,3)
                with self.assertRaises(ValueError):predict_forest(np.zeros((1,13)),forest)

    def test_validation_gates_require_supported_repairs_without_observed_losses(self):
        base=np.array([[.9,.1]]*6)
        expert=np.array([[.05,.95]]*3+[[.6,.4]]*3)
        targets=np.array([1]*3+[0]*3)
        thresholds,margins=fit_gates(base,expert,targets)
        np.testing.assert_array_equal(combine(base,expert,thresholds,margins).argmax(1),targets)
        thresholds,margins=fit_gates(base[:2],expert[:2],targets[:2])
        np.testing.assert_array_equal(combine(base[:2],expert[:2],thresholds,margins),base[:2].astype(np.float32))

    def test_artifact_integrity_and_same_vote_for_live_and_batch(self):
        x=np.stack([prepare_sequence(sequence(moving=bool(i%2)),CHEST_PREPROCESSING) for i in range(10)])
        model=ExtraTreesClassifier(n_estimators=5,random_state=1).fit(features(x),np.arange(10)%2)
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder);path=directory/'geometry_forest.npz';export_forest(model,path)
            vote={'version':VOTE_VERSION,'feature_version':FEATURE_VERSION,'feature_count':features(x).shape[1],
                  'class_count':2,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                  'thresholds':[.5,.5],'margins':[.05,.05]}
            loaded=load_vote(vote,directory);p=np.tile([.5,.5],(len(x),1))
            batch=apply_vote(x,p,loaded)
            for i in range(len(x)):
                np.testing.assert_array_equal(batch[i],apply_vote(x[i],p[i],loaded))
            with self.assertRaises(ValueError):apply_vote(x,p,vote)
            with self.assertRaises(ValueError):load_vote({**vote,'sha256':'bad'},directory)

    def test_planar_expert_needs_raw_points_and_matches_live_and_batch(self):
        from geometry_expert import (planar_features, PLANAR_FEATURE_VERSION, PLANAR_VOTE_VERSION,
                                     planar_bone_summary)
        from tools.fit_pooled_forest import fit_reliable_gates
        raws=np.stack([sequence(moving=bool(i%2)) for i in range(10)])
        x=np.stack([prepare_sequence(r,CHEST_PREPROCESSING) for r in raws])
        f=planar_features(x,raws)
        self.assertEqual(f.shape[1],features(x).shape[1]+planar_bone_summary(raws[0]).shape[0])
        with self.assertRaises(ValueError):planar_features(x,raws[:3])
        model=ExtraTreesClassifier(n_estimators=5,random_state=1).fit(f,np.arange(10)%2)
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder);path=directory/'geometry_forest.npz'
            export_forest(model,path,PLANAR_FEATURE_VERSION)
            with self.assertRaises(ValueError):load_forest(path)          # versión equivocada
            vote={'version':PLANAR_VOTE_VERSION,'feature_version':PLANAR_FEATURE_VERSION,'feature_count':f.shape[1],
                  'class_count':2,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                  'thresholds':[.5,.5],'margins':[.05,.05]}
            loaded=load_vote(vote,directory);p=np.tile([.9,.1],(len(x),1)).astype(np.float32)
            batch=apply_vote(x,p,loaded,raw=raws)
            self.assertTrue(np.any(batch.argmax(1)==1))             # el bosque corrige la clase 1
            for i in range(len(x)):
                np.testing.assert_allclose(batch[i],apply_vote(x[i],p[i],loaded,raw=raws[i]),atol=1e-6)
            # Sin los puntos crudos no se inventan características: queda la red.
            np.testing.assert_array_equal(apply_vote(x,p,loaded),p)
            with self.assertRaises(ValueError):load_vote({**vote,'feature_version':FEATURE_VERSION},directory)

    def test_reliable_gates_only_where_out_of_fold_precision_is_high(self):
        from tools.fit_pooled_forest import fit_reliable_gates
        sure=np.array([[.9,.1]]*6+[[.2,.8]]*6)
        thresholds,margins,chosen=fit_reliable_gates(sure,np.array([0]*6+[1]*6))
        self.assertLess(thresholds[0],1.01);self.assertLess(thresholds[1],1.01)
        noisy=np.array([[.9,.1]]*6+[[.2,.8]]*6)
        thresholds,margins,chosen=fit_reliable_gates(noisy,np.array([0]*5+[1]+[1]*6))
        self.assertEqual(thresholds[0],1.01)                         # 5/6 = 83 %: no corrige
        self.assertNotIn(0,chosen)


if __name__=='__main__':unittest.main()
