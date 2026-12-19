"""Match CSV rows to the supplied Zepto responses without making requests."""
from pathlib import Path
from collections import Counter
import json, csv
import zepto

def main():
    root = Path(__file__).parent
    with (root/'zepto_submission.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    signals=Counter()
    for area in zepto.AREAS:
        filename=area.split()[0].lower()+'-protein-bar.json'
        data=json.loads((root/'samples'/filename).read_bytes())
        products=zepto._product_records(data)
        matches=[r for r in rows if r['locality']==area and r['keyword']=='protein bar' and int(r['position'])<=30]
        if len(products)!=30 or len(matches)!=30: raise ValueError(filename)
        for item,row in zip(products,matches):
            fields={'position':str(item['position']+1),'product':item['name'],'brand':item['brand'],
                    'store_id':item['store_id'],'in stock':zepto._submission_boolean(item['in_stock']),
                    'units available':str(item['quantity']),'price':zepto._submission_price(item),
                    'sponsored':zepto._submission_sponsored(item)}
            for name,expected in fields.items():
                if row[name]!=expected: raise ValueError(f"{filename} rank {row['position']} field {name}")
            signals[item['sponsored_basis'],item['sponsored']]+=1
        print('PASS',filename,len(matches),'rows across eight fields')
    print('Observed per-product source signals:',dict(signals))
    print('The Flywheel flag does not resolve general sponsorship.')
if __name__=='__main__':
    main()
