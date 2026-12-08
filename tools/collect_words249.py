"""Import distinct human performances from published JPG frame sequences.

https://data.mendeley.com/datasets/6rj76z6y3n/1 — CC BY 4.0.
The publisher supplies 11 people, not 40 recordings per class. Neither frames
nor converted containers count as additional human performances.
"""
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import requests
from tools.collect_lsm_videos import CACHE, real_entries, write_json, audit
from sign_languages import labels_for
from web_dataset import save_sequence
from synthetic_dataset import digest

# Exact glossary equivalents; no concatenation of separate signs into phrases.
GLOSSES = {1:'Buenos días', 2:'Buenas tardes', 3:'Buenas noches', 4:'Gracias',
           5:'Por favor', 6:'Hasta luego', 7:'Adiós', 8:'Día', 9:'Hora', 10:'Semana',
           13:'Lunes', 14:'Martes', 15:'Miércoles', 16:'Jueves', 17:'Viernes',
           18:'Sábado', 19:'Domingo', 32:'Año', 36:'Escuela', 46:'Abuela',
           47:'Abuelo', 48:'Esposa', 49:'Esposo', 50:'Familia', 51:'Hermana',
           52:'Hermano', 53:'Hijo', 54:'Hija', 57:'Papá', 58:'Mamá', 68:'Baño',
           71:'Casa', 85:'Puerta', 89:'Bebé', 93:'Sordo', 134:'Cabeza', 149:'Carro',
           155:'Autobús', 163:'Hospital', 167:'Restaurante', 170:'Yo', 171:'Tú',
           172:'Él', 173:'Ella', 174:'Ellos', 176:'Nosotros', 178:'Ustedes',
           185:'Ayudar', 190:'Comer', 192:'Dormir', 195:'Jugar', 201:'Hacer',
           208:'Doctor', 209:'Maestro'}
SOURCE = 'https://data.mendeley.com/datasets/6rj76z6y3n/1'
BASE = CACHE/'words249'
API = 'https://data.mendeley.com/public-api/datasets/6rj76z6y3n'


def published_frames_to_sequence(frames):
    """Resample a publisher-delimited performance, whose FPS is unpublished.

    A 13-image published performance is not necessarily a 1.3-second video.
    Keep observed coordinates and internal gaps; never invent joint positions.
    This still yields exactly one dataset take for that source performance.
    """
    frames = np.asarray(frames, dtype=np.float32)
    if frames.ndim != 2 or frames.shape[1] != 492 or len(frames)<2 or not np.isfinite(frames).all():
        raise ValueError('Secuencia de observaciones incompatible.')
    present = np.any(frames[:,366:] != 0,axis=1)
    if not present.any():
        raise ValueError('No se detectaron manos.')
    first,last = np.flatnonzero(present)[[0,-1]]
    active=frames[max(0,first-2):min(len(frames),last+3)]
    if np.any(active[:,366:]!=0,axis=1).mean()<.9:
        raise ValueError('Faltan manos en demasiadas observaciones.')
    return active[np.round(np.linspace(0,len(active)-1,30)).astype(int)].copy()


def verified_file(row):
    expected = row['content_details']['sha256_hash']
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise ValueError('Huella publicada inválida.')
    target = BASE/'frames'/expected[:2]/(expected+'.jpg')
    if not target.exists():
        response = requests.get(row['content_details']['download_url'], timeout=35)
        response.raise_for_status()
        if len(response.content) > 10_000_000 or hashlib.sha256(response.content).hexdigest() != expected:
            raise ValueError('Descarga distinta de la publicada.')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
    elif hashlib.sha256(target.read_bytes()).hexdigest() != expected:
        raise ValueError('Archivo local alterado.')
    return target


def collect():
    from synthetic_media import Detector, decode_image
    from capture_quality import sequence_quality
    folders = json.loads((BASE/'folders.json').read_text())
    root = next(r['id'] for r in folders if r['name']=='MSLwords1')
    classes = {int(r['name']):r for r in folders if r.get('parent_id')==root and r['name'].isdigit()}
    for number, text in GLOSSES.items():
        profiles = [(lang, row) for lang in ('lsm','lsm_frases') for row in labels_for(lang) if row['text']==text]
        if not profiles or all(len(real_entries(lang,row['id']))>=40 for lang,row in profiles):
            continue
        children = sorted((r for r in folders if r.get('parent_id')==classes[number]['id']), key=lambda r:r['name'])
        for clip in children:
            needed = [(lang,row) for lang,row in profiles if len(real_entries(lang,row['id']))<40
                      and not any(meta.get('source_url')==SOURCE and meta.get('source_clip')==clip['id']
                                  for _,_,meta in real_entries(lang,row['id']))]
            if not needed:
                continue
            try:
                index = BASE/('files_'+clip['id']+'.json')
                if not index.exists():
                    response = requests.get(API+'/files',params={'folder_id':clip['id'],'version':1,'$start':0,'$limit':1000},timeout=30)
                    response.raise_for_status(); write_json(index,response.json())
                files = json.loads(index.read_text())
                files = sorted((r for r in files if re.fullmatch(r'\d+\.jpg',r['filename'],re.I)),key=lambda r:int(Path(r['filename']).stem))
                if len(files)<2:
                    raise ValueError('La publicación no contiene una secuencia de observaciones.')
                frames, rigs, hands = [], [], []
                detector = Detector('lsm',static=False)
                try:
                    for row in files:
                        found = detector(decode_image(verified_file(row).read_bytes()),mirror=True)
                        frames.append(found['points']);rigs.append(found['rig']);hands.append(found['hands'])
                finally:
                    detector.close()
                raw = published_frames_to_sequence(np.stack(frames));quality = sequence_quality(raw)
                if quality['usable_ratio']<.9:
                    raise ValueError('Calidad insuficiente: '+str(quality))
                participant = 'uaem249-persona-'+clip['name'][:2]
                meta = {'origin':'public-human-frame-sequence','synthetic':False,
                        'source_url':SOURCE,'source_clip':clip['id'],'source_folder':clip['name'],
                        'source_gloss_number':number,'source_gloss_text':text,
                        'source_frame_sha256':[r['content_details']['sha256_hash'] for r in files],
                        'license':'CC BY 4.0','credit':'Josue Espejel, Laura Y. Dominguez, Jair Cervantes y Jared Cervantes',
                        'participant':participant,'session_id':participant,
                        'original_media_available':False,'original_frames_available':True,
                        'source_frame_count':len(files),'source_fps':None,
                        'temporal_note':'Secuencia JPG publicada; cadencia original no publicada, remuestreo a 30 observaciones.',
                        'mirrored':True,'quality':quality,'captured_at':time.time(),
                        'import_pipeline':'synthetic_media.Detector+publisher-observation-resampling-v1'}
                h=digest(raw)
                for lang,row in needed:
                    if h not in {entry[1] for entry in real_entries(lang,row['id'])}:
                        save_sequence(lang,row['id'],raw,sample_id=h[:32],metadata=meta)
                print('IMPORTADO',text,clip['name'],flush=True)
            except Exception as exc:
                with (BASE/'errors.jsonl').open('a') as stream:
                    stream.write(json.dumps({'text':text,'clip':clip['id'],'error':str(exc)},ensure_ascii=False)+'\n')
                print('DESCARTADO',text,clip['name'],str(exc),flush=True)
    audit()


if __name__=='__main__':
    collect()
