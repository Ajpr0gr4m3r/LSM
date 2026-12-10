"""Voto lineal opcional sobre la misma ventana que recibe la red temporal."""
import numpy as np
from config import FEATURE_DIM


def summary(sequences):
    x = np.asarray(sequences, dtype=np.float32)
    n, frames, _ = x.shape
    fingers = x[:, :, FEATURE_DIM:FEATURE_DIM + 158]
    shape = fingers.reshape(n, 3, frames // 3, 158).mean(axis=2)
    hands = x[:, :, FEATURE_DIM-126:FEATURE_DIM].reshape(n, frames, 2, 21, 3)
    tracks = hands[:, :, :, [0, 4, 8, 12, 16, 20], :2].reshape(n, 5, frames // 5, 24).mean(axis=2)
    return np.concatenate((shape.reshape(n,-1), np.diff(tracks, axis=1).reshape(n,-1)), axis=1)


def _probabilities(x, vote):
    logits = np.einsum('ij,kj->ik', summary(x), np.asarray(vote['weights'],np.float32))
    logits += np.asarray(vote['bias'],np.float32)
    exp = np.exp(logits - logits.max(axis=1,keepdims=True))
    return exp / exp.sum(axis=1,keepdims=True)


def combine(net, expert, threshold):
    mix = .25 * net + .75 * expert
    change = (expert.max(axis=1) >= threshold) & (mix.argmax(axis=1) != net.argmax(axis=1))
    return np.where(change[:,None], mix, net)


def apply_vote(x, probs, vote, raw=None):
    """``raw``: puntos crudos de las mismas ventanas (los necesita el experto con planos)."""
    if not vote:
        return probs
    if vote.get('version') == 'forest-geometry-planar-v1':
        from geometry_expert import planar_features, predict_forest, combine as forest_combine
        base = apply_vote(x,probs,vote.get('base_vote'))
        if raw is None:
            # Sin los puntos crudos no se pueden calcular sus características: queda la red.
            return base
        if '_forest' not in vote:
            raise ValueError('Falta cargar el experto geométrico del modelo.')
        single = np.ndim(probs) == 1
        prepared = np.asarray(x, dtype=np.float32).reshape(-1, *np.shape(x)[-2:])
        points = np.asarray(raw, dtype=np.float32).reshape(-1, *np.shape(raw)[-2:])
        out = forest_combine(np.atleast_2d(base),predict_forest(planar_features(prepared,points),vote['_forest']),
                             vote['thresholds'],vote['margins'])
        return out[0] if single else out
    if vote.get('version') == 'forest-geometry-v1':
        from geometry_expert import features, predict_forest, combine as forest_combine
        base = apply_vote(x,probs,vote.get('base_vote'))
        if '_forest' not in vote:
            raise ValueError('Falta cargar el experto geométrico del modelo.')
        out = forest_combine(base,predict_forest(features(x),vote['_forest']),vote['thresholds'],vote['margins'])
        return out[0] if np.ndim(probs) == 1 else out
    single = np.ndim(probs) == 1
    out = combine(np.atleast_2d(probs), _probabilities(np.asarray(x).reshape(-1,*x.shape[-2:]),vote), vote['threshold'])
    return out[0] if single else out


def load_vote(vote, directory):
    if not vote:
        return vote
    if vote.get('version') in ('forest-geometry-v1', 'forest-geometry-planar-v1'):
        import hashlib
        from geometry_expert import load_forest, FEATURE_VERSION, PLANAR_FEATURE_VERSION
        path = directory / 'geometry_forest.npz'
        expected = PLANAR_FEATURE_VERSION if vote['version'] == 'forest-geometry-planar-v1' else FEATURE_VERSION
        if (vote.get('feature_version') != expected or
                hashlib.sha256(path.read_bytes()).hexdigest() != vote.get('sha256')):
            raise ValueError('El experto geométrico está incompleto o fue modificado.')
        return {**vote,'_forest':load_forest(path,vote['feature_count'],vote['class_count'],expected),
                'base_vote':load_vote(vote.get('base_vote'),directory)}
    return {**vote,'weights':np.asarray(vote['weights'],np.float32)}


def fit_vote(train, y, selection, targets, net):
    from sklearn.linear_model import LogisticRegression
    estimator = LogisticRegression(C=.3,class_weight='balanced',max_iter=350).fit(summary(train),y)
    weights, bias = estimator.coef_, estimator.intercept_
    if len(weights) == 1:  # sklearn representa dos clases mediante un único logit.
        weights = np.vstack((np.zeros_like(weights), weights))
        bias = np.r_[0.,bias]
    vote = {'weights':weights.tolist(),'bias':bias.tolist()}
    expert = _probabilities(selection,vote)
    before = net.argmax(axis=1)
    for cutoff in (.70,.75,.80,.85,.90,.95):
        after = combine(net, expert, cutoff).argmax(axis=1)
        repaired = (before != targets) & (after == targets)
        lost = (before == targets) & (after != targets)
        if repaired.sum() >= 3 and not lost.any():
            return {**vote,'threshold':cutoff,'selection_repaired':int(repaired.sum())}
    return None
