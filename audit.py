"""Report observed coverage and verify every persisted response offline."""
from collections import Counter
from app import snapshot,compare
from crawl import connect,validate,DAYS
import json

def audit():
    data=snapshot()
    stores,keywords,pages,aliases=data
    issues=Counter()
    for key,x in pages.items():
        validate(x,key,pages[(*key[:3],1)]['total'])
    pending=0
    db=connect()
    errors={(s,k,d,p):e for s,k,d,p,e in db.execute('select store,kw,day,p,error from pages where error is not null')}
    db.close()
    for s in stores:
        for k in keywords:
            for d in DAYS:
                for p in (1,2,3):
                    key=s,k,d,p
                    if key in errors:
                        issues[s,d,p,errors[key].split(' for url')[0]]+=1
                        break
                    if key not in pages:
                        pending+=1
                        break
                    if not pages[key]['has_next']: break
    print('Validated pages',len(pages),'Unattempted searches or continuations',pending,'Unresolved',len(errors))
    for detail,n in sorted(issues.items()): print(n,*detail)
    print('Merged store IDs',aliases)
    print(json.dumps(compare(data),indent=2))
    return int(bool(pending or not pages))
if __name__=='__main__': raise SystemExit(audit())
