"""Consolidación no destructiva de las tomas históricas de LSM · Frases."""
from __future__ import annotations
import hashlib
import json
import os
import zipfile
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import sign_languages as languages
from web_dataset import load_sequence, save_sequence
from synthetic_dataset import read_synthetic, save_synthetic, synthetic_dir


def point_digest(points):
    return hashlib.sha256(np.asarray(points, dtype=np.float32).tobytes()).hexdigest()


def migrate_legacy_phrases():
    """Copia tomas únicas al perfil general; deja originales y modelos intactos.

    Las huellas se comparan por etiqueta y por tipo (real/sintética), nunca se
    convierte una generación en una toma real. El formato, los puntos y la
    procedencia temporal de las tomas originales se conservan.
    """
    source_language, target_language = 'lsm_frases', 'lsm'
    source_labels = languages.custom_labels(source_language)
    source_real = languages.dataset_dir(source_language)
    source_synthetic = synthetic_dir(source_language)
    report_path = languages.WEB_DATA / 'migrations' / 'lsm-unified.json'
    # Las marcas de archivos y vocabulario permiten un arranque rápido después
    # de la primera consolidación y detectan nuevas tomas de una versión vieja.
    files = sorted([*source_real.glob('*/*.npz'), *source_synthetic.glob('*/*.npz')])
    file_marks = [(p.relative_to(languages.WEB_DATA).as_posix(), p.stat().st_size, p.stat().st_mtime_ns) for p in files]
    signature = hashlib.sha256(json.dumps([source_labels, file_marks], sort_keys=True).encode()).hexdigest()
    old_signature = hashlib.sha256(json.dumps([source_labels, [(str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in files]], sort_keys=True).encode()).hexdigest()
    previous = {}
    if report_path.exists():
        previous = json.loads(report_path.read_text(encoding='utf-8'))
        if previous.get('signature') in (signature, old_signature) and not previous.get('invalid'):
            if previous.get('signature') != signature:
                previous['signature'] = signature
                converted = []
                for item in previous.get('sources_processed', []):
                    path, size, modified = item.rsplit(':', 2)
                    converted.append(f'{Path(path).relative_to(languages.WEB_DATA).as_posix()}:{size}:{modified}')
                previous['sources_processed'] = converted
                temporary = report_path.with_suffix('.tmp')
                temporary.write_text(json.dumps(previous, ensure_ascii=False, indent=2), encoding='utf-8')
                os.replace(temporary, report_path)
            return {**previous, 'cached': True}
    report = {'source': source_language, 'target': target_language, 'signature': signature,
              'real_added': 0, 'synthetic_added': 0, 'duplicates': 0,
              'invalid': [], 'labels': {}, 'originals_preserved': True,
              'models_preserved': True, 'completed_at': None,
              'sources_processed': list(previous.get('sources_processed', []))}
    processed = set(report['sources_processed'])
    vocabulary = languages.WEB_DATA / 'vocabulary' / 'lsm.json'
    backup = report_path.parent / 'lsm-vocabulary-before-unification.json'
    if vocabulary.exists() and not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(vocabulary.read_bytes())
    for source_label in source_labels:
        target_label = languages.register_label(target_language, source_label['text'])
        report['labels'][source_label['id']] = target_label['id']
        for kind, source_root, target_root in (
            ('real', source_real, languages.dataset_dir(target_language)),
            ('synthetic', source_synthetic, synthetic_dir(target_language)),
        ):
            paths = []
            for source in sorted((source_root / source_label['id']).glob('*.npz')):
                stat = source.stat()
                key = f'{source.relative_to(languages.WEB_DATA).as_posix()}:{stat.st_size}:{stat.st_mtime_ns}'
                if key not in processed:
                    paths.append((source, key))
            if not paths:
                continue
            folder = target_root / target_label['id']
            known = set()
            for existing in folder.glob('*.npz'):
                try:
                    known.add(point_digest(load_sequence(existing)))
                except (ValueError, KeyError, OSError, zipfile.BadZipFile):
                    continue  # No tocar ni contar archivos que ya eran inválidos.
            for source, source_key in paths:
                try:
                    if kind == 'synthetic':
                        points, metadata = read_synthetic(source)
                    else:
                        points = load_sequence(source)
                        with np.load(source, allow_pickle=False) as data:
                            metadata = json.loads(str(data['metadata'].item())) if 'metadata' in data else {}
                    digest = point_digest(points)
                    if digest in known:
                        report['duplicates'] += 1
                        processed.add(source_key)
                        continue
                    identifier = source.stem
                    if (folder / f'{identifier}.npz').exists():
                        identifier = hashlib.sha256(f'{source_language}:{source_label["id"]}:{source.name}:{digest}'.encode()).hexdigest()[:32]
                    metadata = {**metadata, 'profile_unification': {
                        'source_profile': source_language, 'source_label': source_label['id'],
                        'source_sample': source.stem,
                    }}
                    if kind == 'synthetic':
                        save_synthetic(target_language, target_label['id'], points, metadata, sample_id=identifier)
                    else:
                        save_sequence(target_language, target_label['id'], points, sample_id=identifier, metadata=metadata)
                    known.add(digest)
                    processed.add(source_key)
                    report[kind + '_added'] += 1
                except (ValueError, KeyError, OSError, zipfile.BadZipFile) as error:
                    report['invalid'].append({'path': source.relative_to(languages.WEB_DATA).as_posix(), 'error': str(error)})
    report['sources_processed'] = sorted(processed)
    report['completed_at'] = datetime.now(timezone.utc).isoformat()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = report_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temporary, report_path)
    return report


if __name__ == '__main__':
    print(json.dumps(migrate_legacy_phrases(), ensure_ascii=False, indent=2))
