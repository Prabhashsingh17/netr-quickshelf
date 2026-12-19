import unittest
from pathlib import Path
from unittest.mock import patch
import zepto as z

class Extra(unittest.TestCase):
    def test_page_local_reset(self):
        with patch.object(z,'_product_records',side_effect=lambda pp:[dict(position=x) for x in pp]):
            data=z._records_from_page_entries([([0,1],Path('a')),([0,1,2,3],Path('b'))])
            self.assertEqual([r['position'] for r in data],list(range(6)))

    def test_source_overlap_preserved(self):
        with patch.object(z,'_product_records',side_effect=lambda pp:[dict(position=x) for x in pp]):
            data=z._records_from_page_entries([([0,1,2],Path('a')),([2,3],Path('b'))])
            self.assertEqual([r['position'] for r in data],[0,1,2,2,3])

    def test_conflicting_ad_signals(self):
        self.assertIsNone(z._product_sponsored_status([{'isSponsored':False,'is_fly_wheel_ad':True}])[0])

    def test_final_export(self):
        with patch.object(z,'_export_to') as export:
            z.export()
            export.assert_called_once_with('zepto_final.csv',submission=True)

    def test_resume_only_unambiguous_continuations(self):
        self.assertTrue(z._can_resume([]))
        page=dict(currentPage=0,hasReachedEnd=True,nextPageParams={'pageNumber':1})
        self.assertFalse(z._can_resume([(page,None)]))
        page['hasReachedEnd']=False
        self.assertTrue(z._can_resume([(page,None)]))
        page['nextPageParams']={}
        self.assertFalse(z._can_resume([(page,None)]))

    def test_sponsored_card_label(self):
        for key in ['tagName','tagType','text','label']:
            tag={'productCardTags':{'slot1':[{key:' Sponsored '}]},'meta':{'is_fly_wheel_ad':False}}
            value,basis=z._product_sponsored_status([tag])
            self.assertEqual(z._submission_sponsored(dict(sponsored=value,sponsored_basis=basis)),'yes')

    def test_not_inherited_from_recommendations_or_banner(self):
        listing={'otherProducts':[{'isSponsored':True}],'adContainer':{'sponsored':True},
                 'productCardTags':{'slot3':[{'tagName':'Organic'}]},'pricingCampaigns':['sale']}
        self.assertEqual(z._product_sponsored_status([listing]),(None,None))

    def test_card_conflicts_with_false(self):
        value,_=z._product_sponsored_status([{'isSponsored':False,'productCardTags':[{'text':'Sponsored'}]}])
        self.assertIsNone(value)

    def test_conflict_halts_even_during_pagination(self):
        from unittest.mock import Mock
        page=dict(currentPage=6,hasReachedEnd=True,nextPageParams={'pageNumber':7})
        client=Mock()
        with patch.object(z,'_write_search_checkpoint') as checkpoint:
            self.assertFalse(z._continue_paginated_search(client,0,'greek yogurt','GET','',{},None,{},[(page,None)]))
            self.assertEqual(checkpoint.call_args.args[-1],'completion_unverified')
            client.request.assert_not_called()
