"""Collect genuine human gloss videos from Zenodo 18330565 (CC BY 4.0).

Twelve people perform each gloss once. These are never advertised as 40 real
takes or multiplied into real takes by changing extraction settings.
"""
import hashlib
import json
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path, PurePosixPath

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.collect_lsm_videos import CACHE,real_entries,audit
from sign_languages import labels_for
from web_dataset import save_sequence
from synthetic_dataset import digest

BASE=CACHE/'cicese_glosses'
SOURCE='https://zenodo.org/records/18330565'


def gloss_key(text):
    # Strip acute accents and punctuation, retaining Ñ as a distinct letter.
    text=unicodedata.normalize('NFD',text.casefold().replace('ñ','\ue000'))
    text=''.join(c for c in text if unicodedata.category(c)!='Mn')
    return ''.join(c for c in text.replace('\ue000','ñ') if c.isalnum())


def extract():
    archive=BASE/'Mexican Sign Language Glosses.7z'
    with archive.open('rb') as stream:
        md5=hashlib.md5()
        for chunk in iter(lambda:stream.read(1024*1024),b''):md5.update(chunk)
    if md5.hexdigest()!='eb2d79005661728a2e94150f4b8d8bdd':
        raise ValueError('El archivo no coincide con la publicación verificada.')
    result=subprocess.run(['/usr/bin/bsdtar','-tf',str(archive)],check=True,capture_output=True,text=True)
    members=[]
    for name in result.stdout.splitlines():
        path=PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name:
            raise ValueError('Ruta de archivo incompatible.')
        if name.lower().endswith('.mp4'):members.append(name)
    destination=BASE/'extracted';destination.mkdir(exist_ok=True)
    # Extract explicit video members only; no executables or source code.
    missing=[name for name in members if not (destination/name).is_file()]
    if missing:
        subprocess.run(['/usr/bin/bsdtar','-xf',str(archive),'-C',str(destination),*missing],check=True)
    return destination


def collect():
    from synthetic_media import video_source
    from capture_quality import sequence_quality
    root=extract()
    lookup={}
    for lang in ('lsm','lsm_frases'):
        for row in labels_for(lang):
            if row['text'] not in ('Espacio','Te q'):
                lookup.setdefault(gloss_key(row['text']),[]).append((lang,row))
    for path in sorted(root.rglob('*.mp4')):
        match=re.fullmatch(r'(.+)_(\d+)\.mp4',path.name,re.I)
        if not match or not 0<=int(match[2])<=11:
            continue
        profiles=lookup.get(gloss_key(match[1]),[])
        clip=str(path.relative_to(root))
        needed=[(lang,row) for lang,row in profiles if len(real_entries(lang,row['id']))<40
                and not any(meta.get('source_url')==SOURCE and meta.get('source_clip')==clip
                            for _,_,meta in real_entries(lang,row['id']))]
        if not needed:continue
        try:
            b=path.read_bytes();video_hash=hashlib.sha256(b).hexdigest()
            decoded=video_source(b,'lsm');raw=decoded['sequence'];quality=sequence_quality(raw)
            if quality['usable_ratio']<.9:raise ValueError('Detección insuficiente: '+str(quality))
            person=int(match[2]);participant=f'cicese-glosses-S{person}'
            meta={'origin':'public-video','synthetic':False,'source_url':SOURCE,
                  'source_clip':clip,'source_video_sha256':video_hash,'source_gloss':match[1],
                  'original_video':str(path.relative_to(ROOT)),'license':'CC BY 4.0',
                  'credit':'Jesús Antonio Navarrete López, Michelle Sainos-Vizuett e Irvin Hussein Lopez-Nava, CICESE',
                  'participant':participant,'session_id':participant,
                  'publisher_participant_expertise':'professional interpreter' if person==0 else 'Deaf LSM signer' if person==11 else 'non-signer',
                  'participant_note':'Identificador dentro de este corpus; identidades entre corpus desconocidas.',
                  'quality':quality,'mirrored':True,'import_pipeline':'synthetic_media.video_source',
                  'captured_at':time.time()}
            h=digest(raw)
            for lang,row in needed:
                if h not in {entry[1] for entry in real_entries(lang,row['id'])}:
                    save_sequence(lang,row['id'],raw,sample_id=h[:32],metadata=meta)
            print('IMPORTADO GLOSA',match[1],person,flush=True)
        except Exception as exc:
            with (BASE/'errors.jsonl').open('a') as stream:
                stream.write(json.dumps({'clip':clip,'error':str(exc)},ensure_ascii=False)+'\n')
            print('DESCARTADO GLOSA',clip,str(exc),flush=True)
    audit()


if __name__=='__main__':
    collect()
