import json,sys
from collections import Counter
from engine import reprocess,learn,LABELS
from controller import Controller
p=json.load(open(sys.argv[1],encoding='utf-8'));records=reprocess([r for r in p['records'] if r['label'] in LABELS]);model=learn(records);stats=Counter();extra=0
for r in records:
    d=Controller(model['rules']);out=[]
    for pair in r['rest']+r['raw']:
        event=d.feed(pair)
        if event and event['accepted']:out.append(event['label'])
    expected=[] if r['label']=='CENTER' else [r['label']]
    stats[(r['label'],out==expected)]+=1
    extra+=max(0,len(out)-len(expected))
    print(r['label'],out,'PASS' if out==expected else 'FAIL')
print('Results:',stats,'Extra actions:',extra)
