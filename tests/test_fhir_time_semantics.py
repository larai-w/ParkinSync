"""The round trip passes, yet two time slots claim more than the source holds."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fhir_time_semantics import check, round_trip_identity  # noqa: E402

RECORD = json.loads((ROOT / "fhir" / "synthetic_normalized_record.json").read_text(encoding="utf-8"))
BUNDLE = json.loads(
    (ROOT / "fhir" / "generated" / "bundle-synthetic-transaction-bundle.json").read_text(encoding="utf-8")
)


def _statement(bundle: dict, statement_id: str) -> dict:
    for entry in bundle["entry"]:
        resource = entry["resource"]
        if resource.get("resourceType") == "MedicationStatement" and resource["id"] == statement_id:
            return resource
    raise KeyError(statement_id)


class RoundTripPassesTest(unittest.TestCase):
    def test_value_for_value_round_trip_is_green(self) -> None:
        returned = json.loads(json.dumps(BUNDLE))  # what an echoing server sends back
        self.assertTrue(round_trip_identity(BUNDLE, returned))

    def test_round_trip_catches_a_changed_value(self) -> None:
        returned = copy.deepcopy(BUNDLE)
        _statement(returned, "synthetic-medication-morning")["effectiveDateTime"] = "2035-01-01T07:05:00+09:00"
        self.assertFalse(round_trip_identity(BUNDLE, returned))


class ScheduledOnlySlotsTest(unittest.TestCase):
    def test_current_demo_reports_three_findings_and_one_note(self) -> None:
        report = check(RECORD, BUNDLE)
        self.assertTrue(report["round_trip_identity_would_pass"])
        self.assertEqual(report["findings"], 3)
        self.assertEqual(report["notes"], 1)
        flagged = {(item["resource"], item["slot"], item["severity"]) for item in report["items"]}
        self.assertEqual(
            flagged,
            {
                ("MedicationStatement/synthetic-medication-morning", "effectiveDateTime", "finding"),
                ("MedicationStatement/synthetic-medication-morning", "dateAsserted", "finding"),
                ("MedicationStatement/synthetic-medication-lunch", "effectiveDateTime", "note"),
                ("MedicationStatement/synthetic-medication-lunch", "dateAsserted", "finding"),
            },
        )

    def test_dosage_timing_is_not_flagged(self) -> None:
        # dosage.timing.event is where a scheduled instant belongs.
        report = check(RECORD, BUNDLE)
        self.assertNotIn("dosage", {item["slot"] for item in report["items"]})

    def test_source_fields_that_support_the_meaning_clear_the_findings(self) -> None:
        record = copy.deepcopy(RECORD)
        for medication in record["medications"]:
            medication["recorded_at"] = "2035-01-01T20:00:00+09:00"
            if medication["taken"]:
                medication["taken_at"] = "2035-01-01T07:12:00+09:00"
        report = check(record, BUNDLE)
        self.assertEqual(report["findings"], 0)
        self.assertEqual(report["notes"], 1)  # not-taken slot without taken_at stays a note

    def test_offset_spelling_does_not_hide_a_match(self) -> None:
        bundle = copy.deepcopy(BUNDLE)
        _statement(bundle, "synthetic-medication-morning")["dateAsserted"] = "2034-12-31T22:00:00+00:00"
        report = check(RECORD, bundle)
        slots = {(item["resource"], item["slot"]) for item in report["items"]}
        self.assertIn(("MedicationStatement/synthetic-medication-morning", "dateAsserted"), slots)

    def test_report_is_deterministic(self) -> None:
        self.assertEqual(json.dumps(check(RECORD, BUNDLE), sort_keys=True), json.dumps(check(RECORD, BUNDLE), sort_keys=True))


if __name__ == "__main__":
    unittest.main()
