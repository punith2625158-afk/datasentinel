"""Exploratory sensitivity study on three bundled datasets and two splits."""
import argparse,json,platform
from pathlib import Path
import numpy as np
import scipy,sklearn
from experiment import setup,audit

def run(trials=10):
    if trials<1:raise ValueError('positive trial count required')
    records=[]
    for dataset in ('digits','wine','breast_cancer'):
        for split in (42,73):
            p,g,y=setup(dataset,split)
            budgets=sorted({int(len(y)*f) for f in (.05,.1,.15,.2,.4,1)})
            for method in ('uniform','disagreement','static','casea'):
                runs=[audit(p,g,y,s,method,budgets)[0] for s in range(trials)]
                for b in budgets:
                    records.append(dict(dataset=dataset,split=split,method=method,pool=len(y),budget=b,trials=trials,**{k:float(np.mean([r[b][k] for r in runs])) for k in runs[0][b]}))
    return dict(scope='exploratory fixed-pool study; breast cancer is a benchmark, not clinical validation',versions=dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__),records=records)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--trials',type=int,default=10);p.add_argument('--output',default='multi_results.json');a=p.parse_args();r=run(a.trials);Path(a.output).write_text(json.dumps(r,indent=2)+'\n');print('Completed',len(r['records']),'summary records')
