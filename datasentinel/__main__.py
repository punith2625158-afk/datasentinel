import argparse,json
from pathlib import Path
from .core import run_demo
from .report import render
p=argparse.ArgumentParser(); p.add_argument('--db',default='data/demo.sqlite'); p.add_argument('--output',default='data/report.html'); p.add_argument('--seed',type=int,default=100); p.add_argument('--rows',type=int,default=1000)
a=p.parse_args(); Path(a.db).parent.mkdir(parents=True,exist_ok=True); Path(a.output).parent.mkdir(parents=True,exist_ok=True)
r=run_demo(a.db,a.seed,a.rows); Path(a.output).write_text(render(r),encoding='utf-8'); print(json.dumps(r,indent=2)); print('HTML report:',a.output)
