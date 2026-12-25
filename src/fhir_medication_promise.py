"""Map a synthetic Medication Promise v2 export to FHIR R4 MedicationStatements.

The export has a field called ``actualTime``, but the app fills it in three ways: a
one-tap button stores the configured reminder time, a form stores what was typed
(starting from the same reminder time), and the voice path stores the time of speaking
or a spoken offset. The export does not say which. This adapter therefore states only
the day in ``effectiveDateTime`` and keeps the stored clock time in a labelled note.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fhir.resources.bundle import Bundle
from fhir.resources.medicationstatement import MedicationStatement

from fhir_export import (
    _build_patient,
    _entry_full_url,
    _rewrite_local_references,
    _synthetic_meta,
    serialize_resource,
)


INPUT_SCHEMA_VERSION = "parkinsync-medication-promise-demo-v1"
EXPORT_VERSION = "medication-promise-export/v2"
EVENT_VERSION = "care-event/v1"
SOURCE_URI = "https://veai.jp/schemas/medication-promise-export/v2.json"
EVENT_IDENTIFIER_SYSTEM = "https://veai.jp/fhir/medication-promise-event"
USE_SCOPE_SYSTEM = "https://veai.jp/fhir/CodeSystem/use-scope"
ABSENT_REASON_SYSTEM = "http://terminology.hl7.org/CodeSystem/data-absent-reason"
BUNDLE_ID = "synthetic-medication-promise-collection"
BUNDLE_FILE = f"bundle-{BUNDLE_ID}.json"
REPORT_FILE = "conversion-report.json"

JST = timezone(timedelta(hours=9))
SLOTS = ("朝", "昼", "晩", "夜8時", "夜9時")
CHANNELS = {"manual": "app screen", "alexa": "voice"}
CLOCK = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
EVENT_ID = re.compile(r"mp-[a-f0-9]{32}")

ENVELOPE_KEYS = {
    "schemaVersion", "exportedAt", "timezone", "purpose", "recordCount", "records",
    "dailyConditions", "limitations",
}
EVENT_KEYS = {
    "schemaVersion", "eventId", "eventType", "source", "patientId", "careTeamId",
    "occurredAt", "recordedAt", "localDate", "payload", "missingness", "provenance",
    "consentScope", "exportVersion", "correction",
}
EVENT_CONSTANTS = {
    "schemaVersion": EVENT_VERSION,
    "eventType": "medication_taken",
    "source": "medication-promise",
    "patientId": "self",
    "careTeamId": "household",
    "missingness": "observed",
    "consentScope": "personal_review",
    "exportVersion": EXPORT_VERSION,
}
PAYLOAD_REQUIRED = {"timing", "scheduledTime", "scheduledTimeStatus", "actualTime", "inputSource"}
PAYLOAD_OPTIONAL = {"scheduledTimeProvenance", "medicationRef", "notes"}

NEVER_IN_SOURCE = [
    "how the stored clock time was obtained (button preset, typed, or spoken)",
    "who made the entry",
    "medication name and dose",
    "doses that were not taken, and slots without a record",
]


def _require(condition: Any, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _instant(value: Any, field: str) -> datetime:
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{field} must be an ISO date-time") from error
    _require(moment.utcoffset() is not None, f"{field} must include a UTC offset")
    return moment


def _check_event(event: Any, exported_at: str, field: str) -> dict[str, Any]:
    """Accept exactly the v2 event contract; an unknown or missing key is refused."""
    _require(isinstance(event, dict) and set(event) == EVENT_KEYS, f"{field} has unexpected fields")
    for key, expected in EVENT_CONSTANTS.items():
        _require(event[key] == expected, f"{field}.{key} must be {expected}")
    event_id = event["eventId"]
    _require(isinstance(event_id, str) and EVENT_ID.fullmatch(event_id), f"{field}.eventId is invalid")
    _require(
        event["provenance"]
        == {
            "source": "medication-promise",
            "sourceRecordId": event_id,
            "recordedAt": event["recordedAt"],
            "exportedAt": exported_at,
            "transformVersion": EXPORT_VERSION,
        },
        f"{field}.provenance does not match the event",
    )
    _require(
        event["correction"] in ({"status": "original"}, {"status": "corrected"}),
        f"{field}.correction is invalid",
    )

    payload = event["payload"]
    _require(
        isinstance(payload, dict)
        and PAYLOAD_REQUIRED <= set(payload) <= PAYLOAD_REQUIRED | PAYLOAD_OPTIONAL,
        f"{field}.payload has unexpected fields",
    )
    _require(payload["timing"] in SLOTS, f"{field}.payload.timing is invalid")
    _require(payload["inputSource"] in CHANNELS, f"{field}.payload.inputSource is invalid")
    stored = payload["actualTime"]
    _require(isinstance(stored, str) and CLOCK.fullmatch(stored), f"{field}.payload.actualTime is invalid")
    try:
        date.fromisoformat(event["localDate"])
    except (TypeError, ValueError) as error:
        raise ValueError(f"{field}.localDate must be an ISO date") from error
    _require(
        event["occurredAt"] == f"{event['localDate']}T{stored}:00+09:00",
        f"{field}.occurredAt does not match localDate and actualTime",
    )
    _require(
        _instant(event["recordedAt"], f"{field}.recordedAt") <= _instant(exported_at, "exportedAt"),
        f"{field}.recordedAt is later than the export",
    )

    scheduled = payload["scheduledTime"]
    if payload["scheduledTimeStatus"] == "unknown":
        _require(
            scheduled is None and "scheduledTimeProvenance" not in payload,
            f"{field}.payload has a schedule marked unknown",
        )
    else:
        _require(
            payload["scheduledTimeStatus"] == "recorded_snapshot"
            and isinstance(scheduled, str)
            and CLOCK.fullmatch(scheduled)
            and isinstance(payload.get("scheduledTimeProvenance"), dict)
            and set(payload["scheduledTimeProvenance"]) == {"settingsUpdatedAt", "capturedAt"},
            f"{field}.payload has an incomplete schedule",
        )
    return event


def _load_events(record: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    _require(record.get("classification") == "synthetic", "only synthetic input is accepted")
    _require(
        record.get("schema_version") == INPUT_SCHEMA_VERSION,
        f"schema_version must be {INPUT_SCHEMA_VERSION}",
    )
    export = record.get("export")
    _require(isinstance(export, dict) and set(export) == ENVELOPE_KEYS, "export has unexpected fields")
    _require(export["schemaVersion"] == EXPORT_VERSION, f"export must be {EXPORT_VERSION}")
    _require(export["timezone"] == "Asia/Tokyo", "export timezone must be Asia/Tokyo")
    _require(export["purpose"] == "personal_review", "export purpose must be personal_review")
    _require(
        isinstance(export["records"], list) and isinstance(export["dailyConditions"], list),
        "export records and dailyConditions must be arrays",
    )
    events = [
        _check_event(event, export["exportedAt"], f"records[{index}]")
        for index, event in enumerate(export["records"])
    ]
    _require(export["recordCount"] == len(events), "recordCount does not match the records")
    _require(len({event["eventId"] for event in events}) == len(events), "eventId must be unique")
    return export, events


def _withheld_reason(event: dict[str, Any], slot_counts: Counter) -> str | None:
    if slot_counts[(event["localDate"], event["payload"]["timing"])] > 1:
        # A restated entry and a second dose look the same in the export.
        return "same-day-and-slot-recorded-more-than-once"
    saved_day = _instant(event["recordedAt"], "recordedAt").astimezone(JST).date()
    if saved_day < date.fromisoformat(event["localDate"]):
        return "saved-before-the-day-it-describes"
    return None


def _statement(event: dict[str, Any], patient_reference: str) -> MedicationStatement:
    payload = event["payload"]
    scheduled = payload["scheduledTime"]
    dosage: dict[str, Any] = {"text": f"Reminder slot {payload['timing']}; scheduled time unknown"}
    if scheduled is not None:
        dosage = {
            "text": f"Reminder slot {payload['timing']}; scheduled {scheduled} (saved reminder setting)",
            "timing": {"event": [f"{event['localDate']}T{scheduled}:00+09:00"]},
        }
    note = (
        f"Clock time stored by the app: {payload['actualTime']} Asia/Tokyo, entered by "
        f"{CHANNELS[payload['inputSource']]}. The export does not say whether this is the time of "
        "intake, a button preset, or the time of speaking, so only the day is stated as effective. "
        "Intake was not independently confirmed."
    )
    corrected = event["correction"]["status"] == "corrected"
    if corrected:
        note += " The entry was changed after it was first saved; the time of the change is not exported."

    meta = _synthetic_meta()
    meta["source"] = SOURCE_URI
    meta["tag"].append(
        {"system": USE_SCOPE_SYSTEM, "code": "personal-review", "display": "Personal review only"}
    )
    resource = {
        "resourceType": "MedicationStatement",
        "id": f"synthetic-{event['eventId']}",
        "meta": meta,
        "identifier": [{"system": EVENT_IDENTIFIER_SYSTEM, "value": event["eventId"]}],
        "status": "completed",
        "medicationCodeableConcept": {
            "coding": [{"system": ABSENT_REASON_SYSTEM, "code": "unknown", "display": "Unknown"}],
            "text": "Medication not identified in the source record",
        },
        "subject": {"reference": patient_reference},
        "effectiveDateTime": event["localDate"],
        "dosage": [dosage],
        "note": [{"text": note}],
    }
    if not corrected:
        # recordedAt is the first save. It cannot date a statement whose content changed later.
        resource["dateAsserted"] = event["recordedAt"]
    return MedicationStatement.parse_obj(resource)


def _stored_time_check(event: dict[str, Any]) -> str:
    """Describe the stored time for a reviewer. This never changes the FHIR output."""
    payload = event["payload"]
    if _instant(event["occurredAt"], "occurredAt") > _instant(event["recordedAt"], "recordedAt"):
        return "later-than-first-save"
    if payload["scheduledTime"] is None:
        return "schedule-unknown"
    return "equals-schedule" if payload["scheduledTime"] == payload["actualTime"] else "differs-from-schedule"


def convert(record: dict[str, Any]) -> tuple[Bundle, dict[str, Any]]:
    """Return a read-only collection Bundle and a report of everything it leaves out."""
    export, events = _load_events(record)
    patient = _build_patient(record)
    patient_reference = f"Patient/{patient.id}"
    slot_counts = Counter((event["localDate"], event["payload"]["timing"]) for event in events)

    statements, converted, withheld = [], [], []
    for event in events:
        reason = _withheld_reason(event, slot_counts)
        if reason:
            withheld.append({"event_id": event["eventId"], "reason": reason})
            continue
        statement = _statement(event, patient_reference)
        statements.append(statement)
        left_out = [key for key in ("medicationRef", "notes") if key in event["payload"]]
        if event["correction"]["status"] == "corrected":
            left_out.append("recordedAt")
        converted.append(
            {
                "event_id": event["eventId"],
                "resource": f"MedicationStatement/{statement.id}",
                "stored_time": event["payload"]["actualTime"],
                "stored_time_check": _stored_time_check(event),
                "left_out": left_out,
            }
        )

    payloads = [json.loads(item.json(exclude_none=True, by_alias=True)) for item in [patient, *statements]]
    full_urls = {
        f"{item['resourceType']}/{item['id']}": _entry_full_url(item["resourceType"], item["id"])
        for item in payloads
    }
    bundle = Bundle.parse_obj(
        {
            "resourceType": "Bundle",
            "id": BUNDLE_ID,
            "meta": _synthetic_meta(),
            "type": "collection",
            "entry": [
                {
                    "fullUrl": full_urls[f"{item['resourceType']}/{item['id']}"],
                    "resource": _rewrite_local_references(item, full_urls),
                }
                for item in payloads
            ],
        }
    )
    report = {
        "bundle_file": BUNDLE_FILE,
        "classification": "synthetic",
        "source_contract": EXPORT_VERSION,
        "source_app_commit": record.get("source_app_commit"),
        "counts": {
            "source_records": len(events),
            "statements": len(statements),
            "withheld": len(withheld),
            "daily_conditions_not_mapped": len(export["dailyConditions"]),
        },
        "converted": converted,
        "withheld": withheld,
        "never_in_source": NEVER_IN_SOURCE,
    }
    return bundle, report


def render_outputs(record: dict[str, Any]) -> dict[str, str]:
    bundle, report = convert(record)
    return {
        BUNDLE_FILE: serialize_resource(bundle),
        REPORT_FILE: json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    }
