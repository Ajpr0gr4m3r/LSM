"""Import published human Holistic observations, not generated variants.

Source: https://data.mendeley.com/datasets/hmsc33hmkz/1
Gloss mapping: publisher Table A1/A2, doi:10.3390/electronics14071423.
License: CC BY-NC 3.0. Retain non-commercial-use provenance.
"""
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np
from tools.collect_lsm_videos import CACHE,real_entries,audit
from sign_languages import labels_for
from web_dataset import save_sequence
from synthetic_dataset import digest
from capture_quality import sequence_quality

SOURCE='https://data.mendeley.com/datasets/hmsc33hmkz/1'
STATIC={0:'Uno',1:'Dos',2:'Tres',3:'Cuatro',4:'Cinco',5:'Seis',6:'Siete',7:'Ocho',28:'Y'}
DYNAMIC={0:'Nueve',1:'Diez'}


def hands_to_sequence(observations):
    observations=np.asarray(observations,dtype=np.float32)
    if observations.ndim!=2 or observations.shape[1]!=126 or len(observations) not in (1,30) or not np.isfinite(observations).all():
        raise ValueError('Formato de observaciones incompatible.')
    # Same static-posture representation as synthetic_media.image_source.
    # A repeated observed posture remains ONE human source take, never 30.
    output=np.zeros((30,492),np.float32)
    output[:,366:]=observations if len(observations)==30 else observations[0]
    return output


def collect():
    base=CACHE/'numbers'
    for kind,mapping in [('static_data',STATIC),('dynamic_data',DYNAMIC)]:
        index=json.loads((base/f'hmsc33hmkz_{kind}_files.json').read_text())
        for name in ('sequences.npy','labels.npy'):
            row=next(r for r in index if r['filename']==name)
            path=base/(kind+'_'+name)
            if hashlib.sha256(path.read_bytes()).hexdigest()!=row['content_details']['sha256_hash']:
                raise ValueError('Los datos no coinciden con la publicación.')
        raw=np.load(base/(kind+'_sequences.npy'),allow_pickle=False)
        classes=np.load(base/(kind+'_labels.npy'),allow_pickle=False)
        if classes.shape!=(len(raw),):raise ValueError('Etiquetas incompatibles.')
        for label_number,text in mapping.items():
            targets=[(lang,r) for lang in ('lsm','lsm_frases') for r in labels_for(lang) if r['text']==text]
            for i in np.flatnonzero(classes==label_number):
                clip=f'{kind}:row-{int(i)}'
                needed=[(lang,r) for lang,r in targets if len(real_entries(lang,r['id']))<40
                        and not any(m.get('source_url')==SOURCE and m.get('source_clip')==clip
                                    for _,_,m in real_entries(lang,r['id']))]
                if not needed:
                    if all(len(real_entries(lang,r['id']))>=40 for lang,r in targets):break
                    continue
                sequence=hands_to_sequence(raw[i]);quality=sequence_quality(sequence)
                if quality['low_quality']:continue
                h=digest(sequence)
                meta={'origin':'public-human-landmarks','synthetic':False,'source_url':SOURCE,
                      'source_clip':clip,'source_label_number':label_number,'source_kind':kind,
                      'license':'CC BY-NC 3.0','license_noncommercial':True,
                      'credit':'Mario Rodriguez, Outmane Oubram, Bassam Ali y Noureddine Lakouari',
                      'label_reference':'https://doi.org/10.3390/electronics14071423, Tables A1 and A2',
                      'source_observations':int(raw.shape[1]),'missing_features':['body','face'],
                      'participant':'','session_id':'hmsc33hmkz-unknown-source-session',
                      'session_note':'El agregado publicado no identifica persona o ciclo por fila; no se inventan sesiones independientes.',
                      'original_media_available':False,'import_pipeline':'published-Holistic-hands-126-v1',
                      'quality':quality,'captured_at':time.time()}
                for lang,r in needed:
                    if h not in {entry[1] for entry in real_entries(lang,r['id'])}:
                        save_sequence(lang,r['id'],sequence,sample_id=h[:32],metadata=meta)
                        print('IMPORTADO HUMANO',lang,text,len(real_entries(lang,r['id'])),flush=True)
    audit()


if __name__=='__main__':collect()
