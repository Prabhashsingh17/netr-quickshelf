"""Offline coverage by search. Join the historical page audit to the submitted CSV."""
import csv
from collections import defaultdict,Counter
from pathlib import Path
import zepto as z

ROOT = Path(__file__).resolve().parent

def report():
    areas=dict(zip(('K','W','Y'),z.AREAS))
    audit={}
    for line in (ROOT/'ZEPTO_FINAL_AUDIT.md').read_text(encoding='utf-8').splitlines():
        fields=[s.strip() for s in line.strip('|').split('|')]
        if len(fields)!=8 or fields[0] not in areas: continue
        code,kw,pages,count,total,state,gaps,duplicates=fields
        end,nxt=state.split(' / ')
        audit[areas[code],kw]=(int(pages),int(count),int(total),end,nxt,int(gaps),int(duplicates))
    groups=defaultdict(list)
    with (ROOT/'zepto_submission.csv').open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f): groups[r['locality'],r['keyword']].append(r)
    if set(groups)!=set(audit) or len(groups)!=30: raise ValueError('Audit and CSV scopes differ')
    output=[]
    for key,rows in groups.items():
        pages,count,total,end,nxt,gaps,repeats=audit[key]
        ranks=[int(r['position']) for r in rows]
        if len(rows)!=count or ranks!=sorted(set(ranks)) or max(ranks)-len(rows)!=gaps:
            raise ValueError(f'Historical audit no longer matches {key}')
        ad=Counter(r['sponsored'] for r in rows)
        if set(ad)-{'yes','no',''}: raise ValueError('Unexpected sponsored value')
        output.append([*key,pages,count,total,end,nxt,'conflicting signals' if end=='true' else 'continuation available',
                       gaps,repeats,len(set(ranks)&set(range(1,21))),ad['yes'],ad['no'],ad['']])
    return output

if __name__=='__main__':
    import sys
    writer=csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow(['locality','keyword','pages','rows','reported_total','end_flag','next_page','pagination',
                     'rank_gaps','repeated_identities','positions_1_to_20','sponsored_yes','sponsored_no','unknown'])
    writer.writerows(report())
