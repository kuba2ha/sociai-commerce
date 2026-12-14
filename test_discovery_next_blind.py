"""Blind seller sheet: versions hidden, nothing overwritten, scoring per version."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from discovery_next import blind
from isolated_env import setUpModule, tearDownModule


def dump(path, version, products):
    answers = [{"query_id": "Q001", "query": "rukavice", "status": "confirmed", "question": "", "message": "",
                "products": [{"id": p, "name": "SYN " + p, "facts": "", "price": 100} for p in products]},
               {"query_id": "Q002", "query": "něco", "status": "ambiguous_intent", "question": "Jaký typ?",
                "message": "", "products": []}]
    path.write_text(json.dumps({"version": version, "answers": answers}), encoding="utf-8")
    return path


class BlindTests(unittest.TestCase):
    def test_sheet_hides_versions_and_scores_each(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            a = dump(folder / "a.json", "0.5.4", ["X", "Y"])
            b = dump(folder / "b.json", "0.6.0", ["Y", "X"])
            sheet = blind.prepare(a, b, folder / "out")
            text = sheet.read_text(encoding="utf-8-sig")
            self.assertNotIn("0.5.4", text)
            self.assertNotIn("0.6.0", text)
            with self.assertRaises(FileExistsError):
                blind.prepare(a, b, folder / "out")
            key = json.loads((folder / "out" / "blind-key.json").read_text(encoding="utf-8"))
            with open(sheet, encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle, delimiter=";"))
            for row in rows:
                if row["kind"] == "product":
                    # The seller likes X and rejects Y.
                    row["grade"] = "3" if row["shown"] == "SYN X" else "0"
                else:
                    row["question_ok"] = "ano"
            with open(sheet, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, blind.COLUMNS, delimiter=";")
                writer.writeheader()
                writer.writerows(rows)
            result = blind.score(sheet, folder / "out" / "blind-key.json")
            self.assertEqual(set(result), {"0.5.4", "0.6.0"})
            self.assertGreater(result["0.5.4"]["ndcg_at_10_seller"], result["0.6.0"]["ndcg_at_10_seller"])
            self.assertEqual(result["0.6.0"]["questions_fair"], "1/1")
            self.assertEqual(set(key["Q001"].values()), {"0.5.4", "0.6.0"})

    def test_different_queries_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            a = dump(folder / "a.json", "0.5.4", ["X"])
            data = json.loads(a.read_text(encoding="utf-8"))
            data["answers"][0]["query"] = "jiné"
            b = folder / "b.json"
            b.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                blind.prepare(a, b, folder / "out")


if __name__ == "__main__":
    unittest.main()
