"""Reproduce observed placement counts from the submission CSV, offline."""
from collections import Counter, defaultdict
import csv
from pathlib import Path

def main():
    with Path(__file__).with_name('zepto_submission.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    groups=defaultdict(list)
    for row in rows:
        groups[row['locality'],row['keyword']].append(row)
    areas={a for a,k in groups}
    words={k for a,k in groups}
    if (len(areas),len(words),len(groups))!=(3,10,30):
        raise ValueError('Expected three areas and ten keywords per area')
    for key,items in groups.items():
        ranks=sorted(int(i['position']) for i in items if int(i['position'])<=20)
        if ranks!=list(range(1,21)):
            raise ValueError(f'Missing or duplicate top-20 position for {key}')
    print(len(rows),'observations.',sum(not r['sponsored'] for r in rows),'unknown sponsorship values.')
    for n in (8,20):
        print(f'Top {n} across {len(areas)} localities')
        for word in sorted(words):
            counts=Counter(r['brand'] for r in rows if r['keyword']==word and int(r['position'])<=n)
            print(word, 'Yoga Bar',counts['Yoga Bar'],'of',sum(counts.values()),'| leaders',counts.most_common(3))

if __name__=='__main__':
    main()
