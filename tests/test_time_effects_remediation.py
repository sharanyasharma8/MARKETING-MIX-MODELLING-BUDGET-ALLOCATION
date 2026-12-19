from __future__ import annotations

import json

from scripts.summarize_time_effects_remediation import summarize


def test_candidate_summary_keeps_fit_and_approval_status_separate(tmp_path) -> None:
    candidate = tmp_path / "aks-cap-8"
    candidate.mkdir()
    (candidate / "run_manifest.json").write_text(
        json.dumps(
            {
                "meridian": {
                    "health_status": "Status.PASS",
                    "health_score": 99.0,
                    "holdout_start": "2023-10-23",
                    "holdout_end": "2024-01-15",
                    "holdout_kpi_excluded_from_likelihood": True,
                    "posterior_diagnostics": {
                        "max_r_hat": 1.02,
                        "parameters_r_hat_over_1_01": 8,
                        "rhat_parameters_unassessed": 0,
                        "divergence_count": 3,
                        "convergence_gate": {"status": "FAIL"},
                    },
                    "time_effects": {
                        "selected_knot_count": 10,
                        "selected_knot_locations": [0, 14, 30, 142],
                        "aks_tuning": {"max_internal_knots": 8},
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    report = summarize(tmp_path)

    row = report["candidates"][0]
    assert row["fit_status"] == "COMPLETED"
    assert row["convergence_status"] == "FAIL"
    assert row["selected_knot_count"] == 10
    assert row["decision_use_approved"] is False
    assert report["candidate_selection"] == "NOT_SELECTED"
    assert report["real_campaign_decision_use"] == "NOT_APPROVED"


def test_candidate_summary_records_sampling_failure_without_calling_it_a_fit(tmp_path) -> None:
    candidate = tmp_path / "aks-cap-10"
    candidate.mkdir()
    (candidate / "sampling_failure.json").write_text(
        json.dumps({"exception_type": "RuntimeError", "message": "sampling failed"}),
        encoding="utf-8",
    )

    report = summarize(tmp_path)

    row = report["candidates"][0]
    assert row["fit_status"] == "SAMPLING_FAILED"
    assert row["convergence_status"] == "NOT_ASSESSED"
    assert row["decision_use_approved"] is False



def test_candidate_summary_distinguishes_aks_selection_failure_from_sampling_failure(
    tmp_path,
) -> None:
    candidate = tmp_path / "aks-cap-8"
    candidate.mkdir()
    (candidate / "aks_selection_failure.json").write_text(
        json.dumps(
            {
                "exception_type": "ValueError",
                "message": "No feasible knot count in the selected range.",
                "training_end": "2023-10-16",
            }
        ),
        encoding="utf-8",
    )

    report = summarize(tmp_path)

    row = report["candidates"][0]
    assert row["fit_status"] == "AKS_SELECTION_FAILED"
    assert row["convergence_status"] == "NOT_ASSESSED"
    assert row["failure"]["exception_type"] == "ValueError"
    assert row["decision_use_approved"] is False
