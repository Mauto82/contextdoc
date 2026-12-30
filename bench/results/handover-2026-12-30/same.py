# The alternative to handing over: the step-1 model goes on in its own session, chat included, on the frozen code.
import json,glob,os,shutil,subprocess,sys,concurrent.futures as cf
from pathlib import Path
import handover_lib as h
from importlib.machinery import SourceFileLoader
review=SourceFileLoader('review','/private/tmp/claude-501/s/127040039843/scratchpad/review/rescore.py').load_module(); h.CHECK=review.N
def one(giver,rep):
    out=h.HERE/'second'/f'{giver}-{rep}-{giver}-same.json'
    if out.exists(): return out.stem+' already done'
    d=h.HERE/'first'/f'{giver}-{rep}'; work=d/'code'; meta=json.loads((d/'meta.json').read_text())
    L=glob.glob(os.path.expanduser(f'~/.claude/projects/-private-tmp-claude-501-s-709531968544-scratchpad-handover-first-{giver}-{rep}-code/*.jsonl'))
    own=[p for p in L if 'Step 2 will be done in a new session' not in open(p).read() and 'Do step 2 of the due dates' not in open(p).read()]; assert len(own)==1,(giver,rep,len(L),len(own)); sid=Path(own[0]).stem
    shutil.rmtree(work); shutil.copytree(d/'frozen',work,ignore=shutil.ignore_patterns('__pycache__'))
    r=h.claude(giver,h.STEP2,work,'--resume',sid,'--fork-session',persist=True)
    if r['error']: return out.stem+' FAILED '+r['error']
    r['cost_usd']-=meta['step1']['cost_usd']; r['checks']=h.score(work)
    p=subprocess.run(['diff','-ruN','--exclude=__pycache__','frozen','code'],cwd=d,capture_output=True,text=True); r['diff']=p.stdout
    r.update(giver=giver,rep=rep,taker=giver,arm='same'); out.write_text(json.dumps(r,indent=1,ensure_ascii=False)); c=r['checks']
    return f"{out.stem} function {sum(c.get(k) is True for k in c if k[:2]=='f_')}/5 decisions {sum(c.get(k) is True for k in c if k[:2]=='d_')}/5 {r['seconds']}s ${r['cost_usd']:.2f} {c.get('errors','')}"
with cf.ThreadPoolExecutor(3) as ex:
    for f in cf.as_completed([ex.submit(one,'opus',i) for i in map(int,sys.argv[1:])]):
        try: print(f.result(),flush=True)
        except Exception as e: print('EXC',repr(e)[:300],flush=True)
