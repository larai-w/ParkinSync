import json
import re
import unittest
from copy import deepcopy
from pathlib import Path

from fhir_export import load_record
from fhir_medication_promise import BUNDLE_FILE, REPORT_FILE, convert, render_outputs


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "fhir" / "medication-promise"


class MedicationPromiseFhirTests(unittest.TestCase):
    def setUp(self):
        self.record = load_record(DEMO / "synthetic-export-v2.json")
        self.events = self.record["export"]["records"]

    def run_convert(self, record=None):
        bundle, report = convert(record or self.record)
        payload = json.loads(bundle.json(exclude_none=True, by_alias=True))
        statements = {
            entry["resource"]["identifier"][0]["value"]: entry["resource"]
            for entry in payload["entry"]
            if entry["resource"]["resourceType"] == "MedicationStatement"
        }
        return payload, statements, report

    def event(self, day, slot):
        return next(
            e for e in self.events if e["localDate"] == day and e["payload"]["timing"] == slot
        )

    def set_time(self, event, clock):
        event["payload"]["actualTime"] = clock
        event["occurredAt"] = f"{event['localDate']}T{clock}:00+09:00"

    def assert_refused(self, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            convert(self.record)

    def test_tracked_output_is_reproducible(self):
        for name, content in render_outputs(self.record).items():
            self.assertEqual(content, (DEMO / "generated" / name).read_text(encoding="utf-8"), name)
        self.assertEqual(
            {path.name for path in (DEMO / "generated").iterdir()}, {BUNDLE_FILE, REPORT_FILE}
        )

    def test_effective_time_never_claims_a_clock_time(self):
        _, statements, _ = self.run_convert()
        self.assertEqual(len(statements), 5)
        for event in self.events:
            statement = statements.get(event["eventId"])
            if statement:
                self.assertEqual(statement["effectiveDateTime"], event["localDate"])
                self.assertRegex(statement["effectiveDateTime"], r"^\d{4}-\d{2}-\d{2}$")

    def test_stored_time_is_kept_in_the_note_with_its_uncertainty(self):
        _, statements, _ = self.run_convert()
        event = self.event("2035-01-15", "昼")
        note = statements[event["eventId"]]["note"][0]["text"]
        self.assertIn("12:25", note)
        self.assertIn("does not say whether", note)

    def test_schedule_and_save_time_stay_in_their_own_elements(self):
        _, statements, _ = self.run_convert()
        event = self.event("2035-01-15", "昼")
        statement = statements[event["eventId"]]
        self.assertEqual(statement["dosage"][0]["timing"]["event"], ["2035-01-15T12:00:00+09:00"])
        self.assertEqual(statement["dateAsserted"], "2035-01-15T03:26:00+00:00")
        self.assertNotIn("doseAndRate", statement["dosage"][0])

    def test_unknown_schedule_is_stated_and_not_filled_in(self):
        _, statements, _ = self.run_convert()
        dosage = statements[self.event("2035-01-15", "晩")["eventId"]]["dosage"][0]
        self.assertNotIn("timing", dosage)
        self.assertIn("scheduled time unknown", dosage["text"])

    def test_corrected_entry_has_no_assertion_date(self):
        _, statements, report = self.run_convert()
        event = self.event("2035-01-16", "昼")
        statement = statements[event["eventId"]]
        self.assertNotIn("dateAsserted", statement)
        self.assertIn("changed after it was first saved", statement["note"][0]["text"])
        row = next(r for r in report["converted"] if r["event_id"] == event["eventId"])
        self.assertIn("recordedAt", row["left_out"])

    def test_repeated_slot_is_withheld_not_counted_twice(self):
        _, statements, report = self.run_convert()
        repeated = {e["eventId"] for e in self.events if e["payload"]["timing"] == "夜8時"}
        self.assertEqual(len(repeated), 2)
        self.assertFalse(repeated & set(statements))
        self.assertEqual({row["event_id"] for row in report["withheld"]}, repeated)

    def test_entry_saved_before_its_day_is_withheld(self):
        event = self.event("2035-01-15", "朝")
        event["recordedAt"] = event["provenance"]["recordedAt"] = "2035-01-14T14:59:59.000Z"
        _, statements, report = self.run_convert()
        self.assertNotIn(event["eventId"], statements)
        self.assertIn("saved-before-the-day-it-describes", {r["reason"] for r in report["withheld"]})

    def test_slot_without_a_record_produces_nothing(self):
        payload, statements, report = self.run_convert()
        self.assertNotIn("not-taken", json.dumps(payload))
        self.assertEqual({s["status"] for s in statements.values()}, {"completed"})
        counts = report["counts"]
        self.assertEqual(counts["statements"] + counts["withheld"], counts["source_records"])

        self.record["export"].update(records=[], recordCount=0)
        payload, statements, _ = self.run_convert()
        self.assertEqual(statements, {})
        self.assertEqual([e["resource"]["resourceType"] for e in payload["entry"]], ["Patient"])

    def test_private_text_and_opaque_references_do_not_leave(self):
        event = self.event("2035-01-15", "昼")
        event["payload"]["notes"] = "SYNTHETIC-NOTE-NEVER-COPY"
        text = "".join(render_outputs(self.record).values())
        for token in ("SYNTHETIC-NOTE-NEVER-COPY", event["payload"]["medicationRef"], "household"):
            self.assertNotIn(token, text)

    def test_who_reported_is_not_guessed(self):
        _, statements, _ = self.run_convert()
        for statement in statements.values():
            self.assertNotIn("informationSource", statement)

    def test_a_later_export_of_the_same_records_gives_the_same_bundle(self):
        before = render_outputs(self.record)[BUNDLE_FILE]
        later = deepcopy(self.record)
        later["export"]["exportedAt"] = "2035-02-01T00:00:00.000Z"
        for event in later["export"]["records"]:
            event["provenance"]["exportedAt"] = "2035-02-01T00:00:00.000Z"
        self.assertEqual(before, render_outputs(later)[BUNDLE_FILE])

    def test_references_resolve_and_every_resource_is_tagged_synthetic(self):
        payload, statements, _ = self.run_convert()
        self.assertEqual(payload["type"], "collection")
        patient_url = payload["entry"][0]["fullUrl"]
        for statement in statements.values():
            self.assertEqual(statement["subject"]["reference"], patient_url)
        for entry in payload["entry"]:
            self.assertIn("synthetic", {tag["code"] for tag in entry["resource"]["meta"]["tag"]})

    def test_only_marked_synthetic_v2_input_is_accepted(self):
        for change, pattern in (
            ({"classification": "production"}, "synthetic"),
            ({"schema_version": "other"}, "schema_version"),
            ({"export": {**self.record["export"], "schemaVersion": "medication-promise-export/v1"}}, "v2"),
            ({"export": {**self.record["export"], "purpose": "research"}}, "purpose"),
            ({"export": {**self.record["export"], "recordCount": 6}}, "recordCount"),
            ({"export": {**self.record["export"], "extra": 1}}, "unexpected fields"),
        ):
            with self.subTest(pattern=pattern), self.assertRaisesRegex(ValueError, pattern):
                convert({**self.record, **change})

    def test_a_raw_app_export_is_refused(self):
        with self.assertRaisesRegex(ValueError, "synthetic"):
            convert(self.record["export"])

    def test_malformed_events_are_refused(self):
        original = deepcopy(self.events[0])
        cases = {
            "unexpected fields": lambda e: e.update(actorRole="family"),
            "eventType": lambda e: e.update(eventType="medication_missed"),
            "missingness": lambda e: e.update(missingness="confirmed_none"),
            "eventId": lambda e: e.update(eventId="mp-1"),
            "provenance": lambda e: e["provenance"].update(sourceRecordId="mp-" + "0" * 32),
            "correction": lambda e: e.update(correction={"status": "deleted"}),
            "occurredAt": lambda e: e.update(occurredAt="2035-01-15T08:01:00+09:00"),
            "actualTime": lambda e: e["payload"].update(actualTime="24:00"),
            "timing": lambda e: e["payload"].update(timing="深夜"),
            "marked unknown": lambda e: e["payload"].update(scheduledTimeStatus="unknown"),
            "incomplete schedule": lambda e: e["payload"].pop("scheduledTimeProvenance"),
            "payload has unexpected": lambda e: e["payload"].update(taken=False),
        }
        for pattern, change in cases.items():
            self.events[0] = deepcopy(original)
            change(self.events[0])
            with self.subTest(pattern=pattern):
                self.assert_refused(pattern)

    def test_a_save_time_without_offset_or_after_the_export_is_refused(self):
        for value, pattern in (("2035-01-15T08:20:00", "UTC offset"), ("2035-03-01T00:00:00Z", "later than")):
            self.events[0]["recordedAt"] = self.events[0]["provenance"]["recordedAt"] = value
            with self.subTest(value=value):
                self.assert_refused(pattern)

    def test_duplicate_event_ids_are_refused(self):
        self.events.append(deepcopy(self.events[0]))
        self.record["export"]["recordCount"] += 1
        self.assert_refused("unique")

    def test_report_describes_the_stored_time_without_changing_the_output(self):
        event = self.event("2035-01-15", "朝")
        _, before, report = self.run_convert()
        checks = {row["event_id"]: row["stored_time_check"] for row in report["converted"]}
        self.assertEqual(checks[event["eventId"]], "equals-schedule")
        self.set_time(event, "08:05")
        _, after, report = self.run_convert()
        checks = {row["event_id"]: row["stored_time_check"] for row in report["converted"]}
        self.assertEqual(checks[event["eventId"]], "differs-from-schedule")
        strip = lambda s: {k: v for k, v in s.items() if k != "note"}
        self.assertEqual(strip(before[event["eventId"]]), strip(after[event["eventId"]]))
        self.assertTrue(re.search("08:05", after[event["eventId"]]["note"][0]["text"]))


if __name__ == "__main__":
    unittest.main()
