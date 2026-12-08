"""Fit a portable geometric expert using training/validation, then test once.

python tools/improve_geometry.py --language lsm --json reports/geometry_accuracy.json
Add --activate to adopt only a candidate that passes validation AND reserved-test
regression checks. No old models/data are removed; the neural weights are copied.
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np
from geometry_expert import features, export_forest, load_forest, predict_forest, combine, fit_gates, FEATURE_VERSION, VOTE_VERSION
from posture_vote import apply_vote, load_vote
from recognition_features import prepare_sequence
from recognition_analysis import temperature_probabilities, evaluate, regression_check
from recognition_decision import batch_evidence, policy_allowed, calibrate_joint_policy, rejection_report
from tools.replay_recognition import load_split
from web_train import write_json


def read_rows(metadata, split, language):
    rows = load_split(metadata,split,language,0)
    wanted = set(metadata['split_hashes'][split]); seen=set(); points=[]; targets=[]
    by_id = {row['id']:i for i,row in enumerate(metadata['labels'])}
    for label, raw in rows:
        digest = hashlib.sha256(raw.tobytes()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest); points.append(raw); targets.append(by_id[label['id']])
    if seen != wanted:
        raise ValueError(f'Faltan tomas de {split}: {len(wanted-seen)}. No cambiar la reserva.')
    return np.stack(points),np.array(targets)


def prepared(raw, metadata):
    return np.stack([prepare_sequence(row,metadata.get('preprocessing')) for row in raw])


def predict_net(model, x, metadata):
    values = np.concatenate([model(x[i:i+64],training=False).numpy() for i in range(0,len(x),64)])
    return apply_vote(x,temperature_probabilities(values,metadata.get('temperature',1.)),metadata.get('posture_vote'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language',default='lsm')
    parser.add_argument('--base-version')
    parser.add_argument('--json',type=Path,required=True)
    parser.add_argument('--activate',action='store_true')
    parser.add_argument('--selected-only', choices=('extra_leaf1', 'extra_leaf3', 'forest_leaf2'),
                        help='Refit one previously selected configuration without repeating the search.')
    args=parser.parse_args()
    from sign_languages import model_dir, pipeline_spec
    from web_dataset import validate_identifier
    from studio_services import load_inference_model, activate_version
    from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
    import tensorflow as tf
    root=model_dir(args.language); manifest=root/'current.json'
    base=args.base_version or json.loads(manifest.read_text(encoding='utf-8'))['version']
    validate_identifier(base)
    original=json.loads((root/base/'metadata.json').read_text(encoding='utf-8'))
    if original.get('pipeline') != pipeline_spec() or original.get('language') != args.language:
        raise ValueError('El modelo no corresponde a la captura/lengua actual.')
    if (original.get('posture_vote') or {}).get('version') == VOTE_VERSION:
        raise ValueError('Selecciona como base una versión neuronal, sin apilar expertos geométricos.')
    for a,b in [('train','validation'),('train','test'),('validation','test')]:
        if set(original['split_hashes'][a]) & set(original['split_hashes'][b]):
            raise ValueError('Los conjuntos contienen tomas compartidas.')
    metadata=copy.deepcopy(original)
    metadata['posture_vote']=load_vote(metadata.get('posture_vote'),root/base)
    # Compile references once, identically to live inference, without changing JSON metadata.
    for guard in ('hand_guard','temporal_guard'):
        for row in (metadata.get(guard) or {}).get('classes',[]):
            row['references']=np.asarray(row['references'],dtype=np.float32)
    model=load_inference_model(root/base/'model.keras')
    model.call=tf.function(model.call,reduce_retracing=True)
    print('Preparing training/validation; test is not read for selection.',flush=True)
    raw_train,yt=read_rows(metadata,'train',args.language)
    raw_val,yv=read_rows(metadata,'validation',args.language)
    train_features=features(prepared(raw_train,metadata)); del raw_train
    xv=prepared(raw_val,metadata); val_features=features(xv)
    base_val=predict_net(model,xv,metadata)
    baseline_scores=batch_evidence(raw_val,base_val,metadata)
    baseline=evaluate(base_val,yv,metadata['labels'],metadata['decision_policy'],
                      policy_allowed(base_val,metadata['decision_policy'],baseline_scores))
    options=[('extra_leaf1',ExtraTreesClassifier,dict(min_samples_leaf=1,max_features=.5)),
             ('extra_leaf3',ExtraTreesClassifier,dict(min_samples_leaf=3,max_features=.5)),
             ('forest_leaf2',RandomForestClassifier,dict(min_samples_leaf=2,max_features=.3))]
    if args.selected_only:
        options=[option for option in options if option[0] == args.selected_only]
    selected=None; experiments=[]
    for name,algorithm,params in options:
        estimator=algorithm(n_estimators=256,class_weight='balanced',n_jobs=2,random_state=42,**params)
        estimator.fit(train_features,yt)
        probabilities=estimator.predict_proba(val_features)
        thresholds,margins=fit_gates(base_val,probabilities,yv)
        fused=combine(base_val,probabilities,thresholds,margins)
        evaluation=evaluate(fused,yv,metadata['labels'])
        losses=int(np.sum((base_val.argmax(1)==yv)&(fused.argmax(1)!=yv)))
        repairs=int(np.sum((base_val.argmax(1)!=yv)&(fused.argmax(1)==yv)))
        experiments.append({'name':name,'validation_accuracy':evaluation['accuracy'],
            'validation_macro_f1':evaluation['macro_f1'],'repaired':repairs,'lost':losses})
        print(experiments[-1],flush=True)
        rank=(evaluation['macro_f1'],evaluation['accuracy'])
        if selected is None or rank>selected[0]:
            selected=(rank,estimator,name,thresholds,margins,fused)
    _,estimator,name,thresholds,margins,fused=selected
    version=uuid.uuid4().hex; directory=root/version;directory.mkdir(exist_ok=False)
    artifact=directory/'geometry_forest.npz';export_forest(estimator,artifact)
    forest=load_forest(artifact,train_features.shape[1],len(metadata['labels']))
    np.testing.assert_allclose(predict_forest(val_features,forest),estimator.predict_proba(val_features),atol=1e-7)
    vote={'version':VOTE_VERSION,'feature_version':FEATURE_VERSION,'feature_count':train_features.shape[1],
        'class_count':len(metadata['labels']),'thresholds':thresholds,'margins':margins,
        'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest(),'base_vote':original.get('posture_vote')}
    scores=batch_evidence(raw_val,fused,metadata)
    policy=calibrate_joint_policy(fused,yv,scores,metadata.get('hand_guard'),motion_guard=metadata.get('temporal_guard'))
    validation=evaluate(fused,yv,metadata['labels'],policy,policy_allowed(fused,policy,scores))
    validation_gate=regression_check(validation,baseline)
    print('Frozen candidate; now evaluating reserved test.',flush=True)
    raw_test,ytest=read_rows(metadata,'test',args.language);xtest=prepared(raw_test,metadata)
    before=predict_net(model,xtest,metadata)
    after=combine(before,predict_forest(features(xtest),forest),thresholds,margins)
    before_scores=batch_evidence(raw_test,before,metadata);after_scores=batch_evidence(raw_test,after,metadata)
    baseline_test=evaluate(before,ytest,metadata['labels'],metadata['decision_policy'],policy_allowed(before,metadata['decision_policy'],before_scores))
    test=evaluate(after,ytest,metadata['labels'],policy,policy_allowed(after,policy,after_scores))
    test_gate=regression_check(test,baseline_test)
    report={'base_version':base,'candidate':version,'selected':name,'experiments':experiments,
        'training_samples':len(yt),'validation_samples':len(yv),'test_samples':len(ytest),
        'baseline_validation':baseline,'candidate_validation':validation,'validation_gate':validation_gate,
        'baseline_test':baseline_test,'candidate_test':test,'test_gate':test_gate,'activated':False,
        'unknown_false_accept_rate':None,'note':original.get('provenance',{}).get('note')}
    candidate=copy.deepcopy(original)
    candidate.update(created_at=datetime.now(timezone.utc).isoformat(),strategy='geometry-expert',
        architecture=original.get('architecture'),posture_vote=vote,decision_policy=policy,
        decision_threshold=policy['threshold'],decision_margin=policy['margin'],auto_activate=False,activated=False,
        geometry_expert_training={'base_version':base,'selection':'validation-only; >=3 repairs, zero observed losses per correction gate',
            'selected':name,'experiments':experiments,'train_samples':len(yt),'feature_version':FEATURE_VERSION},
        validation_evaluation=validation,validation_decisions=validation,validation_by_class=validation['by_class'],
        test_evaluation=test,test_decisions=test,test_accuracy=test['accuracy'],report=test['report'],
        confusion_matrix=test['confusion_matrix'],model_comparison=validation_gate,
        independent_test_comparison=test_gate,history=original.get('history',[]))
    candidate['geometry_expert_training']['independent_calibration']=False
    # Accepted events changed after fusion. The parent's intervals refer to a
    # different classifier and must not be presented as this candidate's support.
    candidate.pop('evaluation_support', None)
    candidate['evaluation_support_note']='See fused test_evaluation.by_class for observed counts; parent acceptance intervals are not reused.'
    candidate['recognition_diagnostics'] = {
        'validation':rejection_report(fused,yv,metadata['labels'],policy,scores),
        'test':rejection_report(after,ytest,metadata['labels'],policy,after_scores)}
    candidate['diagnostics'] = {key:value for key,value in original.get('diagnostics',{}).items()
                                if key not in ('train_macro_f1','generalization_gap')}
    candidate['diagnostics']['expert_note']='Training/validation gap of the fused model was not estimated; see reserved evaluation.'
    candidate['evaluation_note']='Candidate selected/calibrated on validation, then evaluated once on unchanged test. Historic session limitations remain.'
    shutil.copy2(root/base/'model.keras',directory/'model.keras')
    write_json(directory/'metadata.json',candidate)
    # Changes are never selected using test. Test is an additional release veto.
    better=test['accuracy']>baseline_test['accuracy'] and test['macro_f1']>baseline_test['macro_f1']
    if args.activate and validation_gate['passed'] and test_gate['passed'] and better:
        if json.loads(manifest.read_text(encoding='utf-8'))['version'] != base:
            raise RuntimeError('Cambió el modelo activo durante la prueba. Candidato conservado sin activar.')
        candidate.update(auto_activate=True,activated=True)
        write_json(directory/'metadata.json',candidate)
        try:
            activate_version(args.language,version)
        except Exception:
            candidate.update(auto_activate=False,activated=False)
            write_json(directory/'metadata.json',candidate)
            raise
        report['activated']=True
    write_json(args.json,report)
    print(json.dumps({'candidate':version,'accuracy':test['accuracy'],'macro_f1':test['macro_f1'],
        'validation_passed':validation_gate['passed'],'test_passed':test_gate['passed'],'activated':report['activated']}),flush=True)


if __name__=='__main__':
    main()
