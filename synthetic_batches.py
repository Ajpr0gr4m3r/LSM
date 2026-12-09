"""Generación secuencial por etiqueta, con memoria acotada y procedencia real."""
import hashlib
import errno
import threading
import time
import uuid
import shutil
from pathlib import Path

from sign_languages import language_info, labels_for, WEB_DATA
from web_dataset import inventory
from synthetic_dataset import digest, save_synthetic, synthetic_dir
from synthetic_seeds import select_seed, representative_seed
from synthetic_jobs import SyntheticStudio
import synthetic_generator as generator

MAX_BATCH_TOTAL = 100000
CHUNK_SIZE = 32


class SyntheticBatches:
    def __init__(self):
        self.lock = threading.Lock()
        self.job = None

    def running(self):
        return bool(self.job and self.job['state'] == 'running')

    def options(self, language):
        language_info(language)
        return [{'id': row['id'], 'text': row['text'], 'samples': row['samples'],
                 'eligible': row['samples'] > 0}
                for row in inventory(language) if row['id'] != 'espacio']

    def start(self, language, label_ids, count, level='equilibrado', seed=42,
              bundle=None, distance=True, semantic=True, scenarios=True):
        language_info(language)
        if type(count) is not int or not 1 <= count <= 10000:
            raise ValueError('Elige entre 1 y 10000 generaciones por seña.')
        if level not in generator.LEVELS or type(seed) is not int:
            raise ValueError('Nivel o semilla no válidos.')
        options = {row['id']: row for row in self.options(language)}
        if not isinstance(label_ids, list) or not label_ids or any(not isinstance(x, str) for x in label_ids):
            raise ValueError('Selecciona una o varias señas del Dataset.')
        ids = list(dict.fromkeys(label_ids))
        if any(identifier not in options for identifier in ids):
            raise ValueError('Una etiqueta no pertenece a este Dataset.')
        if len(ids)*count > MAX_BATCH_TOTAL:
            raise ValueError(f'Máximo {MAX_BATCH_TOTAL} muestras por lote. Reduce la cantidad por seña o selecciona menos etiquetas.')
        storage = WEB_DATA
        while not storage.exists(): storage = storage.parent
        estimate = len(ids)*count*30*492*4
        if shutil.disk_usage(storage).free < estimate + 128*1024*1024:
            raise ValueError('No hay espacio libre suficiente para este lote. Reduce la cantidad de muestras.')
        with self.lock:
            if self.running():
                raise ValueError('Ya hay un lote en curso. Espera o cancélalo.')
            job = {'id': uuid.uuid4().hex, 'language': language, 'state': 'running',
                   'count_per_label': count, 'requested': len(ids)*count, 'seed':seed,
                   'level':level, 'distance':bool(distance), 'semantic':bool(semantic),
                   'scenarios':bool(scenarios), 'cancel':False, 'started':time.time(),
                   'saved':0, 'completed':0, 'rows':[dict(options[x], state='pending', generated=0,
                       saved=0, existing=0, rejected=0, error=None) for x in ids]}
            self.job = job
            threading.Thread(target=self._run, args=(job,bundle), daemon=True).start()
        return self.state(language)

    def cancel(self, language, identifier):
        with self.lock:
            if not self.job or self.job['id'] != identifier or self.job['language'] != language:
                raise ValueError('Lote no encontrado.')
            self.job['cancel'] = True
        return {'cancelled':True}

    def state(self, language):
        with self.lock:
            if not self.job or self.job['language'] != language:
                return {'batch':None}
            job = self.job
            return {'batch':{key: ([dict(row) for row in value] if key == 'rows' else value)
                             for key,value in dict(job).items() if key != 'cancel'}}

    def _seed(self, language, label_id, bundle):
        if bundle and any(row['id'] == label_id for row in bundle[1]['labels']):
            return select_seed(language,label_id,bundle)
        reserved = {h for role, hashes in (bundle[1].get('split_hashes',{}) if bundle else {}).items()
                    if role != 'train' for h in hashes}
        return representative_seed(language,label_id,reserved_extra=reserved)

    def _run(self, job, bundle):
        try:
            for row in job['rows']:
                if job['cancel']:
                    break
                row['state'] = 'selecting'
                try:
                    if not row['eligible']:
                        raise ValueError('No hay tomas reales para usar como base.')
                    score, path, source = self._seed(job['language'],row['id'],bundle)
                    source_digest = digest(source)
                    check, note = SyntheticStudio()._semantic_check(bundle if job['semantic'] else None,row['text'],source)
                    row['validation'] = note
                    if job['semantic'] and bundle and note == 'el modelo activo no reconoce el original como esta seña':
                        raise ValueError('La toma base no es reconocida como esta seña; revisa sus ejemplos antes de aumentarla.')
                    row.update(state='generating',source=path.name,source_score=score)
                    label_seed = (job['seed'] + int(hashlib.sha256(row['id'].encode()).hexdigest()[:8],16)) % (2**31)
                    chunks = (job['count_per_label']+CHUNK_SIZE-1)//CHUNK_SIZE
                    for chunk in range(chunks):
                        if job['cancel']:
                            break
                        amount = min(CHUNK_SIZE,job['count_per_label']-chunk*CHUNK_SIZE)
                        result = generator.generate(source,amount,job['level'],seed=(label_seed+chunk*9973)%(2**31),
                            static=False,label_text=row['text'],semantic_check=check,
                            cancelled=lambda:job['cancel'],scenarios=job['scenarios'],distance=job['distance'])
                        row['rejected'] += sum(result.rejected.values())
                        row['generated'] += len(result.samples)
                        for points,params in zip(result.samples,result.params):
                            sample_id = generator.sample_id(source_digest,params,job['level'])
                            if (synthetic_dir(job['language'])/row['id']/f'{sample_id}.npz').exists():
                                row['existing'] += 1
                                continue
                            save_synthetic(job['language'],row['id'],points,{
                                'origin':'dataset-batch','label_text':row['text'],'batch_id':job['id'],
                                'source_digest':source_digest,'file':path.name,'review':'automatic-validation',
                                'semantic_validation':note,'level':job['level'],'seed':params.seed,
                                'scenario':params.scenario,'distance_band':params.distance_band,
                                'transform':params.summary(),'created_at':time.time()},sample_id=sample_id)
                            row['saved'] += 1; job['saved'] += 1
                        if result.cancelled:
                            break
                        time.sleep(.01)  # Cede CPU entre bloques, sin acumular secuencias en RAM.
                    row['state'] = 'cancelled' if job['cancel'] else ('done' if row['generated'] == job['count_per_label'] else 'partial')
                except Exception as error:
                    row.update(state='error' if row['saved'] else 'skipped',error=str(error))
                    if isinstance(error,OSError) and error.errno == errno.ENOSPC:
                        raise OSError('Se agotó el espacio en disco; el lote se detuvo y conserva lo guardado.') from error
                job['completed'] += 1
            if job['cancel']:
                for row in job['rows']:
                    if row['state'] == 'pending': row['state'] = 'cancelled'
            job['state'] = 'cancelled' if job['cancel'] else 'done'
        except Exception as error:
            job.update(state='error',error=str(error))
        finally:
            job['elapsed'] = round(time.time()-job['started'],1)


BATCHES = SyntheticBatches()
