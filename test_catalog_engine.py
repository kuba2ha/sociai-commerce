import tempfile,unittest
from pathlib import Path
import catalog_engine as e
from isolated_env import setUpModule, tearDownModule

class CatalogEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'test.sqlite3'
        e.build(Path(__file__).parent/'samples'/'catalog_engine_demo.jsonl',self.db)
    def tearDown(self):self.tmp.cleanup()
    def search(self,q,vehicle=None):return e.search(q,vehicle,db=self.db)
    def ids(self,q,vehicle=None):return {r['id'] for r in self.search(q,vehicle)['results']}
    def test_warm_outfit(self):self.assertEqual(self.ids('teplé oblečení na motorku'),{'D1','D2','D4'})
    def test_winter_jacket(self):self.assertEqual(self.ids('teplá bunda na zimní počasí'),{'D2'})
    def test_budget(self):self.assertEqual(self.ids('teplé oblečení do 2'),{'D1','D4'})
    def test_stock(self):self.assertEqual(self.ids('teplé oblečení skladem'),{'D1','D2'})
    def test_fitment(self):self.assertEqual(self.ids('brzdové destičky Yamaha MT-07 2020'),{'D5'})
    def test_fitment_other_year(self):self.assertEqual(self.ids('brzdové destičky Yamaha MT-07 2021'),{'D6'})
    def test_missing_year(self):
        d=self.search('brzdové destičky MT-07');self.assertEqual(d['results'],[]);self.assertEqual(len(d['vehicle_options']),2)
    def test_unknown_vehicle(self):self.assertEqual(self.ids('brzdové destičky Honda 2020'),set())
    def test_no_catalog_overwrite(self):
        bad=Path(self.tmp.name)/'bad.jsonl';bad.write_text('{}')
        with self.assertRaises(ValueError):e.build(bad,self.db)
        self.assertEqual(self.ids('teplá bunda'),{'D2'})
