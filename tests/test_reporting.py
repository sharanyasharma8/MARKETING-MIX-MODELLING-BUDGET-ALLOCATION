from __future__ import annotations

import json

from mmm_decision_lab.reporting import generate_stakeholder_report


def _write_json(path, value) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def test_report_generates_with_missing_artifacts(tmp_path) -> None:
    target = generate_stakeholder_report(tmp_path)

    content = target.read_text(encoding="utf-8")
    assert target.is_file()
    assert "MMM Decision Lab" in content
    assert "simulated geo-level marketing dataset" in content
    assert "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS" in content
    assert "Baseline metrics are unavailable." in content
    assert "model metrics" in content


def test_report_uses_recorded_artifacts_and_does_not_invent_currency(tmp_path) -> None:
    _write_json(
        tmp_path / "run_manifest.json",
        {
            "package_version": "1.0.0",
            "dataset_rows": 6240,
            "dataset_url": "https://example.invalid/source.csv",
            "dataset_source_commit": "deadbeef",
            "dataset_git_blob_sha1": "cafebabe",
            "meridian": {
                "framework": "Google Meridian",
                "profile": "standard",
                "decision_grade_sampling_profile": True,
                "chains": 4,
                "holdout_start": "2023-10-01",
                "optimization_end": "2023-09-24",
                "adstock": "geometric",
                "saturation": "Hill",
            },
        },
    )
    _write_json(
        tmp_path / "data_profile.json",
        {
            "rows": 6240,
            "geographies": 40,
            "weeks": 156,
            "start_date": "2021-01-25",
            "end_date": "2024-01-15",
            "paid_channels": [
                {"channel": "Channel0", "spend_share_pct": 20.0}
            ],
        },
    )
    _write_json(
        tmp_path / "baseline_metrics.json",
        {
            "r_squared": 0.68,
            "mae": 123.0,
            "rmse": 456.0,
            "mape_pct": 12.3,
            "wmape_pct": 10.1,
            "train_end": "2023-09-24",
            "test_start": "2023-10-01",
        },
    )
    (tmp_path / "channel_summary.csv").write_text(
        "channel,roi_mean\nChannel0,1.2\n", encoding="utf-8"
    )
    target = generate_stakeholder_report(tmp_path)
    content = target.read_text(encoding="utf-8")

    assert "6,240" in content
    assert "0.68" in content
    assert "Channel0" in content
    assert "Google Meridian" in content
    assert "USD" not in content
    assert "No currency is inferred" in content


def test_report_escapes_untrusted_csv_content(tmp_path) -> None:
    (tmp_path / "channel_summary.csv").write_text(
        "channel,roi_mean\n<script>alert(1)</script>,1.2\n",
        encoding="utf-8",
    )
    target = generate_stakeholder_report(tmp_path)
    content = target.read_text(encoding="utf-8")

    assert "<script>alert(1)</script>" not in content
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content


def test_report_includes_machine_readable_posterior_diagnostics(tmp_path) -> None:
    _write_json(
        tmp_path / "posterior_diagnostics.json",
        {
            "rhat_method": "ArviZ rank-normalized split R-hat",
            "max_r_hat": 1.003,
            "parameters_r_hat_over_1_01": 0,
            "parameters_r_hat_over_1_05": 0,
            "divergence_count": 0,
            "divergence_rate": 0.0,
        },
    )
    target = generate_stakeholder_report(tmp_path)
    content = target.read_text(encoding="utf-8")

    assert "Numeric posterior diagnostics" in content
    assert "max_r_hat" in content
    assert "1.003" in content


def test_report_can_be_written_to_a_separate_path(tmp_path) -> None:
    output = tmp_path / "reports" / "executive.html"

    target = generate_stakeholder_report(tmp_path, output)

    assert target == output
    assert output.is_file()
