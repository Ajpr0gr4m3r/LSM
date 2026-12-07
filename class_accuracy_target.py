"""Per-sign acceptance criteria; a global average cannot hide a failing class."""
import math


def assess(labels, evaluation, target=.82, metric='recall'):
    if metric not in ('recall','accepted_recall') or not math.isfinite(target) or not 0<target<=1:
        raise ValueError('Usa recall o accepted_recall y una meta entre 0 y 1.')
    expected=[row['id'] for row in labels]
    if len(set(expected)) != len(expected) or not expected:
        raise ValueError('Las etiquetas deben ser únicas y no estar vacías.')
    rows=evaluation.get('by_class') or []
    by_id={row['id']:row for row in rows}
    if len(by_id) != len(rows) or set(by_id) != set(expected):
        raise ValueError('La evaluación debe incluir todas las señas exactamente una vez.')
    output=[]
    for label in labels:
        row=by_id[label['id']];value=float(row.get(metric,float('nan')));support=float(row.get('support',0))
        valid=math.isfinite(value) and 0<=value<=1 and math.isfinite(support) and support>0
        output.append({'id':label['id'],'text':label['text'],'support':support,
            'score':value if math.isfinite(value) else None,'passed':bool(valid and value+1e-12>=target),
            'accepted_recall':row.get('accepted_recall'),'precision':row.get('precision')})
    return {'target':target,'metric':metric,'all_classes_pass':all(row['passed'] for row in output),
            'classes_evaluated':len(output),'by_class':output,
            'failing':[row['text'] for row in output if not row['passed']],
            'minimum_score':min((row['score'] for row in output if row['score'] is not None),default=None),
            'note':'Observed recall on reserved recordings; not a confidence percentage or a guarantee for new users.'}
