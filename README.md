# ParkinSync

**A serverless data pipeline that bridges paper-based caregiver logs with cloud analytics for Parkinson's Disease care.**

Caregiver observations written on structured paper forms are extracted by AWS Textract, enriched with weather and indoor temperature telemetry, and normalized into a 25-column schema for exploratory analysis. The current OCR handler automatically appends extracted rows to the Master sheet; an operator must review those imported rows before treating them as verified observations.

**Status:** In development (v1.3.0)

### Open-source collaboration

- **Home Assistant** — **Merged** PR: [Accessible names for analytics consent switches](https://github.com/home-assistant/frontend/pull/54083)
- **Microduck** — **Merged** PR: [Fresh camera snapshots through robotctl and console HTTP](https://github.com/pollen-robotics/microduck/pull/241)
- **stack-chan** — **In review** PR: [READMEs for the smoke-test and calibration mods](https://github.com/stack-chan/stack-chan/pull/904)

[Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [Changelog](CHANGELOG.md)

- Quick start for first contributions: open an issue with [Good first issue](https://github.com/larai-w/ParkinSync/issues/new?template=good-first-issue.yml).
- For code changes, open a pull request from [Compare changes](https://github.com/larai-w/ParkinSync/compare).

[![CI](https://github.com/larai-w/ParkinSync/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/larai-w/ParkinSync/actions/workflows/ci.yml?query=branch%3Amain)
[![Security baseline](https://github.com/larai-w/ParkinSync/actions/workflows/security-baseline.yml/badge.svg?branch=main)](https://github.com/larai-w/ParkinSync/actions/workflows/security-baseline.yml?query=branch%3Amain)

---

## Five-minute FHIR review

The FHIR path is fully present on `main`; it is not a generated-artifact-only demonstration. A
technical reviewer can follow the evidence in this order:

| Review question | Direct evidence | What to verify |
|---|---|---|
| How are ParkinSync fields mapped without inventing clinical meaning? | [`src/fhir_export.py`](src/fhir_export.py) and the [mapping boundary](fhir/README.md) | Reviewed LOINC/UCUM mappings, explicit medication fields, synthetic-only enforcement, and fail-closed input checks |
| Does the transaction resolve and validate? | [Generated R4 transaction Bundle](fhir/generated/bundle-synthetic-transaction-bundle.json) and [`tests/test_fhir_export.py`](tests/test_fhir_export.py) | Deterministic `fullUrl` values, matching `PUT` requests, Patient reference resolution, and independent HL7 Validator CI |
| How is GenAI grounding enforced? | [`src/fhir_summary.py`](src/fhir_summary.py), [fact bundle](fhir/summary/generated/fact-bundle.json), and [offline summary](fhir/summary/generated/offline-summary.json) | Stable fact IDs, value-level FHIRPath provenance, exact-number checks, mandatory citations, and human review |
| Does the summary cover a real seven-day evidence window? | [`src/fhir_weekly.py`](src/fhir_weekly.py), [weekly transaction Bundle](fhir/weekly/generated/bundle-synthetic-weekly-transaction-bundle.json), and [weekly summary](fhir/weekly/generated/weekly-summary.json) | 30 FHIR resources, 28 event facts, 3 traceable aggregate facts, complete daily coverage, and structured missingness |
| Does a FHIR server accept and preserve the transaction? | [`src/fhir_roundtrip.py`](src/fhir_roundtrip.py), [round-trip contract](fhir/server/roundtrip-contract.json), and [dedicated workflow](.github/workflows/fhir-roundtrip.yml) | Pinned ephemeral HAPI R4, transaction-response checks, 30 logical-ID reads, synthetic-tag retention, and exact semantic comparison |
| Is national-profile handling abstracted without erasing country differences? | [`src/fhir_jurisdiction.py`](src/fhir_jurisdiction.py), [`src/fhir_nzbase.py`](src/fhir_nzbase.py), and [`src/fhir_jpcore.py`](src/fhir_jpcore.py) | One fail-closed overlay contract, separate reviewed profile maps, optional structural overlays, and country-specific no-inference checks |
| Does each national derivative have reproducible evidence? | [NZ Base Bundle](fhir/nzbase/generated/bundle-synthetic-weekly-nzbase-transaction-bundle.json), [NZ manifest](fhir/nzbase/generated/manifest.json), [JP Core Bundle](fhir/jpcore/generated/bundle-synthetic-weekly-jpcore-transaction-bundle.json), and [JP manifest](fhir/jpcore/generated/manifest.json) | Pinned NZ Base 3.1.0 and JP Core 1.2.0 packages, exact profile counts, source/derivative digests, and independent IG validation |
| What happens with adversarial or incomplete input? | [`tests/test_fhir_summary.py`](tests/test_fhir_summary.py) and [evaluation cases](fhir/summary/evaluation-cases.json) | Rejection of changed numbers, uncited claims, omitted `not-taken` medication, conflicting timestamps, clinical advice, and prompt-injection text |
| Is the evidence reproducible and continuously checked? | [CI workflow](.github/workflows/ci.yml), [latest main CI](https://github.com/larai-w/ParkinSync/actions/workflows/ci.yml?query=branch%3Amain), and [latest security baseline](https://github.com/larai-w/ParkinSync/actions/workflows/security-baseline.yml?query=branch%3Amain) | Deterministic regeneration, public-artifact policy, full test suite, HL7 Validator CLI, secret scan, and dependency audit |

The fixture year **2035 is intentional**: a conspicuous future date, synthetic IDs, and
`meta.tag=synthetic` reduce the risk that demonstration records are mistaken for current participant
data. It is not a forecast or a real care period.

**Evidence boundary:** this proves a synthetic base FHIR R4 transaction, grounded-summary software
path, round trip through one pinned ephemeral HAPI server, and bounded instance validation against
reviewed NZ Base 3.1.0 and JP Core 1.2.0 profiles. It does not claim complete national use-case,
arbitrary-server, terminology-server, patient-summary, identity integration, clinical,
medical-device, treatment, security, performance, or regulatory conformance. No participant or
production record is transmitted.

The summary gate is not a semantic correctness check. To audit its boundaries with
authored synthetic controls, run `python scripts/evaluate_summary_gate.py` after
installing `requirements-fhir.txt`. It prints a deterministic JSON report and exits
with status 1 when a candidate error is missed, a benign control is rejected, or an
invalid source is not blocked. No model or network is used.

The current 12-case audit finds 4 candidate errors detected, 3 missed (negation,
unit substitution, and swapped temporal values), 2 invalid inputs blocked before
summarization, and 3 unsupported narrative categories. Each candidate mutation has
an accepted benign control. Source blocks and unsupported cases are reported
separately from detections. These English synthetic examples are not a clinical
benchmark or evidence of Japanese-language coverage; accepted summaries still
require human review and cannot be shared automatically.

The repository currently validates explicit synthetic ParkinSync records. It does not ingest GutPacer
or Medication Promise production exports, connect to a clinical EHR, or claim a live cross-product
FHIR integration. These boundaries keep the public demonstration reproducible and prevent
participant data from being treated as clinical interoperability evidence.

The initial structured caregiver-observation contract is defined in
[`docs/schemas/caregiver-observation-v1.schema.json`](docs/schemas/caregiver-observation-v1.schema.json)
and exercised only by the synthetic fixture in `tests/fixtures/`. Version 1 is limited to `fall` and
`assistance_required`, preserves caregiver actor/provenance/missingness, and is not wired to production
ingestion or assigned a clinical terminology code.

---

## Why this exists

OFF periods in Parkinson's Disease are described in varied ways and are not always captured or
communicated systematically. Everyday care tools also rarely align caregiver observations with
contextual data in a form that can be reviewed later. ParkinSync synchronizes these streams by date
and produces a tidy dataset for exploratory analysis; it does not test treatment efficacy or establish
that an observed association is causal.

## Research Evidence and Boundaries

ParkinSync's design rationale is informed by peer-reviewed work on medication-adherence technology,
health-technology adoption among older adults, OFF-period reporting, gastrointestinal barriers to
levodopa absorption, and automation bias. These sources motivate product decisions; they do not
validate ParkinSync's clinical outcomes.

Key sources:

- [Bohlmann, Mostafa, and Kumar (2021) — machine learning and medication adherence](https://doi.org/10.2196/26993)
- [Bertolazzi, Quaglia, and Bongelli (2024) — health-technology adoption by older adults](https://doi.org/10.1186/s12889-024-18036-5)
- [Mantri et al. (2021) — descriptions and self-reported triggers of OFF periods](https://doi.org/10.17294/2330-0698.1836)
- [Leta et al. (2023) — gastrointestinal barriers to levodopa transport and absorption](https://doi.org/10.1111/ene.15734)

See the
**[claim-to-source evidence map](docs/RESEARCH_EVIDENCE.md)** for supported claims, limitations, and
the publication boundary for project-generated observations. The
**[data governance policy](docs/DATA_GOVERNANCE.md)** defines consent, access, retention, research,
publication tiers, and time-series re-identification review.

---

## Product Management

ParkinSync doubles as a working **product-management portfolio** — a research-driven data product built
solo and AI-assisted, delivered with an evidence-first, boundary-aware discipline. What it demonstrates:

- **Evidence-based delivery** — the goal is a reviewable, analysis-ready dataset, and the project is
  explicit about what it does *not* claim: public fixtures and exploratory analyses are not clinical
  evidence, diagnosis, or treatment guidance.
- **Stakeholder management** — it preserves the caregiver's existing paper workflow (no new app to adopt)
  while producing structured data for whoever reviews it later; a human stays at the boundary where raw
  observations become records.
- **Technical product management** — a serverless pipeline owned end to end: multi-stream ingestion
  (paper logs + weather + indoor telemetry), a fixed schema, and a deliberate choice to keep OCR as
  supporting infrastructure rather than the final authority (see **Architecture** below).
- **Agile in practice** — a live **[GitHub Project — ParkinSync Delivery](https://github.com/users/larai-w/projects/4)**
  and **[issues](https://github.com/larai-w/ParkinSync/issues)** tracking experiments, decisions and tasks.

Related engineering write-ups are on the [VEAI LAB blog](https://veai.jp/blog/).

---

## Research Direction

ParkinSync is also the seed of a longer research programme: moving from **manual, environment-correlated
logging** toward **automated, sensor-driven analysis of movement in Parkinson's Disease**. Planned directions:

- **Wearable / ambient sensing** — augment or replace manual paper logs with inertial and ambient sensors
  to capture gait, tremor, and daily-activity signals continuously and unobtrusively at home.
- **Machine learning on sensor data** — investigate whether validated sensor datasets can support
  detection of **gait anomalies, fall risk, and daily-rhythm disruptions**, and analysis of how motor
  observations co-vary with environmental context. These questions require consent, representative
  data, and validation beyond the current repository.
- **Human-in-the-loop clinical interpretation** — keep a caregiver or clinician at the boundary between
  raw signals and care decisions; the system informs, it does not diagnose.

This direction is exploratory and forward-looking — the current codebase is the data-pipeline foundation it
would build on. It aligns with doctoral research interests in **AgeTech, human activity recognition, and AI
for digital health and wearable sensing.**

---

## Architecture

```
Caregiver paper log
  │
  └─ [manual scan / upload to S3]
         │
         ▼
  AWS S3 (ingestion staging bucket)
         │
         ├─ S3 event trigger
         │      ▼
         │  Lambda: ParkinSync_OCR_Handler  (Python 3.12)
         │    ├─ Amazon Textract  (table-cell extraction)
         │    ├─ Visual Crossing Weather API  (historical weather by log date)
         │    └─ Google Sheets API v4  (append extracted rows to master ledger)
         │         └─ operator review after import (not enforced by handler)
         │
         └─ [independent, schedule-driven]
                ▼
         Amazon EventBridge  (cron: every 3 hours)
                ▼
         Lambda: ParkinSync_IndoorTemp_Logger  (Python 3.12)
           ├─ SwitchBot Open API  (indoor temperature)
           └─ Google Sheets API v4
                ├─ append measured-at timestamp + event ID to TempHistory
                └─ recompute local-day avg/min/max and update
                   U:X only when one matching master row exists

Master ledger (Google Sheets, 25-column schema)
  ├─ Local Python EDA (deterministic synthetic fixtures; cloud execution unverified)
  └─ Offline FHIR R4 adapter (synthetic demo only)
       ├─ Patient / MedicationStatement / Observation / CarePlan transaction Bundle
       ├─ deterministic facts, data-quality gate, and grounded offline summary
       ├─ seven-day Bundle, aggregate facts, missingness, and weekly summary
       ├─ ephemeral HAPI transaction/read-back integration test (synthetic only)
       └─ shared jurisdiction overlay: NZ Base 3.1.0 + JP Core 1.2.0

Secrets: Secrets Manager retrieval in OCR/telemetry source (live configuration unverified)
IaC: deploy.sh (bash) — packages Lambda zips and calls aws lambda update-function-code
```

The current OCR handler extracts table cells and writes the aligned rows to Google Sheets. Its next-action guidance is to review the imported rows in the Master sheet. It does not enforce a human approval gate before that write. Human review remains an operator responsibility; a successful import is not proof that the observations are correct or reviewed.

---

## Tech Stack

| Layer | Choice |
|---|---|
| Compute | AWS Lambda (Python 3.12), 2 decoupled functions |
| Scheduling | Amazon EventBridge (3-hour cron) |
| OCR / Audit | Amazon Textract |
| Secrets | AWS Secrets Manager |
| Aggregation | Python Lambda + Google Sheets API v4 |
| IoT polling | SwitchBot Open API |
| Weather enrichment | Visual Crossing Weather API |
| Analytics | Local Python EDA on deterministic synthetic fixtures |
| Interoperability demo | HL7 FHIR R4.0.1, `fhir.resources` / Pydantic |
| Deploy | `deploy.sh` (bash, `aws lambda update-function-code`) |

The repository includes local exploratory analysis of deterministic synthetic fixtures. SageMaker execution and lag-analysis results are unverified; dependency declarations are not evidence of a cloud run.

---

## Testing

```
tests/test_lambda_function.py       — 29 OCR, weather, date, idempotency,
                                      quarantine, and handler cases
tests/test_indoor_temp_logger.py    — 11 synthetic telemetry cases covering daily
                                      aggregation, JST measurement dates, retries,
                                      missing/duplicate master dates, dependency
                                      failure propagation, and mocked Sheets sync
analytics/pd_correlation_analysis.py — synthetic-fixture schema and EDA audit
tests/test_fhir_export.py           — FHIR R4 mapping, safety, reference, and
                                      reproducibility checks
tests/test_fhir_summary.py          — grounded fact provenance, data quality,
                                      adversarial claims, and summary gating
tests/test_fhir_weekly.py           — seven-day generation, aggregate provenance,
                                      missingness, and weekly adversarial checks
tests/test_fhir_roundtrip.py        — FHIR capability, transaction response, semantic
                                      read-back, and fail-closed integration contracts
tests/test_fhir_nzbase.py           — NZ Base profile overlay, no-inference boundary,
                                      manifest, and reproducibility contracts
tests/test_fhir_jpcore.py           — JP Core profile overlay, written-guidance boundary,
                                      manifest, and reproducibility contracts
tests/test_readme_links.py          — reviewer-path and repository-relative link checks
```

Run tests: `python scripts/run_local_tests.py` (requires
`pip install -r requirements.txt -r requirements-fhir.txt`). The script supplies
the same `src` import path used by CI and uses only local synthetic fixtures and
mocked services.

---

## Local Development

### Offline synthetic benchmark (P4)

The [P4 runner](analytics/p4_run_all.py) generates a deterministic 30-day fixture
and checks missingness, record-source conflation, and simple baseline evaluators.
It uses only the Python standard library and does not access AWS or production data.

```bash
# Use a new directory outside the repository for each evidence run.
python3 analytics/p4_run_all.py --output-dir /tmp/parkinsync-p4-run-001
python3 -m unittest discover -s analytics -p 'test_p4_*.py' -v
```

The output includes `manifest.json`, generated labels, and comparison reports.
Relative output paths resolve from the caller's working directory. Existing output
directories are rejected so previous evidence cannot be silently overwritten.

Interpret these as software regression checks:

- The 29 next-day label rows split chronologically into 17 training, 6 validation,
  and 6 test rows. They do not estimate real-world prediction performance.
- `auroc` gives tied scores half credit. The legacy `prAuc` field reports stepwise
  **average precision**, grouping tied scores; it is not trapezoidal PR area.
  Suite version `P4-full-suite-v2` includes these corrected tie calculations.
- The feature/date guard rejects empty or malformed metadata, forbidden feature
  names, and invalid date order or next-day horizons. It does not establish when
  real observations became available or validate arbitrary data provenance.
- Use the runner's generated labels. Individual `--labels` commands are development
  helpers; their `syntheticOnly` flag does not authenticate external input.
- `PASS` means the commands and regression tests succeeded. Negative-control
  performance has no pass threshold; subgroup reports are fixture partitions,
  not fairness evidence. This runner is invoked manually, not by the current CI.

### Application and FHIR development

```bash
# Python environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-fhir.txt

# Unit tests
PYTHONPATH=src python -m unittest discover -s tests -v

# Schema audit (uses the deterministic synthetic fixture)
python analytics/pd_correlation_analysis.py

# Confirm generated public artifacts are reproducible
python scripts/generate_synthetic_fixture.py --check
python scripts/export_synthetic_fhir.py --check
PYTHONPATH=src python scripts/generate_grounded_summary.py --check
PYTHONPATH=src python scripts/generate_weekly_fhir.py --check
PYTHONPATH=src python scripts/generate_nzbase_fhir.py --check
PYTHONPATH=src python scripts/generate_jpcore_fhir.py --check

# In-process mock server contract tests; no Docker or network required
PYTHONPATH=src python -m unittest tests.test_fhir_roundtrip -v

# Deploy only the indoor telemetry Lambda; OCR remains behind its release guard
DEPLOY_TARGET=iot AWS_REGION=us-east-1 bash deploy.sh

# Build and verify the source-only package without updating AWS
DRY_RUN=1 DEPLOY_TARGET=iot bash deploy.sh
```

See [the dependency update procedure](docs/DEPENDENCIES.md) to reproduce the
Linux Python 3.12 CI snapshot and review intentional dependency updates.

---

## Repository Layout

```
src/
  ParkinSync_OCR_Handler.py    # Event-driven Lambda: OCR + weather enrichment
  indoor_temp_logger.py        # Schedule-driven Lambda: SwitchBot telemetry
  fhir_export.py               # Synthetic normalized record -> FHIR R4 adapter
  fhir_summary.py              # FHIR facts, data quality, and summary claim gate
  fhir_weekly.py               # Seven-day synthetic Bundle and aggregate facts
  fhir_roundtrip.py            # FHIR transaction and semantic read-back verifier
  fhir_jurisdiction.py         # Shared fail-closed national profile overlay contract
  fhir_nzbase.py               # Synthetic weekly Bundle -> bounded NZ Base overlay
  fhir_jpcore.py               # Synthetic weekly Bundle -> bounded JP Core overlay
tests/
  test_lambda_function.py      # OCR and weather unittest suite
  test_indoor_temp_logger.py   # Synthetic daily-aggregation unittest suite
  test_fhir_export.py          # FHIR model, mapping, and reproducibility tests
  test_fhir_summary.py         # Grounding, quality, and adversarial summary tests
  test_fhir_weekly.py          # Weekly completeness, provenance, and claim tests
  test_fhir_roundtrip.py       # FHIR server round-trip contract tests
  test_fhir_nzbase.py          # NZ Base profile and no-inference boundary tests
  test_fhir_jpcore.py          # JP Core profile and no-inference boundary tests
fhir/                          # Synthetic FHIR and grounded-summary evidence
analytics/
  pd_correlation_analysis.py   # EDA / schema audit script
  synthetic_sample_data_v1.3.csv # Deterministic fixture; not clinical evidence
  synthetic_fixture_manifest.json # Public provenance and permitted-use boundary
architecture/                  # SVG system and sequence diagrams
design/                        # Paper log template, master schema definition
docs/                          # Public product, evidence, and governance documentation
content/blog-drafts/           # Anonymized GitHub case-study draft
scripts/                       # CI and repository hygiene checks
deploy.sh                      # Lambda packaging and deployment script
```

---

## Security & Privacy

- The OCR and indoor-telemetry handlers retrieve service credentials through AWS Secrets Manager. This source review does not verify all credentials or the live configuration of every deployment.
- The ingestion contract excludes personally identifiable information; each approved collection must
  enforce its reviewed data map before records enter the pipeline.
- Deployment IAM policies must be reviewed for least privilege and the required S3/Sheets targets. This source review does not verify live role permissions.
- Capstone source documents and non-anonymized PDFs are intentionally excluded from the public repository. CI blocks known report filenames, office-source documents, and common secret patterns.
- Participant-derived data is not permitted in Git. See [Data Governance](docs/DATA_GOVERNANCE.md) for
  consent, withdrawal, deletion, retention, access, publication, and re-identification controls.

---

## Branching

- `main`: maintained source; live code equivalence must be verified per function and deployment version.
- `development`: active iteration

---

## License

MIT — see [LICENSE](LICENSE)

Part of the [VEAI LAB.](https://veai.jp) ecosystem — [ParkinSync product page](https://veai.jp/apps/parkinsync/)
