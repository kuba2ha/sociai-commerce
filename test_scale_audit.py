import json
import unittest
from unittest.mock import patch
import scale_audit as s
from isolated_env import setUpModule, tearDownModule

class ScaleAuditTests(unittest.TestCase):
    def test_corpus_preserves_base(self):
        base=s.preview.public_rows()
        rows=s.make_corpus(10000,base)
        self.assertEqual(len(rows),10000)
        self.assertEqual(rows[:len(base)],base)
        self.assertEqual(len({r["sku"] for r in rows}),10000)
        added=rows[len(base):]
        self.assertEqual(len({r["name"] for r in added}),len(added))
        self.assertEqual({r["category"] for r in added},set(s.LINES))
        self.assertTrue(all(r["source_kind"]=="synthetic_demo" and not r["url"] and not r["image_url"] for r in added))
        self.assertEqual(s.make_corpus(10000,base),rows)

    def test_schema_and_exact_codes(self):
        rows=s.make_corpus(600)
        row=rows[-1]
        doc=s.document(row)
        self.assertEqual(doc["id"],row["sku"])
        self.assertIn(s.d.norm(row["name"].split()[2]),doc["title"].split())
        self.assertNotIn("embedding",doc)
        p=s.params("temporary",("unknown","ls2 ff909",None))
        self.assertFalse(p["enable_typos_for_alpha_numerical_tokens"])
        self.assertFalse(p["enable_typos_for_numerical_tokens"])
        self.assertEqual(p["drop_tokens_threshold"],0)
        p=s.params("temporary",("budget","helma do 2500",2500))
        self.assertEqual(p["q"],"*")
        self.assertIn("price:<=2500",p["filter_by"])
        self.assertIn("price:>=0",p["filter_by"])

    def test_workload(self):
        rows=s.make_corpus(600)
        cases=s.cases(rows)
        self.assertEqual(len(cases),75)
        self.assertEqual(sum(g=="generated_exact" for g,c in cases),10)
        self.assertEqual(len({c[1] for g,c in cases}),75)
        ids={r["sku"] for r in rows}
        self.assertTrue(all(c[2].issubset(ids) for g,c in cases if c[0]=="name"))

    def test_temporary_collection_cleanup_on_failure(self):
        rows=s.make_corpus(555)
        calls=[]
        def fake(base,path,body=None,**kw):
            calls.append((path,kw.get("method")))
            if path=="/collections":return {}
            if "/documents/import" in path:return [{"success":False}]
            if kw.get("method")=="DELETE":return {}
            raise AssertionError(path)
        with patch("scale_audit.lab.request",side_effect=fake):
            with self.assertRaises(ValueError):
                with s.temporary_index(rows,"dummy"):
                    self.fail("Import should fail before yielding")
        name=calls[1][0].split("/")[2]
        self.assertTrue(name.startswith("sociai_scale_"))
        self.assertEqual(calls[-1],("/collections/"+name,"DELETE"))

    def test_count_verified_and_restoration(self):
        rows=s.make_corpus(555)[:2]
        def fake(base,path,body=None,**kw):
            if path=="/collections":return {}
            if "/documents/import" in path:
                docs=[json.loads(line) for line in body.splitlines()]
                self.assertEqual([x["id"] for x in docs],[r["sku"] for r in rows])
                return [{"success":True} for _ in docs]
            if path=="/multi_search":return {"results":[{"hits":[{"document":{"id":rows[1]["sku"]}}]}]}
            if kw.get("method")=="DELETE":return {}
            return {"num_documents":len(rows)}
        with patch("scale_audit.lab.request",side_effect=fake):
            with s.temporary_index(rows,"dummy") as name:
                self.assertEqual(s.indexed(name,("name","sample",{rows[1]["sku"]}),{r["sku"]:r for r in rows},"dummy")["results"],[rows[1]])
