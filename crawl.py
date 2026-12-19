"""Single writer, durable page checkpoints. Run one instance per database."""
import asyncio, json, math, os, random, sqlite3, time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from itertools import product
import httpx

DAYS=[f'2026-11-{n:02}' for n in range(1,15)]
BASE=os.getenv('SHELF_URL','http://127.0.0.1:8765')
RATE_LIMIT_FALLBACK_SECONDS=900

def retry_after_seconds(value,now=None):
    if value is None: return None
    try:
        seconds=float(value)
        return max(0,seconds) if math.isfinite(seconds) else None
    except (TypeError,ValueError):
        pass
    try:
        retry_at=parsedate_to_datetime(value)
        if retry_at.tzinfo is None: retry_at=retry_at.replace(tzinfo=timezone.utc)
        now=now or datetime.now(timezone.utc)
        if now.tzinfo is None: now=now.replace(tzinfo=timezone.utc)
        return max(0,(retry_at-now).total_seconds())
    except (TypeError,ValueError,OverflowError):
        return None

def connect():
    db=sqlite3.connect(os.getenv('SHELF_DB','shelf.db'),timeout=20)
    db.execute('pragma journal_mode=WAL')
    db.executescript("""
    create table if not exists stores(id text primary key,name,city,lat,lng);
    create table if not exists keywords(kw text primary key,volume integer);
    create table if not exists pages(store,kw,day,p,body,error,primary key(store,kw,day,p));
    """)
    return db

def validate(x,key,total=None):
    s,k,d,p=key
    if not isinstance(x,dict) or [x.get(i) for i in ('store_id','keyword','day','page')]!=list(key):
        raise ValueError('identity mismatch')
    n=x.get('total')
    if type(n)!=int or not 0<=n<=24 or (total is not None and total!=n):
        raise ValueError('missing or inconsistent total')
    rows=x['results']
    if x['has_next'] is not (8*p<n) or [r['position'] for r in rows]!=list(range(8*p-7,min(n,8*p)+1)):
        raise ValueError('incomplete page')
    for r in rows:
        if not all(r[a] for a in ['title','brand','product_id']) or not 0<=r['price']<=r['mrp'] or any(type(r[a])!=bool for a in ['in_stock','sponsored']):
            raise ValueError('invalid listing')

async def run():
    db=connect()
    gate=asyncio.Lock()
    due=0
    async with httpx.AsyncClient(base_url=BASE,timeout=11,trust_env=False) as client:
        async def get(path,params,check):
            nonlocal due
            for attempt in range(4):
                async with gate:
                    await asyncio.sleep(max(0,due-time.monotonic()))
                    due=time.monotonic()+0.095
                try:
                    resp=await client.get(path,params=params)
                    if resp.status_code==429:
                        delay=retry_after_seconds(resp.headers.get('Retry-After'))
                        if delay is None: delay=RATE_LIMIT_FALLBACK_SECONDS
                        due=max(due,time.monotonic()+delay)
                    resp.raise_for_status()
                    data=resp.json()
                    check(data)
                    return data
                except (httpx.HTTPError,ValueError,KeyError,TypeError) as exc:
                    if attempt==3: raise
                    await asyncio.sleep(.35*2**attempt+random.random()*.2)
        for name in ['stores','keywords']:
            data=await get('/v1/'+name,{},lambda x:x[name])
            with db:
                for r in data[name]:
                    if name=='stores':
                        db.execute('replace into stores values(?,?,?,?,?)',[r[a] for a in ('store_id','name','city','lat','lng')])
                    else:
                        db.execute('replace into keywords values(?,?)',(r['keyword'],r['monthly_searches']))
        jobs=list(product([r[0] for r in db.execute('select id from stores')],[r[0] for r in db.execute('select kw from keywords')],DAYS))
        sem=asyncio.Semaphore(18)
        async def job(s,k,d):
            async with sem:
                n=None
                for p in range(1,4):
                    key=(s,k,d,p)
                    old=db.execute('select body from pages where store=? and kw=? and day=? and p=?',key).fetchone()
                    if old and old[0]:
                        data=json.loads(old[0])
                    else:
                        try:
                            data=await get('/v1/search',dict(store=s,keyword=k,day=d,page=p),lambda x:validate(x,key,n))
                        except (ValueError,TypeError,KeyError,httpx.HTTPError) as e:
                            with db: db.execute('replace into pages values(?,?,?,?,NULL,?)',(*key,str(e)))
                            break
                        with db: db.execute('replace into pages values(?,?,?,?,?,NULL)',(*key,json.dumps(data)))
                    n=data['total']
                    if not data['has_next']: break
        print(len(jobs),'searches. Cached pages skipped. See dashboard for coverage.',flush=True)
        await asyncio.gather(*(job(*j) for j in jobs))
        print(db.execute('select count(body),count(error) from pages').fetchone(),'valid / unresolved pages')
    db.close()
if __name__=='__main__': asyncio.run(run())
