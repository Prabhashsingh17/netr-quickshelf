"""Twenty repeatable offline /ask checks with independently queried fixture metrics."""
import os
import sqlite3
import json
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

# Expected meaning is set before calling the application. Dates use the mock clock.
CASES = [
    ("How did we do on protein bar this week?", "summary", "protein bar"),
    ("What was our organic share for peanut butter last week?", "organic", "peanut butter", "previous"),
    ("Show sponsored share for oats today", "ads", "oats", "day"),
    ("How much paid visibility did we get for whey protein in Pune?", "ads", "whey protein", "week","Pune"),
    ("What's our in-stock rate for dark chocolate in Bengaluru?", "stock", "dark chocolate", "week","Bengaluru"),
    ("Any stockouts in Whitefield for protein bars?", "stock", "protein bar","week","Whitefield"),
    ("What is our organic share in Bangalore for oats?", "organic","oats","week","Bengaluru"),
    ("How complete is our data over 14 days?", "coverage","","all"),
    ("Which searches are incomplete in Pune?", "missing","","week","Pune"),
    ("Compare cities for muesli", "city_performance","muesli"),
    ("Compare stores in Pune for granola", "store_performance","granola","week","Pune"),
    ("Which keywords lost the most organic visibility?", "keyword_performance"),
    ("Which competitors gained the most organic visibility?", "competitors"),
    ("What is our ad share for trail mix?", "ads","trail mix"),
    ("Show organic share for oats yesterday", "organic","oats","yesterday"),
    ("What was our organic share in Mumbai?", "unsupported"),
    ("What was our revenue from protein bar?", "unsupported"),
    ("Why did our organic share change?", "unsupported"),
    ("Show our visibility for store S99", "unsupported"),
    ("What is our visibility for oats and peanut butter?", "unsupported"),
]

def reference(db, keyword, period, area):
    windows={'week':(8,14),'previous':(1,7),'day':(14,14),'yesterday':(13,13),'all':(1,14)}
    first,last=windows[period]
    days=[f'2026-11-{i:02d}' for i in range(first,last+1)]
    # S07 is the fixture's verified alias of S03. Do not count that store twice.
    stores={s for s,name,city in db.execute('select id,name,city from stores') if s!='S07' and area in ('',name,city,s)}
    volume=dict(db.execute('select kw,volume from keywords'))
    groups=defaultdict(dict)
    for s,k,date,p,body in db.execute('select store,kw,day,p,body from pages where body is not null and day between ? and ?', (days[0],days[-1])):
        if s in stores and (not keyword or keyword==k):
            groups[s,k,date][p]=json.loads(body)
    positions=Counter()
    stock=defaultdict(set)
    measured=complete=0
    for (s,k,date),pages in groups.items():
        if 1 not in pages: continue
        measured+=1
        for item in pages[1]['results']:
            positions[item['sponsored'],item['brand']]+=volume[k]
        if any(p['has_next'] and n+1 not in pages for n,p in pages.items()): continue
        complete+=1
        for page in pages.values():
            for item in page['results']:
                if item['brand']=='Peakfuel':
                    stock[s,date,item['product_id']].add(item['in_stock'])
    def percent(n,d): return round(100*n/d,2) if d else None
    result=dict(expected=len(stores)*len(days)*(1 if keyword else len(volume)),measured=measured,
                complete=complete,span=[days[0],days[-1]],stock=percent(sum(v=={True} for v in stock.values()),sum(len(v)==1 for v in stock.values())))
    for paid,name in [(False,'organic'),(True,'ads')]:
        result[name]=percent(positions[paid,'Peakfuel'],sum(v for (channel,b),v in positions.items() if channel==paid))
    return result

def check(db,client,question,metric,keyword='',period='week',area=''):
    response=client.post('/ask',json={'question':question})
    response.raise_for_status()
    result=response.json()
    f=result['filters']
    if f['metric']!=metric: return 'intent '+f['metric']
    if metric=='unsupported':
        return 'OK' if result['evidence']=={} else 'unsupported question returned evidence'
    if (f['keyword'],f['period'],f['area'],f['brand'],f['store_id'])!=(keyword,period,area,'Peakfuel',''):
        return 'incorrect scope'
    evidence=result['evidence']
    expected=reference(db,keyword,period,area)
    for key,value in expected.items():
        if evidence['current'].get(key)!=value: return 'different '+key
    answer=result['answer']
    if metric=='missing' and evidence.get('incomplete_count')!=expected['expected']-expected['complete']:
        return 'missing search count differs'
    if period=='week':
        prior=reference(db,keyword,'previous',area)
        for key,value in prior.items():
            if evidence['prior'].get(key)!=value: return 'different prior '+key
    if metric in ('organic','ads','stock') and str(expected[metric])+'%' not in answer:
        return 'missing numeric answer'
    for key,word in [('competitors','competitor gain'),('keyword_performance','keyword decline'),('missing','searches not complete')]:
        if metric==key and word not in answer.lower(): return 'missing '+word
    if metric in ('city_performance','store_performance'):
        if len(evidence.get('locations',{}))!=(2 if metric=='city_performance' else 5): return 'wrong location count'
    return 'OK'

if __name__=='__main__':
    from fastapi.testclient import TestClient
    with patch.dict(os.environ,{'GEMINI_API_KEY':'','OPENAI_API_KEY':''}):
        from app import app
        db=sqlite3.connect(Path(os.getenv('SHELF_DB','shelf.db')).resolve().as_uri()+'?mode=ro',uri=True)
        passed=0
        with TestClient(app) as client:
            for i,case in enumerate(CASES,1):
                result=check(db,client,*case)
                passed+=int(result=='OK')
                print(f'{i:02} {result} | {case[0]}')
        db.close()
        print(f'{passed}/{len(CASES)} passed (offline classifier and local SQLite fixture)')
        raise SystemExit(passed!=len(CASES))
