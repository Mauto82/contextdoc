import json,glob
from collections import defaultdict
import sys; sys.path.insert(0,'.')
G=defaultdict(list)
for p in glob.glob('second/*.json'):
    r=json.load(open(p)); G[(r['giver'],r['taker'],r['arm'])].append(r)
av=lambda x:sum(x)/len(x)
for k in sorted(G):
    R=G[k]; crash=[r for r in R if 'NameError' in str(r['checks'].get('errors')) or 'crash' in r['checks'] or 'Import' in str(r['checks'].get('errors'))]
    D=lambda r,c:sum(v is True for q,v in r['checks'].items() if q[:2]==c)
    t=[r['tokens'] for r in R]
    print('%-5s->%-6s %-4s n=%d funzione %s decisioni %s crash %d | $%.2f | uscita %.0f nuovi in ingresso %.0fk cache %.0fk | %.0fs'%(*k,len(R),[D(r,'f_') for r in R],[D(r,'d_') for r in R],len(crash),av([r['cost_usd'] for r in R]),av([x['output'] for x in t]),av([x['input']+x['cache_write'] for x in t])/1e3,av([x['cache_read'] for x in t])/1e3,av([r['seconds'] for r in R])))
