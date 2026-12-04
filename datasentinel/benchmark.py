"""Run seeded synthetic fault-localization trials and emit JSON evidence."""
import argparse,json,tempfile
from pathlib import Path
from .core import run_demo

def benchmark(first=101,count=10,rows=600):
    records=[]
    with tempfile.TemporaryDirectory() as t:
        for seed in range(first,first+count):
            r=run_demo(Path(t)/f'{seed}.db',seed,rows)
            records.extend(dict(seed=seed,scenario=k,psi=v['score_psi'],alert=v['alert'],candidate=v['candidate_source'],feature_alerts=v['feature_alerts']) for k,v in r.items())
    faulty=[x for x in records if x['scenario']!='clean']; clean=[x for x in records if x['scenario']=='clean']
    return dict(summary=dict(fault_trials=len(faulty),score_alerts=sum(x['alert'] for x in faulty),correct_replay_candidates=sum(x['candidate']==x['scenario'] for x in faulty),correct_feature_alerts=sum(x['scenario'] in x['feature_alerts'] for x in faulty),clean_trials=len(clean),clean_score_alerts=sum(x['alert'] for x in clean),clean_feature_alerts=sum(bool(x['feature_alerts']) for x in clean)),records=records)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--first',type=int,default=101);p.add_argument('--count',type=int,default=10);p.add_argument('--rows',type=int,default=600);p.add_argument('--output',default='data/benchmark.json');a=p.parse_args(); result=benchmark(a.first,a.count,a.rows); path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result['summary'],indent=2))
