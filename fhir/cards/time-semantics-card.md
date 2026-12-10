# Reproduction card: a green round trip that still says too much

**One command:** `python scripts/check_fhir_time_semantics.py`
**Tests:** `python -m unittest tests.test_fhir_time_semantics -v` (standard library only)
**Scope:** the synthetic base demo (`fhir/synthetic_normalized_record.json` →
`fhir/generated/bundle-synthetic-transaction-bundle.json`). No real record is involved.

## What passes

The exporter builds each MedicationStatement time from `recorded_date + scheduled_time + timezone`
and writes that one instant into three places: `effectiveDateTime`, `dateAsserted` and
`dosage.timing.event` (see the mapping table in [`fhir/README.md`](../README.md)). The ephemeral
HAPI round trip compares what was sent with what comes back, value for value. Every value matches,
so the round trip is green — correctly, because the server preserved the data.

## Why it is still wrong

A round trip proves the **values** survived. It cannot prove the **meaning** was supported in the
first place. The source record for the morning dose says only:

```json
{ "scheduled_time": "07:00", "taken": true }
```

| Slot | Value | How a reader takes it | What the source supports |
|---|---|---|---|
| `dosage.timing.event` | 07:00 | the scheduled time | ✅ the scheduled time |
| `effectiveDateTime` (completed) | 07:00 | the dose was **taken at 07:00** | ❌ only that it was taken, at some time |
| `dateAsserted` | 07:00 | the statement was **recorded at 07:00** | ❌ no recording time exists |
| `effectiveDateTime` (not-taken) | 12:00 | the 12:00 dose was not taken | ⚠️ reasonable reading; reported as a note |

A downstream system that computes "minutes late" or "recorded promptly" from these slots would get a
clean, precise, and unsupported answer. Nothing in the pipeline would turn red.

## What the check does

`src/fhir_time_semantics.py` reads the source record and the Bundle as plain JSON. For each
MedicationStatement it reports a slot when its instant equals the scheduled instant (offset-aware)
**and** the source has no field that would support that slot's meaning (`taken_at` for
`effectiveDateTime`, `recorded_at` for `dateAsserted`). On the current demo it reports
**3 findings and 1 note**. If the source carried those fields, the findings would clear; the test
suite shows both directions.

## What this card does not change

- The exporter, the generated Bundles, their digests, and the national-profile derivatives are
  unchanged by this card.
- A fix is proposed separately in [#136](https://github.com/larai-w/ParkinSync/pull/136): keep the
  scheduled instant in `dosage.timing.event` and omit `effective[x]` and `dateAsserted` when the
  input has no observed time. Run against the single-day Bundle regenerated on that branch, this
  check reports **0 findings and 0 notes**:

  ```bash
  python scripts/check_fhir_time_semantics.py --bundle <#136>/fhir/generated/bundle-synthetic-transaction-bundle.json
  ```

  The card and the fix are independent: the card documents the gap and gives a reviewer a way to
  see it close.
- The check is not wired into CI as a gate. `--strict` exits 1 when findings exist, for use once a
  fix is chosen.
- The weekly, NZ Base and JP Core Bundles use the same mapping but are not checked by this card.
- This is a reviewer aid for a synthetic demo. It is not an HL7 conformance check and makes no claim
  about any real person's medication.

## The point, in one line

**"It round-trips" answers "did the server keep my data?" — not "did my data say this?"** Integration
tests need both questions, and only the second one needs the source record.
