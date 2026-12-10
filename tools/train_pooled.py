"""Entrena la red con más sesiones: entrenamiento + validación originales juntos.

Las tomas de PRUEBA del modelo de referencia (--reference) quedan intactas y fuera
del ajuste: siguen siendo la única medida honesta. Todas las demás tomas reales
(entrenamiento, validación y las nuevas que no estaban en ningún conjunto) forman un
solo grupo; de cada seña se aparta al azar una parte para elegir la época y calibrar
los umbrales. Esa validación comparte sesiones con el entrenamiento (es optimista),
por eso el modelo solo se acepta si en la PRUEBA no baja la precisión.

No escribe evaluation_split.json ni calibration_split.json (usa copias temporales)
y no activa el modelo.

python tools/train_pooled.py --reference f674dbaa240641eb89ec5f68acfb9cdc --epochs 8
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

import web_train
from sign_languages import model_dir


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', default='lsm')
    parser.add_argument('--reference', required=True, help='Modelo cuya PRUEBA se conserva intacta')
    parser.add_argument('--epochs', type=int, default=8)
    parser.add_argument('--validation-share', type=float, default=.2)
    parser.add_argument('--strategy', default='adaptive')
    parser.add_argument('--synthetic-mode', default='mixed')
    parser.add_argument('--synthetic-ratio', type=float, default=.75)
    parser.add_argument('--job-id', default=None)
    parser.add_argument('--exclude', nargs='*', default=[], help='Textos de señas que no se entrenan (sin tomas suficientes)')
    args = parser.parse_args()

    root = model_dir(args.language)
    reference = json.loads((root / args.reference / 'metadata.json').read_text(encoding='utf-8'))
    reserved_test = set(reference['split_hashes']['test'])
    scratch = Path(tempfile.mkdtemp(prefix='sena_pooled_'))
    original_calibration = web_train.calibration_split

    def pooled_split(targets, groups, path, seed=42, fingerprints=None, label_names=None):
        if fingerprints is None:
            raise ValueError('Se necesitan las huellas de las tomas.')
        test = np.array([i for i, h in enumerate(fingerprints) if h in reserved_test], dtype=int)
        rng = np.random.default_rng(seed)
        train, validation = [], []
        for c in np.unique(targets):
            pool = np.array([i for i in np.flatnonzero(targets == c) if fingerprints[i] not in reserved_test])
            rng.shuffle(pool)
            held = max(3, int(round(len(pool) * args.validation_share)))
            if len(pool) - held < 3:
                raise ValueError(f'Muy pocas tomas para {label_names[int(c)] if label_names else c}.')
            validation.extend(pool[:held].tolist())
            train.extend(pool[held:].tolist())
        missing = reserved_test - {fingerprints[i] for i in test}
        print(f'Prueba intacta: {len(test)} tomas ({len(missing)} de la referencia ya no están en disco). '
              f'Ajuste {len(train)}, validación (misma sesión) {len(validation)}.', flush=True)
        return np.array(train, dtype=int), np.array(validation, dtype=int), test

    def temporary_calibration(targets, groups, validation, path, fingerprints=None):
        # La validación comparte sesiones con el ajuste a propósito: se marcan como
        # grupos propios (igual que «misma sesión» en web_train) para que la
        # calibración no los confunda con los de entrenamiento.
        marked = np.array(groups, dtype=object)
        for i in validation:
            marked[i] = str(marked[i]) + '#pooled-val'
        return original_calibration(targets, marked, validation, scratch / 'calibration_split.json', fingerprints)

    # Entrenar exactamente estas señas (sin agregar las del modelo activo que no tienen tomas suficientes).
    web_train.retained_label_ids = lambda language, ids: ids
    web_train.persistent_split = pooled_split
    web_train.calibration_split = temporary_calibration
    job = args.job_id or uuid.uuid4().hex
    print('Modelo:', job, flush=True)
    # Las mismas señas que el modelo de referencia (comparación justa, seña por seña).
    label_ids = [label['id'] for label in reference['labels'] if label['text'] not in set(args.exclude)]
    web_train.train_language(args.language, args.epochs, job, label_ids, args.strategy, False,
                             args.synthetic_mode, args.synthetic_ratio)
    metadata_path = root / job / 'metadata.json'
    metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
    metadata['pooled_training'] = {
        'reference': args.reference, 'validation_share': args.validation_share,
        'note': 'Entrenamiento y validación originales juntos (más sesiones). La validación comparte '
                'sesiones con el ajuste; la prueba es la del modelo de referencia, sin cambios.'}
    web_train.write_json(metadata_path, metadata)
    shutil.rmtree(scratch, ignore_errors=True)


if __name__ == '__main__':
    main()
