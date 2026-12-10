"""Report FHIR time slots whose value is supported only by a *scheduled* time.

The synthetic exporter (``src/fhir_export.py``) builds every MedicationStatement
time from ``recorded_date`` + ``scheduled_time`` + ``timezone`` and writes the
same instant into ``effectiveDateTime``, ``dateAsserted`` and
``dosage.timing.event``. A write/read-back comparison of those values passes,
because the server returns exactly what was sent. The comparison cannot tell
that two of the three slots claim more than the source record holds:

* ``effectiveDateTime`` on a ``completed`` statement reads as "taken at this
  time", but the source only says ``taken: true`` for a scheduled slot.
* ``dateAsserted`` reads as "the statement was recorded at this time", but the
  source has no recording time at all.

This module does not change the exporter or any generated artifact. It reads a
source record and a transaction Bundle (plain JSON, standard library only) and
lists each slot whose value equals the scheduled instant while the source has no
field that supports that meaning. It is a reviewer aid for the synthetic demo,
not a conformance validator and not a statement about any real record.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

REPORT_VERSION = "parkinsync-fhir-time-semantics-v1"

# Source fields that would support each slot's meaning if a future schema
# carried them. Schema ``parkinsync-fhir-demo-v1`` carries neither.
SUPPORTING_SOURCE_FIELD = {
    "effectiveDateTime": "taken_at",
    "dateAsserted": "recorded_at",
}

SLOT_MEANING = {
    ("effectiveDateTime", "completed"): "administration time",
    ("effectiveDateTime", "not-taken"): "time the dose was not taken",
    ("dateAsserted", "completed"): "time the statement was recorded",
    ("dateAsserted", "not-taken"): "time the statement was recorded",
}

# A not-taken statement placed at its scheduled slot is a reasonable reading of
# "this scheduled dose was not taken"; it is reported as a note, not a finding.
SEVERITY = {
    ("effectiveDateTime", "completed"): "finding",
    ("effectiveDateTime", "not-taken"): "note",
    ("dateAsserted", "completed"): "finding",
    ("dateAsserted", "not-taken"): "finding",
}


def _scheduled_instant(record: dict[str, Any], scheduled_time: str) -> datetime:
    return datetime.fromisoformat(
        f"{record['recorded_date']}T{scheduled_time}:00{record['timezone']}"
    )


def _same_instant(value: Any, instant: datetime) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value) == instant
    except ValueError:
        return False


def _medication_statements(bundle: dict[str, Any]) -> dict[str, dict[str, Any]]:
    statements: dict[str, dict[str, Any]] = {}
    for entry in bundle.get("entry", []):
        resource = entry.get("resource", {})
        if resource.get("resourceType") == "MedicationStatement":
            statements[resource["id"]] = resource
    return statements


def round_trip_identity(sent: dict[str, Any], returned: dict[str, Any]) -> bool:
    """The check a value-for-value round trip performs: every time slot matches."""
    sent_statements = _medication_statements(sent)
    returned_statements = _medication_statements(returned)
    if sent_statements.keys() != returned_statements.keys():
        return False
    for statement_id, resource in sent_statements.items():
        other = returned_statements[statement_id]
        for slot in SUPPORTING_SOURCE_FIELD:
            if resource.get(slot) != other.get(slot):
                return False
    return True


def check(record: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    """Return a deterministic report of scheduled-only time slots."""
    statements = _medication_statements(bundle)
    items: list[dict[str, Any]] = []
    for medication in record.get("medications", []):
        statement = statements.get(medication["id"])
        if statement is None:
            continue
        status = statement.get("status")
        instant = _scheduled_instant(record, medication["scheduled_time"])
        for slot, source_field in SUPPORTING_SOURCE_FIELD.items():
            if medication.get(source_field) is not None:
                continue
            if not _same_instant(statement.get(slot), instant):
                continue
            items.append(
                {
                    "resource": f"MedicationStatement/{statement['id']}",
                    "status": status,
                    "slot": slot,
                    "value": statement[slot],
                    "reads_as": SLOT_MEANING.get((slot, status), "unclassified"),
                    "source_support": f"scheduled_time only; no {source_field}",
                    "severity": SEVERITY.get((slot, status), "finding"),
                }
            )
    return {
        "report_version": REPORT_VERSION,
        "round_trip_identity_would_pass": round_trip_identity(bundle, bundle),
        "findings": sum(1 for item in items if item["severity"] == "finding"),
        "notes": sum(1 for item in items if item["severity"] == "note"),
        "items": items,
    }


def check_files(record_path: Path, bundle_path: Path) -> dict[str, Any]:
    record = json.loads(record_path.read_text(encoding="utf-8"))
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    return check(record, bundle)
