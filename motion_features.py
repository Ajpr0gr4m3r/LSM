"""Ordered fingertip trajectories; all coordinates preserve handedness/direction."""
import numpy as np


# Extrae trayectorias de muñecas y puntas de dedos en coordenadas relativas al cuerpo.
def tracks(points):
    from recognition_features import regions, normalize_sequence, smooth_landmarks
    raw = np.asarray(points, np.float32)
    body = normalize_sequence(smooth_landmarks(raw))
    output, visible = [], []
    for original, hand in zip(regions(raw)[-2:], regions(body)[-2:]):
        present = np.any(original != 0, axis=(1, 2))
        output.append(hand[:, [0, 4, 8, 12, 16, 20], :2])
        visible.append(present)
    return np.concatenate(output, axis=1), np.stack(visible, axis=1)


# Resume desplazamiento, velocidad con signo y recorrido conservando orden y lateralidad.
def trajectory_descriptor(points):
    """16 ordered samples of wrist + ALL tips, displacement and signed velocity.

    Translate each track relative to its first visible point. Never rotate,
    reflect or reverse the path. Missing frames are masked, not motion jumps.
    """
    paths, visible = tracks(points)
    descriptors = []
    for h in range(2):
        present = visible[:, h]
        path = paths[:, h*6:(h+1)*6]
        if np.count_nonzero(present) < .8 * len(path):
            descriptors.append(np.zeros(16*24 + 6 + 1, np.float32))
            continue
        valid = np.flatnonzero(present)
        flattened = path.reshape(len(path), 12)
        filled = np.stack([np.interp(np.arange(len(path)), valid, flattened[valid, i]) for i in range(12)], axis=1)
        sample = np.stack([np.interp(np.linspace(0, len(path)-1, 16), np.arange(len(path)), filled[:, i]) for i in range(12)], axis=1)
        delta = np.diff(sample, axis=0, prepend=sample[:1])
        displacement = sample - sample[:1]
        length = np.linalg.norm(delta.reshape(16, 6, 2), axis=-1).sum(axis=0)
        descriptors.append(np.r_[displacement.ravel(), delta.ravel()*4, length, present.mean()])
    return np.concatenate(descriptors).astype(np.float32)


# Mide amplitud y velocidad final para describir cuánto movimiento contiene una secuencia.
def motion_summary(points):
    paths, visible = tracks(points)
    speeds, extents = [], []
    for h in range(2):
        valid = visible[1:, h] & visible[:-1, h]
        path = paths[:, h*6:(h+1)*6]
        delta = np.linalg.norm(np.diff(path, axis=0), axis=-1)
        if visible[:, h].mean() < .8: continue
        extent = np.linalg.norm(np.ptp(path[visible[:, h]], axis=0), axis=-1)
        extents.append(float(np.max(extent)))
        tail = delta[-4:][valid[-4:]]
        if len(tail) == 4: speeds.append(float(np.max(np.mean(tail, axis=0))))
    return {'extent': max(extents, default=0.), 'tail_speed': max(speeds, default=0.)}


# Estima qué clases necesitan movimiento a partir de sus ejemplos de entrenamiento.
def fit_motion_profile(points, targets):
    """Learn which classes move; no label names or letter-specific rules."""
    summaries = [motion_summary(p) for p in points]
    extent = np.array([r['extent'] for r in summaries])
    tails = np.array([r['tail_speed'] for r in summaries])
    medians = [float(np.median(extent[targets == i])) for i in sorted(np.unique(targets))]
    # El recorrido solo es obligatorio cuando distingue posturas parecidas.
    # Una clase quieta nueva no debe desplazar un umbral global del vocabulario.
    from recognition_features import hand_descriptor
    descriptors = np.stack([hand_descriptor(p, True, 'finger-articulation-v3') for p in points])
    centers, radii = [], []
    for i in sorted(np.unique(targets)):
        values = descriptors[targets == i]
        center = np.median(values, axis=0)
        centers.append(center)
        radii.append(max(.035, float(np.quantile(np.sqrt(np.mean((values-center)**2, axis=1)), .9))))
    moving = [i for i, extent in enumerate(medians)
              if extent > .12 and any(
                  i != j and extent > 2.5 * max(.04, medians[j])
                  and np.sqrt(np.mean((centers[i]-centers[j])**2)) <= min(radii[i], radii[j])
                  for j in range(len(medians)))]
    quiet = tails[tails <= np.quantile(tails, .4)]
    threshold = max(.02, float(np.median(quiet))*3)
    return {'version': 'shape-motion-profile-v2', 'moving_classes': moving,
            'tail_speed_reference': threshold, 'class_extent_medians': medians,
            'note': 'Movimiento aprendido solo con entrenamiento; una postura inicial no permite anticipar un movimiento futuro.'}


# Genera variantes de velocidad y breve postura final sin invertir el recorrido.
def augment_timing(points, targets):
    """Ordered time warps preserve direction and endpoints, including a brief
    final hold. No reversal or mirroring and no additional training volume
    compared with the existing three-way augmentation.
    """
    from recognition_features import regions
    outputs=[points.copy()]
    for exponent,hold in ((.8,0),(1.2,4)):
        varied=np.empty_like(points)
        for i,sequence in enumerate(points):
            count=len(sequence)-hold
            positions=(np.linspace(0,1,count)**exponent)*(len(sequence)-1)
            if hold:positions=np.r_[positions,np.repeat(len(sequence)-1,hold)]
            low=np.floor(positions).astype(int);high=np.ceil(positions).astype(int)
            alpha=(positions-low)[:,None]
            varied[i]=sequence[low]*(1-alpha)+sequence[high]*alpha
            for original,region in zip(regions(sequence),regions(varied[i])):
                present=np.any(original[...,:3]!=0,axis=-1)
                valid=present[low]&present[high]
                region[...,:3]=np.where(valid[...,None],region[...,:3],0)
        outputs.append(varied)
    return np.concatenate(outputs),np.concatenate([targets]*3)


# Señas hechas más rápido: la persona real no ocupa los 3 s de la toma.
def augment_speed(points, targets, seed=42, low=.45, high=.72):
    """Una variante por toma, comprimida en el tiempo (1.4–2.2× más rápida) y
    colocada al final de la ventana: así se ve la ventana justo cuando alguien
    termina una seña a velocidad natural. El inicio se rellena sosteniendo la
    postura inicial y al final hay 0–3 cuadros quietos. Nunca invierte el
    recorrido ni mezcla tomas; una mano ausente sigue ausente.
    """
    from recognition_features import regions
    rng = np.random.default_rng(seed)
    varied = np.empty_like(points)
    for i, sequence in enumerate(points):
        length = len(sequence)
        count = max(8, int(round(length * rng.uniform(low, high))))
        hold = int(rng.integers(0, 4))
        positions = np.linspace(0, length - 1, count)
        low_i = np.floor(positions).astype(int); high_i = np.ceil(positions).astype(int)
        alpha = (positions - low_i)[:, None]
        fast = sequence[low_i] * (1 - alpha) + sequence[high_i] * alpha
        for original, region in zip(regions(sequence), regions(fast)):
            present = np.any(original[..., :3] != 0, axis=-1)
            valid = present[low_i] & present[high_i]
            region[..., :3] = np.where(valid[..., None], region[..., :3], 0)
        front = length - count - hold
        varied[i] = np.concatenate([np.repeat(fast[:1], max(front, 0), 0), fast, np.repeat(fast[-1:], hold, 0)])[-length:]
    return varied, targets.copy()


# Señas dentro de una frase: antes de cada seña viene el final de otra.
def augment_context(points, targets, seed=7, low=.45, high=.72, blend=3):
    """Una variante por toma: la seña comprimida (1.4–2.2× más rápida) al final
    de la ventana y, antes, el final de OTRA seña (también acelerada), unidas
    con una transición corta. Así el modelo aprende a reconocer la seña que
    acaba de terminar aunque la ventana todavía tenga la anterior, como pasa
    al señar una frase seguida. La etiqueta es siempre la seña del final.
    """
    from recognition_features import regions
    rng = np.random.default_rng(seed)
    classes = np.argmax(targets, axis=1)
    varied = np.empty_like(points)

    def compress(sequence, count):
        length = len(sequence)
        positions = np.linspace(0, length - 1, count)
        low_i = np.floor(positions).astype(int); high_i = np.ceil(positions).astype(int)
        alpha = (positions - low_i)[:, None]
        fast = sequence[low_i] * (1 - alpha) + sequence[high_i] * alpha
        for original, region in zip(regions(sequence), regions(fast)):
            present = np.any(original[..., :3] != 0, axis=-1)
            valid = present[low_i] & present[high_i]
            region[..., :3] = np.where(valid[..., None], region[..., :3], 0)
        return fast

    for i, sequence in enumerate(points):
        length = len(sequence)
        count = max(8, int(round(length * rng.uniform(low, high))))
        own = compress(sequence, count)
        others = np.flatnonzero(classes != classes[i])
        front = length - count
        if front <= 0 or not len(others):
            varied[i] = own[-length:] if len(own) >= length else np.concatenate([np.repeat(own[:1], length - len(own), 0), own])
            continue
        other = points[int(rng.choice(others))]
        previous = compress(other, max(front, int(round(len(other) * rng.uniform(low, high)))))[-front:]
        window = np.concatenate([previous, own])
        # Transición: la mano va del final de una seña al inicio de la siguiente.
        start = front
        for k in range(1, min(blend, front) + 1):
            weight = k / (min(blend, front) + 1)
            mixed = (1 - weight) * window[start - min(blend, front) - 1 + k] + weight * own[0]
            target = window[start - min(blend, front) - 1 + k]
            for region_new, region_old, region_own in zip(regions(mixed[None])[:], regions(target[None]), regions(own[:1])):
                both = np.any(region_old[..., :3] != 0, axis=-1) & np.any(region_own[..., :3] != 0, axis=-1)
                region_new[..., :3] = np.where(both[..., None], region_new[..., :3], region_old[..., :3])
            window[start - min(blend, front) - 1 + k] = mixed
        varied[i] = window[-length:]
    return varied, targets.copy()


# Comprueba el filtro temporal con variantes congeladas, invertidas o recortadas; no mide precisión global.
def motion_challenges(points, targets, profile, guard, labels):
    """Synthetic trajectory checks on held-out recordings, not unknown-sign FAR.
    The candidate class is deliberately fixed, so this does not measure the
    complete classifier. Results never choose checkpoints or decision limits.
    """
    from recognition_features import temporal_guard_accept
    rows=[]
    for i in profile['moving_classes']:
        selected=points[targets==i]
        counts={'original_accepted':0,'static_rejected':0,'reversed_rejected':0,'partial_rejected':0}
        for p in selected:
            frozen=np.repeat(p[:1],len(p),axis=0)
            partial=np.concatenate([p[:len(p)//2],np.repeat(p[len(p)//2-1:len(p)//2],len(p)-len(p)//2,axis=0)])
            counts['original_accepted']+=int(temporal_guard_accept(p,i,guard))
            counts['static_rejected']+=int(not temporal_guard_accept(frozen,i,guard))
            counts['reversed_rejected']+=int(not temporal_guard_accept(p[::-1],i,guard))
            counts['partial_rejected']+=int(not temporal_guard_accept(partial,i,guard))
        rows.append({**labels[i],'evaluated':len(selected),**counts})
    return {'by_class':rows,'note':'Variantes sintéticas con clase fijada: diagnóstico del filtro temporal, no precisión del clasificador ni tasa de falsos positivos reales.'}


def longer_motion_windows(history, length=30):
    """Two ordered views of a longer gesture; retain original detected frames.

    Subsample rather than interpolating missing hands. Both windows include the
    newest frame and must independently pass the existing recognition policy.
    """
    points = np.asarray(history, dtype=np.float32)
    span = length + length//2
    if len(points) < span:
        return []
    return [points[-n:][np.rint(np.linspace(0,n-1,length)).astype(int)]
            for n in (span, span-max(1,length//10))]
