"""Versioned geometry/path summaries for a complementary sequence classifier."""
import numpy as np
from config import FEATURE_DIM

FEATURE_VERSION = 'geometry-path-summary-v1'
VOTE_VERSION = 'forest-geometry-v1'


def features(sequences):
    x = np.asarray(sequences, dtype=np.float32)
    if x.ndim == 2:
        x = x[None]
    if x.ndim != 3 or x.shape[1] != 30 or x.shape[2] < FEATURE_DIM + 158 or not np.isfinite(x).all():
        raise ValueError('El experto necesita 30 fotogramas con geometría versionada.')
    geometry = x[:, :, FEATURE_DIM:]
    chunks = np.stack([np.median(chunk, axis=1) for chunk in np.array_split(geometry, 3, axis=1)],axis=1)
    stats = [geometry.std(axis=1), np.quantile(geometry,.1,axis=1),np.quantile(geometry,.9,axis=1),
             geometry[:,-3:].mean(axis=1)-geometry[:,:3].mean(axis=1)]
    hands = x[:,:,FEATURE_DIM-126:FEATURE_DIM].reshape(len(x),30,2,21,3)
    track = hands[:,:,:,[0,4,8,12,16,20],:2].reshape(len(x),5,6,24).mean(axis=2)
    return np.concatenate([chunks.reshape(len(x),-1),*stats,
                           np.diff(track,axis=1).reshape(len(x),-1)],axis=1).astype(np.float32)


PLANAR_FEATURE_VERSION = 'geometry-path-planar-v1'
PLANAR_VOTE_VERSION = 'forest-geometry-planar-v1'


def planar_bone_summary(raw, yscale=.75):
    """Direcciones de huesos en el plano de la imagen, proporciones de dedos y ángulos.

    Igual que tools/research_hand_representation.planar_bone_summary (donde se
    investigó): no depende de la profundidad estimada, que cambia mucho entre
    sesiones. Necesita los puntos crudos de la ventana (no los preparados)."""
    from recognition_features import regions, smooth_landmarks
    raw=smooth_landmarks(np.asarray(raw,dtype=np.float32));hands=np.stack(regions(raw)[-2:],axis=1)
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


def planar_features(prepared, raw):
    """Características del experto con planos: las de features() + planar_bone_summary()."""
    prepared = np.asarray(prepared, dtype=np.float32)
    raw = np.asarray(raw, dtype=np.float32)
    if prepared.ndim == 2:
        prepared = prepared[None]
    if raw.ndim == 2:
        raw = raw[None]
    if len(raw) != len(prepared):
        raise ValueError('Faltan los puntos crudos de cada ventana del experto.')
    return np.c_[features(prepared), np.stack([planar_bone_summary(row) for row in raw])].astype(np.float32)


def export_forest(estimator, path, feature_version=FEATURE_VERSION):
    """Export numeric arrays only: no pickle or executable model objects."""
    trees = estimator.estimators_
    size = max(tree.tree_.node_count for tree in trees)
    count, classes = len(trees), len(estimator.classes_)
    if not np.array_equal(estimator.classes_, np.arange(classes)):
        raise ValueError('Faltan clases contiguas de entrenamiento.')
    arrays = {'left':np.full((count,size),-1,np.int32), 'right':np.full((count,size),-1,np.int32),
              'feature':np.zeros((count,size),np.int32), 'threshold':np.zeros((count,size),np.float64),
              'value':np.zeros((count,size,classes),np.float64)}
    for i, estimator_tree in enumerate(trees):
        tree = estimator_tree.tree_; n = tree.node_count
        arrays['left'][i,:n] = tree.children_left; arrays['right'][i,:n] = tree.children_right
        arrays['feature'][i,:n] = tree.feature; arrays['threshold'][i,:n] = tree.threshold
        values = tree.value[:,0,:]
        arrays['value'][i,:n] = values / np.maximum(values.sum(axis=1,keepdims=True),1e-12)
    np.savez_compressed(path, **arrays, feature_count=estimator.n_features_in_,
                        depth=max(t.tree_.max_depth for t in trees), feature_version=feature_version)


def load_forest(path, expected_features=None, expected_classes=None, feature_version=FEATURE_VERSION):
    with np.load(path,allow_pickle=False) as data:
        forest = {key:data[key] for key in ('left','right','feature','threshold','value','feature_count','depth')}
        if str(data['feature_version'].item()) != feature_version:
            raise ValueError('Versión de características del experto incompatible.')
    shape = forest['left'].shape
    if (len(shape) != 2 or not 1 <= shape[0] <= 512 or not 1 <= shape[1] <= 10000
            or any(forest[key].shape != shape for key in ('right','feature','threshold'))
            or forest['value'].shape[:2] != shape or forest['value'].ndim != 3
            or not 0 <= int(forest['depth']) <= 128 or not 1 <= int(forest['feature_count']) <= 8192):
        raise ValueError('Dimensiones del experto inválidas.')
    classes = forest['value'].shape[2]
    if ((expected_features is not None and int(forest['feature_count']) != expected_features)
            or (expected_classes is not None and classes != expected_classes)):
        raise ValueError('El experto no coincide con sus características o clases.')
    if (not np.isfinite(forest['threshold']).all() or not np.isfinite(forest['value']).all()
            or np.any(forest['value'] < 0)):
        raise ValueError('Valores del experto inválidos.')
    for key in ('left','right'):
        if not np.issubdtype(forest[key].dtype,np.integer) or np.any((forest[key] < -1)|(forest[key] >= shape[1])):
            raise ValueError('Árbol del experto inválido.')
    internal = forest['left'] >= 0
    if (not np.issubdtype(forest['feature'].dtype,np.integer)
            or np.any(forest['right'][internal] < 0)
            or np.any((forest['feature'][internal] < 0)|(forest['feature'][internal] >= int(forest['feature_count'])))):
        raise ValueError('Índices del experto inválidos.')
    return forest


def predict_forest(x, forest):
    x = np.asarray(x,dtype=np.float32)
    if x.ndim != 2 or x.shape[1] != int(forest['feature_count']) or not np.isfinite(x).all():
        raise ValueError('Características del experto inválidas.')
    trees = np.arange(forest['left'].shape[0])[None,:]
    nodes = np.zeros((len(x),trees.size),np.int32)
    for _ in range(int(forest['depth'])+1):
        left = forest['left'][trees,nodes]; right = forest['right'][trees,nodes]
        active = left >= 0
        if not active.any():
            break
        columns = np.maximum(forest['feature'][trees,nodes],0)
        direction = x[np.arange(len(x))[:,None],columns] <= forest['threshold'][trees,nodes]
        nodes = np.where(active,np.where(direction,left,right),nodes)
    if np.any(forest['left'][trees,nodes] >= 0):
        raise ValueError('El experto contiene un ciclo o profundidad inválida.')
    return forest['value'][trees,nodes].mean(axis=1).astype(np.float32)


def combine(net, expert, thresholds, margins):
    net, expert = np.atleast_2d(net),np.atleast_2d(expert)
    if (net.shape != expert.shape or net.shape[1] < 2 or len(thresholds) != net.shape[1]
            or len(margins) != net.shape[1]):
        raise ValueError('El experto y la red no tienen las mismas clases.')
    winners = expert.argmax(axis=1)
    ordered = np.sort(expert,axis=1)
    mix = .25*net + .75*expert
    change = ((expert.max(axis=1) >= np.asarray(thresholds)[winners]) &
              (ordered[:,-1]-ordered[:,-2] >= np.asarray(margins)[winners]) &
              (mix.argmax(axis=1) == winners) & (winners != net.argmax(axis=1)))
    return np.where(change[:,None],mix,net).astype(np.float32)


def fit_gates(net, expert, targets):
    """Validation-only corrections with >=3 repairs and zero observed losses."""
    base = net.argmax(axis=1); winners = expert.argmax(axis=1)
    thresholds, margins = np.full(net.shape[1],1.01),np.full(net.shape[1],1.01)
    for i in range(net.shape[1]):
        best = None
        for threshold in (.4,.5,.6,.7,.8,.85,.9,.95):
            for margin in (.05,.1,.2,.3,.4):
                cut = thresholds.copy(); delta = margins.copy();cut[i]=threshold;delta[i]=margin
                pred = combine(net,expert,cut,delta).argmax(axis=1)
                repaired = int(np.sum((base != targets)&(pred == targets)&(winners == i)))
                lost = np.any((base == targets)&(pred != targets))
                rank = (repaired,threshold,margin)
                if repaired >= 3 and not lost and (best is None or rank > best):
                    best = rank
        if best is not None:
            thresholds[i],margins[i] = best[1:]
    return thresholds.tolist(),margins.tolist()
