"""Local-only authorized request capture and HTTP replay. No cookies written to disk."""
import csv, json, time, re, sys, math
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit,parse_qsl
import httpx

AREAS=['Koramangala 5th Block 560095','Whitefield ITPL Main Road 560066','Yelahanka New Town 560064']
KEYS='protein bar,peanut butter,greek yogurt,cold coffee,energy drink,dark chocolate,muesli,ice cream,chips,paneer'.split(',')
COLUMNS='locality,keyword,position,product,brand,sponsored,price,in stock,units available,store_id,crawled_at'.split(',')
ROOT=Path('private')
VALIDATED_ROOT=ROOT/'product-results'
SITE_URL='https://www.zepto.com/'
NAVIGATION_TIMEOUT_MS=90_000
NAVIGATION_ATTEMPTS=3
NAVIGATION_BACKOFF_SECONDS=(1,3)
PAGE_REQUEST_INTERVAL_SECONDS=1.5
PAGE_REQUEST_ATTEMPTS=3
RATE_LIMIT_FALLBACK_SECONDS=900
RATE_LIMIT_MINIMUM_SECONDS=60
ACCESS_MARKERS=(
    'access denied','verify you are human',"verify you're human",'unusual traffic',
    'security check','captcha','automated requests','bot challenge','robot check',
    'robot verification'
)

class AccessRestrictedError(RuntimeError):
    def __init__(self,message,status_code=None,retry_after=None,retry_source=None):
        super().__init__(message)
        self.status_code=status_code
        self.retry_after=retry_after
        self.retry_source=retry_source

def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)
def replace(x,word):
    if isinstance(x,str) and x.lower()=='protein bar': return word
    if isinstance(x,dict): return {k:replace(v,word) for k,v in x.items()}
    if isinstance(x,list): return [replace(v,word) for v in x]
    return x

def _replayable_query(body,params,keyword):
    pair=[body,params]
    try: request_text=json.dumps(pair,ensure_ascii=False).lower()
    except (TypeError,ValueError): return False
    return keyword.lower() in request_text and replace(pair,'__query_probe__')!=pair

def _safe_page_title(page,playwright_error):
    try: title=' '.join((page.title() or '').split())
    except playwright_error: return 'unavailable'
    title=re.sub(r'(?i)AIza[0-9A-Za-z_-]{20,}|Bearer\s+\S+','[redacted]',title)
    return title[:160] or '(empty)'

def _access_challenge(page,playwright_error):
    title=_safe_page_title(page,playwright_error).lower()
    try: body=page.locator('body').inner_text(timeout=3000).lower()
    except playwright_error: body=''
    for marker in ACCESS_MARKERS:
        if marker in title or marker in body: return marker
    return ''

def _allowed_zepto_url(url):
    host=(urlsplit(url).hostname or '').lower()
    return host in ('zepto.com','zeptonow.com') or host.endswith(('.zepto.com','.zeptonow.com'))

def navigate_with_retries(page,url=SITE_URL):
    from playwright.sync_api import Error as PlaywrightError,TimeoutError as PlaywrightTimeoutError
    for attempt in range(1,NAVIGATION_ATTEMPTS+1):
        response=None
        try:
            response=page.goto(url,wait_until='domcontentloaded',timeout=NAVIGATION_TIMEOUT_MS)
        except PlaywrightTimeoutError:
            title=_safe_page_title(page,PlaywrightError)
            print(f'Navigation attempt {attempt}/{NAVIGATION_ATTEMPTS}: status=timeout; '
                f'page_title={title!r}; reason=domcontentloaded did not complete within {NAVIGATION_TIMEOUT_MS} ms.')
            challenge=_access_challenge(page,PlaywrightError)
            if challenge:
                print(f'Navigation stopped: detected possible access challenge ({challenge}).')
                return 'restricted',None
            if attempt<NAVIGATION_ATTEMPTS:
                time.sleep(NAVIGATION_BACKOFF_SECONDS[min(attempt-1,len(NAVIGATION_BACKOFF_SECONDS)-1)])
                continue
            return 'manual',None
        except PlaywrightError as exc:
            detail=str(exc).upper()
            transient=any(marker in detail for marker in (
                'ERR_CONNECTION_RESET','ERR_CONNECTION_CLOSED','ERR_CONNECTION_REFUSED','ERR_TIMED_OUT',
                'ERR_NETWORK_CHANGED','ERR_INTERNET_DISCONNECTED','ERR_HTTP2_PROTOCOL_ERROR',
                'ERR_QUIC_PROTOCOL_ERROR','ERR_ABORTED'
            ))
            reason='transient network failure' if transient else f'Playwright error ({type(exc).__name__})'
            title=_safe_page_title(page,PlaywrightError)
            print(f'Navigation attempt {attempt}/{NAVIGATION_ATTEMPTS}: status=error; '
                f'page_title={title!r}; reason={reason}.')
            challenge=_access_challenge(page,PlaywrightError)
            if challenge:
                print(f'Navigation stopped: detected possible access challenge ({challenge}).')
                return 'restricted',None
            if transient and attempt<NAVIGATION_ATTEMPTS:
                time.sleep(NAVIGATION_BACKOFF_SECONDS[min(attempt-1,len(NAVIGATION_BACKOFF_SECONDS)-1)])
                continue
            return 'manual',None

        status=response.status if response else None
        title=_safe_page_title(page,PlaywrightError)
        print(f'Navigation attempt {attempt}/{NAVIGATION_ATTEMPTS}: '
            f'status={status if status is not None else "no response"}; page_title={title!r}.')
        if status in (401,403,429):
            return 'restricted',status
        challenge=_access_challenge(page,PlaywrightError)
        if challenge:
            print(f'Navigation stopped: detected possible access challenge ({challenge}).')
            return 'restricted',status
        if status==408 or (status is not None and status>=500):
            if attempt<NAVIGATION_ATTEMPTS:
                time.sleep(NAVIGATION_BACKOFF_SECONDS[min(attempt-1,len(NAVIGATION_BACKOFF_SECONDS)-1)])
                continue
            return 'manual',status
        if status is not None and status>=400:
            return 'manual',status
        return 'ready',status
    return 'manual',None

def manual_navigation(page,area):
    from playwright.sync_api import Error as PlaywrightError
    observed={'status':None}
    def record_document(response):
        try:
            if response.request.resource_type=='document' and _allowed_zepto_url(response.url):
                observed['status']=response.status
        except PlaywrightError:
            return
    page.on('response',record_document)
    try:
        input(f'Automatic navigation did not complete. The visible browser is still open. '
            f'Navigate to Zepto manually, then press Enter to continue for {area}. ')
    except EOFError:
        print('Manual navigation needs an interactive terminal; stopping collection.')
        return 'failed'
    finally:
        page.remove_listener('response',record_document)
    try: current_url=page.url
    except PlaywrightError: current_url=''
    status=observed['status']
    title=_safe_page_title(page,PlaywrightError)
    print(f'Manual navigation: status={status if status is not None else "not observed"}; '
        f'page_title={title!r}.')
    if status in (401,403,429):
        return 'restricted'
    challenge=_access_challenge(page,PlaywrightError)
    if challenge:
        print(f'Manual navigation stopped: detected possible access challenge ({challenge}).')
        return 'restricted'
    if not _allowed_zepto_url(current_url):
        return 'failed'
    if status is not None and status>=400:
        return 'failed'
    return 'ready'

def wait_for_inspection():
    try: input('No further site requests will be made. Inspect the visible browser; press Enter to close it. ')
    except EOFError: pass

def _body_access_challenge(body):
    content=body[:65536].decode('utf-8',errors='ignore').lower()
    return next((marker for marker in ACCESS_MARKERS if marker in content),'')

def _response_access_challenge(response):
    return _body_access_challenge(response.content)

def _nested_dicts(value):
    if isinstance(value,dict):
        yield value
        for child in value.values():
            yield from _nested_dicts(child)
    elif isinstance(value,list):
        for child in value:
            yield from _nested_dicts(child)

def _product_node(response):
    product=response.get('product')
    if isinstance(product,dict): return product
    for node in _nested_dicts(response):
        for key in ('product','productDetails','productInfo'):
            if isinstance(node.get(key),dict): return node[key]
    return None

def _first_field(roots,keys):
    for root in roots:
        for node in _nested_dicts(root):
            for key in keys:
                if key in node: return key,node[key],node
    return None,None,None

def _text_value(value,keys=('name','brandName','displayName','label','title')):
    if isinstance(value,str) and value.strip(): return value.strip()
    for node in _nested_dicts(value):
        for key in keys:
            candidate=node.get(key)
            if isinstance(candidate,str) and candidate.strip(): return candidate.strip()
    return None

def _product_name(product):
    _,value,_=_first_field([product],('name','productName','title','productTitle'))
    return _text_value(value,('name','productName','title','productTitle'))

def _product_brand(product):
    for node in _nested_dicts(product):
        for key in ('brand','brandName','brand_name','brandDetails'):
            if key not in node: continue
            brand=_text_value(node[key],('brandName','name','displayName','label','title'))
            if brand: return brand
    return None

def _number(value):
    if type(value) is int: return value
    if type(value) is float: return value if math.isfinite(value) else None
    if isinstance(value,str):
        cleaned=value.strip().replace(',','')
        cleaned=re.sub(r'^[^\d+-]+|[^\d.]+$','',cleaned)
        try:
            result=float(cleaned) if cleaned else None
            return result if result is None or math.isfinite(result) else None
        except ValueError: return None
    if isinstance(value,dict):
        _,nested,_=_first_field([value],(
            'amount','value','numericValue','sellingPrice','sellingPriceInPaise',
            'discountedSellingPrice','finalPrice','price'
        ))
        if nested is not value: return _number(nested)
    return None

def _displayed_price(roots):
    _,value,_=_first_field(roots,(
        'displayPrice','formattedPrice','sellingPriceDisplay','priceLabel','formattedSellingPrice'
    ))
    if isinstance(value,dict):
        currency_key,currency,_=_first_field([value],('currency','currencyCode','currencySymbol'))
        if not (isinstance(currency,str) and currency.upper() in ('INR','₹','RS','RS.')):
            return None
        _,value,_=_first_field([value],('formattedPrice','displayPrice','label','text','value','amount'))
        return _number(value) if value is not None else None
    if not isinstance(value,str) or not re.search(r'₹|\b(?:INR|Rs\.?)\b',value,re.I):
        return None
    return _number(value)

def _extract_price(roots):
    key,value,source=_first_field(roots,(
        'sellingPrice','selling_price','discountedSellingPrice','finalPrice',
        'sellingPriceInPaise','selling_price_in_paise','price'
    ))
    raw=_number(value)
    if raw is None: return None,'unavailable'
    displayed=_displayed_price(roots)
    if displayed is None:
        return raw,'unverified raw API units'
    if abs(raw-displayed)<0.005:
        return displayed,'INR (matched displayed price)'
    if abs(raw/100-displayed)<0.005:
        return displayed,'INR (paise conversion verified against displayed price)'
    return raw,'unverified raw API units (display price mismatch)'

def _product_store_id(roots,data):
    _,value,_=_first_field(roots,('storeId','store_id'))
    if value is None:
        for root in roots:
            for node in _nested_dicts(root):
                store=node.get('store')
                if isinstance(store,dict) and store.get('id') is not None:
                    value=store['id']
                    break
            if value is not None: break
    if value is not None and str(value).strip(): return str(value)
    store_ids={str(node['storeId']) for node in _nested_dicts(data)
        if node.get('storeId') is not None and str(node.get('storeId')).strip()}
    return next(iter(store_ids)) if len(store_ids)==1 else None

def _product_boolean(roots,keys):
    _,value,_=_first_field(roots,keys)
    return value if type(value) is bool else None

def _product_sponsored_status(roots):
    """Accept direct placement evidence only. Ignore banners, prices and other cards."""
    nodes = []
    explicit_label = False
    for root in roots:
        if not isinstance(root,dict):
            continue
        for owner in (root, root.get('productVariant')):
            if not isinstance(owner,dict):
                continue
            nodes.extend(n for n in (owner,owner.get('meta'),owner.get('promotion'),owner.get('info'))
                         if isinstance(n,dict))
            for tag in _nested_dicts(owner.get('productCardTags')):
                if any(str(tag.get(key,'')).strip().casefold() in ('sponsored','sponsored ad','advertisement')
                       for key in ('tagName','tagType','label','text')):
                    explicit_label=True
    generic=[(key,node[key]) for node in nodes for key in ('isSponsored','sponsored','is_sponsored') if key in node]
    fly=[node['is_fly_wheel_ad'] for node in nodes if 'is_fly_wheel_ad' in node]
    if any(type(v) is not bool for _,v in generic) or any(type(v) is not bool for v in fly):
        return None,'invalid or conflicting source flags'
    if len(set(fly))>1 or len({v for _,v in generic})>1:
        return None,'conflicting source flags'
    if generic:
        key,value=generic[0]
        if not value and (explicit_label or True in fly):
            return None,'conflicting source flags'
        return value,key
    if explicit_label:
        return True,'productCardTags'
    if fly:
        return fly[0],'is_fly_wheel_ad'
    return None,None

def _candidate_product_items(data):
    items=[]
    for item in walk(data):
        response=item.get('productResponse')
        if not isinstance(response,dict): continue
        product=_product_node(response)
        if not isinstance(product,dict): continue
        name=_product_name(product)
        if name:
            items.append((item,response,product))
    return items

def _contains_autocomplete(data):
    for item in walk(data):
        widget=str(item.get('widgetName','')).lower()
        resolver=str(item.get('type','')).lower()
        if 'auto_suggest' in widget or resolver=='auto_suggest':
            return True
        if resolver in ('search_autosuggestion','pip_autosuggestion','see_all_results'):
            return True
    return False

def classify_candidate(status,data,parse_error=False):
    if parse_error or status is None or status>=400:
        return ['Invalid or error response']
    if not isinstance(data,(dict,list)) or any(
        key.lower() in ('error','errors','exception') for item in walk(data) for key in item
    ):
        return ['Invalid or error response']
    classes=[]
    if _candidate_product_items(data):
        classes.append('Actual product listings')
    if _contains_autocomplete(data):
        classes.append('Autocomplete suggestions')
    if any('filter' in str(key).lower() for item in walk(data) for key in item):
        classes.append('Filters')
    if any(key in item for item in walk(data)
           for key in ('meta','metadata','header','footer','pageProductCount',
                       'totalProductCount','currentPage','queryId','algoliaQueryID')):
        classes.append('Metadata')
    return classes or ['Metadata']

def _safe_display_text(value,limit=120):
    text=' '.join(str(value).split())
    text=re.sub(r'(?i)AIza[0-9A-Za-z_-]{20,}|Bearer\s+\S+','[redacted]',text)
    text=re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}','[redacted email]',text)
    text=re.sub(r'\b(?:\+?\d[\d\s().-]{8,}\d)\b','[redacted number]',text)
    return text[:limit]

def _safe_api_path(url):
    path=urlsplit(url).path or '/'
    path=re.sub(r'(?i)AIza[0-9A-Za-z_-]{20,}|Bearer\s+\S+','[redacted]',path)
    path=re.sub(r'(?i)/[^/]*(?:token|api[_-]?key|auth|secret|signature)[^/]*(?:/[^/]*)?(?=/|$)',
        '/[redacted]',path)
    return path[:200]

def summarize_candidate(candidate):
    data=candidate.get('data')
    product_items=_candidate_product_items(data) if data is not None else []
    summary=(f"Request {candidate['number']}: {candidate['method']} {candidate['path']} · "
        f"HTTP {candidate['status'] if candidate['status'] is not None else 'unknown'} · "
        f"{', '.join(candidate['classes'])} · Actual products: {len(product_items)} · "
        f"Validated for 'protein bar': {'yes' if candidate.get('valid_listing') else 'no'} · "
        f"Query replayable: {'yes' if candidate.get('replayable') else 'no'}")
    if product_items:
        examples=[]
        for _,product_response,product in product_items[:3]:
            name=_safe_display_text(_product_name(product) or '(name unavailable)')
            price,unit=_extract_price([product_response,product])
            price_text='unavailable' if price is None else str(price)
            examples.append(f'{name} (price: {price_text}; {unit})')
        summary+='\n  First products: '+'; '.join(examples)
    if candidate.get('validation_reasons'):
        summary+='\n  Validation: '+'; '.join(candidate['validation_reasons'])
    if candidate.get('validation_warnings'):
        summary+='\n  Data warnings: '+'; '.join(candidate['validation_warnings'])
    return summary

def _product_records(data):
    records=[]
    for item,response,product in _candidate_product_items(data):
        roots=[product,response,item]
        price,price_unit=_extract_price([product,response])
        price_source,_,_=_first_field([product,response],(
            'sellingPrice','selling_price','discountedSellingPrice','finalPrice',
            'sellingPriceInPaise','selling_price_in_paise','price'
        ))
        quantity_key,quantity,_=_first_field([product,response],(
            'availableQuantity','available_quantity','unitsAvailable','quantity','stockQuantity'
        ))
        stock=_product_boolean(roots,('inStock','in_stock','isInStock'))
        if stock is None:
            out_of_stock=_product_boolean(roots,('outOfStock','out_of_stock','isOutOfStock'))
            if out_of_stock is not None: stock=not out_of_stock
        sponsored,sponsored_basis=_product_sponsored_status(roots)
        records.append({
            'name':_product_name(product),
            'brand':_product_brand(product),
            'price':price,
            'price_unit':price_unit,
            'price_source':price_source,
            'sponsored':sponsored,
            'sponsored_basis':sponsored_basis,
            'in_stock':stock,
            'quantity':quantity if quantity_key else None,
            'store_id':_product_store_id(roots,data),
            'position':item.get('position') if type(item.get('position')) is int else None
        })
    return records

def _submission_price(record):
    price=record.get('price')
    if price is None:
        return ''
    if str(record.get('price_unit','')).startswith('INR ('):
        return f'{price:.2f}'
    if record.get('price_source')=='sellingPrice' and type(price) is int and price>=0:
        return f'{price/100:.2f}'
    return ''

def _submission_position(record):
    position=record.get('position')
    return position+1 if type(position) is int and position>=0 else ''

def _submission_boolean(value):
    if value is True:
        return 'true'
    if value is False:
        return 'false'
    return ''

def _submission_sponsored(record):
    if record.get('sponsored_basis')=='productCardTags' and record.get('sponsored') is True:
        return 'yes'
    if record.get('sponsored_basis') not in ('isSponsored','sponsored','is_sponsored'):
        return ''
    value=record.get('sponsored')
    if type(value) is not bool: return ''
    return 'yes' if value else 'no'

def _relevant_to_keyword(records,keyword):
    terms=re.findall(r'[a-z0-9]+',keyword.lower())
    return any(terms and all(term in re.findall(r'[a-z0-9]+',(record.get('name') or '').lower())
        for term in terms) for record in records)

def diagnose_product_search(data,keyword):
    candidates=_candidate_product_items(data) if isinstance(data,(dict,list)) else []
    records=_product_records(data) if isinstance(data,(dict,list)) else []
    relevant=[record for record in records if _relevant_to_keyword([record],keyword)]
    qualified=[record for record in relevant if record.get('brand')
        and record.get('price') is not None and record.get('store_id')]
    reasons=[]
    if not candidates:
        reasons.append('no productResponse.product name records found')
    if candidates and not relevant:
        reasons.append(f'no product names match all search terms for {keyword!r}')
    for field,label in (('brand','brand'),('price','numeric price'),('store_id','store ID')):
        missing=sum(not record.get(field) for record in relevant)
        if relevant and missing:
            reasons.append(f'{label} missing or unsupported for {missing}/{len(relevant)} relevant products')
    warnings=[]
    for field,label in (('sponsored','sponsored status'),('in_stock','stock status'),('quantity','available quantity')):
        missing=sum(record.get(field) is None for record in relevant)
        if missing:
            warnings.append(f'{label} unavailable for {missing}/{len(relevant)} relevant products')
    if any(record.get('price') is not None and 'unverified' in record['price_unit']
           for record in relevant):
        warnings.append('price units unverified; raw API amounts are retained without conversion')
    return {
        'valid':bool(qualified),
        'product_count':len(candidates),
        'relevant_count':len(relevant),
        'qualified_count':len(qualified),
        'reasons':reasons,
        'warnings':warnings
    }

def is_valid_product_search(data,keyword):
    return diagnose_product_search(data,keyword)['valid']

def search_result_path(index,keyword):
    base=VALIDATED_ROOT/f'{index}-{keyword}.json'
    if not base.exists(): return base
    version=2
    while True:
        candidate=VALIDATED_ROOT/f'{index}-{keyword}-v{version}.json'
        if not candidate.exists(): return candidate
        version+=1

def _completed_search_path(index,keyword):
    primary=VALIDATED_ROOT/f'{index}-{keyword}.json'
    candidates=[primary]
    candidates.extend(sorted(VALIDATED_ROOT.glob(f'{index}-{keyword}-v*.json')))
    candidates.append(ROOT/f'{index}-{keyword}.json')
    for path in candidates:
        if not path.is_file(): continue
        try:
            if is_valid_product_search(json.loads(path.read_bytes()),keyword):
                return path
        except (OSError,ValueError,TypeError):
            continue
    return None

def _save_validated_search(path,response_bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.tmp')
    try:
        with temporary.open('xb') as output:
            output.write(response_bytes)
        temporary.replace(path)
    finally:
        if temporary.exists(): temporary.unlink()
    path.with_suffix('.time').write_text(datetime.now(timezone.utc).isoformat())

def _pagination_directory(index,keyword):
    return VALIDATED_ROOT/f'{index}-{keyword}-pages'

def _pagination_page_path(index,keyword,page_number):
    return _pagination_directory(index,keyword)/f'page-{page_number:04d}.json'

def _checkpoint_path(index,keyword):
    return _pagination_directory(index,keyword)/'checkpoint.json'

def _rate_limit_pause_path():
    return VALIDATED_ROOT/'rate-limit-pause.json'

def _write_rate_limit_pause(state):
    path=_rate_limit_pause_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+str(time.time_ns())+'.tmp')
    try:
        temporary.write_text(json.dumps(state,indent=2,sort_keys=True),encoding='utf-8')
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()

def acknowledge_rate_limit():
    path=_rate_limit_pause_path()
    if not path.is_file():
        print('No unresolved manual rate-limit hold is recorded.')
        return
    try:
        state=json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):
        print('Rate-limit hold is unreadable; collection remains blocked.')
        return
    if not isinstance(state,dict) or state.get('status')!='manual_hold':
        print('No unresolved manual rate-limit hold is recorded.')
        return
    try:
        confirmation=input(
            'Confirm the platform Retry-After/cooldown has elapsed. '
            'Type ACKNOWLEDGE to release the manual hold: ').strip()
    except EOFError:
        print('Manual rate-limit hold remains active.')
        return
    if confirmation!='ACKNOWLEDGE':
        print('Manual rate-limit hold remains active.')
        return
    state['status']='acknowledged'
    state['acknowledged_at_utc']=datetime.now(timezone.utc).isoformat()
    _write_rate_limit_pause(state)
    print('Manual rate-limit hold acknowledged. Any active per-search Retry-After checkpoint still applies.')

def _write_search_checkpoint(index,keyword,entries,status,retry_after=None,retry_source=None):
    directory=_pagination_directory(index,keyword)
    directory.mkdir(parents=True,exist_ok=True)
    last_data=entries[-1][0] if entries else {}
    next_page=last_data.get('nextPageParams',{})
    checkpoint={
        'location_index':index,
        'keyword':keyword,
        'status':status,
        'saved_page_count':len(entries),
        'collected_product_count':sum(
            len(_candidate_product_items(data)) for data,_ in entries),
        'last_saved_page':last_data.get('currentPage'),
        'next_page_number':next_page.get('pageNumber') if isinstance(next_page,dict) else None,
        'retry_after_utc':retry_after,
        'retry_source':retry_source,
        'retry_eligible':status not in (
            'rate_limited','validation_failed','access_restricted',
            'completion_unverified','invalid_continuation'),
        'updated_at_utc':datetime.now(timezone.utc).isoformat()
    }
    path=_checkpoint_path(index,keyword)
    temporary=path.with_name(path.name+'.'+str(time.time_ns())+'.tmp')
    try:
        temporary.write_text(json.dumps(checkpoint,sort_keys=True),encoding='utf-8')
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return checkpoint

def _load_search_checkpoint(index,keyword):
    path=_checkpoint_path(index,keyword)
    if not path.is_file():
        return None
    data=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or data.get('location_index')!=index or data.get('keyword')!=keyword:
        raise ValueError('checkpoint identity does not match the search')
    return data

def _parse_retry_after(value,now=None):
    now=now or datetime.now(timezone.utc)
    if not value:
        return (now+timedelta(seconds=RATE_LIMIT_FALLBACK_SECONDS)).isoformat(), 'fallback'
    try:
        seconds=float(value.strip())
        if math.isfinite(seconds) and seconds>=0:
            wait=max(seconds,RATE_LIMIT_MINIMUM_SECONDS)
            return (now+timedelta(seconds=wait)).isoformat(), 'delta-seconds'
    except (AttributeError,TypeError,ValueError):
        pass
    try:
        retry_at=parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at=retry_at.replace(tzinfo=timezone.utc)
        retry_at=retry_at.astimezone(timezone.utc)
        retry_at=max(retry_at,now+timedelta(seconds=RATE_LIMIT_MINIMUM_SECONDS))
        return retry_at.isoformat(), 'http-date'
    except (TypeError,ValueError,OverflowError):
        return (now+timedelta(seconds=RATE_LIMIT_FALLBACK_SECONDS)).isoformat(), 'fallback'

def _checkpoint_retry_block(index,keyword,now=None):
    checkpoint=_load_search_checkpoint(index,keyword)
    if not checkpoint:
        return None
    if checkpoint.get('status')=='access_restricted':
        return 'manual review required after access denial or challenge'
    if checkpoint.get('status')!='rate_limited':
        return None
    retry_after=checkpoint.get('retry_after_utc')
    try:
        retry_time=datetime.fromisoformat(retry_after)
        if retry_time.tzinfo is None:
            retry_time=retry_time.replace(tzinfo=timezone.utc)
        retry_time=retry_time.astimezone(timezone.utc)
    except (TypeError,ValueError):
        return 'retry eligibility is unknown; inspect the checkpoint before resuming'
    if retry_time>(now or datetime.now(timezone.utc)):
        return retry_time.isoformat()
    return None

def _rejected_page_paths(index,keyword,page_number):
    rejected=_pagination_directory(index,keyword)/'rejected'
    rejected.mkdir(parents=True,exist_ok=True)
    suffix=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    stem=f'page-{page_number:04d}-{suffix}'
    return rejected/(stem+'.body'),rejected/(stem+'.diagnostic.json')

def _save_rejected_page(index,keyword,page_number,response_bytes,diagnostics):
    raw_path,diagnostic_path=_rejected_page_paths(index,keyword,page_number)
    sanitized=json.dumps(
        _sanitize_validation_diagnostics(diagnostics),indent=2,sort_keys=True)
    for path,content in ((raw_path,response_bytes),(diagnostic_path,sanitized.encode('utf-8'))):
        temporary=path.with_name(path.name+'.tmp')
        try:
            with temporary.open('xb') as output:
                output.write(content)
            temporary.replace(path)
        finally:
            if temporary.exists():
                temporary.unlink()
    return raw_path,diagnostic_path

def _saved_retry_block(index,keywords,now=None):
    blocked=[]
    for keyword in keywords:
        retry_block=_checkpoint_retry_block(index,keyword,now)
        if retry_block:
            blocked.append((keyword,retry_block))
    return blocked

def _all_saved_retry_blocks(now=None):
    blocked=[]
    pause_path=_rate_limit_pause_path()
    if pause_path.is_file():
        try:
            pause=json.loads(pause_path.read_text(encoding='utf-8'))
        except (OSError,ValueError):
            return [('all searches','rate-limit hold is unreadable; manual review required')]
        if isinstance(pause,dict) and pause.get('status')=='manual_hold':
            return [('all searches','the previous HTTP 429 has no saved Retry-After; manual clearance required')]
    for index in range(len(AREAS)):
        for keyword in KEYS:
            retry_block=_checkpoint_retry_block(index,keyword,now)
            if retry_block:
                blocked.append((AREAS[index],keyword,retry_block))
    return blocked

def diagnose_product_page(data,page_number,require_page_number=False):
    if not isinstance(data,dict):
        return {'valid':False,'classification':'invalid response','reasons':['response is not a JSON object']}
    if _contains_autocomplete(data):
        return {'valid':False,'classification':'invalid response','reasons':['autocomplete content is not a product page']}
    if any(key.lower() in ('error','errors','exception') for node in walk(data) for key in node):
        return {'valid':False,'classification':'invalid response','reasons':['error fields are present']}

    reasons=[]
    current=data.get('currentPage')
    if current is None:
        if require_page_number:
            reasons.append('currentPage is missing')
    elif type(current) is not int or current!=page_number:
        reasons.append('currentPage does not match the requested page')

    count=data.get('pageProductCount')
    if type(count) is not int or count<0:
        reasons.append('pageProductCount is missing or not a non-negative integer')
    total=data.get('totalProductCount')
    if type(total) is not int or total<0:
        reasons.append('totalProductCount is missing or not a non-negative integer')
    ended=data.get('hasReachedEnd')
    if type(ended) is not bool:
        reasons.append('hasReachedEnd is missing or not a boolean')

    items=_candidate_product_items(data)
    if type(count) is int and count!=len(items):
        reasons.append('pageProductCount does not match named product records')
    if type(total) is int and type(count) is int and count>total:
        reasons.append('pageProductCount exceeds totalProductCount')

    positions=[item.get('position') for item,_,_ in items]
    if any(type(position) is not int or position<0 for position in positions):
        reasons.append('one or more product positions are missing or invalid')
    elif any(left>=right for left,right in zip(positions,positions[1:])):
        reasons.append('product positions are not strictly increasing')

    if not items and not reasons:
        if count==0 and ended is True:
            return {'valid':True,'classification':'empty final page','reasons':[]}
        reasons.append('empty page is not explicitly marked as final with zero products')
    elif items and ended is False:
        next_params=data.get('nextPageParams')
        try:
            next_page=_next_page_params(data)
        except ValueError:
            next_page=None
        if not isinstance(next_params,dict) or next_page is None:
            reasons.append('non-final page has no valid sequential nextPageParams')

    return {
        'valid':not reasons,
        'classification':'product page' if not reasons else 'invalid response',
        'reasons':reasons
    }

def _valid_product_page(data,page_number,require_page_number=False):
    return diagnose_product_page(data,page_number,require_page_number)['valid']

def _sanitize_validation_diagnostics(diagnostics):
    return {
        'valid':bool(diagnostics.get('valid')),
        'classification':str(diagnostics.get('classification','invalid response')),
        'reasons':[str(reason) for reason in diagnostics.get('reasons',[])],
    }

def _saved_search_page_entries(index,keyword):
    first_path=_completed_search_path(index,keyword)
    if first_path is None:
        directory=_pagination_directory(index,keyword)
        if directory.exists() and any(directory.iterdir()):
            raise ValueError(f'Orphaned pagination pages exist without a valid first page for {keyword}')
        return []
    first=json.loads(first_path.read_bytes())
    if not is_valid_product_search(first,keyword):
        raise ValueError(f'Invalid saved first page for {keyword}')
    current=first.get('currentPage')
    if current is not None and (type(current) is not int or current!=0):
        raise ValueError(f'Saved first page has unexpected currentPage for {keyword}')
    if not _valid_product_page(first,0):
        raise ValueError(f'Saved first page has invalid product positions for {keyword}')
    entries=[(first,first_path)]
    directory=_pagination_directory(index,keyword)
    if not directory.exists():
        return entries
    for path in sorted(directory.glob('page-*.json')):
        match=re.fullmatch(r'page-(\d+)\.json',path.name)
        if not match:
            raise ValueError(f'Unexpected pagination filename: {path.name}')
        page_number=int(match.group(1))
        if page_number!=len(entries):
            raise ValueError(f'Pagination gap or duplicate before page {page_number} for {keyword}')
        data=json.loads(path.read_bytes())
        diagnostics=diagnose_product_page(data,page_number,require_page_number=True)
        if not diagnostics['valid']:
            reason='; '.join(diagnostics['reasons'])
            raise ValueError(f'Invalid saved page {page_number} for {keyword}: {reason}')
        entries.append((data,path))
    return entries

def _search_completion_status(entries):
    if not entries:
        return 'no_saved_pages'
    last=entries[-1][0]
    raw_next_params=last.get('nextPageParams')
    if raw_next_params is not None and not isinstance(raw_next_params,dict):
        return 'invalid_continuation'
    try:
        next_params=_next_page_params(last) if raw_next_params else None
    except ValueError:
        return 'invalid_continuation'
    if next_params:
        if last.get('hasReachedEnd') is True:
            return 'end_flag_conflicts_with_continuation'
        return 'continuation_available'
    observed=sum(len(_candidate_product_items(data)) for data,_ in entries)
    total=last.get('totalProductCount')
    if last.get('hasReachedEnd') is True:
        return 'confirmed_complete' if type(total) is int and observed==total else 'end_flag_total_mismatch'
    if last.get('hasReachedEnd') is False:
        return 'incomplete_without_continuation'
    if type(total) is int and observed==total:
        return 'count_reached_without_end_flag'
    return 'unknown_without_end_or_continuation'

def _search_pages_complete(entries):
    return _search_completion_status(entries)=='confirmed_complete'

def _next_page_params(data):
    params=data.get('nextPageParams')
    if not isinstance(params,dict) or not params:
        return None
    current=data.get('currentPage',0)
    page_number=params.get('pageNumber')
    if type(current) is not int or type(page_number) is not int or page_number!=current+1:
        raise ValueError('Pagination pageNumber is missing or not sequential')
    if any(not isinstance(key,str) or type(value) not in (str,int,float,bool,type(None))
           for key,value in params.items()):
        raise ValueError('Unsupported pagination parameter shape')
    return dict(params)

def _page_request_payload(method,body,params,keyword,next_params=None):
    request_body=replace(deepcopy(body),keyword) if body is not None else None
    request_params=replace(deepcopy(params or {}),keyword)
    if not next_params:
        return request_body,request_params
    keys=set(next_params)
    query_match=keys.intersection(request_params)
    body_matches=(
        [node for node in _nested_dicts(request_body) if keys.intersection(node)]
        if isinstance(request_body,dict) else []
    )
    if method.upper()=='GET':
        request_params.update(next_params)
        return request_body,request_params
    if query_match and body_matches:
        raise ValueError('Pagination fields are ambiguous between query and body')
    if query_match:
        request_params.update(next_params)
        return request_body,request_params
    if isinstance(request_body,dict):
        if len(body_matches)>1:
            raise ValueError('Pagination fields are ambiguous in the captured request')
        (body_matches[0] if body_matches else request_body).update(next_params)
    else:
        request_params.update(next_params)
    return request_body,request_params

def _request_search_page(client,method,url,headers,body,params,keyword,next_params=None):
    request_body,request_params=_page_request_payload(
        method,body,params,keyword,next_params)
    kwargs={'params':request_params}
    if request_body is not None:
        kwargs['json']=request_body
    for attempt in range(PAGE_REQUEST_ATTEMPTS):
        time.sleep(PAGE_REQUEST_INTERVAL_SECONDS if attempt==0 else 2**(attempt-1))
        try:
            response=client.request(method,url,headers=headers,**kwargs)
        except (httpx.TimeoutException,httpx.NetworkError):
            if attempt+1==PAGE_REQUEST_ATTEMPTS:
                raise
            continue
        if response.status_code in (401,403):
            raise AccessRestrictedError(
                f'HTTP {response.status_code} access denial',response.status_code)
        if response.status_code==429:
            retry_after,retry_source=_parse_retry_after(
                response.headers.get('Retry-After'))
            raise AccessRestrictedError(
                'HTTP 429 rate limit',429,retry_after,retry_source)
        challenge=_response_access_challenge(response)
        if challenge:
            raise AccessRestrictedError(
                f'possible access challenge ({challenge})',response.status_code)
        if response.status_code>=500 and attempt+1<PAGE_REQUEST_ATTEMPTS:
            continue
        response.raise_for_status()
        try:
            data=response.json()
        except ValueError:
            data=None
        return data,response.content
    raise RuntimeError('Search request exhausted retry attempts')

def _save_pagination_page(path,response_bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        raise FileExistsError(f'Pagination page already exists: {path.name}')
    temporary=path.with_name(path.name+'.tmp')
    try:
        with temporary.open('xb') as output:
            output.write(response_bytes)
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()
    path.with_suffix('.time').write_text(datetime.now(timezone.utc).isoformat())

def _continue_paginated_search(client,index,keyword,method,url,headers,body,params,entries):
    _write_search_checkpoint(index,keyword,entries,'in_progress')
    while entries and not _search_pages_complete(entries):
        current_data=entries[-1][0]
        if _search_completion_status(entries)=='end_flag_conflicts_with_continuation':
            print(f'{AREAS[index]} / {keyword}: contradictory end and next-page signals. Review required.')
            _write_search_checkpoint(index,keyword,entries,'completion_unverified')
            return False
        try:
            page_params=_next_page_params(current_data)
        except ValueError as exc:
            print(f'{AREAS[index]} / {keyword}: pagination stopped; {exc}.')
            _write_search_checkpoint(index,keyword,entries,'invalid_continuation')
            return False
        if page_params is None:
            status=_search_completion_status(entries)
            print(f'{AREAS[index]} / {keyword}: pagination remains unverified '
                f'({status}); no next page is available and saved pages are retained.')
            _write_search_checkpoint(index,keyword,entries,'completion_unverified')
            return False
        page_number=page_params['pageNumber']
        path=_pagination_page_path(index,keyword,page_number)
        if path.exists():
            try:
                saved=json.loads(path.read_bytes())
            except (OSError,ValueError) as exc:
                print(f'{AREAS[index]} / {keyword}: cannot resume saved page {page_number} ({type(exc).__name__}).')
                return False
            diagnostics=diagnose_product_page(saved,page_number,require_page_number=True)
            if not diagnostics['valid']:
                print(f'{AREAS[index]} / {keyword}: saved page {page_number} rejected: '
                    f'{"; ".join(diagnostics["reasons"])}. Existing file preserved.')
                _write_search_checkpoint(index,keyword,entries,'validation_failed')
                return False
            entries.append((saved,path))
            _write_search_checkpoint(index,keyword,entries,'in_progress')
            continue
        _write_search_checkpoint(index,keyword,entries,'requesting_page')
        try:
            data,response_bytes=_request_search_page(
                client,method,url,headers,body,params,keyword,page_params)
        except AccessRestrictedError as exc:
            if exc.status_code==429:
                _write_search_checkpoint(
                    index,keyword,entries,'rate_limited',exc.retry_after,exc.retry_source)
            else:
                _write_search_checkpoint(index,keyword,entries,'access_restricted')
            raise
        except KeyboardInterrupt:
            _write_search_checkpoint(index,keyword,entries,'interrupted')
            raise
        except AccessRestrictedError:
            raise
        except (httpx.TimeoutException,httpx.NetworkError) as exc:
            print(f'{AREAS[index]} / {keyword}: page {page_number} stopped after bounded network retries ({type(exc).__name__}).')
            _write_search_checkpoint(index,keyword,entries,'network_retry_eligible')
            return False
        except httpx.HTTPStatusError:
            raise
        except ValueError:
            raise
        diagnostics=diagnose_product_page(data,page_number,require_page_number=True)
        if not diagnostics['valid']:
            _write_search_checkpoint(index,keyword,entries,'validation_failed')
            _save_rejected_page(index,keyword,page_number,response_bytes,diagnostics)
            print(f'{AREAS[index]} / {keyword}: page {page_number} rejected '
                f'({diagnostics["classification"]}); reasons: '
                f'{"; ".join(diagnostics["reasons"])}. Response and sanitized diagnostics saved for review.')
            return False
        _save_pagination_page(path,response_bytes)
        entries.append((data,path))
        _write_search_checkpoint(index,keyword,entries,'in_progress')
        print(f'{AREAS[index]} / {keyword}: saved {diagnostics["classification"]} '
            f'{page_number} with {len(_candidate_product_items(data))} products.')
    complete=bool(entries) and _search_completion_status(entries)=='confirmed_complete'
    if complete:
        _write_search_checkpoint(index,keyword,entries,'complete')
    return complete

def _records_from_page_entries(entries):
    records=[]
    global_offset=0
    for page_number,(data,path) in enumerate(entries):
        page_records=_product_records(data)
        # A page-local rank reset applies to the entire page.
        offset=global_offset if page_number and page_records and page_records[0].get('position')==0 else 0
        for record in page_records:
            position=record.get('position')
            if offset and type(position) is int:
                record['position']=global_offset+position
            record['_crawled_at']=(
                path.with_suffix('.time').read_text(encoding='utf-8').strip()
                if path.with_suffix('.time').is_file() else ''
            )
        positions=[record.get('position') for record in page_records
            if type(record.get('position')) is int]
        global_offset=max(global_offset+len(page_records),
            max(positions)+1 if positions else global_offset)
        records.extend(page_records)
    return records

def _can_resume(entries):
    return not entries or _search_completion_status(entries)=='continuation_available'

def _collect():
    from playwright.sync_api import Error as PlaywrightError,sync_playwright
    ROOT.mkdir(exist_ok=True)
    VALIDATED_ROOT.mkdir(exist_ok=True)
    blocked=_all_saved_retry_blocks()
    if blocked:
        if len(blocked[0])==2:
            scope,retry=blocked[0]
            print(f'Collection paused ({scope}: {retry}); no requests sent.')
        else:
            area,keyword,retry=blocked[0]
            print(f'{area} / {keyword}: collection paused ({retry}); no requests sent.')
        return
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=False)
        page=browser.new_page()
        for i,area in enumerate(AREAS):
            pending=[]
            try:
                for word in KEYS:
                    entries=_saved_search_page_entries(i,word)
                    if _can_resume(entries):
                        pending.append(word)
                    elif not _search_pages_complete(entries):
                        print(f'{area} / {word}: unresolved pagination; offline review required.')
            except (OSError,ValueError,TypeError) as exc:
                print(f'{area}: cannot safely resume saved pagination ({type(exc).__name__}); no requests sent.')
                return
            if not pending:
                print(f'{area}: no resumable searches; skipping.')
                continue
            blocked=_saved_retry_block(i,pending)
            if blocked:
                keyword,retry=blocked[0]
                print(f'{area} / {keyword}: collection paused until {retry}; no requests sent.')
                return
            navigation,status=navigate_with_retries(page)
            if navigation=='restricted':
                print(f'Navigation stopped on access restriction (HTTP {status}).')
                wait_for_inspection()
                return
            if navigation=='manual':
                navigation=manual_navigation(page,area)
                if navigation=='restricted':
                    print('Navigation stopped on access restriction or challenge.')
                    wait_for_inspection()
                    return
                if navigation!='ready':
                    print('Manual navigation did not reach the approved Zepto site; stopping collection.')
                    wait_for_inspection()
                    return
            input(f'Set and verify {area} in browser. Press Enter here BEFORE searching. ')
            candidates=[]
            def record_response(response):
                req=response.request
                u=urlsplit(response.url)
                if u.scheme!='https' or not _allowed_zepto_url(response.url): return
                if req.resource_type not in ('xhr','fetch') or req.method not in ('POST','GET'): return
                try:
                    body_bytes=response.body()
                    data=json.loads(body_bytes)
                    parse_error=False
                except (PlaywrightError,ValueError,TypeError):
                    body_bytes=b''
                    data=None
                    parse_error=True
                status=response.status
                classes=classify_candidate(status,data,parse_error)
                try: request_body=json.loads(req.post_data) if req.post_data else None
                except (PlaywrightError,ValueError,TypeError): request_body=None
                request_params=dict(parse_qsl(u.query))
                replayable=_replayable_query(request_body,request_params,'protein bar')
                restricted=status in (401,403,429) or bool(body_bytes and _body_access_challenge(body_bytes))
                validation=diagnose_product_search(data,'protein bar') if not parse_error else {
                    'valid':False,'reasons':['response body is not valid JSON'],'warnings':[]
                }
                candidates.append({
                    'number':len(candidates)+1,
                    'request':req,
                    'request_body':request_body,
                    'request_params':request_params,
                    'method':req.method,
                    'path':_safe_api_path(response.url),
                    'status':status,
                    'data':data,
                    'body':body_bytes,
                    'classes':classes,
                    'valid_listing':status==200 and not restricted and validation['valid'],
                    'replayable':replayable,
                    'restricted':restricted,
                    'validation_reasons':validation['reasons'],
                    'validation_warnings':validation['warnings']
                })
            page.on('response',record_response)
            try:
                input('Search for protein bar in the browser. After results appear press Enter here. ')
                page.wait_for_timeout(700)
            finally:
                page.remove_listener('response',record_response)
            if not candidates:
                print('No Zepto API responses were captured. Check the browser search and site access.')
                continue
            for candidate in candidates:
                print(summarize_candidate(candidate))
            if any(candidate['restricted'] for candidate in candidates):
                print('Collection stopped after an access denial, rate limit, or possible challenge; no replay requests will be sent.')
                wait_for_inspection()
                return
            eligible={candidate['number']:candidate for candidate in candidates
                if candidate['valid_listing'] and candidate['replayable']}
            if not eligible:
                print('No actual relevant product listing response was validated. Autocomplete-only responses are rejected; '
                    'bulk collection will not start.')
                wait_for_inspection()
                return
            try:
                selection=input('Select a request number marked validated for protein bar, or Enter to stop: ').strip()
                candidate=eligible.get(int(selection)) if selection else None
            except ValueError:
                candidate=None
            if not candidate:
                print('No validated, replayable product listing was selected; collection stopped before bulk requests.')
                return
            req=candidate['request']
            body=candidate['request_body']
            params=candidate['request_params']
            headers={k:v for k,v in req.all_headers().items() if k.lower() not in ('host','content-length','connection','accept-encoding') and not k.startswith(':')}
            try:
                with httpx.Client(timeout=20) as client:
                    for word in pending:
                        try:
                            entries=_saved_search_page_entries(i,word)
                        except (OSError,ValueError,TypeError) as exc:
                            print(f'{area} / {word}: cannot safely resume saved pages ({type(exc).__name__}); stopping this locality.')
                            return
                        if _search_pages_complete(entries):
                            print(f'{area} / {word}: already complete; skipping.')
                            continue
                        checkpoint=_load_search_checkpoint(i,word)
                        if checkpoint and checkpoint.get('status')=='validation_failed':
                            try:
                                retry=input(
                                    f'{area} / {word} has a saved validation failure. '
                                    'Review its sanitized diagnostic before retrying? Type RETRY to continue: ').strip()
                            except EOFError:
                                print('Validation failure remains paused for offline review.')
                                return
                            if retry!='RETRY':
                                print('Collection paused; rejected page and checkpoint preserved.')
                                return
                            _write_search_checkpoint(i,word,entries,'in_progress')
                        if not entries:
                            if word=='protein bar':
                                if not _valid_product_page(candidate['data'],0):
                                    print(f'{area} / protein bar: listing lacks validated source positions; cannot paginate safely.')
                                    continue
                                path=search_result_path(i,word)
                                _save_validated_search(path,candidate['body'])
                                entries=[(candidate['data'],path)]
                                _write_search_checkpoint(i,word,entries,'in_progress')
                                print(f'{area} / protein bar: validated first page saved for resume.')
                            else:
                                _write_search_checkpoint(i,word,entries,'requesting_page')
                                try:
                                    data,response_bytes=_request_search_page(
                                        client,req.method,req.url.split('?')[0],headers,
                                        body,params,word)
                                except AccessRestrictedError as exc:
                                    if exc.status_code==429:
                                        _write_search_checkpoint(
                                            i,word,entries,'rate_limited',
                                            exc.retry_after,exc.retry_source)
                                    else:
                                        _write_search_checkpoint(
                                            i,word,entries,'access_restricted')
                                    raise
                                except KeyboardInterrupt:
                                    _write_search_checkpoint(i,word,entries,'interrupted')
                                    raise
                                except (httpx.TimeoutException,httpx.NetworkError) as exc:
                                    print(f'{area} / {word}: first page stopped after bounded network retries ({type(exc).__name__}).')
                                    _write_search_checkpoint(i,word,entries,'network_retry_eligible')
                                    continue
                                if not is_valid_product_search(data,word):
                                    print(f'{area} / {word}: response was not a relevant validated product listing; '
                                        'preserved review data was not replaced.')
                                    continue
                                if not _valid_product_page(data,0):
                                    print(f'{area} / {word}: first page lacks validated source positions; no page was saved.')
                                    continue
                                path=search_result_path(i,word)
                                _save_validated_search(path,response_bytes)
                                entries=[(data,path)]
                                _write_search_checkpoint(i,word,entries,'in_progress')
                                print(f'{area} / {word}: validated first page saved for resume.')
                        complete=_continue_paginated_search(
                            client,i,word,req.method,req.url.split('?')[0],
                            headers,body,params,entries)
                        if not complete:
                            print(f'{area} / {word}: stopped at its last validated checkpoint; '
                                'no later searches were requested.')
                            return
            except AccessRestrictedError as exc:
                if exc.status_code==429:
                    print(f'Collection stopped after HTTP 429. Retry eligibility is persisted until '
                        f'{exc.retry_after or "unknown; inspect the checkpoint"}; no more requests will be sent.')
                else:
                    print(f'Collection stopped: {exc}. No more requests will be sent.')
                wait_for_inspection()
                return
            except httpx.HTTPStatusError as exc:
                status=exc.response.status_code
                print(f'Collection stopped after an unexpected HTTP {status} response; no further requests will be sent.')
                return
            except (OSError,ValueError,TypeError) as exc:
                print(f'Collection stopped after an invalid or unavailable response ({type(exc).__name__}); no further requests will be sent.')
                return
        browser.close()

def collect():
    try:
        _collect()
    except KeyboardInterrupt:
        print('Collection interrupted. Saved pages and checkpoints are preserved; resume when ready.')

def _export_to(filename,submission=False):
    out=[]
    for i,area in enumerate(AREAS):
        for word in KEYS:
            path=_completed_search_path(i,word)
            if not path:
                print('No validated product search response for',area,'/',word);continue
            try:
                entries=_saved_search_page_entries(i,word)
            except (OSError,ValueError,TypeError) as exc:
                print(f'Cannot export {area} / {word}: saved pages are invalid ({type(exc).__name__}).')
                return
            rows=[]
            for record in _records_from_page_entries(entries):
                name=record.get('name')
                if not name: continue
                brand=record.get('brand') or ''
                sponsored=record.get('sponsored')
                stock=record.get('in_stock')
                price=record.get('price')
                quantity=record.get('quantity')
                sponsored_value=(
                    _submission_sponsored(record) if submission
                    else _submission_boolean(sponsored)
                )
                rows.append([
                    area,word,_submission_position(record),name,brand,
                    sponsored_value,_submission_price(record),
                    _submission_boolean(stock),
                    '' if quantity is None else quantity,
                    record.get('store_id') or '',
                    record.get('_crawled_at','')
                ])
            if not rows: print('Needs schema review',path)
            out.extend(rows)
    if out:
        with open(filename,'w',newline='',encoding='utf-8-sig') as f:
            w=csv.writer(f);w.writerow(COLUMNS);w.writerows(out)
        print(len(out),'validated rows saved to',filename)
    else: print('No validated rows. No CSV produced.')

def export():
    _export_to('zepto_final.csv',submission=True)

def export_partial():
    _export_to('zepto_partial.csv')

def export_submission():
    _export_to('zepto_submission.csv',submission=True)

if __name__=='__main__':
    if sys.argv[1:]==['collect']: collect()
    elif sys.argv[1:]==['export']: export()
    elif sys.argv[1:]==['export-partial']: export_partial()
    elif sys.argv[1:]==['export-submission']: export_submission()
    elif sys.argv[1:]==['acknowledge-rate-limit']: acknowledge_rate_limit()
    else: print('python zepto.py collect | export | export-partial | export-submission | acknowledge-rate-limit')
