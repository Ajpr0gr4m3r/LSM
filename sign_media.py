"""Lazy public demonstration catalog. No invented gestures or private-file URLs."""
import hashlib
from pathlib import Path
import re
import time
import zipfile

from sign_languages import ROOT, WEB_DATA, dataset_dir, labels_for
from web_dataset import sequence_metadata

_cache = None
_updated = 0
REMOTE = re.compile(r'^https://raw\.githubusercontent\.com/RexTime007/MSL-video-corpus/main/[A-Za-z0-9_Ññ /.-]+\.mp4$')
REFERENCES = {'Hola': 'HLA/HLA-1.mp4', 'Yo': 'YO/YO-1.mp4', 'Tú': 'TU/TU-1.mp4',
              'No': 'NO/NO-1.mp4', 'Sí': 'SI/SI-1.mp4', 'Gracias': 'GRA/GRA-16.mp4',
              '¿Cómo estás?': 'CME/CME-1.mp4', 'Mal': 'MAL/MAL-1.mp4'}


def _inside_public_media(path):
    root = (WEB_DATA/'source_collection').resolve()
    path = path.resolve()
    return path.is_file() and path.suffix.lower() == '.mp4' and path.is_relative_to(root)


def catalog():
    global _cache, _updated
    if _cache is not None and time.monotonic()-_updated < 30:
        return _cache
    entries, paths = {}, {}
    for language in ('lsm', 'lsm_frases'):
        for label in labels_for(language):
            text = label['text']
            if text in entries:
                continue
            for file in sorted((dataset_dir(language)/label['id']).glob('*.npz')):
                try:
                    meta = sequence_metadata(file)
                    if meta.get('synthetic') or meta.get('source_may_be_synthetic'):
                        continue
                    local = ROOT/meta['original_video'] if meta.get('original_video') else None
                    if local and meta.get('license') == 'CC BY 4.0' and _inside_public_media(local):
                        identifier = hashlib.sha256(str(local.relative_to(ROOT)).encode()).hexdigest()[:24]
                        paths[identifier] = local.resolve()
                        url = '/api/translator/media/'+identifier
                    elif REMOTE.fullmatch(meta.get('source_url', '')):
                        url = meta['source_url']
                        identifier = hashlib.sha256(url.encode()).hexdigest()[:24]
                    else:
                        continue
                    entries[text] = {'id': identifier, 'text': text, 'url': url,
                                     'source_url': meta.get('source_url', ''),
                                     'credit': meta.get('credit') or meta.get('source_corpus') or 'Fuente del Dataset'}
                    break
                except (ValueError, OSError, KeyError, zipfile.BadZipFile):
                    continue
    # Author-labeled dynamic letters, already downloaded under CC BY 4.0.
    for file in sorted((WEB_DATA/'source_collection/cicese/extracted').glob('*/train/*.mp4')):
        match = re.fullmatch(r'S\d+-(J|K|Ñ|Q|X|Z)-(frontal|perfil|profile)-\d+\.mp4', file.name)
        if not match or match[1] in entries or not _inside_public_media(file):
            continue
        identifier = hashlib.sha256(str(file.relative_to(ROOT)).encode()).hexdigest()[:24]
        paths[identifier] = file.resolve()
        entries[match[1]] = {'id': identifier, 'text': match[1], 'url': '/api/translator/media/'+identifier,
                             'source_url': 'https://zenodo.org/records/19154645',
                             'credit': 'Jesús Antonio Navarrete-López e Irvin Hussein Lopez-Nava · CC BY 4.0'}
    for text, filename in REFERENCES.items():
        if text in entries:
            continue
        url = 'https://raw.githubusercontent.com/RexTime007/MSL-video-corpus/main/'+filename
        entries[text] = {'id': hashlib.sha256(url.encode()).hexdigest()[:24], 'text': text, 'url': url,
                         'source_url': 'https://github.com/RexTime007/MSL-video-corpus', 'credit': 'MSL-video-corpus · RexTime007'}
    _cache = {'entries': list(entries.values()), 'paths': paths}
    _updated = time.monotonic()
    return _cache


def public_catalog():
    return {'entries': catalog()['entries'], 'complete_translation': False,
            'note': 'Demostraciones disponibles; no equivale a una traducción gramatical completa de LSM.'}


def resolve_media(identifier):
    if not re.fullmatch(r'[0-9a-f]{24}', identifier):
        raise ValueError('Identificador de video inválido.')
    path = catalog()['paths'].get(identifier)
    if path is None or not _inside_public_media(path):
        raise ValueError('Video no disponible.')
    return path.resolve()
