import unittest
from unittest.mock import patch
import discovery as d
from isolated_env import setUpModule, tearDownModule
class DiscoveryTests(unittest.TestCase):
    def setUp(self):self.rows=d.public_sample()+d.synthetic()
    def search(self,q,**kw):return d.search(q,rows=self.rows,**kw)
    def test_sample(self):
        self.assertEqual(len(self.rows),544)
        self.assertEqual(len({r['sku'] for r in self.rows}),544)
    def test_budget(self):
        x=self.search('helma do 2')
        self.assertGreater(x['total'],0)
        self.assertTrue(all(r['price']<=2000 and r['category'] in d.HELMETS for r in x['results']))
    def test_explicit_czk(self):self.assertEqual(self.search('helma do 2 Kč')['total'],0)
    def test_cold(self):
        x=self.search('teplé oblečení na motorku')
        self.assertGreaterEqual(len({r['category'] for r in x['results']}),3)
        self.assertTrue(all(r['winter'] for r in x['results']))
    def test_jacket(self):
        x=self.search('zimní bunda do 5000 Kč')
        self.assertGreater(x['total'],0)
        self.assertTrue(all(r['category']=='jacket' and r['winter'] and r['price']<=5000 for r in x['results']))
    def test_brand(self):
        x=self.search('Scorpion')
        self.assertGreater(x['total'],0)
        self.assertTrue(all(r['brand']=='Scorpion' for r in x['results']))
    def test_glasses(self):
        x=self.search('Výklopná helma pro brýle')
        self.assertGreater(x['total'],0)
        self.assertTrue(all(r['category']=='modular' and r['glasses'] for r in x['results']))
    def test_fitment(self):self.assertEqual(self.search('brzdové destičky MT-07',vehicle='demo-mt07')['total'],0)
    def test_weight(self):self.assertEqual(self.search('helma do 1500 gramů')['total'],0)
    def test_private_cloud(self):
        rows=[d.product('owner','test','X','modular',kind='owner_upload'),d.product('public','test','X','modular',3000,kind='public_demo')]
        with patch('ai_search.configured',return_value=True),patch('ai_search.select_remote',return_value=['public']) as call:
            d.search('helma',rows=rows,use_ai=True)
        self.assertEqual([r['sku'] for r in call.call_args.args[1]],['public'])
    def test_filter_budget(self):
        self.assertTrue(all(r['price']<=1800 for r in self.search('helma do 2',budget=1800)['results']))
    def test_synthetic_labels(self):
        self.assertTrue(all(r['price_kind']=='demo' and 'DEMO' in r['name'] for r in d.synthetic()))

    def test_public_winter(self):
        x=self.search('zimní bunda do 5000 Kč')
        self.assertIn('MV-1280563',{r['sku'] for r in x['results']})
    def test_public_brand(self):
        self.assertIn('MV-392978',{r['sku'] for r in self.search('Scorpion')['results']})

    def test_public_photo_mapping(self):
        import discovery_photos
        for row in d.public_sample():
            r=discovery_photos.decorate(row)
            self.assertEqual(r['image_kind'],'product',r['sku'])
            self.assertTrue(r['image_url'].startswith('https://'),r['sku'])
            self.assertTrue(r['image_source'].startswith('https://'),r['sku'])
    def test_synthetic_photo_label(self):
        import discovery_photos
        for row in d.synthetic():
            self.assertEqual(discovery_photos.decorate(row)['image_kind'],'illustration')
    def test_real_filter(self):
        r=self.search('helma',real_only=True)
        self.assertGreater(r['total'],0)
        self.assertTrue(all(x['source_kind']!='synthetic_demo' for x in r['results']))

    def test_typo_helmet(self):
        r=self.search('hemla do 2')
        self.assertGreater(r['total'],0)
        self.assertTrue(r['corrections'])
        self.assertTrue(all(x['category'] in d.HELMETS and x['price']<=2000 for x in r['results']))
    def test_typo_brand(self):
        for q,b in [('scropion','Scorpion'),('shrk','Shark'),('schubreth','Schuberth')]:
            r=self.search(q)
            self.assertGreater(r['total'],0,q)
            self.assertTrue(all(x['brand']==b for x in r['results']),q)
    def test_typo_winter(self):
        r=self.search('zimni budna do 5000 kc')
        self.assertGreater(r['total'],0)
        self.assertTrue(all(x['category']=='jacket' and x['winter'] and x['price']<=5000 for x in r['results']))
    def test_model_digits(self):
        r=self.search('LS2 ff 902')
        self.assertIn('MV-1256711',{x['sku'] for x in r['results']})
        self.assertEqual(self.search('LS2 ff 903')['total'],0)
    def test_no_guess_unknown(self):
        self.assertEqual(self.search('zzqxwv')['total'],0)
    def test_conversational_cold(self):
        r=self.search('je mi zima na motorce')
        self.assertGreater(r['total'],0)
        self.assertGreaterEqual(len({x['category'] for x in r['results'][:6]}),3)
        self.assertTrue(r['advice'])
    def test_strict_budget_boundary(self):
        r=self.search('helma pod 1999 Kč')
        self.assertTrue(all(x['price']<1999 for x in r['results']))
    def test_typos_keep_explicit_price(self):
        self.assertEqual(self.search('hemla do 2 Kč')['total'],0)
    def test_spell_distance(self):
        import discovery_spell as s
        self.assertEqual(s.distance('hemla','helma'),1)
        self.assertEqual(s.distance('scropion','scorpion'),1)


    def test_incomplete_title_and_typos(self):
        cases=[
            ('scor exo','MV-392978'),
            ('scrop exo','MV-392978'),
            ('scorpion exo930','MV-392978'),
            ('scorpion exo 930','MV-392978'),
            ('ls2 ff','MV-1256711'),
            ('ls2 ff902 sco','MV-1256711'),
            ('shar rid','MV-1274659'),
            ('shark rdiill','MV-1274659'),
            ('richa gothm','MV-1280563'),
            ('sixs ts2l','MV-1375306'),
            ('sxs ts2l','MV-1375306'),
            ('sixs bt ts','MV-1375306'),
        ]
        for q,sku in cases:
            with self.subTest(q=q):
                r=self.search(q)
                self.assertIn(sku,{x['sku'] for x in r['results'][:5]})
    def test_wrong_numeric_code_stays_unknown(self):
        for q in ['ls2 ff903','scorpion exo931','sixs ts3l']:
            with self.subTest(q=q):
                self.assertFalse(self.search(q)['results'])

    def test_partial_model_explicit_suggestion(self):
        for q in ['ls2 ff90','ls2 fx902']:
            r=self.search(q)
            self.assertFalse(r['results'])
            self.assertIn('ls2 ff902',r['suggestions'])
        r=self.search('ls2 ff903')
        self.assertFalse(r['results'])
        self.assertFalse(r['suggestions'])
    def test_model_completion_preserves_budget(self):
        self.assertFalse(self.search('ls2 ff90 do 1000')['suggestions'])

    def test_exact_short_brand_is_not_corrected(self):
        for q in ["ixs lor","ixs lorni"]:
            r=self.search(q)
            self.assertIn("MV-1093689",{x["sku"] for x in r["results"]},q)
            self.assertTrue(all(d.norm(x["brand"])=="ixs" for x in r["results"]))
    def test_contextual_two_edits_keep_model_and_budget(self):
        r=self.search("ls2 ff902 socp")
        self.assertIn("MV-1256711",{x["sku"] for x in r["results"]})
        self.assertFalse(self.search("ls2 ff903 socp")["results"])
        self.assertFalse(self.search("ls2 ff902 socp do 1000 kc")["results"])
    def test_contextual_fallback_does_not_change_known_words(self):
        r=next(x for x in self.rows if x["sku"]=="MV-1256711")
        self.assertIsNone(d.contextual_name_score(r,["ff903","socp"],{"ls2"},set()))
        self.assertIsNone(d.contextual_name_score(r,["ff902","socp"],{"ls2"},{"socp"}))
