import json
import http.client
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import app
import discovery as d
import discovery_assistant as assistant
import hybrid_preview as preview
from isolated_env import setUpModule, tearDownModule

class PreparedIntegrationTests(unittest.TestCase):
    def enter_patch(self,manager):
        value=manager.start()
        self.addCleanup(manager.stop)
        return value
    def setUp(self):
        self.rows=tuple(preview.public_rows())
        self.enter_patch(patch.object(d,"_prepared_source",None))
        self.enter_patch(patch.object(d,"_prepared_snapshot",None))
        self.catalogue=self.enter_patch(patch.object(d,"catalogue",return_value=self.rows))
        self.enter_patch(patch.dict("os.environ",{"SOCIAI_PREPARED_SEARCH":"1","SOCIAI_HYBRID_PREVIEW":"0","SOCIAI_AI_ADVISOR":"0","SOCIAI_SEMANTIC_SUGGESTIONS":"0"}))
    def test_reuse_and_refresh(self):
        self.assertFalse(d.status()["prepared_ready"])
        old=d.search("ls2 ff902")
        snapshot=d._prepared_snapshot
        self.assertTrue(d.status()["prepared_ready"])
        self.assertTrue(old["results"])
        d.search("helma")
        self.assertIs(d._prepared_snapshot,snapshot)
        # New catalogue generation: removed records must not leak.
        self.catalogue.return_value=tuple(r for r in self.rows if d.norm(r["brand"])!="ls2")
        self.assertFalse(d.status()["prepared_ready"])
        self.assertFalse(d.search("ls2 ff902")["results"])
        self.assertIsNot(d._prepared_snapshot,snapshot)
        self.assertTrue(d.status()["prepared_ready"])
    def test_failed_rebuild_does_not_reuse_stale_catalogue(self):
        d.search("ls2 ff902")
        self.catalogue.return_value=tuple(r for r in self.rows if d.norm(r["brand"])!="ls2")
        with patch.object(d,"PreparedCatalogue",side_effect=ValueError("test preparation failure")):
            self.assertFalse(d.search("ls2 ff902")["results"])
            self.assertFalse(d.status()["prepared_ready"])
        self.assertFalse(d.search("ls2 ff902")["results"])
        self.assertTrue(d.status()["prepared_ready"])
    def test_explicit_rows_and_disabled_mode(self):
        with patch.object(d,"current_prepared",side_effect=AssertionError("unexpected shared snapshot")):
            self.assertTrue(d.search("ls2 ff902",rows=self.rows)["results"])
            with patch.dict("os.environ",{"SOCIAI_PREPARED_SEARCH":"0"}):
                self.assertTrue(d.search("ls2 ff902")["results"])
                self.assertFalse(d.status()["prepared_enabled"])
    def test_actual_http_handler_parity(self):
        class QuietHandler(app.Handler):
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),QuietHandler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join,5)
        self.addCleanup(server.shutdown)
        def request(path,payload=None):
            # The app's fixed localhost Host allowlist is unchanged. The
            # ephemeral port is isolated from the owner's actual demo server.
            conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=10)
            try:
                conn.request("GET" if payload is None else "POST",path,
                    body=None if payload is None else json.dumps(payload),
                    headers={"Host":"127.0.0.1:8765","Content-Type":"application/json"})
                res=conn.getresponse()
                data=json.loads(res.read())
                self.assertEqual(res.status,200)
                return {k:v for k,v in data.items() if k!="elapsed_ms"}
            finally:conn.close()
        self.assertFalse(request("/api/discovery/status")["prepared_ready"])
        for path in ("/api/discovery/search","/api/discovery/assist"):
            for q in ("ls2 ff902","helma do 2500 Kč","ls2 ff909","scorp exo"):
                payload={"query":q}
                with patch.dict("os.environ",{"SOCIAI_PREPARED_SEARCH":"0"}):
                    baseline=request(path,payload)
                actual=request(path,payload)
                self.assertEqual(actual,baseline,(path,q))
        self.assertTrue(request("/api/discovery/status")["prepared_ready"])

    def test_owner_reported_budget_nonempty(self):
        # Actual public/synthetic reference corpus has no modular helmet <=3000.
        # Test the data gap and then a controlled fixture with a valid match.
        self.assertEqual(min(r["price"] for r in self.rows if r["category"]=="modular" and r["price"] is not None),3490)
        for mode in ("0","1"):
            with patch.dict("os.environ",{"SOCIAI_PREPARED_SEARCH":mode,"SOCIAI_UNIFIED_PREVIEW":"0"}):
                for q in ("výklopná helma do 3000 Kč","vyklopna helma do 3000 kc"):
                    with self.subTest(mode=mode,q=q):
                        self.catalogue.return_value=self.rows
                        for r in (d.search(q),assistant.assist(q)):
                            self.assertFalse(r["results"],r)
                            self.assertIn("3490 Kč",r["message"])
                        self.catalogue.return_value=self.rows+(d.product("test-affordable","Fiktivní výklopná helma (DEMO)","SOCIAI LAB","modular",2990),)
                        for r in (d.search(q),assistant.assist(q)):
                            self.assertEqual([x["sku"] for x in r["results"]],["test-affordable"],r)
                        self.catalogue.return_value=self.rows
