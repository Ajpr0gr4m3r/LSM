"""Check every class against the target, failing if any class is below it."""
import argparse
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from class_accuracy_target import assess


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language',default='lsm');parser.add_argument('--version')
    parser.add_argument('--target',type=float,default=.82)
    parser.add_argument('--metric',choices=['recall','accepted_recall'],default='recall')
    parser.add_argument('--json',type=Path)
    args=parser.parse_args()
    from sign_languages import model_dir
    from web_dataset import validate_identifier
    root=model_dir(args.language);version=args.version or json.loads((root/'current.json').read_text())['version']
    validate_identifier(version);metadata=json.loads((root/version/'metadata.json').read_text(encoding='utf-8'))
    report=assess(metadata['labels'],metadata['test_evaluation'],args.target,args.metric)
    report['version']=version
    for row in report['by_class']:
        score=f"{100*row['score']:.1f}%" if row['score'] is not None else 'sin medición'
        print(f"{row['text']:<12} {score:>12} n={row['support']:g} {'CUMPLE' if row['passed'] else 'NO CUMPLE'}")
    print('OBJETIVO ALCANZADO' if report['all_classes_pass'] else 'OBJETIVO PENDIENTE')
    if args.json:
        args.json.parent.mkdir(parents=True,exist_ok=True)
        args.json.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['all_classes_pass'] else 1


if __name__=='__main__':sys.exit(main())
