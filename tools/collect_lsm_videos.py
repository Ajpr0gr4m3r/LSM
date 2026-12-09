"""Resume verified human-recording imports and audit the 40-real/250-synthetic target.

Never treats frames, duplicate URLs, generated variants or augmented corpora as
independent recordings. Uses Seña's actual mirrored video import pipeline.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import zipfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')
import numpy as np

from sign_languages import WEB_DATA, labels_for, dataset_dir
from web_dataset import load_sequence, sequence_metadata, save_sequence
from synthetic_dataset import digest, read_synthetic, synthetic_dir, save_synthetic

SOURCE = 'https://data.mendeley.com/datasets/g45jkzys4f/1'
API = 'https://data.mendeley.com/public-api/datasets/g45jkzys4f'
CACHE = WEB_DATA / 'source_collection'
MEDIA = CACHE / 'iteso'
REPORT = ROOT / 'reports/collection_40_real_250_synthetic.json'
COMMANDS = {'Espacio'}
ALIASES = {'Te q': 'Te quiero'}
_real_cache = {}
_synthetic_cache = {}


def file_signature(folder):
    files, signature = [], []
    for path in sorted(folder.glob('*.npz')):
        try:
            stat = path.stat()
        except OSError:
            continue
        files.append(path); signature.append((path.name, stat.st_mtime_ns, stat.st_size))
    return files, tuple(signature)


def synthetic_count(language, label):
    folder = synthetic_dir(language)/label
    files, signature = file_signature(folder)
    cached = _synthetic_cache.get(str(folder))
    if cached and cached[0] == signature:
        return cached[1:]
    unique, invalid = set(), 0
    for path in files:
        try:
            raw, meta = read_synthetic(path)
            if meta.get('label') != label:
                raise ValueError('Etiqueta incorrecta')
            unique.add(digest(raw))
        except (ValueError, OSError, KeyError, zipfile.BadZipFile):
            invalid += 1
    _synthetic_cache[str(folder)] = (signature, len(unique), invalid)
    return len(unique), invalid


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, path)


def real_entries(language, label):
    folder = dataset_dir(language)/label
    files, signature = file_signature(folder)
    cached = _real_cache.get(str(folder))
    if cached and cached[0] == signature:
        return cached[1]
    seen_points, seen_sources, seen_videos, entries = set(), set(), set(), []
    for path in files:
        try:
            raw = load_sequence(path)
            meta = sequence_metadata(path)
        except (ValueError, OSError, KeyError, zipfile.BadZipFile):
            continue
        origin = str(meta.get('origin', '')).lower()
        if meta.get('synthetic') or meta.get('source_may_be_synthetic') or any(word in origin for word in ('synthetic', 'generated', 'augmented')):
            continue
        h = digest(raw)
        segment = meta.get('source_time_seconds') or [meta.get('start_seconds'), meta.get('end_seconds')]
        source = (meta.get('source_url'), meta.get('source_clip'), tuple(segment))
        video_hash = meta.get('source_video_sha256')
        # A source video may contain several explicitly delimited performances.
        # Mirroring/reprocessing the same interval still counts only once.
        video = (video_hash, tuple(segment)) if video_hash else None
        if h in seen_points or (source[0] and source in seen_sources) or (video and video in seen_videos):
            continue
        seen_points.add(h)
        if source[0]:
            seen_sources.add(source)
        if video:
            seen_videos.add(video)
        entries.append((path, h, meta))
    _real_cache[str(folder)] = (signature, entries)
    return entries


def audit():
    rows = []
    for language in ('lsm', 'lsm_frases'):
        vocabulary = labels_for(language)
        lookup = {row['text']: row for row in vocabulary}
        for label in vocabulary:
            canonical = lookup.get(ALIASES.get(label['text']), label)
            command = label['text'] in COMMANDS
            real = real_entries(language, canonical['id']) if not command else []
            s, invalid = synthetic_count(language, canonical['id']) if not command else (0, 0)
            n = len(real)
            rows.append({'language': language, 'id': label['id'], 'text': label['text'],
                         'kind': 'command' if command else 'alias' if canonical != label else 'sign',
                         'canonical_text': canonical['text'], 'canonical_id': canonical['id'],
                         'real_unique': n, 'synthetic_unique': s,
                         'real_missing': max(0, 40-n) if not command else 0, 'synthetic_missing': max(0, 250-s) if not command else 0,
                         'invalid_synthetic': invalid, 'complete': command or (n >= 40 and s >= 250)})
    report = {'updated_at': time.time(), 'required_real': 40, 'required_synthetic': 250,
              'all_complete': bool(rows) and all(row['complete'] for row in rows),
              'labels_total': len(rows), 'labels_complete': sum(row['complete'] for row in rows),
              'rows': rows, 'note': 'Tomas únicas por etiqueta. Las variantes y los fotogramas de un mismo video no cuentan como grabaciones reales nuevas.'}
    required = [row for row in rows if row['kind'] != 'command']
    report['real_target_total'] = len(required)
    report['real_target_complete'] = sum(row['real_unique'] >= 40 for row in required)
    report['all_real_complete'] = all(row['real_unique'] >= 40 for row in required)
    write_json(REPORT, report)
    print('AUDITORÍA', {k: report[k] for k in ('all_complete', 'labels_total', 'labels_complete')}, flush=True)
    return report


def download(row):
    import requests
    details = row['content_details']
    expected = details['sha256_hash']
    target = MEDIA / (expected + '.mp4')
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        return target
    response = requests.get(details['download_url'], timeout=45)
    response.raise_for_status()
    if len(response.content) > 25_000_000 or b'ftyp' not in response.content[:40]:
        raise ValueError('No es un MP4 válido o supera el tamaño permitido.')
    if hashlib.sha256(response.content).hexdigest() != expected:
        raise ValueError('La descarga no coincide con la huella publicada.')
    MEDIA.mkdir(parents=True, exist_ok=True)
    target.write_bytes(response.content)
    return target


def collect_iteso():
    import requests
    from synthetic_media import video_source
    from capture_quality import sequence_quality
    response = requests.get(API+'/folders/1', timeout=30)
    response.raise_for_status()
    folders = response.json()
    write_json(CACHE/'iteso_folders.json', folders)
    # Exact labels only. "Como" is ambiguous and not silently mapped to "Cómo";
    # separate "Buenos" and "Días" videos never become a real "Buenos días" take.
    matched = {r['name'].casefold(): r for r in folders}
    for label in labels_for('lsm'):
        folder = matched.get(label['text'].casefold())
        if not folder:
            continue
        profiles = [('lsm', label)] + [('lsm_frases', r) for r in labels_for('lsm_frases') if r['text'] == label['text']]
        if all(len(real_entries(language, r['id'])) >= 40 for language, r in profiles):
            continue
        response = requests.get(API+'/files', params={'folder_id': folder['id'], 'version': 1, '$start': 0, '$limit': 1000}, timeout=30)
        response.raise_for_status()
        files = response.json()
        write_json(CACHE/('iteso_'+folder['id']+'.json'), files)
        known = {meta.get('source_file_id') for language, r in profiles for _, _, meta in real_entries(language, r['id'])}
        for row in files:
            if not row['filename'].lower().endswith('.mp4') or row['id'] in known:
                continue
            if all(len(real_entries(language, r['id'])) >= 40 for language, r in profiles):
                break
            try:
                path = download(row)
                decoded = video_source(path.read_bytes(), 'lsm')
                quality = sequence_quality(decoded['sequence'])
                if quality['low_quality']:
                    raise ValueError('Detección insuficiente: '+str(quality))
                h = digest(decoded['sequence'])
                meta = {'origin': 'public-video', 'synthetic': False, 'source_url': SOURCE,
                        'source_clip': row['id'], 'source_file_id': row['id'],
                        'source_filename': row['filename'], 'source_label': folder['name'],
                        'source_video_sha256': row['content_details']['sha256_hash'],
                        'download_url': row['content_details']['download_url'],
                        'license': 'CC BY 4.0', 'credit': 'Victor Hugo Martinez Sanchez, ITESO-MX-100',
                        'participant': '', 'session_id': 'iteso-mx100-unknown-session',
                        'session_note': 'La publicación no identifica al participante/sesión de cada archivo; no se inventan grupos independientes.',
                        'mirrored': True, 'import_pipeline': 'synthetic_media.video_source',
                        'quality': quality, 'warnings': decoded['warnings'],
                        'original_video': str(path.relative_to(ROOT)), 'captured_at': time.time()}
                for language, r in profiles:
                    if len(real_entries(language, r['id'])) >= 40:
                        continue
                    if h not in {entry[1] for entry in real_entries(language, r['id'])}:
                        save_sequence(language, r['id'], decoded['sequence'], sample_id=h[:32], metadata=meta)
                print('IMPORTADO', label['text'], row['filename'], [(lang, len(real_entries(lang, r['id']))) for lang, r in profiles], flush=True)
            except Exception as exc:
                with (CACHE/'errors.jsonl').open('a') as stream:
                    stream.write(json.dumps({'source': SOURCE, 'word': label['text'], 'file': row['id'], 'error': str(exc)}, ensure_ascii=False)+'\n')
                print('DESCARTADO', label['text'], row['filename'], str(exc), flush=True)
        audit()


def collect_drive(index):
    """Use the original public folder linked by the dataset's authors."""
    import requests
    import subprocess
    import unicodedata
    from synthetic_media import video_source
    from capture_quality import sequence_quality
    # The authors' lexicon explicitly glosses COMO as HOW (MDPI 7(8), 83).
    # Normalize accents, but never concatenate separate signs into a real phrase.
    def key(text):
        return unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().casefold()
    files = json.loads(Path(index).read_text())
    groups = {}
    for row in files:
        path = Path(row['path'])
        if path.suffix.lower() == '.mp4':
            groups.setdefault(key(path.parent.name), []).append(row)
    for label in labels_for('lsm'):
        if label['text'] in COMMANDS or label['text'] in ALIASES:
            continue
        candidates = groups.get(key(label['text']))
        if not candidates:
            continue
        profiles = [('lsm', label)] + [('lsm_frases', r) for r in labels_for('lsm_frases') if r['text'] == label['text']]
        if all(len(real_entries(lang, r['id'])) >= 40 for lang, r in profiles):
            continue
        for row in candidates:
            if all(len(real_entries(lang, r['id'])) >= 40 for lang, r in profiles):
                break
            url = row['url']
            if not url.startswith('https://drive.google.com/uc?id='):
                raise ValueError('URL ajena a la fuente pública verificada.')
            filename = Path(row['path']).name
            entries = [entry for lang, r in profiles for entry in real_entries(lang, r['id'])]
            if any(meta.get('source_video_url') == url or
                   (meta.get('source_filename') == filename and meta.get('source_label', '').casefold() == label['text'].casefold())
                   for _, _, meta in entries):
                continue
            target = MEDIA / ('drive-'+hashlib.sha256(url.encode()).hexdigest()[:32]+'.mp4')
            try:
                MEDIA.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    part = target.with_suffix('.partial')
                    # Anonymous public download. gdown's confirmation-page
                    # parser fails for files which this endpoint serves as MP4.
                    with requests.get(url, params={'export':'download'}, stream=True, timeout=(15,35)) as response:
                        response.raise_for_status()
                        if not response.headers.get('Content-Type','').lower().startswith(('video/', 'application/octet-stream')):
                            raise ValueError('La fuente no entregó un video público.')
                        size = 0
                        with part.open('wb') as stream:
                            for chunk in response.iter_content(65536):
                                size += len(chunk)
                                if size > 25_000_000:
                                    raise ValueError('El video supera el tamaño permitido.')
                                stream.write(chunk)
                    if part.stat().st_size > 25_000_000 or b'ftyp' not in part.read_bytes()[:40]:
                        raise ValueError('Descarga inválida o demasiado grande.')
                    os.replace(part, target)
                video_hash = hashlib.sha256(target.read_bytes()).hexdigest()
                if video_hash in {meta.get('source_video_sha256') for _, _, meta in entries}:
                    continue
                decoded = video_source(target.read_bytes(), 'lsm')
                quality = sequence_quality(decoded['sequence'])
                if quality['low_quality']:
                    raise ValueError('Detección insuficiente: '+str(quality))
                h = digest(decoded['sequence'])
                meta = {'origin': 'public-video', 'synthetic': False, 'source_url': SOURCE,
                        'source_clip': url, 'source_video_url': url, 'source_filename': filename,
                        'source_label': label['text'], 'source_video_sha256': video_hash,
                        'license': 'CC BY 4.0', 'credit': 'Victor Hugo Martinez Sanchez, ITESO-MX-100',
                        'publisher_download_source': 'https://www.mdpi.com/2414-4088/7/8/83',
                        'participant': '', 'session_id': 'iteso-mx100-unknown-session',
                        'session_note': 'La fuente no identifica el participante/sesión por archivo.',
                        'mirrored': True, 'import_pipeline': 'synthetic_media.video_source',
                        'quality': quality, 'warnings': decoded['warnings'],
                        'original_video': str(target.relative_to(ROOT)), 'captured_at': time.time()}
                for lang, r in profiles:
                    if len(real_entries(lang, r['id'])) < 40:
                        save_sequence(lang, r['id'], decoded['sequence'], sample_id=h[:32], metadata=meta)
                print('IMPORTADO DRIVE', label['text'], filename,
                      [(lang, len(real_entries(lang, r['id']))) for lang, r in profiles], flush=True)
            except Exception as exc:
                detail = str(exc)
                if isinstance(exc, subprocess.CalledProcessError):
                    detail += ': '+(exc.stderr or b'').decode(errors='replace')[:500]
                with (CACHE/'errors.jsonl').open('a') as stream:
                    stream.write(json.dumps({'source': url, 'word': label['text'], 'error': detail}, ensure_ascii=False)+'\n')
                print('DESCARTADO DRIVE', label['text'], filename, detail, flush=True)
        audit()


def generate_missing():
    from synthetic_generator import generate, sample_id
    held = set()
    for language in ('lsm', 'lsm_frases'):
        for path in (ROOT/'models'/language).glob('*/metadata.json'):
            metadata = json.loads(path.read_text())
            for role in ('validation', 'test'):
                held.update(metadata.get('split_hashes', {}).get(role, []))
    for language in ('lsm', 'lsm_frases'):
        for label in labels_for(language):
            real = real_entries(language, label['id'])
            if len(real) < 40:
                continue
            if synthetic_count(language, label['id'])[0] >= 250:
                continue
            existing = set()
            for path in (synthetic_dir(language)/label['id']).glob('*.npz'):
                try:
                    raw, _ = read_synthetic(path)
                    existing.add(digest(raw))
                except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                    pass
            sources = [entry for entry in real if entry[1] not in held and entry[2].get('publisher_split') != 'test']
            for attempt in range(len(sources)*5):
                if len(existing) >= 250:
                    break
                path, h, source_meta = sources[attempt % len(sources)]
                result = generate(load_sequence(path), min(12, 250-len(existing)), 'conservador',
                                  seed=1261208+attempt*9973, label_text=label['text'], scenarios=True)
                for raw, params in zip(result.samples, result.params):
                    identity = digest(raw)
                    if identity in existing:
                        continue
                    save_synthetic(language, label['id'], raw, {'origin': 'dataset', 'file': path.name,
                        'source_digest': h, 'label_text': label['text'], 'level': 'conservador',
                        'seed': params.seed, 'transform': params.summary(), 'scenario': params.scenario,
                        'batch': '40-real-250-synthetic', 'review': 'automatic',
                        'source_license': source_meta.get('license'),
                        'source_credit': source_meta.get('credit'),
                        'source_url': source_meta.get('source_url'),
                        'license_noncommercial': bool(source_meta.get('license_noncommercial'))}, sample_id=sample_id(h, params, 'conservador'))
                    existing.add(identity)
            print('SINTÉTICAS', language, label['text'], len(existing), flush=True)


def collect_cicese():
    """Import real dynamic-letter recordings, retaining publisher test externally."""
    import re
    from synthetic_media import video_source
    from capture_quality import sequence_quality
    root = CACHE/'cicese/extracted'
    available = []
    for path in root.glob('*/train/*.mp4'):
        match = re.fullmatch(r'S(\d+)-(J|K|Ñ|Q|X|Z)-(frontal|perfil|profile)-(\d+)\.mp4', path.name)
        if match:
            available.append((int(match[4]), int(match[1]), match[2], path))
    for label in labels_for('lsm'):
        if label['text'] not in ('J', 'K', 'Ñ', 'Q', 'X', 'Z'):
            continue
        if len(real_entries('lsm', label['id'])) >= 40:
            continue
        for _, person, letter, path in sorted(available):
            if letter != label['text']:
                continue
            entries = real_entries('lsm', label['id'])
            if len(entries) >= 40:
                break
            try:
                video_hash = hashlib.sha256(path.read_bytes()).hexdigest()
                if video_hash in {meta.get('source_video_sha256') for _, _, meta in entries}:
                    continue
                decoded = video_source(path.read_bytes(), 'lsm')
                quality = sequence_quality(decoded['sequence'])
                if quality['low_quality']:
                    raise ValueError('Detección insuficiente: '+str(quality))
                raw = decoded['sequence']; h = digest(raw)
                meta = {'origin': 'public-video', 'synthetic': False,
                        'source_url': 'https://zenodo.org/records/19154645',
                        'source_clip': str(path.relative_to(root)),
                        'source_video_sha256': video_hash, 'source_filename': path.name,
                        'license': 'CC BY 4.0',
                        'credit': 'Jesús Antonio Navarrete-López e Irvin Hussein Lopez-Nava, CICESE',
                        'participant': f'cicese-dynamic-S{person}', 'session_id': f'cicese-dynamic-S{person}',
                        'publisher_split': 'train', 'publisher_test_imported': False,
                        'mirrored': True, 'import_pipeline': 'synthetic_media.video_source',
                        'quality': quality, 'warnings': decoded['warnings'],
                        'original_video': str(path.relative_to(ROOT)), 'captured_at': time.time()}
                if h not in {entry[1] for entry in entries}:
                    save_sequence('lsm', label['id'], raw, sample_id=h[:32], metadata=meta)
                print('IMPORTADO CICESE', letter, path.name, len(real_entries('lsm', label['id'])), flush=True)
            except Exception as exc:
                with (CACHE/'errors.jsonl').open('a') as stream:
                    stream.write(json.dumps({'source': str(path), 'word': letter, 'error': str(exc)}, ensure_ascii=False)+'\n')
                print('DESCARTADO CICESE', letter, path.name, str(exc), flush=True)
        audit()


def collect_udg(archive):
    import io
    from tools.udg_landmarks import restore_frames, to_sequence, clip_number
    from capture_quality import sequence_quality
    if hashlib.md5(archive.read_bytes()).hexdigest() != '03ddbec46c180f9dfb65c85159b48c40':
        raise ValueError('El archivo no coincide con la publicación UDG verificada.')
    mapping = {'como': 'Cómo', 'cuando': 'Cuándo', 'donde': 'Dónde', 'el': 'Él',
               'perdon': 'Perdón', 'si': 'Sí', 'tu': 'Tú'}
    source = 'https://doi.org/10.5281/zenodo.23744039'
    with zipfile.ZipFile(archive) as z:
        clips = [n for n in z.namelist() if clip_number(n) is not None]
        # Round-robin across signers instead of taking one person's first 40.
        clips.sort(key=lambda n: (clip_number(n), n.split('/')[0], n))
        for name in clips:
            word = name.split('/')[1]
            text = mapping.get(word, word.capitalize())
            profiles = [(language, row) for language in ('lsm', 'lsm_frases')
                        for row in labels_for(language) if row['text'] == text]
            needed = [(language, row) for language, row in profiles
                      if len(real_entries(language, row['id'])) < 40
                      and not any(meta.get('source_clip') == name for _, _, meta in real_entries(language, row['id']))]
            if not needed:
                continue
            try:
                stem = name[:-4]
                load = lambda path: np.load(io.BytesIO(z.read(path)), allow_pickle=False)
                length = int(z.read(stem+'_len.txt'))
                frames = restore_frames(load(name), load(stem+'_norm.npy'), load(stem+'_mask.npy'), length)
                raw = to_sequence(frames)
                quality = sequence_quality(raw)
                if quality['low_quality']:
                    raise ValueError('Calidad de captura insuficiente: '+str(quality))
                h = digest(raw)
                participant = 'udg-conversacion-'+name.split('/')[0]
                metadata = {'origin': 'public-human-landmarks', 'synthetic': False,
                            'source_url': source, 'source_clip': name, 'license': 'CC BY 4.0',
                            'credit': 'Rafael Becerra Aguayo y Auria Lucia Jiménez Gutiérrez, Universidad de Guadalajara',
                            'participant': participant, 'session_id': participant,
                            'original_media_available': False, 'source_frames': length,
                            'import_pipeline': 'udg-exact-inverse-v1', 'quality': quality,
                            'missing_features': ['face_mesh', 'unpublished_pose_points', 'pose_visibility_scores'],
                            'pose_visibility_representation': 'binary published detection mask',
                            'handedness': 'publisher MediaPipe channels; mirror-assumed convention',
                            'captured_at': time.time()}
                for language, row in needed:
                    if h not in {entry[1] for entry in real_entries(language, row['id'])}:
                        save_sequence(language, row['id'], raw, sample_id=h[:32], metadata=metadata)
                        print('IMPORTADO UDG', language, text, name, len(real_entries(language, row['id'])), flush=True)
            except (ValueError, KeyError, OSError) as exc:
                print('DESCARTADO UDG', name, str(exc), flush=True)
    audit()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collect-iteso', action='store_true')
    parser.add_argument('--collect-drive', type=Path, help='Verified gdown --json listing of the authors public folder.')
    parser.add_argument('--generate', action='store_true')
    parser.add_argument('--collect-cicese', action='store_true')
    parser.add_argument('--collect-udg', type=Path)
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    audit()
    if args.collect_iteso:
        collect_iteso()
    if args.collect_drive:
        collect_drive(args.collect_drive)
    if args.collect_cicese:
        collect_cicese()
    if args.collect_udg:
        collect_udg(args.collect_udg)
    if args.generate:
        generate_missing()
    audit()
