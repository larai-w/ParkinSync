import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

WEEK = Path(__file__).resolve().parents[1] / "fhir" / "weekly"


class WeeklyEvidencePreviewTest(unittest.TestCase):
    def test_statement_links_to_every_contributing_record(self):
        summary = json.loads((WEEK / "generated/weekly-summary.json").read_text())
        facts = json.loads((WEEK / "generated/fact-bundle.json").read_text())["facts"]
        by_id = {fact["id"]: fact for fact in facts}
        statement = next(s for s in summary["statements"] if s["text"].startswith("Body temperature"))
        aggregate = by_id[statement["fact_ids"][0]]
        page = ET.parse(WEEK / "evidence-preview.html")
        self.assertIn(statement["text"], "".join(page.getroot().itertext()))
        links = page.findall(".//a")
        self.assertCountEqual([a.get("href") for a in links],
                              ["#" + i for i in aggregate["source"]["derived_from_fact_ids"]])
        for link in links:
            key = link.get("href")[1:]
            fact = by_id[key]
            rows = page.findall(f".//tr[@id='{key}']")
            self.assertEqual(len(rows), 1)
            self.assertEqual([cell.text for cell in rows[0].findall("td")],
                             [fact["effective_time"], str(fact["value"]), fact["unit"],
                              fact["source"]["resource_id"]])
