# Medication Promise export to FHIR R4

This offline adapter converts a **synthetic** `medication-promise-export/v2` file from
[Medication Promise](https://github.com/larai-w/medication-promise-app) into FHIR R4
`MedicationStatement` resources. It sends nothing and accepts no real records.

```bash
python scripts/generate_medication_promise_fhir.py --check
PYTHONPATH=src python -m unittest tests.test_fhir_medication_promise -v
```

## The problem: `actualTime` is not always the time of intake

The export has separate fields for the stored time, the save time, and the scheduled time. The stored
time is called `actualTime`, but the app fills it in three ways:

| How the entry was made | What is stored |
|---|---|
| One-tap button | the configured reminder time, whenever the button is pressed |
| Form | the time in the form, which starts at the same reminder time |
| Voice | the time of speaking, or a spoken offset such as "30 minutes ago" |

The export does not say which one was used. In the fixture, one entry stores 08:00 but was saved at
07:50. Copying `actualTime` into `effectiveDateTime` would claim a time of intake that the source does
not support.

## Mapping

| Source | FHIR R4 target | Rule |
|---|---|---|
| `localDate` | `effectiveDateTime` | Day precision only |
| `payload.actualTime`, `inputSource` | `note` | Kept, with a statement that its meaning is unknown |
| `recordedAt` | `dateAsserted` | First save. Omitted when the entry was corrected, because the time of the change is not exported |
| `payload.scheduledTime` (`recorded_snapshot`) | `dosage.timing.event` | Labelled as a saved reminder setting |
| `payload.scheduledTime` (`unknown`) | `dosage.text` | Stated as unknown; no default is used |
| `eventType=medication_taken` | `status=completed` | One recorded dose. It does not confirm intake |
| medication name | `medicationCodeableConcept` | `data-absent-reason` `unknown`; the export has no name |
| `eventId` | `id`, `identifier` | A later export of the same record gives the same resource |
| `consentScope=personal_review` | `meta.tag` | The use limit travels with the resource |

`MedicationStatement` is used instead of `MedicationAdministration` because the source is a report, not
an observed administration.

## What the adapter does not convert

- **Two entries for the same day and slot** are withheld. A restated entry and a second dose look the
  same in the export.
- **An entry saved before the day it describes** is withheld.
- **A slot without an entry** produces nothing. It is never turned into `not-taken`.
- Notes, the opaque medication reference, and daily condition scores are not copied. The person who made
  the entry is unknown, so `informationSource` is omitted.

`generated/conversion-report.json` lists every converted and withheld record and what was left out.

## Fixture and evidence boundary

`synthetic-export-v2.json` was produced by the app's own export code at the commit in
`source_app_commit` and checked against the app's v2 JSON Schema. Its dates are in 2035. CI checks that
the output is reproducible and runs the HL7 Validator on the Bundle with terminology lookups disabled.

This is not validation against a national profile, a clinical record, or an adherence measure. It has
not been tested with a real export. Stating a clock time as effective would need one new field in the
app: how the time was entered.
