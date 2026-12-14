import unittest
import catalog_expansion as c
import discovery as d
import hybrid_lab as h
import hybrid_policy as p
import discovery_photos as photos
from isolated_env import setUpModule, tearDownModule
class ExpansionTests(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(c.public()),5)
        self.assertEqual(len(c.synthetic()),96)
        self.assertEqual(len(h.corpus()),555)
    def test_real_summer_evidence(self):
        self.assertTrue(all(x['stock'] is None and x['category']=='base' and p.evidence(x,'heat') for x in c.public()))
    def test_sixs_lookup(self):
        r=d.search('SIXS',rows=d.public_sample()+d.synthetic())
        self.assertEqual(len(r['results']),3)
        self.assertTrue(all(x['brand']=='SIXS' for x in r['results']))
    def test_featured(self):
        r=c.featured()
        self.assertGreaterEqual(len(r),10)
        self.assertTrue(all(x['source_kind']=='public_demo' and x['stock'] is None for x in r))
        self.assertTrue(all(x['image_url'].startswith('https://') for x in r))
    def test_fictional_provenance(self):
        for r in c.synthetic():
            self.assertIn('DEMO',r['name'])
            self.assertEqual(r['brand'],'SOCIAI LAB')
            self.assertFalse(r['url'])
            self.assertEqual(photos.decorate(r)['image_kind'],'illustration')

    def test_showcase_has_fifty_per_category(self):
        groups=c.showcase()
        self.assertEqual(len(groups),10)
        for group in groups:
            with self.subTest(category=group['category']):
                self.assertGreaterEqual(group['total'],50)
                self.assertEqual(len(group['products']),50)
                self.assertEqual(len({r['sku'] for r in group['products']}),50)
                self.assertTrue(all(r['category']==group['category'] and r['source_kind']!='owner_upload' for r in group['products']))
    def test_all_synthetic_categories_filled(self):
        rows=d.synthetic()
        for cat in d.LABELS:
            if cat!='helmet':
                self.assertGreaterEqual(sum(r['category']==cat for r in rows),50)
