"""Exercise question interpretation against independently aggregated page records."""
import json,os
from app import ask
from crawl import connect
db=connect()
cases=[('How did we do on protein bar this week?','protein bar','organic'),
       ('What was our sponsored share for oats this week?','oats','ads'),
       ('What was our organic share for peanut butter this week?','peanut butter','organic')]
errors=0
for q,key,metric in cases:
    result=ask({'question':q})
    print(q,result['mode'],result['answer'])
    # Independent check for this supplied fixture only, after verified S07/S03 merge.
    if result.get('evidence',{}).get('current',{}).get('expected')!=77:
        print('INCONCLUSIVE - run after full crawl and store reconciliation')
        errors+=1
        continue
    rows=[r for b, in db.execute("select body from pages where kw=? and p=1 and day>='2026-11-08' and store!='S07' and body is not null",(key,))
          for r in json.loads(b)['results'] if r['sponsored']==(metric=='ads')]
    expected=round(100*sum(r['brand']=='Peakfuel' for r in rows)/len(rows),2) if rows else None
    ok=(result['filters']['keyword']==key and result['filters']['period']=='week' and
        result['evidence']['current'][metric]==expected and str(expected)+'%' in result['answer'].splitlines()[1])
    print('PASS' if ok else 'FAIL',expected)
    errors+=int(not ok)
db.close()
raise SystemExit(int(bool(errors)))
