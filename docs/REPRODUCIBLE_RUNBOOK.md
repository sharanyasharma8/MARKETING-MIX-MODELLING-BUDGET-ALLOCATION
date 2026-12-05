# Reproducibility and clean-room release runbook

**Procedure version:** Priority 4 clean-room reproducibility  
**Audit baseline:** `main` commit `1aa97388bc2e6b139065b0935d1aa0fac45198a2` (2026-12-05)  
**Branch for this workstream:** `priority4/fresh-clone-reproducibility`

## Purpose and evidence boundary

The procedure separates two reproducible activities:

1. **Deterministic clean-room reproduction:** retrieve and verify the pinned panel, regenerate data-quality/profile outputs, the chronological OLS benchmark and the training-period identifiability assessment from a clean checkout. This runs on Python 3.11 and 3.12 and does not install the optional Meridian runtime or perform MCMC.
2. **Saved-evidence post-fit review:** download the exact retained Meridian/sensitivity/geographic/identifiability artifacts, verify their run IDs and provenance, regenerate the integrated review JSON and standalone stakeholder HTML, and validate their agreement. This consumes immutable evidence; it does not fit models or change model outputs.

A successful technical reproduction does not change statistical assessment, causal validity, allocation status or campaign-use approval. The source dataset is Google's simulated panel, not real advertiser evidence. Retain the current `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS` decision-use status.

## Supported environment and dependency groups

Use Python **3.11 or 3.12**. The package declares the supported range `>=3.11,<3.13`.

For deterministic validation, OLS, identifiability, tests and saved-evidence review:

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
# .venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pip check
```

The base project dependencies supply Polars, DuckDB, Pandas, NumPy, Requests, scikit-learn, SciPy and statsmodels. The `dev` extra adds pytest and Ruff. The deterministic pipeline and `mmm-review` do not require Google Meridian, credentials, a hosted service or a database.

Install the separately declared `mmm` extra only when intentionally executing the optional Bayesian model runtime:

```bash
python -m pip install -e ".[mmm,dev]"
```

That installs the pinned `google-meridian[schema]==2.2.2` runtime and related sampling dependencies. Do not launch a full standard fit as part of clean-room reproduction. Full Meridian MCMC is an explicitly separate and expensive operation.

## Fresh clone and explicit commit checkout

Start from a new clone, not an existing developer workspace. Record the exact commit SHA selected for reproduction before executing any commands:

```bash
git clone https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION.git
cd MARKETING-MIX-MODELLING-BUDGET-ALLOCATION
git fetch origin
git checkout <recorded-40-character-commit-sha>
git rev-parse HEAD
git status --porcelain --untracked-files=all
```

The checked-out SHA must be the commit entered in the test evidence table and must match the Actions run's `GITHUB_SHA`. The checkout must be clean before reproduction. Do not copy untracked files, caches, virtual environments, generated reports, credentials or data from another working tree.

For a local clean-room execution after dependency installation:

```bash
ruff check .
pytest -q
python scripts/run_clean_room_reproduction.py --output artifacts/clean-room-reproduction
```

The equivalent Make target is:

```bash
make reproduce-clean-room
```

The runner deletes the selected output directory before use. Keep the output path under the ignored `artifacts/` directory and do not point it at a source artifact directory.

## Deterministic reproduction steps

The runner uses a temporary workspace for raw CSV and Parquet so pre-existing local data cannot be reused. It then executes these commands and records each exit code and its stdout/stderr log:

1. `mmm-lab validate --force-data --data <temporary-panel.csv> --parquet-cache <temporary-panel.parquet> --output <reproduction>/validation`
2. `mmm-lab run --baseline-only --data <temporary-panel.csv> --parquet-cache <temporary-panel.parquet> --output <reproduction>/baseline`
3. `python -m mmm_decision_lab.identifiability --manifest reports/identifiability/input/meridian_run_manifest.json --response-curves reports/identifiability/input/response_curve_spend_range.csv --output <reproduction>/identifiability`
4. `python -m pip check`
5. `python -m pip freeze --all`

The first CLI command force-downloads the immutable raw source URL pinned in `src/mmm_decision_lab/config.py`, verifies the Git blob SHA-1, validates schema and geo-week integrity through Polars/DuckDB, and writes the panel profile. The second command regenerates the chronological fixed-effects OLS benchmark and its predictions/coefficients without Meridian. The identifiability module uses the committed training-period input manifest and response-curve spend-axis projection; it is not regenerated from an unrecorded local posterior.

The runner rejects an unsupported Python version, a dirty checkout, a workflow SHA mismatch, any unsuccessful command, a failed required quality check, missing outputs or a source/fingerprint mismatch. It checks finite baseline metrics and required identifiability output files. It inventories generated outputs with SHA-256, records installed dependency versions and `pip freeze`, and records the explicit expensive-model boundary as `NOT_RUN`.

Pinned dataset identity:

| Field | Required value |
|---|---|
| Source repository | `google/meridian` |
| Source commit | `4229a279581b11ee09ad6f616324f90778480a25` |
| Raw CSV Git blob SHA-1 | `855e25fe5f76cc895d458f456f7a1d45ba5d87b8` |
| Canonical panel SHA-256 | `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7` |
| Panel dimensions | 6,240 rows; 40 geographies; 156 weeks |
| Date range | 2021-01-25 through 2024-01-15 |

The current standard AKS candidate records canonical panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7` under the versioned project fingerprint contract. The historical baseline fit #47153434057 predates this canonical SHA-256; its missing value remains `NOT_ASSESSED`. Do not backfill the historical manifest from the newer candidate's fingerprint or assert historical parity without source evidence.

## Automated GitHub Actions workflow

The dedicated **Clean-clone reproducibility** workflow runs on pull requests to `main` that touch the reproduction code, tests, documentation or associated workflows, and can be manually dispatched. Each matrix leg:

- Checks out the commit afresh with `actions/checkout` and a clean workspace.
- Sets up Python 3.11 or 3.12.
- Installs only `.[dev]`.
- Runs `pip check`, Ruff and pytest.
- Executes the deterministic clean-room command.
- Uploads the reproduction manifest, logs, dependency freeze and generated file inventory as `mmm-clean-room-py3.11` or `mmm-clean-room-py3.12`.

After both legs pass, the workflow calls the saved-evidence review workflow. That workflow downloads the exact retained model and analysis artifacts, verifies the pinned source panel, assembles the review inputs, regenerates independent primary diagnostics from the saved model artifact, runs `mmm-review`, and produces the standalone stakeholder report.

The finalizer then reads GitHub's workflow-run/artifact API metadata and records branch, workflow path, run ID, run SHA, artifact ID, artifact digest, size and expiry for each evidence source. It inventories downloaded/prepared/review files by SHA-256 and checks that:
- the panel raw Git blob SHA-1 and canonical fingerprint equal the pinned values;
- the review pipeline's source-manifest SHA-256 equals the exact downloaded primary model manifest;
- the JSON and rendered HTML show the same overall status;
- governance JSON and the integrated governance stage preserve the same decision-use status;
- stakeholder report generation is recorded as `PASS`;
- both clean-room manifests are successful, use the same tested checkout SHA and reproduce the same pinned fingerprint;
- no required saved-evidence artifact is missing, expired or mismatched.

The automated end-to-end manifest is `artifacts/final_review/reproducibility_manifest.json`; the two isolated runner manifests are under `artifacts/reproducibility/clean-room/` in the review workflow download bundle. GitHub Actions artifacts also include the logs and complete stakeholder review bundle.

## Retained evidence inputs selected for the current saved review

The following exact source runs/artifacts were checked through GitHub Actions on **2026-12-05**. They are retained historical evidence, not model outputs generated by the Priority 4 branch. Artifact expiration is time-limited; the workflow must fail closed if an artifact is unavailable or expired at execution time.

| Evidence role | Workflow run | Source branch / commit | Artifact ID and name | Artifact SHA-256 | Expiration at audit |
|---|---:|---|---|---|---|
| **Current primary standard Meridian AKS candidate** | **47525444481** | `priority1/aks-posterior-diagnostics` / `4164295340a186fa0c4af6457ba5a28c00a9209d` (workflow context SHA `f1223c5f1e8fcabb76fb35ee86c92918c8556c49`) | **15935818860** — `meridian-standard-train-only-aks-47525444481-attempt-1` | `7ae0c2a8ded05d488bc3661bab68a485dea2e84b7e790d2a40d19abc52791316` | 2027-01-04 14:12:34Z |
| Historical primary standard Meridian fit (comparison only; not current primary) | 47153434057 | `account-2/meridian-runtime` / `d0ceb44aeeaad9e49af60d52ee183b9c61a8c5fc` | 15753848694 — `meridian-model-47153434057` | `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf` | 2027-01-02 17:21:36Z |
| Corrected seven-scenario sensitivity and falsification | 47414190377 | `main` / `121d6fd8eda9d5367bda6722ac9982c825787bf2` | 15894617255 — `sensitivity-falsification-evidence-attempt-1` | `ca8bb2adfa309828ad78f280838c4b91531593bb3a0ae9414ad5d14d53da9679` | 2027-01-03 22:01:42Z |
| Geographic predictive evidence | 47321619817 | `account-4/geo-generalization` / `e4087739b91f564f820a869d274f6c4f8f5625c0` | 15834061297 — `geo-validation-predictive-e4087739b91f564f820a869d274f6c4f8f5625c0` | `a1f6bc9cce314aa1a4e3fe9a06a0a3c6accdf21294f261b2f900c68e7bf2ee1a` | 2027-01-03 11:04:45Z |
| Geographic native health | 47320126129 | `account-4/geo-generalization` / `7fa2b1e68a878eae8fc335b75c1d259334a8cf01` | 15834175163 — `geo-validation-health-7fa2b1e68a878eae8fc335b75c1d259334a8cf01` | `74b08728e74f48db2a77023077983b983b5cf8a95a115c03672104a544a360f7` | 2027-01-03 10:57:06Z |
| Geographic convergence | 47320126129 | `account-4/geo-generalization` / `7fa2b1e68a878eae8fc335b75c1d259334a8cf01` | 15833467237 — `geo-validation-diagnostics-7fa2b1e68a878eae8fc335b75c1d259334a8cf01` | `5baadc87db606ae625b124f540fb1654f9b96aca842127e3a4a69cb2bb907ba2` | 2027-01-03 10:55:25Z |
| Geographic transportability/error-attribution supplement (saved-posterior review; no refit) | 47529071237 | `priority3/geo-transportability-review` / `d533b0892d2d36da5e7395c1e5f6fd7086f5d4a4` | 15936536943 — `geo-transportability-review-d533b0892d2d36da5e7395c1e5f6fd7086f5d4a4` | GitHub artifact digest verified in Actions metadata; report-only supplement | 2027-03-05 14:11:06Z |
| Training-period identifiability | 47328402592 | `main` / `7b3f5cfefc95730c7458121b92199c0de254b276` | 15838895679 — `mmm-decision-lab-evidence-py3.12` | `3eb79ab22356bf679c4010da4bfb6c0e4226cc5b3c23d7a77766814064f9a0b0` | 2026-12-18 11:48:35Z |

The current primary candidate, historical baseline, sensitivity matrix, geographic predictive/health/convergence evidence and identifiability inputs come from different recorded branches or commits. The aggregator and review pipeline must continue to perform their existing lineage checks; the Priority 4 manifest preserves each source commit instead of claiming that all evidence was generated by the clean-room checkout. The current primary is the training-only AKS candidate #47525444481, not the historical baseline #47153434057. Its artifact predates the PR #56 prior-aware classification; the saved-evidence review must run `recompute_saved_aks_diagnostics.py` against the retained model and replace the prepared candidate's posterior diagnostic JSON/CSV before generating the stakeholder report. This is a deterministic post-fit recalculation from saved draws and model specification; it is not a model refit.

## Evidence freshness labels

The final reproducibility manifest uses these explicit evidence states:

| State | Meaning |
|---|---|
| `CURRENT` | The evidence or source panel is current to the tested checkout or its pinned immutable contract. |
| `HISTORICAL` | The artifact is valid retained evidence from a different recorded workflow commit; its exact provenance remains attached. |
| `MISSING` | A required artifact or expected input is absent. |
| `EXPIRED` | GitHub reports the artifact has expired or it is no longer retrievable. |
| `MISMATCHED` | The workflow identity, source branch, provenance, digest or linked evidence is contradictory. |
| `NOT_ASSESSED` | The source record does not contain enough information for a supported comparison, such as the original primary model's absent canonical panel SHA-256. |

These labels describe provenance/freshness, not statistical adequacy. Missing or expired mandatory artifacts must not be silently replaced by a different run.

## Run the integrated review manually

The preferred method is the **Clean-clone reproducibility** workflow because it performs the fresh matrix and then passes its artifacts into the reusable saved-evidence review. For a manual post-fit review without a fresh-clone gate, the reusable workflow can also be dispatched independently with the run IDs above. It will label the evidence as historical and does not claim a clean-room execution.

For local manual assembly, download the exact artifacts from their named workflow runs, extract each to a separate directory, retrieve the same pinned panel, and verify its Git blob SHA-1 before invoking:

```bash
mmm-review \
  --artifacts artifacts/model_run \
  --output artifacts/final_review \
  --historical-panel artifacts/inputs/geo_all_channels.csv \
  --sensitivity-dir artifacts/aggregate-sensitivity \
  --falsification-dir artifacts/falsification \
  --geo-validation-dir artifacts/geo_validation \
  --identifiability-dir artifacts/identifiability \
  --diagnostics-dir artifacts/model_diagnostics \
  --calibration-dir artifacts/calibration
```

The existing `scripts/prepare_review_bundle_inputs.py` and `scripts/aggregate_sensitivity_evidence.py` provide the validated staging and aggregation steps. Do not hand-edit their outputs to force status alignment.

## Expected outputs and validation rules

The clean-room runner creates:

- `reproduction_manifest.json`: exact commit, branch, Python, dependency versions, panel fingerprints, command/exit-code records, output checks, freshness and MCMC `NOT_RUN` statement.
- `dependency-freeze.txt`: installed dependency inventory.
- `logs/`: stdout and stderr for each deterministic command.
- `validation/`: data-quality JSON and panel profile.
- `baseline/`: run manifest, OLS metrics, predictions and coefficients.
- `identifiability/`: JSON, CSV and Markdown assessment outputs.

The integrated review creates:

- `review_pipeline.json`: review-stage status, source run-manifest checksum, consumed inputs, provenance, warnings and outputs.
- `allocation_assessment.json`: independent review of the saved allocation outputs.
- `stakeholder_report.html`: self-contained stakeholder report.
- `evidence_view/`: staged model/evidence copy and governance assessment/findings.
- `reproducibility_manifest.json`: end-to-end source-artifact metadata, file hashes, source commit/run IDs, freshness states and JSON/HTML consistency result.

The saved evidence may legitimately produce an integrated status of `BLOCKED` or `WARNING`. Technical reproduction succeeds when the exact required inputs can be retrieved, regenerated/consumed and reconciled—not when the analytical review is changed to PASS. Missing model/evidence inputs, provenance mismatch, output inconsistency or unexpected status changes fail the Priority 4 reproducibility gate.

## Recorded test evidence table

The CI workflow uploads a separate manifest for each Python version. It records the exact tested commit SHA, Python version, dependency versions, every executed command with exit code, output checks and generated-file checksums. The end-to-end manifest then binds both clean-room results to the checkout SHA and the source evidence table above.

Verified execution — 2026-12-05:

- PR: [#61 — clean-clone reproducibility](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/pull/61), branch `priority4/fresh-clone-reproducibility`.
- PR head SHA: `0cf53ca7c3b6d00df05e77fb23a60174993cbf88`.
- Exact GitHub-hosted checkout tested by all three jobs (PR merge ref): `ef101b3c15f8934fa5c73675b60f4b957d67496c`. Both clean-room manifests recorded this same SHA as their checkout and expected workflow SHA.
- Clean-room workflow: [run #47530319339](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47530319339), conclusion `success`.
- Standard CI: [run #47530319280](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47530319280), conclusion `success`; release packaging: [run #47530319260](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47530319260), conclusion `success`.
- Clean-room manifest artifacts: [Python 3.11 artifact #15937380246](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47530319339/artifacts/15937380246), SHA-256 `8b0fdb683243bac308e2f9055ed4348aa8cd00bc8104efc9e5793d63d5155c8b`; [Python 3.12 artifact #15936643935](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47530319339/artifacts/15936643935), SHA-256 `2c374c61ea2c68d6959653166d72e12e94bfdad1e5b4ff4ba8e4f7e7c8ef5a1b`.
- Integrated review bundle: [artifact #15937300801](https://github.com/sharanyasharma8/MARKETING-MIX-MODELLING-BUDGET-ALLOCATION/actions/runs/47530319339/artifacts/15937300801), SHA-256 `93e0bfbe9e3ccb288d31cb137ce9fbfaf2d58b721ecee7d81ebb574c29cc8213`. It contains the two clean-room manifests, consumed evidence, `review_pipeline.json`, `stakeholder_report.html`, and `reproducibility_manifest.json`.
- End-to-end reproducibility manifest SHA-256: `3fc2b5d57698223dfb8f80fdf32ed9eaaa85396f06235ac809c570384be5fa11`; stakeholder HTML SHA-256: `07349c0cf50a34ffcb31efa40c05b738847832e446a9b02f7bdb1cdf466094c7`.
- The two matrices both reported `PASS`, clean Git status before/after, identical pinned panel SHA-256, all 15 recorded command steps exiting zero in each interpreter, and all required quality checks true. OLS metrics agreed to floating-point precision across Python 3.11.18/3.12.16; the identifiability disposition was `review_required` in both runs. The finalizer additionally verified every non-report analytical stage summary appears in the stakeholder HTML.
- Run #47530683131 is a successful clean-room software reproduction, but its review job was explicitly supplied `model_run_id=47153434057` (confirmed in the job log). Its HTML and review JSON therefore describe the historical baseline and are not the current AKS report. Do not cite artifact #15936993978 as the current stakeholder report. A pull-request validation on this runbook revision must consume the default current candidate #47525444481 / artifact #15935818860, recompute prior-aware diagnostics from the saved AKS model without MCMC, and generate a new JSON/HTML review bundle. The expected analytical result remains `BLOCKED`/`NOT_READY` with `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`; successful report generation is only a technical output check. The historical primary model canonical-panel hash comparison remains `NOT_ASSESSED`.

Do not fill this table from a prior green run or a different commit. The #47530683131 review is historical because its explicit model input was #47153434057. Populate the current candidate/report evidence from the new pull-request run triggered by this correction:

| Tested commit | Python | Installation command | Reproduction command | Result / evidence |
|---|---|---|---|---|
| `ef101b3c15f8934fa5c73675b60f4b957d67496c` (PR head `0cf53ca7c3b6d00df05e77fb23a60174993cbf88`) | 3.11.18 | `python -m pip install -e ".[dev]"` | `python scripts/run_clean_room_reproduction.py --output artifacts/clean-room-reproduction` | PASS — run #47530319339; artifact #15937380246; all commands exit 0; manifest panel SHA-256 `88e55ecf…` |
| `ef101b3c15f8934fa5c73675b60f4b957d67496c` (PR head `0cf53ca7c3b6d00df05e77fb23a60174993cbf88`) | 3.12.16 | `python -m pip install -e ".[dev]"` | `python scripts/run_clean_room_reproduction.py --output artifacts/clean-room-reproduction` | PASS — run #47530319339; artifact #15936643935; all commands exit 0; manifest panel SHA-256 `88e55ecf…` |

