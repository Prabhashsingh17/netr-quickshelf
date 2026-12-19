import asyncio, csv, os, re, unittest, tempfile, json
from pathlib import Path
from unittest.mock import Mock, patch
import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app import app,measure,compare,DAYS,ask,interpret
from crawl import validate,connect
from zepto import replace
import crawl,run as launcher,zepto
KEY=('S_A','oats',DAYS[-1],1)
def page(brand='Peakfuel'):
    return dict(store_id='S_A',keyword='oats',day=DAYS[-1],page=1,total=1,has_next=False,
        results=[dict(position=1,product_id='p',brand=brand,title='Oats',price=10,mrp=12,in_stock=True,sponsored=False)])
class Checks(unittest.TestCase):
    def setUp(self):
        self.pages={KEY:page(),('S_A','bar',DAYS[-1],1):page('Other')}
        self.data=({'S_A':('Store','City',1,2)},{'oats':3,'bar':1},self.pages,{})
    def test_empty(self):
        x=page();x.update(total=0,results=[]);validate(x,KEY)
        del x['total']
        with self.assertRaises(ValueError): validate(x,KEY)
    def test_moved(self):
        with self.assertRaises(ValueError): validate(dict(page(),store_id='B'),KEY)
    def test_gap(self):
        with self.assertRaises(ValueError): validate(dict(page(),total=2),KEY)
    def test_weight(self):
        m=compare(self.data)
        self.assertEqual(m['current']['organic'],75)
        self.assertIsNone(m['prior']['organic'])
        self.assertIsNone(m['current']['ads'])
    def test_partial(self):
        self.pages[KEY]['total']=10
        m=measure(self.data,DAYS,'oats')
        self.assertEqual(m['organic'],100)
        self.assertIsNone(m['stock'])
    def test_replay(self):
        self.assertEqual(replace({'query':'protein bar','limit':5},'chips'),{'query':'chips','limit':5})
    def test_zepto_product_validation_and_resumable_paths(self):
        response={'storeId':'store-test','items':[{'productResponse':{
            'product':{'name':'Peakfuel Protein Bar','brand':'Peakfuel'},
            'sellingPrice':120,'inStock':True,'isSponsored':False}}]}
        suggestions={'pageProductCount':0,'totalProductCount':0,'layout':[{
            'widgetName':'AUTO_SUGGEST_SEARCH','data':{'resolver':{'data':{
                'items':[{'name':'Protein bar','type':'search_autosuggestion'}]}}}}]}
        self.assertTrue(zepto.is_valid_product_search(response,'protein bar'))
        self.assertFalse(zepto.is_valid_product_search(response,'paneer'))
        self.assertFalse(zepto.is_valid_product_search(suggestions,'protein bar'))
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                legacy=zepto.ROOT/'0-protein bar.json'
                legacy.write_text(json.dumps(suggestions),encoding='utf-8')
                legacy_bytes=legacy.read_bytes()
                self.assertIsNone(zepto._completed_search_path(0,'protein bar'))
                validated=zepto.search_result_path(0,'protein bar')
                validated.parent.mkdir(parents=True)
                existing_response=validated
                existing_response.write_text(json.dumps(suggestions),encoding='utf-8')
                existing_bytes=existing_response.read_bytes()
                validated=zepto.search_result_path(0,'protein bar')
                self.assertNotEqual(validated,existing_response)
                validated.write_text(json.dumps(response),encoding='utf-8')
                self.assertEqual(zepto._completed_search_path(0,'protein bar'),validated)
                self.assertEqual(existing_response.read_bytes(),existing_bytes)
                self.assertEqual(legacy.read_bytes(),legacy_bytes)
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_candidate_classification_and_summary(self):
        suggestions={'pageProductCount':0,'totalProductCount':0,'layout':[{
            'widgetName':'AUTO_SUGGEST_SEARCH','data':{'resolver':{'type':'auto_suggest',
                'data':{'items':[{'name':'Protein bar','type':'search_autosuggestion'}]}}}}]}
        self.assertIn('Autocomplete suggestions',zepto.classify_candidate(200,suggestions))
        self.assertNotIn('Actual product listings',zepto.classify_candidate(200,suggestions))
        self.assertIn('Metadata',zepto.classify_candidate(200,suggestions))

        products={'filters':[],'meta':{},'items':[
            {'storeId':'store-test','productResponse':{
                'product':{'name':f'Protein Bar {index}','brand':'Peakfuel'},
                'sellingPrice':100+index,'inStock':True,'isSponsored':False}}
            for index in range(1,4)]}
        classes=zepto.classify_candidate(200,products)
        self.assertIn('Actual product listings',classes)
        self.assertIn('Filters',classes)
        self.assertIn('Metadata',classes)
        summary=zepto.summarize_candidate({
            'number':4,'method':'GET',
            'path':zepto._safe_api_path('https://api.zepto.com/search?token=do-not-show'),
            'status':200,'data':products,'classes':classes,
            'valid_listing':True,'replayable':True,
            'headers':{'Authorization':'Bearer hidden-auth-token','Cookie':'session=hidden-cookie'}
        })
        self.assertIn('Request 4: GET /search · HTTP 200',summary)
        self.assertIn('Actual products: 3',summary)
        self.assertIn('Protein Bar 1 (price: 101; unverified raw API units)',summary)
        self.assertNotIn('do-not-show',summary)
        self.assertNotIn('hidden-auth-token',summary)
        self.assertNotIn('hidden-cookie',summary)
        safe_path=zepto._safe_api_path('https://api.zepto.com/token/secret-value')
        self.assertIn('[redacted]',safe_path)
        self.assertNotIn('secret-value',safe_path)
        self.assertTrue(zepto._replayable_query({'query':'protein bar'},{},'protein bar'))
        self.assertFalse(zepto._replayable_query({'query':'peanut butter'},{},'protein bar'))
        self.assertIn('Invalid or error response',zepto.classify_candidate(403,{}))
        self.assertEqual(zepto.classify_candidate(200,None,parse_error=True),
            ['Invalid or error response'])
    def test_zepto_nested_product_schema_and_verified_price_units(self):
        data={'layout':[{'widgetName':'PRODUCT_GRID','data':{'resolver':{'data':{
            'store':{'storeId':'store-test'},
            'items':[{'position':0,'index':0,'productResponse':{
                'product':{
                    'name':'RiteBite Max Protein 10g Protein Bar Choco Almond',
                    'brand':{'brandDetails':{'brandName':{'name':'RiteBite'}}},
                    'price':{'sellingPrice':7900},
                    'displayPrice':'₹79.00'
                },
                'inventory':{'availability':{'inStock':True}},
                'promotion':{'isSponsored':False}
            }}]
        }}}}]}
        records=zepto._product_records(data)
        self.assertEqual(len(records),1)
        self.assertEqual(records[0]['name'],'RiteBite Max Protein 10g Protein Bar Choco Almond')
        self.assertEqual(records[0]['brand'],'RiteBite')
        self.assertEqual(records[0]['price'],79.0)
        self.assertIn('paise conversion verified',records[0]['price_unit'])
        self.assertEqual(records[0]['position'],0)
        self.assertEqual(records[0]['store_id'],'store-test')
        self.assertIs(records[0]['sponsored'],False)
        self.assertIs(records[0]['in_stock'],True)
        self.assertIsNone(records[0]['quantity'])
        diagnostics=zepto.diagnose_product_search(data,'protein bar')
        self.assertTrue(diagnostics['valid'])
        self.assertEqual(diagnostics['product_count'],1)
        self.assertEqual(diagnostics['warnings'],[
            'available quantity unavailable for 1/1 relevant products'])

        unverified={'storeId':'store-test','items':[{'productResponse':{
            'product':{'name':'RiteBite Protein Bar','brand':{'name':'RiteBite'},
                'sellingPrice':7900},
        }}]}
        raw_record=zepto._product_records(unverified)[0]
        self.assertEqual(raw_record['price'],7900.0)
        self.assertEqual(raw_record['price_unit'],'unverified raw API units')
        self.assertIsNone(raw_record['sponsored'])
        self.assertIsNone(raw_record['in_stock'])
        self.assertIsNone(raw_record['quantity'])
        self.assertTrue(zepto.is_valid_product_search(unverified,'protein bar'))
        warnings=zepto.diagnose_product_search(unverified,'protein bar')['warnings']
        self.assertIn('sponsored status unavailable for 1/1 relevant products',warnings)
        self.assertIn('stock status unavailable for 1/1 relevant products',warnings)
        self.assertIn('available quantity unavailable for 1/1 relevant products',warnings)
        self.assertIn('price units unverified; raw API amounts are retained without conversion',warnings)
        mismatch={'storeId':'store-test','items':[{'productResponse':{
            'product':{'name':'RiteBite Protein Bar','brandName':'RiteBite',
                'sellingPrice':7900,'displayPrice':'₹79.50'},
            'isSponsored':False,'inStock':True
        }}]}
        mismatch_record=zepto._product_records(mismatch)[0]
        self.assertEqual(mismatch_record['price'],7900.0)
        self.assertIn('display price mismatch',mismatch_record['price_unit'])
    def test_zepto_final_export_uses_verified_api_price_and_source_rank(self):
        response={'items':[{
            'position':0,
            'productResponse':{
                'storeId':'store-test',
                'sellingPrice':7900,
                'outOfStock':False,
                'availableQuantity':16,
                'product':{'id':'product-test','name':'Protein Bar','brand':'RiteBite'},
                'productVariant':{'id':'variant-test'}
            }
        }]}
        record=zepto._product_records(response)[0]
        self.assertEqual(zepto._submission_price(record),'79.00')
        self.assertEqual(zepto._submission_position(record),1)
        self.assertEqual(zepto._submission_boolean(record['in_stock']),'true')
        self.assertEqual(record['quantity'],16)
        self.assertIsNone(record['sponsored'])
        self.assertEqual(zepto.COLUMNS,[
            'locality','keyword','position','product','brand','sponsored','price',
            'in stock','units available','store_id','crawled_at'
        ])

        record['price']=6300
        self.assertEqual(zepto._submission_price(record),'63.00')
        record['price_source']='price'
        self.assertEqual(zepto._submission_price(record),'')
    def test_zepto_flywheel_ad_flag_is_explicit_and_conflicts_stay_unknown(self):
        response={'items':[{
            'position':0,
            'productResponse':{
                'storeId':'store-test',
                'sellingPrice':7900,
                'product':{'name':'RiteBite protein bar','brand':'RiteBite'},
                'productVariant':{'meta':{'is_fly_wheel_ad':False}},
                'meta':{'is_fly_wheel_ad':False}
            }
        }]}
        record=zepto._product_records(response)[0]
        self.assertIs(record['sponsored'],False)
        self.assertEqual(record['sponsored_basis'],'is_fly_wheel_ad')

        response['items'][0]['productResponse']['meta']['is_fly_wheel_ad']=True
        conflicted=zepto._product_records(response)[0]
        self.assertIsNone(conflicted['sponsored'])
        self.assertEqual(conflicted['sponsored_basis'],'conflicting source flags')
    def test_zepto_submission_sponsorship_requires_general_ad_flag(self):
        self.assertEqual(zepto._submission_sponsored({
            'sponsored':True,'sponsored_basis':'isSponsored'
        }),'yes')
        self.assertEqual(zepto._submission_sponsored({
            'sponsored':False,'sponsored_basis':'sponsored'
        }),'no')
        self.assertEqual(zepto._submission_sponsored({
            'sponsored':False,'sponsored_basis':'is_fly_wheel_ad'
        }),'')
        self.assertEqual(zepto._submission_sponsored({
            'sponsored':None,'sponsored_basis':'conflicting source flags'
        }),'')
    def test_zepto_pagination_request_and_resume_preserve_global_positions(self):
        body={'search':{'query':'protein bar','pageNumber':0,'filterMode':0}}
        updated_body,updated_params=zepto._page_request_payload(
            'POST',body,{},'chips',{'pageNumber':1,'filterMode':1})
        self.assertEqual(updated_body['search'],{
            'query':'chips','pageNumber':1,'filterMode':1
        })
        self.assertEqual(updated_params,{})
        self.assertEqual(body['search']['query'],'protein bar')
        get_body,get_params=zepto._page_request_payload(
            'GET',None,{'query':'protein bar'},'chips',
            {'pageNumber':1,'filterMode':1})
        self.assertIsNone(get_body)
        self.assertEqual(get_params,{
            'query':'chips','pageNumber':1,'filterMode':1
        })

        def result_page(page_number,position,finished,next_page):
            return {
                'currentPage':page_number,
                'pageProductCount':1,
                'totalProductCount':2,
                'hasReachedEnd':finished,
                'nextPageParams':next_page,
                'items':[{
                    'position':position,
                    'productResponse':{
                        'storeId':'store-test',
                        'sellingPrice':7900,
                        'product':{
                            'id':f'product-{page_number}',
                            'name':f'RiteBite protein bar {page_number}',
                            'brand':'RiteBite'
                        },
                        'productVariant':{'id':f'variant-{page_number}'}
                    }
                }]
            }

        first=result_page(0,0,False,{'pageNumber':1,'filterMode':1})
        second=result_page(1,0,True,{})
        response=Mock(status_code=200,content=json.dumps(second).encode())
        response.json.return_value=second
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                first_path=zepto.search_result_path(0,'protein bar')
                zepto._save_validated_search(
                    first_path,json.dumps(first).encode())
                entries=zepto._saved_search_page_entries(0,'protein bar')
                self.assertFalse(zepto._search_pages_complete(entries))
                client=Mock()
                client.request.return_value=response
                with patch('zepto.time.sleep'):
                    complete=zepto._continue_paginated_search(
                        client,0,'protein bar','GET',
                        'https://api.zepto.com/search',{},None,
                        {'query':'protein bar'},entries)
                self.assertTrue(complete)
                self.assertEqual(client.request.call_count,1)
                self.assertEqual(client.request.call_args.kwargs['params'],{
                    'query':'protein bar','pageNumber':1,'filterMode':1
                })
                saved=zepto._saved_search_page_entries(0,'protein bar')
                records=zepto._records_from_page_entries(saved)
                self.assertEqual(
                    [zepto._submission_position(record) for record in records],
                    [1,2]
                )
                page_path=zepto._pagination_page_path(0,'protein bar',1)
                original_page=page_path.read_bytes()
                with self.assertRaises(FileExistsError):
                    zepto._save_pagination_page(page_path,b'{}')
                self.assertEqual(page_path.read_bytes(),original_page)
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_export_preserves_source_rank_gaps_and_repeated_rows(self):
        def result(position,product_id,name):
            return {
                'position':position,
                'productResponse':{
                    'storeId':'store-test',
                    'sellingPrice':7900,
                    'product':{'id':product_id,'name':name,'brand':'RiteBite'},
                    'productVariant':{'id':'variant-'+product_id}
                }
            }
        first={
            'currentPage':0,'pageProductCount':2,'totalProductCount':3,
            'hasReachedEnd':False,'nextPageParams':{'pageNumber':1,'filterMode':1},
            'items':[
                result(0,'same-product','Protein Bar'),
                result(2,'other-product','Protein Bar Other')
            ]
        }
        second={
            'currentPage':1,'pageProductCount':1,'totalProductCount':3,
            'hasReachedEnd':True,'nextPageParams':{},
            'items':[result(30,'same-product','Protein Bar')]
        }
        records=zepto._records_from_page_entries([
            (first,Path('first.json')),(second,Path('second.json'))])
        self.assertEqual(len(records),3)
        self.assertEqual(
            [zepto._submission_position(record) for record in records],
            [1,3,31])
        self.assertEqual([record['name'] for record in records].count('Protein Bar'),2)
    def test_zepto_pagination_stops_immediately_on_rate_limit(self):
        response=Mock(status_code=429,content=b'',headers={'Retry-After':'120'})
        first={
            'currentPage':0,'pageProductCount':1,'totalProductCount':2,
            'hasReachedEnd':False,'nextPageParams':{'pageNumber':1,'filterMode':1},
            'items':[{'position':0,'productResponse':{
                'storeId':'store-test','sellingPrice':7900,
                'product':{'name':'Protein Bar','brand':'RiteBite'}}}]
        }
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                first_path=zepto.search_result_path(0,'protein bar')
                zepto._save_validated_search(first_path,json.dumps(first).encode())
                entries=zepto._saved_search_page_entries(0,'protein bar')
                client=Mock()
                client.request.return_value=response
                with patch('zepto.time.sleep'):
                    with self.assertRaises(zepto.AccessRestrictedError) as caught:
                        zepto._continue_paginated_search(
                            client,0,'protein bar','GET',
                            'https://api.zepto.com/search',{},None,
                            {'query':'protein bar'},entries)
                self.assertEqual(client.request.call_count,1)
                self.assertEqual(caught.exception.status_code,429)
                checkpoint=zepto._load_search_checkpoint(0,'protein bar')
                self.assertEqual(checkpoint['status'],'rate_limited')
                self.assertEqual(checkpoint['retry_source'],'delta-seconds')
                self.assertFalse(checkpoint['retry_eligible'])
                self.assertIsNotNone(zepto._checkpoint_retry_block(
                    0,'protein bar'))
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
        retry_at,source=zepto._parse_retry_after(
            '120',zepto.datetime(2026,1,1,tzinfo=zepto.timezone.utc))
        self.assertEqual(source,'delta-seconds')
        self.assertEqual(retry_at,'2026-01-01T00:02:00+00:00')
        with self.assertRaises(ValueError):
            zepto._next_page_params({
                'currentPage':1,'nextPageParams':{'pageNumber':1,'filterMode':1}
            })
    def test_zepto_empty_final_page_and_checkpoint_resume(self):
        first={
            'currentPage':0,'pageProductCount':1,'totalProductCount':1,
            'hasReachedEnd':False,'nextPageParams':{'pageNumber':1,'filterMode':1},
            'items':[{'position':0,'productResponse':{
                'storeId':'store-test','sellingPrice':7900,
                'product':{'name':'Protein Bar','brand':'RiteBite'},
                'productVariant':{'id':'variant-1'}}}]
        }
        empty_final={
            'currentPage':1,'pageProductCount':0,'totalProductCount':1,
            'hasReachedEnd':True,'nextPageParams':{},
            'items':[]
        }
        diagnostic=zepto.diagnose_product_page(empty_final,1,True)
        self.assertTrue(diagnostic['valid'])
        self.assertEqual(diagnostic['classification'],'empty final page')
        malformed=dict(empty_final,pageProductCount=1)
        bad=zepto.diagnose_product_page(malformed,1,True)
        self.assertFalse(bad['valid'])
        self.assertIn('pageProductCount does not match named product records',bad['reasons'])

        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                first_path=zepto.search_result_path(0,'protein bar')
                zepto._save_validated_search(first_path,json.dumps(first).encode())
                entries=zepto._saved_search_page_entries(0,'protein bar')
                response=Mock(
                    status_code=200,
                    content=json.dumps(empty_final).encode(),
                    headers={}
                )
                response.json.return_value=empty_final
                client=Mock()
                client.request.return_value=response
                with patch('zepto.time.sleep'):
                    complete=zepto._continue_paginated_search(
                        client,0,'protein bar','GET',
                        'https://api.zepto.com/search',{},None,
                        {'query':'protein bar'},entries)
                self.assertTrue(complete)
                self.assertTrue(
                    zepto._pagination_page_path(0,'protein bar',1).is_file())
                checkpoint=zepto._load_search_checkpoint(0,'protein bar')
                self.assertEqual(checkpoint['status'],'complete')
                self.assertEqual(checkpoint['collected_product_count'],1)
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_end_flag_does_not_override_continuation_or_count_mismatch(self):
        first={
            'currentPage':0,'pageProductCount':1,'totalProductCount':3,
            'hasReachedEnd':True,'nextPageParams':{'pageNumber':1,'filterMode':1},
            'items':[{'position':0,'productResponse':{
                'storeId':'store-test','sellingPrice':7900,
                'product':{'id':'product-1','name':'Protein Bar','brand':'RiteBite'},
                'productVariant':{'id':'variant-1'}}}]
        }
        self.assertEqual(zepto._search_completion_status([(first,Path('first.json'))]),
            'end_flag_conflicts_with_continuation')
        self.assertFalse(zepto._search_pages_complete([(first,Path('first.json'))]))

        terminal_mismatch=dict(first,hasReachedEnd=True,nextPageParams={})
        self.assertEqual(
            zepto._search_completion_status([(terminal_mismatch,Path('first.json'))]),
            'end_flag_total_mismatch')
        self.assertFalse(zepto._search_pages_complete([
            (terminal_mismatch,Path('first.json'))]))

        complete=dict(terminal_mismatch,totalProductCount=1)
        self.assertEqual(
            zepto._search_completion_status([(complete,Path('first.json'))]),
            'confirmed_complete')
        self.assertTrue(zepto._search_pages_complete([(complete,Path('first.json'))]))
        malformed=dict(complete,nextPageParams=[])
        self.assertEqual(
            zepto._search_completion_status([(malformed,Path('first.json'))]),
            'invalid_continuation')
    def test_zepto_valid_continuation_but_terminal_count_mismatch_stays_unverified(self):
        first={
            'currentPage':0,'pageProductCount':1,'totalProductCount':3,
            'hasReachedEnd':False,'nextPageParams':{'pageNumber':1,'filterMode':1},
            'items':[{'position':0,'productResponse':{
                'storeId':'store-test','sellingPrice':7900,
                'product':{'id':'product-1','name':'Protein Bar','brand':'RiteBite'},
                'productVariant':{'id':'variant-1'}}}]
        }
        second={
            'currentPage':1,'pageProductCount':1,'totalProductCount':3,
            'hasReachedEnd':True,'nextPageParams':{},
            'items':[{'position':30,'productResponse':{
                'storeId':'store-test','sellingPrice':7900,
                'product':{'id':'product-2','name':'Protein Bar 2','brand':'RiteBite'},
                'productVariant':{'id':'variant-2'}}}]
        }
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                first_path=zepto.search_result_path(0,'protein bar')
                zepto._save_validated_search(first_path,json.dumps(first).encode())
                entries=zepto._saved_search_page_entries(0,'protein bar')
                response=Mock(status_code=200,content=json.dumps(second).encode(),headers={})
                response.json.return_value=second
                client=Mock()
                client.request.return_value=response
                with patch('zepto.time.sleep'):
                    complete=zepto._continue_paginated_search(
                        client,0,'protein bar','GET',
                        'https://api.zepto.com/search',{},None,
                        {'query':'protein bar'},entries)
                self.assertFalse(complete)
                self.assertEqual(client.request.call_count,1)
                saved=zepto._saved_search_page_entries(0,'protein bar')
                self.assertEqual(len(saved),2)
                self.assertEqual(
                    zepto._search_completion_status(saved),'end_flag_total_mismatch')
                checkpoint=zepto._load_search_checkpoint(0,'protein bar')
                self.assertEqual(checkpoint['status'],'completion_unverified')
                self.assertFalse(checkpoint['retry_eligible'])
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_invalid_page_is_saved_with_sanitized_diagnostic(self):
        first={
            'currentPage':0,'pageProductCount':1,'totalProductCount':2,
            'hasReachedEnd':False,'nextPageParams':{'pageNumber':1,'filterMode':1},
            'items':[{'position':0,'productResponse':{
                'storeId':'store-test','sellingPrice':7900,
                'product':{'name':'Protein Bar','brand':'RiteBite'}}}]
        }
        invalid={
            'currentPage':1,'pageProductCount':2,'totalProductCount':2,
            'hasReachedEnd':True,'nextPageParams':{},
            'items':[{'position':30,'productResponse':{
                'storeId':'store-test','sellingPrice':7900,
                'product':{'name':'Protein Bar','brand':'RiteBite'}}}]
        }
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                first_path=zepto.search_result_path(0,'protein bar')
                zepto._save_validated_search(first_path,json.dumps(first).encode())
                entries=zepto._saved_search_page_entries(0,'protein bar')
                response=Mock(status_code=200,content=json.dumps(invalid).encode(),headers={})
                response.json.return_value=invalid
                client=Mock()
                client.request.return_value=response
                with patch('zepto.time.sleep'):
                    complete=zepto._continue_paginated_search(
                        client,0,'protein bar','GET',
                        'https://api.zepto.com/search',{},None,
                        {'query':'protein bar'},entries)
                self.assertFalse(complete)
                self.assertFalse(
                    zepto._pagination_page_path(0,'protein bar',1).exists())
                rejected=list(zepto._pagination_directory(0,'protein bar').glob(
                    'rejected/*.diagnostic.json'))
                self.assertEqual(len(rejected),1)
                diagnostic=json.loads(rejected[0].read_text(encoding='utf-8'))
                self.assertIn(
                    'pageProductCount does not match named product records',
                    diagnostic['reasons'])
                checkpoint=zepto._load_search_checkpoint(0,'protein bar')
                self.assertEqual(checkpoint['status'],'validation_failed')
                self.assertFalse(checkpoint['retry_eligible'])
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_rate_limit_checkpoint_blocks_early_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                now=zepto.datetime.now(zepto.timezone.utc)
                retry_at=(now+zepto.timedelta(minutes=5)).isoformat()
                zepto._write_search_checkpoint(
                    0,'protein bar',[],'rate_limited',retry_at,'delta-seconds')
                self.assertIsNotNone(zepto._checkpoint_retry_block(
                    0,'protein bar',now))
                self.assertIsNone(zepto._checkpoint_retry_block(
                    0,'protein bar',now+zepto.timedelta(minutes=6)))
                checkpoint=zepto._load_search_checkpoint(0,'protein bar')
                self.assertEqual(checkpoint['retry_source'],'delta-seconds')
                self.assertFalse(checkpoint['retry_eligible'])
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_historical_429_manual_hold_requires_acknowledgement(self):
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                zepto._write_rate_limit_pause({
                    'status':'manual_hold',
                    'retry_after_utc':None,
                    'reason':'test hold'
                })
                self.assertTrue(zepto._all_saved_retry_blocks())
                with patch('playwright.sync_api.sync_playwright') as playwright:
                    zepto._collect()
                    playwright.assert_not_called()
                with patch('builtins.input',return_value='no'):
                    zepto.acknowledge_rate_limit()
                self.assertEqual(
                    json.loads(zepto._rate_limit_pause_path().read_text())['status'],
                    'manual_hold')
                with patch('builtins.input',return_value='ACKNOWLEDGE'):
                    zepto.acknowledge_rate_limit()
                self.assertEqual(
                    json.loads(zepto._rate_limit_pause_path().read_text())['status'],
                    'acknowledged')
                self.assertFalse(zepto._all_saved_retry_blocks())
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_keyboard_interrupt_persists_last_checkpoint(self):
        first={
            'currentPage':0,'pageProductCount':1,'totalProductCount':2,
            'hasReachedEnd':False,'nextPageParams':{'pageNumber':1,'filterMode':1},
            'items':[{'position':0,'productResponse':{
                'storeId':'store-test','sellingPrice':7900,
                'product':{'name':'Protein Bar','brand':'RiteBite'}}}]
        }
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                first_path=zepto.search_result_path(0,'protein bar')
                zepto._save_validated_search(first_path,json.dumps(first).encode())
                entries=zepto._saved_search_page_entries(0,'protein bar')
                client=Mock()
                client.request.side_effect=KeyboardInterrupt()
                with patch('zepto.time.sleep'):
                    with self.assertRaises(KeyboardInterrupt):
                        zepto._continue_paginated_search(
                            client,0,'protein bar','GET',
                            'https://api.zepto.com/search',{},None,
                            {'query':'protein bar'},entries)
                checkpoint=zepto._load_search_checkpoint(0,'protein bar')
                self.assertEqual(checkpoint['status'],'interrupted')
                self.assertEqual(checkpoint['saved_page_count'],1)
                self.assertEqual(checkpoint['next_page_number'],1)
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_pagination_rejects_pages_without_a_valid_first_page(self):
        with tempfile.TemporaryDirectory() as temp:
            original_root=zepto.ROOT
            original_validated_root=zepto.VALIDATED_ROOT
            try:
                zepto.ROOT=Path(temp)
                zepto.VALIDATED_ROOT=zepto.ROOT/'product-results'
                directory=zepto._pagination_directory(0,'protein bar')
                directory.mkdir(parents=True)
                (directory/'page-0001.json').write_text('{}',encoding='utf-8')
                with self.assertRaises(ValueError):
                    zepto._saved_search_page_entries(0,'protein bar')
            finally:
                zepto.ROOT=original_root
                zepto.VALIDATED_ROOT=original_validated_root
    def test_zepto_validation_diagnostics_name_missing_conditions(self):
        missing_brand={'storeId':'store-test','items':[{'productResponse':{
            'product':{'name':'RiteBite Protein Bar','sellingPrice':7900},
            'isSponsored':False,'inStock':True
        }}]}
        diagnostic=zepto.diagnose_product_search(missing_brand,'protein bar')
        self.assertFalse(diagnostic['valid'])
        self.assertEqual(diagnostic['product_count'],1)
        self.assertEqual(diagnostic['reasons'],[
            'brand missing or unsupported for 1/1 relevant products'])
        self.assertIn('price units unverified; raw API amounts are retained without conversion',
            diagnostic['warnings'])
        summary=zepto.summarize_candidate({
            'number':2,'method':'POST','path':'/search','status':200,
            'data':missing_brand,'classes':['Actual product listings'],
            'valid_listing':False,'replayable':True,
            'validation_reasons':diagnostic['reasons'],
            'validation_warnings':diagnostic['warnings']
        })
        self.assertIn('brand missing or unsupported for 1/1 relevant products',summary)
    def test_gemini_preferred_and_validates_filters(self):
        expected=dict(keyword='oats',area='City',store_id='',brand='Peakfuel',
            period='week',metric='organic')
        response=Mock(status_code=200)
        response.json.return_value={'choices':[{'message':{'content':json.dumps(expected)}}]}
        with patch.dict(os.environ,{'GEMINI_API_KEY':'gemini-test-secret',
                'OPENAI_API_KEY':'openai-test-secret'},clear=True):
            with patch('app.httpx.post',return_value=response) as post:
                filters,mode=interpret('How is organic visibility in City this week?',self.data)
        args,kwargs=post.call_args
        self.assertEqual(args[0],'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions')
        self.assertEqual(kwargs['headers']['Authorization'],'Bearer gemini-test-secret')
        self.assertEqual(kwargs['json']['model'],'gemini-3.5-flash-lite')
        self.assertEqual(kwargs['json']['response_format'],{'type':'json_object'})
        self.assertNotIn('gemini-test-secret',json.dumps(kwargs['json']))
        self.assertEqual(filters,expected)
        self.assertEqual(mode,'Gemini AI')
        with patch.dict(os.environ,{'GEMINI_API_KEY':'gemini-test-secret',
                'GEMINI_MODEL':'gemini-custom'},clear=True):
            with patch('app.httpx.post',return_value=response) as custom_post:
                interpret('How is organic visibility in City this week?',self.data)
        self.assertEqual(custom_post.call_args.kwargs['json']['model'],'gemini-custom')
    def test_openai_remains_available_without_gemini(self):
        filters=dict(keyword='',area='',store_id='',brand='Peakfuel',
            period='week',metric='summary')
        response=Mock(status_code=200)
        response.json.return_value={'choices':[{'message':{'content':json.dumps(filters)}}]}
        with patch.dict(os.environ,{'OPENAI_API_KEY':'openai-test-secret',
                'OPENAI_MODEL':'gpt-test'},clear=True):
            with patch('app.httpx.post',return_value=response) as post:
                _,mode=interpret('Summarize this week',self.data)
        self.assertEqual(post.call_args.args[0],'https://api.openai.com/v1/chat/completions')
        self.assertEqual(post.call_args.kwargs['json']['model'],'gpt-test')
        self.assertEqual(mode,'AI')
    def test_gemini_provider_failures_are_safe(self):
        for provider_status,expected_status in [(401,502),(403,502),(404,502),(429,503),(500,503)]:
            response=Mock(status_code=provider_status)
            with self.subTest(provider_status=provider_status):
                with patch.dict(os.environ,{'GEMINI_API_KEY':'gemini-test-secret'},clear=True):
                    with patch('app.httpx.post',return_value=response):
                        with self.assertRaises(HTTPException) as caught:
                            interpret('Summarize this week',self.data)
                self.assertEqual(caught.exception.status_code,expected_status)
                self.assertNotIn('gemini-test-secret',caught.exception.detail)
    def test_gemini_rejects_malformed_or_unapproved_filters(self):
        for content in ['not-json',json.dumps({'keyword':'unknown'})]:
            response=Mock(status_code=200)
            response.json.return_value={'choices':[{'message':{'content':content}}]}
            with self.subTest(content=content):
                with patch.dict(os.environ,{'GEMINI_API_KEY':'gemini-test-secret'},clear=True):
                    with patch('app.httpx.post',return_value=response):
                        with self.assertRaises(HTTPException) as caught:
                            interpret('Summarize this week',self.data)
                self.assertEqual(caught.exception.status_code,502)
                self.assertIn('filters',caught.exception.detail)
    def test_gemini_timeout_is_reported_without_fallback(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'gemini-test-secret'},clear=True):
            with patch('app.httpx.post',side_effect=httpx.TimeoutException('private request details')):
                with self.assertRaises(HTTPException) as caught:
                    interpret('Summarize this week',self.data)
        self.assertEqual(caught.exception.status_code,504)
        self.assertIn('timed out',caught.exception.detail)
        self.assertNotIn('private request details',caught.exception.detail)
    def test_live_routes(self):
        with tempfile.TemporaryDirectory() as temp,patch.dict(os.environ,
                SHELF_DB=temp+'/x.db',OPENAI_API_KEY='',GEMINI_API_KEY=''):
            db=connect()
            with db:
                db.execute("insert into stores values ('S_A','North Market','City',1,2)")
                db.execute("insert into stores values ('S_B','South Market','Other City',3,4)")
                db.execute("insert into keywords values ('oats',3)")
                for _ in range(2): db.execute('replace into pages values(?,?,?,?,?,NULL)',(*KEY,json.dumps(page())))
            self.assertEqual(db.execute('select count(*) from pages').fetchone()[0],1)
            db.close()
            with TestClient(app) as c:
                self.assertEqual(c.get('/').status_code,200)
                self.assertEqual(c.get('/api').json()['current']['organic'],100)
                self.assertEqual(c.get('/static/dashboard.js').status_code,200)
                dashboard=c.get('/api').json()
                self.assertEqual(dashboard['areas'],['City','North Market','Other City','South Market'])
                self.assertEqual(dashboard['cities'],['City','Other City'])
                self.assertEqual(len(dashboard['trendDates']),14)
                self.assertEqual(len(dashboard['adsTrend']),14)
                self.assertIsNone(dashboard['adsTrend'][-1])
                self.assertEqual(c.get('/api?store_id=S_A').json()['current']['expected'],7)
                self.assertEqual(c.get('/api?store_id=S_B').json()['current']['measured'],0)
                self.assertEqual(c.get('/api?area=City').json()['current']['expected'],7)
                scoped=c.get('/api?area=City&store_id=S_A&keyword=oats').json()['current']
                self.assertEqual((scoped['expected'],scoped['measured']),(7,1))
                for q,t in [('how did we do on oats this week','Organic share 100.0%'),('stock for oats','In stock 100.0%'),('What was our sponsored visibility this week','Ad share unmeasured'),('sales','Try organic'),('coverage','1/14 first screens'),('how complete is our data','1/14 first screens')]:
                    self.assertIn(t,c.post('/ask',json={'question':q}).json()['answer'])
                keyword_answer=c.post('/ask',json={'question':'Which keyword had the best visibility this week?'}).json()
                self.assertEqual(keyword_answer['filters']['metric'],'keyword_performance')
                self.assertEqual(keyword_answer['evidence']['keywords']['oats']['current']['organic'],100)
                city_answer=c.post('/ask',json={'question':'Compare cities this week'}).json()
                self.assertEqual(city_answer['filters']['metric'],'city_performance')
                self.assertEqual(set(city_answer['evidence']['locations']),{'City','Other City'})
                store_answer=c.post('/ask',json={'question':'Compare stores this week'}).json()
                self.assertEqual(store_answer['filters']['metric'],'store_performance')
                self.assertEqual(set(store_answer['evidence']['locations']),{'North Market (City)','South Market (Other City)'})
                gemini_filters=dict(keyword='oats',area='City',store_id='',brand='Peakfuel',
                    period='week',metric='organic')
                gemini_response=Mock(status_code=200)
                gemini_response.json.return_value={'choices':[{'message':{
                    'content':json.dumps(gemini_filters)}}]}
                with patch.dict(os.environ,{'GEMINI_API_KEY':'gemini-endpoint-secret',
                        'OPENAI_API_KEY':''}):
                    with patch('app.httpx.post',return_value=gemini_response) as gemini_post:
                        result=c.post('/ask',json={'question':'Explain the current organic result in City'})
                body=result.json()
                self.assertEqual(result.status_code,200)
                self.assertEqual(body['mode'],'Gemini AI')
                self.assertEqual(body['filters'],gemini_filters)
                self.assertEqual(body['evidence']['current']['organic'],100)
                self.assertIn('1/7 first screens',body['answer'])
                self.assertNotIn('gemini-endpoint-secret',json.dumps(body))
                self.assertEqual(gemini_post.call_args.args[0],
                    'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions')

class ReadinessChecks(unittest.TestCase):
    def test_retry_after_accepts_seconds_and_http_dates(self):
        now=crawl.datetime(2026,11,1,tzinfo=crawl.timezone.utc)
        self.assertEqual(crawl.retry_after_seconds('12',now),12)
        self.assertEqual(
            crawl.retry_after_seconds('Sun, 01 Nov 2026 00:01:00 GMT',now),60
        )
        self.assertIsNone(crawl.retry_after_seconds('not-a-date',now))
        self.assertEqual(crawl.RATE_LIMIT_FALLBACK_SECONDS,900)

    def test_crawler_restart_skips_committed_search_pages(self):
        requests=[]
        class Response:
            status_code=200
            headers={}
            def __init__(self,data): self.data=data
            def raise_for_status(self): return None
            def json(self): return self.data
        class Client:
            def __init__(self,*args,**kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self,*args): return None
            async def get(self,path,params=None):
                requests.append(path)
                if path=='/v1/stores':
                    return Response({'stores':[{
                        'store_id':'S_A','name':'Test Store','city':'Test City',
                        'lat':0,'lng':0
                    }]})
                if path=='/v1/keywords':
                    return Response({'keywords':[{
                        'keyword':'oats','monthly_searches':1
                    }]})
                return Response({
                    'store_id':params['store'],'keyword':params['keyword'],
                    'day':params['day'],'page':params['page'],'total':1,
                    'has_next':False,'results':[{
                        'position':1,'product_id':'p','brand':'Peakfuel',
                        'title':'Oats','price':10,'mrp':12,'in_stock':True,
                        'sponsored':False
                    }]
                })
        async def no_sleep(_): return None
        with tempfile.TemporaryDirectory() as temp,patch.dict(
                os.environ,{'SHELF_DB':str(Path(temp)/'restart.db')}),\
                patch.object(crawl,'BASE','http://test'),\
                patch.object(crawl.httpx,'AsyncClient',Client),\
                patch.object(crawl.asyncio,'sleep',new=no_sleep):
            asyncio.run(crawl.run())
            first_run=len(requests)
            self.assertEqual(first_run,2+len(crawl.DAYS))
            asyncio.run(crawl.run())
            self.assertEqual(len(requests)-first_run,2)

    def test_launcher_starts_and_cleans_workers_after_health_recovery(self):
        class Response:
            def raise_for_status(self): return None
        class Client:
            def __init__(self,*args,**kwargs): self.calls=0
            def __enter__(self): return self
            def __exit__(self,*args): return None
            def get(self,*args,**kwargs):
                self.calls+=1
                if self.calls==1: raise httpx.ConnectError('refused')
                return Response()
        class Process:
            def __init__(self,args): self.args=args; self.stopped=False
            def poll(self): return 1 if self.stopped else None
            def terminate(self): self.stopped=True
            def wait(self): return 0
        started=[]
        def fake_popen(args):
            process=Process(args);started.append(process);return process
        with patch.object(launcher,'BASE','http://127.0.0.1:8765'),\
                patch.object(launcher.httpx,'Client',Client),\
                patch.object(launcher.subprocess,'Popen',side_effect=fake_popen),\
                patch.object(launcher.time,'sleep'),\
                patch.object(launcher.uvicorn,'run'):
            launcher.main()
        self.assertEqual(len(started),2)
        self.assertEqual([Path(p.args[1]).name for p in started],
            ['quickshelf_mock.py','crawl.py'])
        self.assertTrue(all(p.stopped for p in started))

    def test_launcher_reports_health_timeout_without_starting_workers(self):
        class Client:
            def __init__(self,*args,**kwargs): pass
            def __enter__(self): return self
            def __exit__(self,*args): return None
            def get(self,*args,**kwargs): raise httpx.ReadTimeout('private detail')
        with patch.object(launcher,'BASE','http://mock.test'),\
                patch.object(launcher.httpx,'Client',Client),\
                patch.object(launcher.subprocess,'Popen') as popen:
            with self.assertRaisesRegex(RuntimeError,'Health check timed out'):
                launcher.main()
        popen.assert_not_called()

    def test_launcher_starts_mock_after_initial_connection_timeout(self):
        class Response:
            def raise_for_status(self): return None
        class Client:
            def __init__(self,*args,**kwargs): self.calls=0
            def __enter__(self): return self
            def __exit__(self,*args): return None
            def get(self,*args,**kwargs):
                self.calls+=1
                if self.calls==1: raise httpx.ConnectTimeout('refused')
                return Response()
        class Process:
            def __init__(self,args): self.args=args; self.stopped=False
            def poll(self): return 1 if self.stopped else None
            def terminate(self): self.stopped=True
            def wait(self): return 0
        started=[]
        def fake_popen(args):
            process=Process(args);started.append(process);return process
        with patch.object(launcher,'BASE','http://127.0.0.1:8765'),\
                patch.object(launcher.httpx,'Client',Client),\
                patch.object(launcher.subprocess,'Popen',side_effect=fake_popen),\
                patch.object(launcher.time,'sleep'),\
                patch.object(launcher.uvicorn,'run'):
            launcher.main()
        self.assertEqual([Path(p.args[1]).name for p in started],
            ['quickshelf_mock.py','crawl.py'])
        self.assertTrue(all(p.stopped for p in started))

    def test_submission_csv_has_schema_and_preserves_partial_rows(self):
        with open('zepto_partial.csv',encoding='utf-8-sig',newline='') as source:
            original=list(csv.DictReader(source))
        with open('zepto_submission.csv',encoding='utf-8-sig',newline='') as source:
            submitted=list(csv.DictReader(source))
        self.assertEqual(list(submitted[0]),zepto.COLUMNS)
        self.assertEqual(len(submitted),1317)
        self.assertEqual(len(original),len(submitted))
        for old,new in zip(original,submitted):
            self.assertEqual(
                {key:value for key,value in old.items() if key!='sponsored'},
                {key:value for key,value in new.items() if key!='sponsored'}
            )
            self.assertIn(new['sponsored'],('','yes','no'))
        self.assertTrue(all(not row['sponsored'] for row in submitted))

    def test_sanitized_samples_preserve_products_and_redact_private_values(self):
        samples=sorted(Path('samples').glob('*.json'))
        self.assertEqual(len(samples),3)
        sensitive=re.compile(
            r'auth|cookie|token|password|secret|api.?key|user|email|phone|mobile|address|'
            r'latitude|longitude|coordinate|gps|device.?id|ip.?address',re.I
        )
        def redacted(value):
            if isinstance(value,dict): return all(redacted(item) for item in value.values())
            if isinstance(value,list): return all(redacted(item) for item in value)
            return value=='[REDACTED]'
        def verify(value):
            if isinstance(value,dict):
                for key,item in value.items():
                    if sensitive.search(str(key)): self.assertTrue(redacted(item),str(key))
                    else: verify(item)
            elif isinstance(value,list):
                for item in value: verify(item)
            elif isinstance(value,str):
                self.assertIsNone(re.search(
                    r'(?i)\b(?:Bearer\s+\S+|AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9_-]{20,})',
                    value
                ))
                self.assertIsNone(re.search(
                    r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b',value,re.I
                ))
        for sample in samples:
            data=json.loads(sample.read_text(encoding='utf-8'))
            self.assertEqual(len(zepto._product_records(data)),30)
            verify(data)

if __name__=='__main__': unittest.main()
