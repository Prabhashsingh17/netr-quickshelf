import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
import app

class QuestionScope(unittest.TestCase):
    def setUp(self):
        stores={'S03':('Indiranagar','Bengaluru',1,2),'S07':('Indiranagar 100ft Rd','Bengaluru',1,2)}
        self.data=stores,{'oats':5,'energy bar':3},{},{'S07':'S03'}
        env=patch.dict(os.environ,GEMINI_API_KEY='',OPENAI_API_KEY='')
        env.start()
        self.addCleanup(env.stop)

    def query(self,q):
        with patch('app.snapshot',return_value=self.data):
            return app.ask({'question':q})

    def test_no_unrelated_total(self):
        for q in ('organic share for coffee', 'organic share in Kochi','visibility for store S88','visibility for oats and energy bar'):
            with self.subTest(q=q):
                self.assertEqual(self.query(q)['evidence'],{})

    def test_alias(self):
        for location in ('S07','Indiranagar 100ft Rd'):
            a=self.query('Show organic share in '+location)
            self.assertEqual(a['filters']['store_id'],'S03')
            self.assertEqual(a['evidence']['current']['expected'],14)

    def test_empty_data(self):
        a=self.query('What is our ad share for energy bars yesterday?')
        self.assertIsNone(a['evidence']['current']['ads'])
        self.assertIn('Ad share unmeasured',a['answer'])
        self.assertEqual(a['evidence']['current']['span'],[app.DAYS[-2]]*2)

    def test_incomplete_details_capped(self):
        a=self.query('Which searches are incomplete?')['evidence']
        self.assertEqual(a['incomplete_count'],14)
        self.assertEqual(len(a['incomplete_examples']),12)
        self.assertTrue(all(x['page']==1 for x in a['incomplete_examples']))

    def test_placeholder_prevents_accidental_provider_call(self):
        with patch.dict(os.environ,GEMINI_API_KEY='replace-with-your-gemini-api-key'),patch('app.httpx.post') as http:
            self.assertEqual(self.query('Show availability for oats')['mode'],'Offline keywords')
            http.assert_not_called()

    def test_reject_non_text_before_provider_or_db(self):
        with patch('app.snapshot') as fetch:
            for q in (None,{},[],10):
                with self.assertRaises(HTTPException):app.ask({'question':q})
            fetch.assert_not_called()
