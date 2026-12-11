"""Entrenamiento aislado por lengua. Lo inicia la página en un subproceso."""
import argparse
import hashlib
import json
import os
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from sign_languages import WEB_DATA, MIN_SAMPLES, language_info, model_dir, pipeline_spec
from studio_services import load_inference_model
from web_dataset import read_dataset, split_per_class
from recognition_features import (prepare_sequence, augment_training, augment_viewpoints, validation_threshold, decision_metrics,
                                  HAND_PREPROCESSING, STABLE_PREPROCESSING, FINGER_PREPROCESSING, fit_hand_guard, hand_guard_accept,
                                  fit_temporal_guard, temporal_guard_accept, calibrate_decision)
from dataset_tools import TRAIN_SUPPORT_TARGET, training_provenance, grouped_split, persistent_split
from posture_vote import apply_vote, fit_vote, load_vote
from motion_features import fit_motion_profile, augment_timing, augment_speed, augment_context, motion_challenges
from validation_protocol import calibration_split, validation_support
from recognition_decision import batch_evidence, calibrate_joint_policy, policy_allowed, rejection_report, decision_details
from recognition_features import ADAPTIVE_PREPROCESSING, CHEST_PREPROCESSING, DISCRIMINATIVE_PREPROCESSING, augment_articulation, augment_robust
from recognition_runtime import confusion_summary
from recognition_analysis import (evaluate, temperature_probabilities, fit_temperature, calibrate_policy,
    dataset_summary, deduplicate, regression_check, preprocessing_probe, label_review_candidates)


# Incluye clases anteriores que conservan ejemplos para no entrenar solamente el vocabulario nuevo.
def retained_label_ids(language, label_ids):
    """Rehearsal uses all retained classes from the active model, never just new ones."""
    if label_ids is None: return None
    manifest=model_dir(language)/'current.json'
    if not manifest.exists():return label_ids
    selection=json.loads(manifest.read_text(encoding='utf-8'))
    from web_dataset import validate_identifier, inventory
    version=selection.get('version');validate_identifier(version)
    meta=json.loads((model_dir(language)/version/'metadata.json').read_text(encoding='utf-8'))
    if meta['pipeline'] != pipeline_spec():return label_ids
    counts={r['id']:r['samples'] for r in inventory(language)}
    # Una seña del modelo activo a la que le borraron tomas ya no se puede
    # reentrenar: se omite (y se avisa) en vez de bloquear todo el entrenamiento.
    retained=[l['id'] for l in meta['labels'] if counts.get(l['id'],0)>=MIN_SAMPLES]
    dropped=[l['text'] for l in meta['labels'] if 0<counts.get(l['id'],0)<MIN_SAMPLES and l['id'] not in label_ids]
    if dropped:
        print('Se omiten del modelo activo por tener menos de', MIN_SAMPLES, 'tomas:', ', '.join(dropped), flush=True)
    return list(dict.fromkeys(list(label_ids)+retained))



# Resume aciertos, F1 y aceptación para comparar resultados de validación.
def validation_summary(probabilities, targets, allowed, threshold, margin=.15):
    import numpy as np
    from sklearn.metrics import f1_score
    return {**decision_metrics(probabilities, targets, threshold, margin, allowed=allowed),
            'accuracy': float(np.mean(np.argmax(probabilities, axis=1) == targets)),
            'macro_f1': float(f1_score(targets, np.argmax(probabilities, axis=1), average='macro', zero_division=0))}


# Calcula precisión de aceptaciones, recuperación y cobertura separadas por clase.
def class_decisions(probabilities, targets, allowed, threshold, margin, labels):
    """Accepted precision is by predicted class; recall/coverage by true class."""
    import numpy as np
    predicted = np.argmax(probabilities, axis=1)
    order = np.sort(probabilities, axis=1)
    accepted = (np.asarray(allowed, bool) & (order[:, -1] >= threshold)
                & ((order[:, -1] - order[:, -2]) >= margin))
    output = []
    for i, label in enumerate(labels):
        true = targets == i
        chosen = accepted & (predicted == i)
        output.append({'id': label['id'], 'text': label['text'],
                       'support': int(true.sum()), 'accepted': int(chosen.sum()),
                       'recall': float(np.mean(predicted[true] == i)) if true.any() else 0.,
                       'coverage': float(np.mean(accepted[true])) if true.any() else 0.,
                       'precision': float(np.mean(targets[chosen] == i)) if chosen.any() else None})
    return output


# Compara métricas globales del candidato y el anterior cuando existe una referencia comparable.
def candidate_is_not_worse(candidate, previous):
    if previous is None:
        return True
    return all(float(candidate.get(key) or 0) + 1e-6 >= float(previous.get(key) or 0)
               for key in ('accuracy', 'macro_f1', 'accepted_accuracy', 'coverage'))


# Escribe progreso o metadatos en un archivo temporal y lo sustituye atómicamente.
def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, path)


# Permite entrenar señas grabadas en 1–2 sesiones: sus tomas de validación y
# prueba salen de la misma sesión (evaluación NO independiente, se anota en el
# metadata como «same_session_classes»). Las demás señas usan la partición
# persistente por sesiones de siempre. Desactivado por defecto.
ALLOW_SAME_SESSION = os.environ.get('SENA_ALLOW_SAME_SESSION', '0') == '1'


def same_session_split(y, groups, fingerprints, labels, language, seed=42):
    """Partición persistente para las señas con sesiones suficientes y, para las
    demás, una separación por tomas dentro de sus sesiones (la sesión más
    pequeña va a prueba cuando hay dos)."""
    import collections
    import numpy as np
    rng = np.random.default_rng(seed)
    deficient = []
    for c in range(len(labels)):
        if len(set(groups[y == c])) < 3:
            deficient.append(c)
    keep = np.flatnonzero(~np.isin(y, deficient))
    names = [label['text'] for label in labels]
    tr, va, te = persistent_split(y[keep], groups[keep], model_dir(language) / 'evaluation_split.json',
                                  fingerprints=[fingerprints[i] for i in keep], label_names=names)
    train, validation, test = list(keep[tr]), list(keep[va]), list(keep[te])
    for c in deficient:
        members = np.flatnonzero(y == c)
        sizes = collections.Counter(groups[members])
        rest = members
        if len(sizes) >= 2:
            smallest = min(sizes, key=sizes.get)
            if sizes[smallest] >= 3:
                test += list(members[groups[members] == smallest])
                rest = members[groups[members] != smallest]
        rest = rng.permutation(rest)
        n_eval = max(3, int(round(len(members) * .15)))
        if len(test) and any(y[i] == c for i in test):
            validation += list(rest[:n_eval]); train += list(rest[n_eval:])
        else:
            validation += list(rest[:n_eval]); test += list(rest[n_eval:2 * n_eval]); train += list(rest[2 * n_eval:])
    return (np.array(sorted(train)), np.array(sorted(validation)), np.array(sorted(test)),
            [names[c] for c in deficient])


# Variantes de seña rápida (ver motion_features.augment_speed).
SPEED_AUGMENT = os.environ.get('SENA_SPEED_AUGMENT', '1') != '0'
# Experimento: añade cercanía mano–cuerpo (barbilla, mejillas, frente…) al modelo «adaptive».
ANATOMY = os.environ.get('SENA_ANATOMY', '0') == '1'


# Tamaño de lote para estrategias de lotes simples (configurable para medir).
BATCH_SIZE = int(os.environ.get('SENA_BATCH_SIZE', '16'))

# Ciclos (épocas) de entrenamiento. Nunca se detiene antes de MIN_EPOCHS. Después
# sigue sola hasta MAX_EPOCHS y se detiene en cuanto el error de validación es
# ≤ MAX_ERROR_RATE o si deja de mejorar EARLY_STOP_PATIENCE épocas seguidas.
# Siempre se guarda y se usa el mejor checkpoint de validación, no el último.
# MIN_EPOCHS = 0 vuelve al comportamiento anterior (las épocas que pida la interfaz).
MIN_EPOCHS = int(os.environ.get('SENA_MIN_EPOCHS', '100'))
MAX_EPOCHS = int(os.environ.get('SENA_MAX_EPOCHS', '200'))
MAX_ERROR_RATE = float(os.environ.get('SENA_MAX_ERROR_RATE', '0.02'))
EARLY_STOP_PATIENCE = int(os.environ.get('SENA_EARLY_STOP_PATIENCE', '16'))


def epoch_plan(requested):
    """(épocas máximas, época desde la que puede parar) para las épocas pedidas."""
    if MIN_EPOCHS <= 0:
        return int(requested), 0
    return max(int(requested), MIN_EPOCHS, MAX_EPOCHS), MIN_EPOCHS


def target_reached(epoch, logs, minimum=None, max_error=None):
    """True cuando ya pasaron las épocas mínimas y el error de validación es aceptable."""
    minimum = MIN_EPOCHS if minimum is None else minimum
    max_error = MAX_ERROR_RATE if max_error is None else max_error
    accuracy = (logs or {}).get('val_accuracy')
    return epoch + 1 >= minimum and accuracy is not None and 1. - float(accuracy) <= max_error + 1e-9


def resident_mb():
    """Memoria residente actual del proceso (Linux); None donde no se puede leer."""
    try:
        with open('/proc/self/statm') as handle:
            return int(handle.read().split()[1]) * os.sysconf('SC_PAGE_SIZE') // 2**20
    except (OSError, ValueError, AttributeError):
        return None


def concatenate_releasing(parts):
    """np.concatenate que vacía la lista mientras copia (pico ≈ total + una parte)."""
    import numpy as np
    total = sum(len(part) for part in parts)
    out = np.empty((total,) + parts[0].shape[1:], dtype=parts[0].dtype)
    position = 0
    while parts:
        part = parts.pop(0)
        out[position:position + len(part)] = part
        position += len(part)
        del part
    return out


def BatchesFromArrays(x, y, batch_size, class_weights, seed=42):
    """Lotes barajados por época con pesos de clase, sin copiar todo el arreglo."""
    import numpy as np
    import tensorflow as tf

    # Los arreglos viven en un contenedor que release() vacía: Keras/tf.data pueden
    # conservar la secuencia después de fit y, con ella, varios GB de variantes.
    data, size, classes = {'x': x, 'y': y}, len(x), y.shape[1]
    del x, y

    class Batches(tf.keras.utils.Sequence):
        def __init__(self):
            self.rng = np.random.default_rng(seed)
            self.order = self.rng.permutation(size)
            self.weights = np.array([class_weights[i] for i in range(classes)], np.float32)

        def __len__(self):
            return int(np.ceil(size / batch_size))

        def __getitem__(self, index):
            rows = np.sort(self.order[index * batch_size:(index + 1) * batch_size])
            targets = data['y'][rows]
            # Las variantes se guardan en float16 (mitad de memoria); la red recibe float32.
            return data['x'][rows].astype(np.float32), targets, self.weights[np.argmax(targets, axis=1)]

        def on_epoch_end(self):
            self.order = self.rng.permutation(size)

        def release(self):
            data.clear()

    return Batches()


# Ejecuta separación, aumentos, entrenamiento, calibración, evaluación y posible activación de una versión.
def train_language(language, epochs, job_id, label_ids=None, strategy="baseline", activate=True,
                   synthetic_mode="real", synthetic_ratio=1.):
    training_started = time.time()
    import recognition_features
    recognition_features.MEMO_ENABLED = False  # cada secuencia es distinta: no hay nada que reutilizar
    language_info(language)
    if len(job_id) != 32 or any(c not in '0123456789abcdef' for c in job_id):
        raise ValueError('Identificador de entrenamiento inválido.')
    progress_path = WEB_DATA / 'jobs' / f'{job_id}.json'
    status = {'id': job_id, 'language': language, 'state': 'running', 'epoch': 0,
              'epochs': epochs, 'pid': os.getpid(), 'message': 'Cargando ejemplos completos…'}
    write_json(progress_path, status)
    timings, stage_started = {}, [time.time()]

    def stage(name, message):
        """Cierra la etapa anterior (para medir) y muestra qué está haciendo ahora."""
        now = time.time()
        timings[name] = round(now - stage_started[0], 1)
        stage_started[0] = now
        status['message'] = message
        status['timings'] = timings
        write_json(progress_path, status)
    try:
        import numpy as np
        import tensorflow as tf
        from sklearn.metrics import classification_report, confusion_matrix, f1_score, recall_score
        from model import build_web_model
        import keras_portability
        # Guarda rutas internas con «/» para que el modelo cargue en Windows, macOS y Linux.
        keras_portability.install()

        tf.keras.utils.set_random_seed(int(os.environ.get('SENA_SEED', '42')))
        if strategy not in ('baseline', 'discriminative', 'contrastive', 'trajectory', 'robust', 'torso', 'adaptive'):
            raise ValueError('Estrategia de entrenamiento desconocida.')
        label_ids = retained_label_ids(language, label_ids)
        raw, y, labels = read_dataset(language, MIN_SAMPLES, label_ids)
        raw, y, removed_duplicates = deduplicate(raw, y)
        if np.min(np.bincount(y)) < MIN_SAMPLES:
            raise ValueError('Faltan ejemplos únicos por clase después de quitar duplicados.')
        groups, provenance = training_provenance(language, raw, y, labels)
        fingerprints = [hashlib.sha256(p.tobytes()).hexdigest() for p in raw]
        same_session = []
        try:
            train, validation, test = persistent_split(y, groups, model_dir(language)/'evaluation_split.json', fingerprints=fingerprints, label_names=[label['text'] for label in labels])
        except ValueError as error:
            if not ALLOW_SAME_SESSION or 'Faltan sesiones independientes' not in str(error):
                raise
            train, validation, test, same_session = same_session_split(y, groups, fingerprints, labels, language)
            # Sus tomas reservadas quedan como grupos propios (marcados), para que
            # la calibración no mezcle grupos; la evaluación sigue anotada como
            # no independiente en «same_session_classes».
            groups = np.array(groups, dtype=object)
            names_same = {label['text'] for label in labels}
            for part, suffix in ((validation, '#misma-sesion-val'), (test, '#misma-sesion-prueba')):
                for i in part:
                    if labels[y[i]]['text'] in same_session:
                        groups[i] = str(groups[i]) + suffix
            status['data_warning'] = ('Evaluación no independiente (misma sesión) para: ' + ', '.join(same_session)
                                      + '. Graba otra sesión de cada una para medirlas bien.')
            write_json(progress_path, status)
        counts = np.bincount(y[train], minlength=len(labels))
        low_support = [f'{label["text"]} ({count})'
                       for label, count in zip(labels, counts) if count < TRAIN_SUPPORT_TARGET]
        if low_support:
            status['data_warning'] = (
                'Estas señas tienen pocas tomas únicas para aprender. ' + ', '.join(low_support)
                + f'. Busca al menos {TRAIN_SUPPORT_TARGET} por seña en entrenamiento.'
                ' Graba más ejemplos en nuevas sesiones. Las tomas reservadas para evaluar se conservan.'
            )
            write_json(progress_path, status)
        selection, calibration_indices, protocol = calibration_split(y, groups, validation,
            model_dir(language)/'calibration_split.json',
            fingerprints=[hashlib.sha256(p.tobytes()).hexdigest() for p in raw])
        protocol.update(independent_calibration=protocol['independent'],
                        selection_samples=len(selection), calibration_samples=len(calibration_indices))
        dataset_diagnostics = dataset_summary(raw, y, labels, groups, provenance)
        preprocessing = {
            'baseline': FINGER_PREPROCESSING,
            'torso': CHEST_PREPROCESSING,
            'adaptive': ADAPTIVE_PREPROCESSING,
        }.get(strategy, DISCRIMINATIVE_PREPROCESSING)
        if ANATOMY and preprocessing == ADAPTIVE_PREPROCESSING:
            from recognition_features import ANATOMY_PREPROCESSING
            preprocessing = ANATOMY_PREPROCESSING
        stage('cargar', f'Calculando características de {len(raw)} tomas reales…')
        X = np.stack([prepare_sequence(sequence, preprocessing) for sequence in raw])
        onehot = tf.keras.utils.to_categorical(y, len(labels))
        directory = model_dir(language) / job_id
        directory.mkdir(parents=True, exist_ok=False)
        checkpoint = directory / 'model.keras'
        # Estadísticas solo del entrenamiento; jamás de validación o prueba.
        mean = X[train].mean(axis=(0, 1))
        variance = np.maximum(X[train].var(axis=(0, 1)), .01)
        core = build_web_model(len(labels), input_dim=X.shape[-1])
        inputs = tf.keras.Input(shape=X.shape[1:])
        normalized = tf.keras.layers.Normalization(mean=mean, variance=variance)(inputs)
        model = tf.keras.Model(inputs, core(normalized), name='Sign_Web_Normalized')
        # El optimizador legacy de TF 2.15 evita la ruta lenta de Adam en Apple Silicon.
        model.compile(optimizer=tf.keras.optimizers.legacy.Adam(learning_rate=5e-4, clipnorm=1.0),
                      loss='categorical_crossentropy', metrics=['accuracy'])
        # Separar primero: ninguna variante puede filtrarse a validación/prueba.
        stage('caracteristicas', f'Creando variantes de {len(train)} tomas de entrenamiento…')
        view_points, view_targets = augment_viewpoints(raw[train], onehot[train])
        # Derive every feature from the SAME augmented landmarks. Never perturb
        # normalized coordinates independently of finger geometry.
        augment = (augment_robust if strategy in ('robust', 'adaptive') else augment_timing if strategy in ('baseline', 'trajectory', 'torso', 'adaptive') else augment_articulation)
        # Aumentar y preparar por partes: nunca coexisten todas las variantes crudas
        # y sus características (con 4,000 tomas eso pasaba de 6 GB y se cerraba).
        parts_x, parts_y = [], []
        # Guardar las variantes en float16 reduce a la mitad la memoria del ajuste
        # (≈2.6 → 1.3 GB con 29 mil variantes); los lotes vuelven a float32.
        compact_fit = strategy in ('baseline', 'trajectory', 'robust', 'torso', 'adaptive')

        def compact(array):
            array = np.asarray(array, dtype=np.float32)
            return np.clip(array, -6e4, 6e4).astype(np.float16) if compact_fit else array
        for start in range(0, len(view_points), 400):
            chunk_points, chunk_y = augment(view_points[start:start + 400], view_targets[start:start + 400])
            chunk_x = np.empty((len(chunk_points),) + X.shape[1:], dtype=np.float32)
            for row, sequence in enumerate(chunk_points):
                chunk_x[row] = prepare_sequence(sequence, preprocessing)
            parts_x.append(compact(chunk_x))
            del chunk_x
            parts_y.append(np.asarray(chunk_y, dtype=np.float32))
            del chunk_points
            done = min(start + 400, len(view_points))
            status['message'] = (f'Preparando variantes de entrenamiento: {round(done / len(view_points) * 100)} % '
                                 f'({sum(len(p) for p in parts_x):,} listas).')
            write_json(progress_path, status)
        if SPEED_AUGMENT:
            # Una variante rápida por toma original (no por cada punto de vista):
            # suficiente para aprender señas más veloces sin disparar la memoria.
            for start in range(0, len(train), 400):
                fast_points, fast_y = augment_speed(raw[train][start:start + 400], onehot[train][start:start + 400],
                                                    seed=start)
                parts_x.append(compact(np.stack([prepare_sequence(sequence, preprocessing) for sequence in fast_points])))
                parts_y.append(np.asarray(fast_y, dtype=np.float32))
                del fast_points, fast_y
            # Señas dentro de una frase (el final de otra seña antes): una por toma.
            context_points, context_y = augment_context(raw[train], onehot[train], seed=11)
            for start in range(0, len(train), 400):
                parts_x.append(compact(np.stack([prepare_sequence(sequence, preprocessing)
                                                 for sequence in context_points[start:start + 400]])))
                parts_y.append(np.asarray(context_y[start:start + 400], dtype=np.float32))
            del context_points, context_y
        # Unir liberando cada parte al copiarla: con np.concatenate coexistían dos
        # copias completas (≈6 GB con 29 mil variantes) y el proceso se cerraba.
        X_fit = concatenate_releasing(parts_x)
        y_fit = concatenate_releasing(parts_y)
        del parts_x, parts_y

        # Datos sintéticos: SOLO en el ajuste de pesos y solo si su origen es una toma
        # de entrenamiento (o una foto/video ajena a validación y prueba). La
        # selección del checkpoint, la calibración y la prueba usan solo tomas reales.
        from synthetic_dataset import select_for_training
        fingerprints = [hashlib.sha256(p.tobytes()).hexdigest() for p in raw]
        synthetic_points, synthetic_y, synthetic_summary = select_for_training(
            language, [label['id'] for label in labels],
            train_digests={fingerprints[i] for i in train},
            eval_digests={fingerprints[i] for i in np.concatenate([validation, test])},
            real_train_counts=counts, mode=synthetic_mode, ratio=float(synthetic_ratio))
        if synthetic_mode != 'real':
            if not len(synthetic_points):
                raise ValueError('No hay muestras sintéticas utilizables para las señas elegidas. '
                                 'Genéralas en «Generador sintético» o entrena solo con datos reales.')
            X_synthetic = compact(np.stack([prepare_sequence(sequence, preprocessing) for sequence in synthetic_points]))
            y_synthetic = tf.keras.utils.to_categorical(synthetic_y, len(labels))
            if synthetic_mode == 'synthetic':
                # Experimental: los pesos se ajustan solo con sintéticas; la evaluación sigue siendo real.
                missing = [label['text'] for i, label in enumerate(labels) if not np.any(synthetic_y == i)]
                if missing:
                    raise ValueError('Faltan sintéticas para: ' + ', '.join(missing))
                X_fit, y_fit = X_synthetic, y_synthetic
            else:
                X_fit = np.concatenate([X_fit, X_synthetic])
                y_fit = np.concatenate([y_fit, y_synthetic])
            del X_synthetic, synthetic_points
            status['message'] = (f'Entrenando con {synthetic_summary["total"]} muestras sintéticas '
                                 f'({"solo sintéticas" if synthetic_mode == "synthetic" else "mezcladas con reales"}).')
            status['synthetic'] = synthetic_summary
            write_json(progress_path, status)

        from discriminative_learning import HardExampleSequence, MineHardExamples, contrastive_warmup
        contrastive_history = []
        if strategy == 'contrastive':
            status['message'] = 'Separando representaciones con aprendizaje contrastivo (solo entrenamiento).'
            write_json(progress_path, status)
            embedding_core = tf.keras.Model(core.input, core.layers[-3].output)
            encoder = tf.keras.Model(inputs, embedding_core(normalized))
            contrastive_history = contrastive_warmup(encoder, X[train], y[train], epochs=min(4, max(1, epochs//4)))
        history = []

        # Calcula una métrica de selección que considera F1 macro y la clase con menor recuperación.
        class BalancedValidation(tf.keras.callbacks.Callback):
            # Evalúa la reserva de selección y añade las métricas equilibradas a los registros de la época.
            def on_epoch_end(self, epoch, logs=None):
                probabilities = self.model(X[selection], training=False).numpy()
                predicted = np.argmax(probabilities, axis=1)
                macro = float(f1_score(y[selection], predicted, average='macro', zero_division=0))
                worst = float(np.min(recall_score(y[selection], predicted,
                                                  labels=np.arange(len(labels)), average=None, zero_division=0)))
                logs['val_macro_f1'] = macro
                logs['val_min_recall'] = worst
                # Tiny loss term breaks metric ties; worst class cannot hide
                # behind high accuracy in the easy or overrepresented classes.
                logs['val_balanced_score'] = .7 * macro + .3 * worst - 1e-4 * min(float(logs['val_loss']), 100)

        # Publica en disco el avance que la interfaz consulta durante el entrenamiento.
        class Progress(tf.keras.callbacks.Callback):
            # Añade métricas e historia de la época y actualiza el trabajo de entrenamiento.
            def on_epoch_end(self, epoch, logs=None):
                status.update(epoch=epoch + 1, message='Entrenando y evaluando la validación.',
                              metrics={k: float(v) for k, v in (logs or {}).items()})
                history.append({'epoch': epoch + 1, **status['metrics']})
                status['history'] = history
                write_json(progress_path, status)

        # Detiene el ajuste cuando se cumple la meta de error tras las épocas mínimas.
        class ErrorTarget(tf.keras.callbacks.Callback):
            def on_epoch_end(self, epoch, logs=None):
                if target_reached(epoch, logs):
                    status['stop_reason'] = (f'Error de validación ≤ {MAX_ERROR_RATE:.0%} '
                                             f'después de {epoch + 1} épocas.')
                    self.model.stop_training = True

        weights = {i: float(len(train) / (len(labels) * n)) for i, n in enumerate(counts)}
        if synthetic_mode != 'real':
            fit_counts = np.maximum(np.bincount(np.argmax(y_fit, axis=1), minlength=len(labels)), 1)
            weights = {i: float(len(y_fit) / (len(labels) * n)) for i, n in enumerate(fit_counts)}
        fit_epochs, stop_from = epoch_plan(epochs)
        status['epochs'] = fit_epochs
        status['epoch_plan'] = {'min_epochs': stop_from, 'max_epochs': fit_epochs,
                                'max_error_rate': MAX_ERROR_RATE if stop_from else None,
                                'patience': EARLY_STOP_PATIENCE}
        callbacks = [BalancedValidation(),
            tf.keras.callbacks.ModelCheckpoint(str(checkpoint), monitor='val_balanced_score', mode='max', save_best_only=True),
            tf.keras.callbacks.EarlyStopping(monitor='val_balanced_score', mode='max', min_delta=1e-6,
                                             patience=EARLY_STOP_PATIENCE, restore_best_weights=True,
                                             start_from_epoch=stop_from),
            tf.keras.callbacks.ReduceLROnPlateau(monitor='val_loss', patience=5, factor=.5)]
        if stop_from:
            callbacks.append(ErrorTarget())
        initial_weights = model.get_weights()
        if strategy in ('baseline', 'trajectory', 'robust', 'torso', 'adaptive'):
            # Lotes desde el arreglo: Keras no hace otra copia completa en memoria.
            fit_args = dict(x=BatchesFromArrays(X_fit, y_fit, min(BATCH_SIZE, len(train)), weights), workers=1,
                            use_multiprocessing=False)
            fit_callbacks = callbacks+[Progress()]
        else:
            fit_data=HardExampleSequence(X_fit,y_fit,min(16,len(train)))
            fit_args = dict(x=fit_data, workers=1, use_multiprocessing=False)
            fit_callbacks = callbacks+[MineHardExamples(fit_data),Progress()]
        common = dict(validation_data=(X[selection],onehot[selection]),epochs=fit_epochs,
                      verbose=2,callbacks=fit_callbacks)
        print(f'Memoria con las variantes listas: {resident_mb()} MB', flush=True)
        stage('variantes', f'Entrenando con {len(y_fit):,} ejemplos por época…')
        recovery = None
        try:
            model.fit(**fit_args, **common)
        except tf.errors.InvalidArgumentError as error:
            if 'var and grad do not have the same shape' not in str(error):
                raise
            # Un paso fallido puede haber actualizado solo algunas variables.
            # Recuperar pesos y slots de un checkpoint completo antes de seguir.
            if checkpoint.exists():
                model = tf.keras.models.load_model(checkpoint, safe_mode=True)
                start_epoch = int(max(history,key=lambda row: row['val_balanced_score'])['epoch'])
                optimizer = model.optimizer
                history[:] = [row for row in history if row['epoch'] <= start_epoch]
            else:
                model.set_weights(initial_weights)
                start_epoch = 0
                history.clear()
                optimizer = tf.keras.optimizers.legacy.Adam(learning_rate=5e-4,clipnorm=1.0)
            recovery = dict(reason='invalid_recurrent_gradient_shape',
                            resumed_epoch=start_epoch,execution='eager')
            status.update(message='Recuperando el mejor checkpoint. El entrenamiento continúa en modo compatible.',
                          recovery=recovery,history=history,epoch=start_epoch)
            write_json(progress_path,status)
            model.compile(optimizer=optimizer,loss='categorical_crossentropy',
                          metrics=['accuracy'],run_eagerly=True)
            model.fit(**fit_args, **common, initial_epoch=start_epoch)
        # Las variantes de ajuste ya no se usan: liberarlas (≈3 GB con frases y señas
        # rápidas) antes de calibrar; si no, la calibración se quedaba sin memoria.
        if hasattr(fit_args['x'], 'release'):
            fit_args['x'].release()
        fit_args = fit_data = fit_callbacks = common = X_fit = y_fit = None
        import gc
        gc.collect()
        print(f'Memoria tras liberar variantes: {resident_mb()} MB', flush=True)
        stage('entrenar', 'Calibrando filtros de forma, movimiento y confianza con la validación…')
        model = load_inference_model(checkpoint)
        status.update(message='Calibrando forma, trayectoria y decisiones con la reserva de validación.')
        write_json(progress_path, status)
        val_probs = model(X[validation], training=False).numpy()
        cal_probs = model(X[calibration_indices], training=False).numpy()
        guard = fit_hand_guard(view_points, np.argmax(view_targets, axis=1), raw[calibration_indices], y[calibration_indices], contrastive=True, descriptor_version='finger-articulation-v3')
        temporal_guard = fit_temporal_guard(raw[train], y[train], raw[calibration_indices], y[calibration_indices], descriptor_version='trajectory-v2')
        motion_profile = fit_motion_profile(raw[train], y[train])
        temperature = fit_temperature(cal_probs, y[calibration_indices])
        cal_probs = temperature_probabilities(cal_probs, temperature)
        val_probs = temperature_probabilities(val_probs, temperature)
        select_probs = temperature_probabilities(model(X[selection], training=False).numpy(), temperature)
        vote = fit_vote(X[train], y[train], X[selection], y[selection], select_probs)
        cal_probs = apply_vote(X[calibration_indices], cal_probs, vote)
        val_probs = apply_vote(X[validation], val_probs, vote)
        guard_metadata = {'hand_guard': guard, 'temporal_guard': temporal_guard}
        cal_scores = batch_evidence(raw[calibration_indices], cal_probs, guard_metadata)
        policy = calibrate_joint_policy(cal_probs, y[calibration_indices], cal_scores, guard, groups[calibration_indices], motion_guard=temporal_guard)
        val_scores = batch_evidence(raw[validation], val_probs, guard_metadata)
        val_allowed = policy_allowed(val_probs, policy, val_scores)
        calibration = {'threshold': policy['threshold'], 'margin': policy['margin']}
        validation_evaluation = evaluate(val_probs, y[validation], labels, policy, val_allowed)
        candidate_validation = validation_summary(val_probs, y[validation], val_allowed, calibration['threshold'], calibration['margin'])
        previous_validation, previous_version = None, None
        comparison_note = 'Primer modelo para este vocabulario.'
        previous_bundle = None
        manifest = model_dir(language) / 'current.json'
        if manifest.exists():
            previous_version = json.loads(manifest.read_text(encoding='utf-8')).get('version')
            from web_dataset import validate_identifier
            if previous_version:
                validate_identifier(previous_version)
                previous_path = model_dir(language) / previous_version
                old_meta = json.loads((previous_path / 'metadata.json').read_text(encoding='utf-8'))
                old_meta['posture_vote'] = load_vote(old_meta.get('posture_vote'),previous_path)
                if old_meta['pipeline'] == pipeline_spec():
                    old_model = load_inference_model(previous_path / 'model.keras')
                    previous_bundle = (old_model, old_meta)
                comparison_note = 'Se comparan clases comunes solo en ejemplos ajenos al entrenamiento y calibración anteriores.'
        class_validation = [{**row, 'precision': row['accepted_precision']} for row in validation_evaluation['by_class']]
        probabilities = temperature_probabilities(model(X[test], training=False).numpy(), temperature)
        probabilities = apply_vote(X[test], probabilities, vote)
        pred = np.argmax(probabilities, axis=1)
        test_scores = batch_evidence(raw[test], probabilities, guard_metadata)
        test_allowed = policy_allowed(probabilities, policy, test_scores)
        report = classification_report(y[test], pred, labels=list(range(len(labels))),
                                       target_names=[x['id'] for x in labels],
                                       output_dict=True, zero_division=0)
        test_evaluation = evaluate(probabilities, y[test], labels, policy, test_allowed)
        train_probs = temperature_probabilities(model(X[train], training=False).numpy(), temperature)
        train_probs = apply_vote(X[train], train_probs, vote)
        train_evaluation = evaluate(train_probs, y[train], labels, policy)
        comparison = {'previous_version':previous_version,'note':comparison_note,'comparable':False,'passed':False}
        test_comparison = {'comparable':False,'note':'No hay una prueba independiente común documentada.'}
        if previous_bundle:
            old_model,old_meta=previous_bundle
            old_ids=[l['id'] for l in old_meta['labels']]
            # Compara modelos solo en ejemplos comunes ajenos a sus entrenamientos y calibraciones.
            def compare_previous(indices_set, candidate_probs, candidate_allowed, final_test=False):
                excluded_splits=('train','validation') if final_test else ('train',)
                excluded=set(h for part in excluded_splits for h in old_meta.get('split_hashes',{}).get(part,[]))
                old_groups=set(g for part in excluded_splits for g in old_meta.get('split_groups',{}).get(part,[]))
                common=[j for j,k in enumerate(indices_set) if labels[y[k]]['id'] in old_ids
                        and hashlib.sha256(raw[k].tobytes()).hexdigest() not in excluded and str(groups[k]) not in old_groups]
                if not excluded or not old_meta.get('split_groups') or not common:
                    return {'comparable':False,'passed':False,'note':'Falta procedencia o reserva común independiente suficiente.'}
                indices=indices_set[common];old_y=np.array([old_ids.index(labels[y[k]]['id']) for k in indices])
                old_x=np.stack([prepare_sequence(raw[k],old_meta.get('preprocessing')) for k in indices])
                old_p=temperature_probabilities(old_model(old_x,training=False).numpy(),old_meta.get('temperature',1.))
                old_p=apply_vote(old_x,old_p,old_meta.get('posture_vote'))
                old_allowed=[decision_details(raw[k],p,old_meta)['accepted'] for k,p in zip(indices,old_p)]
                previous_result=evaluate(old_p,old_y,old_meta['labels'],old_meta.get('decision_policy',{'threshold':old_meta.get('decision_threshold',.85),'margin':old_meta.get('decision_margin',.15)}),old_allowed)
                candidate_result=evaluate(candidate_probs[common],y[indices],labels,policy,np.asarray(candidate_allowed)[common])
                common_rows=[row for row in candidate_result['by_class'] if row['id'] in old_ids]
                candidate_result['macro_f1']=float(np.mean([row['f1-score'] for row in common_rows]))
                result=regression_check(candidate_result,previous_result)
                result['passed'] &= all(row['support']>=3 for row in previous_result['by_class'])
                return {**result,'candidate':candidate_result,'previous':previous_result,'samples':len(common),
                        'split':'test' if final_test else 'validation',
                        'note':'Prueba excluida del ajuste y selección.' if final_test else 'Validación ajena al ajuste de pesos; se reutiliza para calibración y selección.'}
            comparison.update(compare_previous(validation,val_probs,val_allowed))
            test_comparison=compare_previous(test,probabilities,test_allowed,True)
        diagnostics = {
            'dataset':dataset_diagnostics, 'duplicates_removed':removed_duplicates,
            'preprocessing_probe':preprocessing_probe(raw,y,train,validation),
            'label_review':label_review_candidates(raw,y,labels,train),
            'train_macro_f1':train_evaluation['macro_f1'],
            'generalization_gap':train_evaluation['macro_f1']-validation_evaluation['macro_f1'],
            'causes':[{'area':'datos','evidence':provenance['note']},
                      {'area':'preprocesamiento','evidence':'Se conserva lateralidad y orientación; nuevas articulaciones y velocidades con versión independiente.'},
                      {'area':'arquitectura','evidence':'La diferencia entrenamiento/validación y las alternativas ayudan a distinguir capacidad de sobreajuste; no prueban causalidad.'},
                      {'area':'inferencia','evidence':'Rechazos y errores aceptados se evalúan por separado; falta un conjunto real de señas desconocidas.'}],
            'needs_more_data': [r['id'] for r in validation_evaluation['by_class'] if r['recall']<.8 or r['coverage']<.5 or r['support']<5],
        }
        # Preserve a validated active model when a newly trained version regresses.
        activated = bool(activate and (previous_bundle is None
                                     or (comparison.get('comparable') and comparison.get('passed'))))
        stage('calibrar_y_evaluar', 'Guardando la versión…')
        metadata = {
            'language': language, 'pipeline': pipeline_spec(), 'labels': labels,
            'recognition_runtime': 'general-temporal-v1' if strategy == 'adaptive' else 'legacy-compatible',
            'activation_gate': 'validation-regression',
            'learned_confusions': confusion_summary(select_probs, y[selection], labels),
            'created_at': datetime.now(timezone.utc).isoformat(),
            'split_hashes': {name: [hashlib.sha256(p.tobytes()).hexdigest() for p in raw[indices]] for name, indices in (('train',train),('validation',validation),('test',test))},
            'samples': len(y), 'split': {'train': len(train), 'validation': len(validation), 'test': len(test)},
            'test_accuracy': float(np.mean(pred == y[test])), 'report': report,
            'preprocessing': preprocessing, 'architecture': 'compact-bilstm-articulation-v6',
            'training_recovery':recovery, 'strategy': strategy, 'synthetic': synthetic_summary,
            'training_seconds': round(time.time() - training_started), 'timings': timings,
            'same_session_classes': same_session,
            'speed_augmentation': {'factor': [.45, .72], 'variants_per_original_take': 1, 'sentence_context': True} if SPEED_AUGMENT else None, 'posture_vote':vote, 'temperature':temperature, 'decision_policy':policy,
            'decision_input': 'single-window-v1', 'validation_protocol': protocol,
            'recognition_diagnostics': {
                'validation': rejection_report(val_probs, y[validation], labels, policy, val_scores),
                'calibration': rejection_report(cal_probs, y[calibration_indices], labels, policy, cal_scores),
                'test': rejection_report(probabilities, y[test], labels, policy, test_scores)},
            'evaluation_support': validation_support(y[test], groups[test], labels, pred,
                __import__('recognition_analysis').accepted_mask(probabilities, policy, test_allowed)),
            'validation_evaluation':validation_evaluation, 'test_evaluation':test_evaluation,
            'diagnostics':diagnostics, 'contrastive_history':contrastive_history,
            'split_groups':{name:sorted(set(groups[indices].tolist())) for name,indices in (('train',train),('validation',validation),('test',test))},
            'provenance': provenance, 'history': history, 'temporal_guard': temporal_guard, 'motion_profile': motion_profile,
            'motion_evaluation': motion_challenges(raw[test], y[test], motion_profile, temporal_guard, labels) if strategy in ('baseline', 'trajectory', 'robust', 'torso', 'adaptive') else None,
            'input_dim': int(X.shape[-1]), 'hand_guard': guard,
            'dataset_sha256': hashlib.sha256(raw.tobytes()).hexdigest(),
            'augmentation': {'training_only': True, 'variants_per_original': 8,
                             'jitter': 'distance-timing-articulation-v1' if strategy in ('robust', 'adaptive') else 'ordered-time-warp' if strategy in ('baseline', 'trajectory', 'torso', 'adaptive') else 'palm-scaled-temporally-correlated',
                             'temporal_warp': {'exponents': [.8, 1.2], 'end_hold_frames': 4, 'direction_preserved': True} if strategy in ('baseline', 'trajectory', 'robust', 'torso', 'adaptive') else None,
                             'distance_scale': [.72, 1.12] if strategy in ('robust', 'adaptive') else None,
                             'camera_roll_degrees': [4, 10], 'horizontal_scale': [.95, 1.05]},
            'validation_decisions': validation_evaluation,
            'validation_by_class': class_validation,
            'checkpoint_selection': '0.7 * validation macro F1 + 0.3 * minimum class recall; loss breaks ties',
            'epoch_plan': {**status.get('epoch_plan', {}), 'epochs_run': len(history),
                           'stop_reason': status.get('stop_reason') or ('sin mejora en validación'
                                          if len(history) < status.get('epoch_plan', {}).get('max_epochs', 0)
                                          else 'llegó al máximo de épocas')},
            'test_decisions': test_evaluation,
            'model_comparison': comparison, 'independent_test_comparison':test_comparison,
            'activated': activated, 'auto_activate': bool(activate),
            'decision_threshold': calibration['threshold'], 'decision_margin': calibration['margin'], 'stability_frames': 5,
            'confusion_matrix': confusion_matrix(y[test], pred, labels=list(range(len(labels)))).tolist(),
            'evaluation_note': 'Prueba con secuencias reservadas del mismo dataset; no demuestra rendimiento con nuevos usuarios.',
        }
        write_json(directory / 'metadata.json', metadata)
        # Solo activar después de guardar modelo y metadatos completos.
        if activated:
            write_json(manifest, {'version': job_id})
        status.update(state='completed', activated=activated,
                      message='Modelo entrenado, comparado y activado. Ya puedes probarlo.' if activated else
                      ('Versión guardada sin activar: no superó la comparación de validación con el modelo activo.'
                       if activate else 'Versión guardada sin activar por solicitud del entrenamiento.'), result=metadata)
        write_json(progress_path, status)
    except Exception as exc:
        status.update(state='failed', message=str(exc))
        write_json(progress_path, status)
        traceback.print_exc()
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--language', required=True)
    parser.add_argument('--epochs', type=int, default=40)
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--labels', nargs='+', help='IDs de las señas seleccionadas; cada una requiere el mínimo real.')
    parser.add_argument('--strategy', choices=['baseline','discriminative','contrastive','trajectory','robust','torso','adaptive'], default='baseline')
    parser.add_argument('--no-activate', action='store_true', help='Guardar evaluación sin cambiar el modelo activo.')
    parser.add_argument('--synthetic-mode', choices=['real', 'mixed', 'synthetic'], default='real',
                        help='real: solo tomas reales · mixed: reales + sintéticas · synthetic: solo sintéticas (experimental).')
    parser.add_argument('--allow-same-session', action='store_true',
                        help='Entrenar señas con 1–2 sesiones (su evaluación no será independiente).')
    parser.add_argument('--synthetic-ratio', type=float, default=1.,
                        help='En modo mixed, sintéticas por cada toma real de entrenamiento (0.1–5).')
    args = parser.parse_args()
    if args.allow_same_session:
        ALLOW_SAME_SESSION = True
    if not 5 <= args.epochs <= 200:
        parser.error('Las épocas deben estar entre 5 y 200.')
    train_language(args.language, args.epochs, args.job_id, args.labels, args.strategy, not args.no_activate,
                   args.synthetic_mode, min(max(args.synthetic_ratio, 0.), 5.))
