# Priority 4 — pre-implementation reproducibility audit

**Audit date:** 2026-12-05  
**Audited branch:** `main`  
**Audited commit:** `1aa97388bc2e6b139065b0935d1aa0fac45198a2`  
**Work branch:** `priority4/fresh-clone-reproducibility`

This record captures the repository state before Priority 4 implementation changes. It is an engineering reproducibility audit, not a statistical reassessment.

## Findings

| ID | Area | Finding before implementation | Reproducibility consequence |
|---|---|---|---|
| R4-001 | Clean-room execution | The runbook described a fresh clone but had no single command that reset output paths, ran the pinned-panel validation, regenerated the chronological OLS benchmark and training-period identifiability outputs, or recorded every command and exit code. | A developer could follow fragments of the workflow while unknowingly retaining local generated files. |
| R4-002 | Dependency boundaries | `pyproject.toml` declares core analytical dependencies in the main dependency list, `dev` adds pytest/Ruff, and `mmm` adds `google-meridian[schema]==2.2.2`. CI uses `.[dev]`, while README/runbook commonly show `.[mmm,dev]`. | Deterministic validation and saved-evidence review do not require a fresh Meridian fit; the documented installation path did not make this cost boundary sufficiently explicit. |
| R4-003 | Source panel | `mmm-lab validate` downloads the immutable Google Meridian source URL and checks its Git blob SHA-1. The runbook also allowed a locally retained CSV but left verification to the user. | The clean-room command must force a new retrieval, verify the exact blob and record the canonical panel fingerprint. |
| R4-004 | Saved evidence | The runbook instructed users to download the primary model, sensitivity/falsification, geographic, identifiability and model-review evidence manually. The Actions review workflow uses explicit run IDs and artifact names, but those inputs were not assembled into a single durable provenance inventory. | Missing/expired inputs and artifact identity could be discovered late; source workflow IDs, artifact IDs, digests and expiration state were not carried together in a Priority 4 reproduction manifest. |
| R4-005 | Evidence freshness | The saved primary artifact predates the canonical panel SHA-256 field. The code already reports this limitation rather than backfilling a hash. The current sensitivity evidence records canonical panel SHA-256 `88e55ecfa01a1a45aa8e6ec5f46031be3bd0b559439fdd578a3e2c8573ffcff7`. | Direct canonical-hash equality to the archived primary model remains `NOT_ASSESSED`; source blob and panel metadata can still be checked. |
| R4-006 | CI coverage | The existing Python 3.11/3.12 CI validates the pinned panel, runs the OLS benchmark, executes identifiability, tests the package and uploads evidence. The separate post-fit workflow downloads saved artifacts and runs `mmm-review` on Python 3.11. | Neither workflow alone proves the combined clean-clone → regenerated deterministic evidence → saved-evidence ingestion → integrated review → stakeholder HTML path. |
| R4-007 | Output integrity | The review pipeline records the source run-manifest SHA-256 and writes the integrated JSON, governance files and stakeholder HTML. It does not itself inventory every external Actions artifact digest or compare the final rendered disposition against the machine-readable status as a release gate. | The release evidence needs a separate end-to-end consistency check and per-artifact provenance register. |
| R4-008 | Acceptance freshness | `reports/FINAL_PROJECT_ACCEPTANCE.md` names audited main SHA `121d6fd8eda9d5367bda6722ac9982c825787bf2`, while the current `main` is `1aa97388bc2e6b139065b0935d1aa0fac45198a2`. The latter is a subsequent documentation clarification. | Any updated acceptance statement must identify the exact commit and fresh workflow runs; earlier results cannot be represented as tests of the newer SHA. |

## Retained evidence selected for the clean-room review

The following immutable workflow runs were present and their artifacts were not expired when audited on 2026-12-05:

| Evidence | Workflow run | Artifact | Artifact SHA-256 |
|---|---:|---|---|
| Historical standard Meridian fit (comparison only; superseded primary) | 47153434057 | 15753848694 — `meridian-model-47153434057` | `f9d116a2a87db0c360ff94c23bfc838f46a67ce20bd7b05400d4f1affd065abf` |
| Corrected seven-scenario sensitivity/falsification bundle | 47414190377 | 15894617255 — `sensitivity-falsification-evidence-attempt-1` | `ca8bb2adfa309828ad78f280838c4b91531593bb3a0ae9414ad5d14d53da9679` |
| Geographic predictive evidence | 47321619817 | 15834061297 | `a1f6bc9cce314aa1a4e3fe9a06a0a3c6accdf21294f261b2f900c68e7bf2ee1a` |
| Geographic native health evidence | 47320126129 | 15834175163 | `74b08728e74f48db2a77023077983b983b5cf8a95a115c03672104a544a360f7` |
| Geographic convergence evidence | 47320126129 | 15833467237 | `5baadc87db606ae625b124f540fb1654f9b96aca842127e3a4a69cb2bb907ba2` |
| Training-period identifiability | 47328402592 | 15838895679 — `mmm-decision-lab-evidence-py3.12` | `3eb79ab22356bf679c4010da4bfb6c0e4226cc5b3c23d7a77766814064f9a0b0` |

The recorded primary model was produced by a historical `historical model-runtime branch` branch; the sensitivity bundle is from `main`; geographic evidence is from `separate geographic validation branch`; and identifiability is from `main`. Those inputs are retained historical evidence, not outputs freshly generated by the Priority 4 checkout. Their original workflow IDs, source SHAs, artifact IDs, digests and expiry states must remain visible.

## Governance constraints preserved

The historical fit above is comparison-only and is not the current standard AKS candidate. The current primary is workflow #47525444481 / artifact #15935818860; the historical and current provenance records must remain separate.

- The source dataset is Google's simulated panel, not real advertiser data.
- Do not launch another full Meridian MCMC run in this workstream.
- Do not reinterpret historical sampling, convergence, predictive, geographic, falsification or allocation results.
- Preserve the missing archived-primary canonical panel hash as `NOT_ASSESSED`.
- Preserve the integrated review disposition and `NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS`; report generation is not statistical acceptance or campaign authorization.
