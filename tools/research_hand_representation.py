"""Validation-only experiments: dominant-hand geometry and orientation channels.

Does not change models, labels, splits or the active version. Test is not opened.
"""
import json
import sys
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from recognition_features import regions, smooth_landmarks, normalize_sequence, finger_geometry, articulation_motion, prepare_sequence
from geometry_expert import features
from tools.improve_geometry import read_rows


def dominant_summary(raw):
    raw=smooth_landmarks(raw); body=normalize_sequence(raw)
    hands=np.stack(regions(raw)[-2:],axis=1)
    palm=np.linalg.norm(hands[:,:,9]-hands[:,:,0],axis=-1)
    dominant=int(np.argmax(np.median(palm,axis=0)))
    order=[dominant,1-dominant]; parts=[]
    for slot in order:
        hand=hands[:,slot];scale=palm[:,slot];present=scale>1e-4
        relative=(hand-hand[:,:1])/np.maximum(scale[:,None,None],1e-4)
        def unit(x):return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-5)
        up=unit(relative[:,9]);across=relative[:,5]-relative[:,17]
        across=unit(across-(across*up).sum(-1,keepdims=True)*up)
        normal=unit(np.cross(across,up));basis=np.stack([across,up,normal],axis=-1)
        canonical=(relative@basis).reshape(len(raw),-1)
        # Shape can generalize across rotations; absolute directions are retained
        # separately so direction-dependent signs do not collapse together.
        descriptor=np.concatenate([canonical,up,across,normal,relative.reshape(len(raw),-1)],axis=1)
        parts.append(np.where(present[:,None],descriptor,0))
    body_hands=np.stack(regions(body)[-2:],axis=1)[:,order]
    wrists=body_hands[:,:,0,:2].reshape(len(raw),4)
    fingers=finger_geometry(raw).reshape(len(raw),2,15)[:,order].reshape(len(raw),30)
    frame=np.concatenate([*parts,fingers,wrists],axis=1)
    chunks=np.concatenate([np.median(x,axis=0) for x in np.array_split(frame,3)])
    path=np.stack([x.mean(axis=0) for x in np.array_split(wrists,5)])
    return np.r_[chunks,np.std(frame,axis=0),np.diff(path,axis=0).ravel()].astype(np.float32)


def relational_summary(raw):
    """Signed finger ordering and all joint distances; no sign-name rules."""
    raw=smooth_landmarks(raw);hands=np.stack(regions(raw)[-2:],axis=1)
    palm=np.linalg.norm(hands[:,:,9]-hands[:,:,0],axis=-1)
    dominant=int(np.argmax(np.median(palm,axis=0)));parts=[]
    for slot in (dominant,1-dominant):
        hand=hands[:,slot];scale=palm[:,slot];present=scale>1e-4
        local=(hand-hand[:,:1])/np.maximum(scale[:,None,None],1e-4)
        a,b=np.triu_indices(21,1)
        distances=np.linalg.norm(local[:,a]-local[:,b],axis=-1)
        tips=local[:,[4,8,12,16,20]];bases=local[:,[1,5,9,13,17]]
        ordering=[]
        for i in range(5):
            for j in range(i+1,5):
                across=bases[:,i]-bases[:,j];width=(across**2).sum(-1)
                ordering.append(((tips[:,i]-tips[:,j])*across).sum(-1)/np.maximum(width,1e-4))
        extension=[]
        for base in (1,5,9,13,17):
            chain=local[:,base:base+4]
            length=np.linalg.norm(np.diff(chain,axis=1),axis=-1).sum(-1)
            extension.append(np.linalg.norm(chain[:,-1]-chain[:,0],axis=-1)/np.maximum(length,1e-4))
        up=local[:,9]/np.maximum(np.linalg.norm(local[:,9],axis=-1,keepdims=True),1e-4)
        descriptor=np.c_[distances,np.stack(ordering,axis=1),np.stack(extension,axis=1),up]
        parts.append(np.where(present[:,None],descriptor,0))
    frame=np.concatenate(parts,axis=1)
    chunks=np.concatenate([np.median(x,axis=0) for x in np.array_split(frame,3)])
    return np.r_[chunks,np.std(frame,axis=0)].astype(np.float32)


def planar_bone_summary(raw, yscale=.75):
    """2D bone directions, finger proportions and signed relative angles.

    Separates a depth-free experiment from the production XYZ pipeline. Image
    aspect ratio was not stored consistently in historical recordings, so the
    scale assumption is explicit and cannot be presented as a recovered value.
    """
    raw=smooth_landmarks(raw);hands=np.stack(regions(raw)[-2:],axis=1)
    palm=np.linalg.norm(hands[:,:,9,:2]-hands[:,:,0,:2],axis=-1)
    order=np.argsort(-np.median(palm,axis=0));parts=[]
    parents=[0,1,2,3,0,5,6,7,0,9,10,11,0,13,14,15,0,17,18,19]
    children=list(range(1,21));i,j=np.triu_indices(20,1)
    for slot in order:
        hand=hands[:,slot,:,:2].copy();hand[:,:,1]*=yscale
        visible=np.any(hand!=0,axis=(1,2));bones=hand[:,children]-hand[:,parents]
        lengths=np.linalg.norm(bones,axis=-1)
        unit=bones/np.maximum(lengths[:,:,None],1e-5)
        cos=(unit[:,i]*unit[:,j]).sum(-1)
        cross=unit[:,i,0]*unit[:,j,1]-unit[:,i,1]*unit[:,j,0]
        up=hand[:,9]-hand[:,0];across=hand[:,5]-hand[:,17]
        sign=np.sign(across[:,0]*up[:,1]-across[:,1]*up[:,0])
        cross*=sign[:,None]
        finger_lengths=lengths.reshape(len(raw),5,4).sum(-1)
        ratios=(lengths.reshape(len(raw),5,4)/np.maximum(finger_lengths[:,:,None],1e-5)).reshape(len(raw),20)
        straight=np.linalg.norm(hand[:,[4,8,12,16,20]]-hand[:,[0,0,0,0,0]],axis=-1)/np.maximum(finger_lengths,1e-5)
        tips=hand[:,[4,8,12,16,20]];a,b=np.triu_indices(5,1)
        gap=np.linalg.norm(tips[:,a]-tips[:,b],axis=-1)/np.maximum(finger_lengths[:,a]+finger_lengths[:,b],1e-5)
        up/=np.maximum(np.linalg.norm(up,axis=-1,keepdims=True),1e-5)
        frame=np.c_[unit.reshape(len(raw),40),cos,cross,ratios,straight,gap,up]
        parts.append(np.where(visible[:,None],frame,0))
    frame=np.concatenate(parts,axis=1)
    return np.r_[*[np.median(x,axis=0) for x in np.array_split(frame,3)],np.std(frame,axis=0)].astype(np.float32)


def finger_ray_summary(raw, yscale=.75):
    """Whole-finger rays weighted by extension, with explicit camera direction.

    A foreshortened palm axis is not a reliable proxy for an extended finger's
    pointing direction. Preserve both XY and XYZ, and encode finger identity.
    """
    raw=smooth_landmarks(raw);hands=np.stack(regions(raw)[-2:],axis=1)
    dominant=int(np.argmax(np.median(np.linalg.norm(hands[:,:,9]-hands[:,:,0],axis=-1),axis=0)))
    parts=[]
    for slot in (dominant,1-dominant):
        hand=hands[:,slot].copy();hand[:,:,1]*=yscale
        present=np.any(hand!=0,axis=(1,2));rays=[];lengths=[]
        for base in (1,5,9,13,17):
            chain=hand[:,base:base+4];ray=chain[:,-1]-chain[:,0]
            chain_length=np.linalg.norm(np.diff(chain,axis=1),axis=-1).sum(-1)
            norm=np.linalg.norm(ray,axis=-1);normxy=np.linalg.norm(ray[:,:2],axis=-1)
            extension=norm/np.maximum(chain_length,1e-5)
            unit=ray/np.maximum(norm[:,None],1e-5);unitxy=ray[:,:2]/np.maximum(normxy[:,None],1e-5)
            rays.append(np.c_[unitxy,unit,extension,extension[:,None]*unitxy,
                              normxy/np.maximum(norm,1e-5)])
            lengths.append(chain_length)
        tips=hand[:,[4,8,12,16,20]];i,j=np.triu_indices(5,1);lengths=np.stack(lengths,axis=1)
        gaps=np.linalg.norm(tips[:,i]-tips[:,j],axis=-1)/np.maximum(lengths[:,i]+lengths[:,j],1e-5)
        frame=np.c_[*rays,gaps,present.astype(np.float32)]
        parts.append(np.where(present[:,None],frame,0))
    frame=np.concatenate(parts,axis=1)
    return np.r_[*[np.median(x,axis=0) for x in np.array_split(frame,3)],
                  np.std(frame,axis=0),np.quantile(frame,.1,axis=0),np.quantile(frame,.9,axis=0)].astype(np.float32)


def finger_reach_summary(raw, yscale=.75):
    """Compare projected finger reach without depending on a foreshortened palm.

    A short collapsed tracked finger can have a straight bone-chain ratio.
    Keep its relative reach as separate evidence rather than treating it as
    equivalent to a fully extended finger. No categorical finger/sign rules.
    """
    raw=smooth_landmarks(raw);hands=np.stack(regions(raw)[-2:],axis=1)
    order=np.argsort(-np.median(np.linalg.norm(hands[:,:,9]-hands[:,:,0],axis=-1),axis=0));parts=[]
    for slot in order:
        h=hands[:,slot].copy();h[:,:,1]*=yscale;present=np.any(h!=0,axis=(1,2))
        tips=h[:,[4,8,12,16,20]];bases=h[:,[1,5,9,13,17]];delta=tips-bases
        reachxy=np.linalg.norm(delta[:,:,:2],axis=-1);reach=np.linalg.norm(delta,axis=-1)
        lengths=np.stack([np.linalg.norm(np.diff(h[:,b:b+4],axis=1),axis=-1).sum(-1) for b in (1,5,9,13,17)],axis=1)
        scale=np.maximum(lengths.max(1,keepdims=True),1e-5);scalexy=np.maximum(reachxy.max(1,keepdims=True),1e-5)
        localxy=((h[:,:,:2]-h[:,:1,:2])/scalexy[:,:,None]).reshape(len(raw),42)
        contact=np.linalg.norm(tips[:,:,None,:2]-bases[:,None,:,:2],axis=-1).reshape(len(raw),25)/scalexy
        frame=np.c_[reachxy/scalexy,reach/scale,lengths/scale,localxy,contact]
        parts.append(np.where(present[:,None],frame,0))
    frame=np.concatenate(parts,axis=1)
    return np.r_[*[np.median(x,axis=0) for x in np.array_split(frame,3)],
                  np.std(frame,axis=0)].astype(np.float32)


def arm_context_summary(raw):
    """Upper-body angles and hand/forearm relations; no facial identity features."""
    stable=smooth_landmarks(raw);body=normalize_sequence(stable);pose=regions(body)[0]
    selected=[0,7,8,11,12,13,14,15,16,23,24]
    observed=pose[:,selected,:3];valid=pose[:,selected,3]>=.4
    position=np.where(valid[:,:,None],observed,0).reshape(len(raw),-1)
    values=[position,valid.astype(np.float32)]
    for shoulder,elbow,wrist,hand in zip((11,12),(13,14),(15,16),regions(body)[-2:]):
        forearm=pose[:,wrist,:3]-pose[:,elbow,:3]
        upper=pose[:,elbow,:3]-pose[:,shoulder,:3]
        good=(pose[:,wrist,3]>=.4)&(pose[:,elbow,3]>=.4)&(pose[:,shoulder,3]>=.4)
        forearm/=np.maximum(np.linalg.norm(forearm,axis=-1,keepdims=True),1e-5)
        upper/=np.maximum(np.linalg.norm(upper,axis=-1,keepdims=True),1e-5)
        values.append(np.where(good[:,None],np.c_[forearm,upper,(forearm*upper).sum(-1)],0))
        present=np.any(hand!=0,axis=(1,2))&good
        anchors=hand[:,[0,4,8,9,12,16,20],:2]
        relative=(anchors-pose[:,None,wrist,:2]).reshape(len(raw),-1)
        values.append(np.where(present[:,None],relative,0))
    frame=np.concatenate(values,axis=1)
    return np.r_[*[np.median(x,axis=0) for x in np.array_split(frame,3)],np.std(frame,axis=0)].astype(np.float32)


def affine_hand_summary(raw):
    """Palm-affine XY coordinates with separate absolute direction evidence.

    Compensates projected scale/shear instead of trusting depth or just one
    palm length. Singular views are regularized and reported, not extrapolated
    without bounds. Retaining world axes prevents erasing meaningful direction.
    """
    raw=smooth_landmarks(raw);hands=np.stack(regions(raw)[-2:],axis=1)
    order=np.argsort(-np.median(np.linalg.norm(hands[:,:,9]-hands[:,:,0],axis=-1),axis=0));parts=[]
    for slot in order:
        h=hands[:,slot,:,:2];present=np.any(h!=0,axis=(1,2));up=h[:,9]-h[:,0];across=h[:,5]-h[:,17]
        basis=np.stack([across,up],axis=-1)
        u,s,v=np.linalg.svd(basis)
        safe=np.maximum(s,np.maximum(s[:,:1]*.03,1e-5))
        inverse=np.matmul(v.transpose(0,2,1)/safe[:,None,:],u.transpose(0,2,1))
        local=np.matmul(h-h[:,:1],inverse.transpose(0,2,1));local=np.clip(local,-8,8)
        a,b=np.triu_indices(21,1);dist=np.linalg.norm(local[:,a]-local[:,b],axis=-1)
        unit=lambda x:x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-5)
        finger=unit(h[:,8]-h[:,5])
        frame=np.c_[local.reshape(len(raw),42),dist,unit(up),unit(across),finger,
                    s[:,1]/np.maximum(s[:,0],1e-5),present.astype(np.float32)]
        parts.append(np.where(present[:,None],frame,0))
    frame=np.concatenate(parts,axis=1)
    return np.r_[*[np.median(x,axis=0) for x in np.array_split(frame,3)],np.std(frame,axis=0)].astype(np.float32)


def main():
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler,RobustScaler
    from sklearn.svm import SVC
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.metrics import accuracy_score,recall_score,f1_score
    import joblib
    root=ROOT/'models/lsm';base='8786e67e4f4d4a4781450ad95235fece'
    metadata=json.loads((root/base/'metadata.json').read_text())
    cache=ROOT/'web_data/cache/dominant_representation_v1.npz'
    if cache.exists():
        with np.load(cache) as data:train,y,val,targets=[data[k] for k in ('train','y','val','targets')]
    else:
        arrays=[]
        for split in ('train','validation'):
            raw,labels=read_rows(metadata,split,'lsm')
            arrays.extend([np.stack([dominant_summary(row) for row in raw]),labels])
            print('features',split,len(labels),flush=True)
        train,y,val,targets=arrays
        np.savez_compressed(cache,train=train,y=y,val=val,targets=targets)
    old=np.load(ROOT/'web_data/cache/geometry_experiment_v1.npz')
    report=[]
    for representation,tx,vx in [('dominant',train,val),('combined',np.c_[train,old['train']],np.c_[val,old['val']])]:
        options=[('svm10',make_pipeline(StandardScaler(),SVC(C=10,class_weight='balanced'))),
                 ('svm100',make_pipeline(StandardScaler(),SVC(C=100,class_weight='balanced'))),
                 ('robust_svm',make_pipeline(RobustScaler(quantile_range=(10,90)),SVC(C=10,class_weight='balanced'))),
                 ('extra',ExtraTreesClassifier(n_estimators=256,min_samples_leaf=2,max_features=.5,class_weight='balanced',n_jobs=2,random_state=42))]
        for name,model in options:
            start=time.perf_counter();model.fit(tx,y);pred=model.predict(vx)
            recall=recall_score(targets,pred,labels=np.arange(len(metadata['labels'])),average=None,zero_division=0)
            row={'name':representation+'_'+name,'accuracy':accuracy_score(targets,pred),
                'macro_f1':f1_score(targets,pred,average='macro'),'minimum_recall':float(recall.min()),
                'by_class':[{'text':label['text'],'recall':float(rec),'support':int(np.sum(targets==i))}
                            for i,(label,rec) in enumerate(zip(metadata['labels'],recall))],
                'seconds':time.perf_counter()-start}
            report.append(row);print(row,flush=True)
            joblib.dump(model,ROOT/f'web_data/cache/{row["name"]}.joblib')
            (ROOT/'reports/representation_minimum_accuracy.json').write_text(json.dumps({
                'selection':'validation only; test not opened','target_minimum_recall':.82,'models':report},indent=2))


if __name__=='__main__':main()
