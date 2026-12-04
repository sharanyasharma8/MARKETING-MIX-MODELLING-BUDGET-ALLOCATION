"""Dependency-light stakeholder report generation from reproducible run artifacts."""

from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any

from mmm_decision_lab.governance import assess_run


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _read_csv(path: Path, limit: int = 25) -> tuple[list[str], list[list[str]], bool]:
    if not path.is_file():
        return [], [], False
    try:
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            headers = next(reader, [])
            rows: list[list[str]] = []
            truncated = False
            for index, row in enumerate(reader):
                if index >= limit:
                    truncated = True
                    break
                rows.append(row)
            return headers, rows, truncated
    except (OSError, csv.Error):
        return [], [], False


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _pretty(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:,.4f}".rstrip("0").rstrip(".")
    if isinstance(value, int) and not isinstance(value, bool):
        return f"{value:,}"
    return _e(value)


def _card(label: str, value: Any, note: str = "") -> str:
    return (
        '<div class="metric-card"><div class="metric-label">'
        + _e(label)
        + '</div><div class="metric-value">'
        + _pretty(value)
        + '</div><div class="metric-note">'
        + _e(note)
        + "</div></div>"
    )


def _table(
    headers: list[str], rows: list[list[str]], *, empty: str = "No artifact available."
) -> str:
    if not headers:
        return '<p class="empty">' + _e(empty) + "</p>"
    heading = "".join("<th>" + _e(value) + "</th>" for value in headers)
    body = "".join(
        "<tr>" + "".join("<td>" + _e(value) + "</td>" for value in row) + "</tr>"
        for row in rows
    )
    return (
        '<div class="table-wrap"><table><thead><tr>'
        + heading
        + "</tr></thead><tbody>"
        + body
        + "</tbody></table></div>"
    )


def _dict_table(values: dict[str, Any]) -> str:
    if not values:
        return '<p class="empty">No artifact available.</p>'
    rows = [[str(key), str(value)] for key, value in values.items()]
    return _table(["Field", "Recorded value"], rows)


def _section(title: str, content: str, section_id: str) -> str:
    return (
        '<section id="'
        + _e(section_id)
        + '"><h2>'
        + _e(title)
        + "</h2>"
        + content
        + "</section>"
    )


def _load_table(root: Path, filename: str, title: str) -> str:
    headers, rows, truncated = _read_csv(root / filename)
    content = _table(headers, rows, empty=f"{filename} has not been generated.")
    if truncated:
        content += '<p class="note">Showing the first 25 rows of this artifact.</p>'
    return "<h3>" + _e(title) + "</h3>" + content


def generate_stakeholder_report(
    artifact_dir: str | Path,
    output_path: str | Path | None = None,
) -> Path:
    """Build a self-contained HTML report from an artifacts directory.

    Missing or partial model artifacts are reported as unavailable instead of being
    replaced with estimated, fabricated or hard-coded model results.
    """
    root = Path(artifact_dir)
    root.mkdir(parents=True, exist_ok=True)
    target = Path(output_path) if output_path else root / "stakeholder_report.html"
    target.parent.mkdir(parents=True, exist_ok=True)

    manifest = _read_json(root / "run_manifest.json")
    profile = _read_json(root / "data_profile.json")
    quality = _read_json(root / "data_quality.json")
    baseline = _read_json(root / "baseline_metrics.json")
    health = _read_json(root / "model_health.json")
    posterior_diagnostics = _read_json(root / "posterior_diagnostics.json")
    rhat_unavailable = _read_json(root / "rhat_plot_unavailable.json")
    governance = _read_json(root / "governance_assessment.json")
    if not governance:
        governance = assess_run(root, write_outputs=False)

    meridian = manifest.get("meridian")
    meridian = meridian if isinstance(meridian, dict) else {}
    channels = profile.get("paid_channels", [])
    channel_rows = [
        [
            str(item.get("channel", "")),
            str(item.get("spend_share_pct", "")),
            str(item.get("zero_spend_observation_pct", "")),
            str(item.get("weekly_spend_coefficient_of_variation", "")),
        ]
        for item in channels
        if isinstance(item, dict)
    ]
    channel_profile_table = _table(
        [
            "Channel",
            "Spend share (%)",
            "Zero-spend observations (%)",
            "Weekly spend coefficient of variation",
        ],
        channel_rows,
        empty="Channel profile is unavailable.",
    )

    data_cards = "".join(
        [
            _card("Observations", profile.get("rows", manifest.get("dataset_rows", "Unavailable"))),
            _card("Geographies", profile.get("geographies", "Unavailable")),
            _card("Weekly periods", profile.get("weeks", "Unavailable")),
            _card(
                "Observation window",
                (
                    f"{profile.get('start_date', 'Unavailable')} to "
                    f"{profile.get('end_date', 'Unavailable')}"
                ),
            ),
        ]
    )
    baseline_cards = "".join(
        _card(key.replace("_", " ").upper(), baseline.get(key, "Unavailable"))
        for key in ("r_squared", "mae", "rmse", "mape_pct", "wmape_pct")
    )
    baseline_note = (
        "<p class=\"note\">The OLS benchmark is predictive, not a causal estimate. "
        "Metric values are shown as recorded by the run. No currency is inferred from these values.</p>"
        if baseline
        else '<p class="empty">Baseline metrics are unavailable.</p>'
    )

    meridian_summary = {
        "Framework": meridian.get("framework", "Unavailable"),
        "Framework version": meridian.get("framework_version", "Unavailable"),
        "Profile": meridian.get("profile", "Unavailable"),
        "Decision-grade sampling profile": meridian.get(
            "decision_grade_sampling_profile", "Unavailable"
        ),
        "Chains": meridian.get("chains", "Unavailable"),
        "Adapt iterations per chain": meridian.get("adapt_draws_per_chain", "Unavailable"),
        "Burn-in iterations per chain": meridian.get("burnin_draws_per_chain", "Unavailable"),
        "Retained draws per chain": meridian.get("kept_draws_per_chain", "Unavailable"),
        "Prior draws": meridian.get("prior_draws", "Unavailable"),
        "Holdout start": meridian.get("holdout_start", "Unavailable"),
        "Holdout end": meridian.get("holdout_end", "Unavailable"),
        "Optimization end": meridian.get("optimization_end", "Unavailable"),
        "Adstock": meridian.get("adstock", "Unavailable"),
        "Saturation": meridian.get("saturation", "Unavailable"),
        "Health status in run manifest": meridian.get("health_status", "Unavailable"),
    }
    health_summary = {
        "Overall status": health.get("overall_status", "Unavailable"),
        "Health score": health.get("health_score", "Unavailable"),
        "Checks": json.dumps(health.get("checks_status", {}), sort_keys=True),
        "Experimental calibration claimed": health.get(
            "experimental_calibration_claimed", "Unavailable"
        ),
    }

    gate_rows = [
        [str(item.get("name", "")), str(item.get("status", "")), str(item.get("summary", ""))]
        for item in governance.get("gates", [])
        if isinstance(item, dict)
    ]
    finding_rows = [
        [
            str(item.get("id", "")),
            str(item.get("severity", "")),
            str(item.get("title", "")),
            str(item.get("evidence", "")),
            str(item.get("recommendation", "")),
        ]
        for item in governance.get("findings", [])
        if isinstance(item, dict)
    ]

    pipeline = _read_json(root / "review_pipeline.json")
    pipeline_rows = [
        [
            str(item.get("name", "")),
            str(item.get("status", "")),
            str(item.get("summary", "")),
            "; ".join(str(value) for value in item.get("warnings", [])),
            "; ".join(str(value) for value in item.get("errors", [])),
        ]
        for item in pipeline.get("stages", [])
        if isinstance(item, dict)
    ]
    pipeline_html = _table(
        ["Stage", "Status", "Summary", "Warnings", "Errors"],
        pipeline_rows,
        empty="The integrated review pipeline has not been run.",
    )

    quality_checks = quality.get("checks", {})
    quality_html = _dict_table(quality_checks if isinstance(quality_checks, dict) else {})
    baseline_dates = {
        "Training end": baseline.get("train_end", "Unavailable"),
        "Holdout start": baseline.get("test_start", "Unavailable"),
        "Training rows": baseline.get("train_rows", "Unavailable"),
        "Test rows": baseline.get("test_rows", "Unavailable"),
        "Holdout weeks": baseline.get("holdout_weeks", "Unavailable"),
    }

    missing_evidence = [
        name
        for name in (
            "data_quality.json",
            "data_profile.json",
            "baseline_metrics.json",
            "run_manifest.json",
            "model_health.json",
            "channel_summary.csv",
            "budget_optimized.csv",
            "budget_nonoptimized.csv",
        )
        if not (root / name).is_file()
    ]
    missing_text = (
        "<ul>" + "".join("<li>" + _e(name) + "</li>" for name in missing_evidence) + "</ul>"
        if missing_evidence
        else "<p>No missing files from the standard reporting checklist.</p>"
    )

    readiness = governance.get("technical_readiness", "REVIEW_REQUIRED")
    decision_use = governance.get(
        "decision_use_status", "NOT_APPROVED_FOR_REAL_CAMPAIGN_DECISIONS"
    )
    findings_count = governance.get("finding_counts", {})
    status_html = (
        '<div class="status-grid">'
        + _card("Technical review status", readiness, "Evidence completeness only")
        + _card("Decision-use status", decision_use, "Not a business/model approval")
        + _card("Critical findings", findings_count.get("CRITICAL", 0))
        + _card("High findings", findings_count.get("HIGH", 0))
        + "</div>"
    )

    content = "".join(
        [
            status_html,
            '<div class="warning"><strong>Dataset and use limitation.</strong> '
            "This portfolio uses Google's simulated geo-level marketing dataset. "
            "It is not American Express data, a real advertiser dataset or evidence of "
            "real campaign performance. Do not use these outputs to set a real budget "
            "or claim causal ROI.</div>",
            _section("Executive overview", (
                "<p>This report is generated from the run artifacts available in the "
                "selected directory. Missing results are labelled unavailable; no model "
                "metrics, currency labels or business outcomes are fabricated.</p>"
            ), "overview"),
            _section("Dataset and provenance", (
                '<div class="metric-grid">' + data_cards + "</div>"
                + _dict_table({
                    "Dataset URL": manifest.get("dataset_url", "Unavailable"),
                    "Source commit": manifest.get("dataset_source_commit", "Unavailable"),
                    "Source Git blob SHA-1": manifest.get("dataset_git_blob_sha1", "Unavailable"),
                    "Package version": manifest.get("package_version", "Unavailable"),
                })
                + "<h3>Paid-channel profile</h3>" + channel_profile_table
            ), "dataset"),
            _section("Data quality", quality_html, "quality"),
            _section("OLS predictive benchmark", (
                '<div class="metric-grid">' + baseline_cards + "</div>"
                + _dict_table(baseline_dates)
                + baseline_note
                + _load_table(root, "baseline_predictions.csv", "Prediction sample")
            ), "baseline"),
            _section("Bayesian MMM configuration and health", (
                _dict_table(meridian_summary)
                + "<h3>Native model-health evidence</h3>" + _dict_table(health_summary)
                + "<h3>Numeric posterior diagnostics</h3>" + _dict_table(posterior_diagnostics)
                + _dict_table(rhat_unavailable)
                + _load_table(root, "rhat_by_parameter.csv", "R-hat by parameter")
                + _load_table(root, "posterior_summary.csv", "Posterior summary")
                + _load_table(root, "predictive_accuracy.csv", "Predictive accuracy")
                + _load_table(root, "channel_summary.csv", "Channel summary")
            ), "mmm"),
            _section("Budget allocation evidence", (
                "<p>The proposed allocation is a model-conditional scenario. Inspect the "
                "fixed-budget constraint, channel bounds, historical spend support and "
                "posterior uncertainty before drawing conclusions.</p>"
                + _load_table(root, "budget_nonoptimized.csv", "Historical allocation")
                + _load_table(root, "budget_optimized.csv", "Optimized allocation")
            ), "allocation"),
            _section("Integrated review pipeline", (
                "<p>Each analytical workstream is shown with its actual status. A successful report build does not promote an incomplete or failed assessment to a pass.</p>"
                + pipeline_html
            ), "integrated-review"),
            _section("Governance gates", _table(
                ["Gate", "Status", "Evidence summary"], gate_rows,
                empty="No governance gates are available.",
            ), "governance"),
            _section("Findings register", _table(
                ["ID", "Severity", "Finding", "Evidence", "Recommendation"],
                finding_rows,
                empty="No findings have been recorded.",
            ), "findings"),
            _section("Missing evidence", missing_text, "missing"),
            _section("Interpretation and limitations", (
                "<ul>"
                "<li>Predictive fit does not establish causal media effectiveness.</li>"
                "<li>Observational MMM depends on assumptions about confounding, media allocation, "
                "geographic interference, timing and functional form.</li>"
                "<li>No randomized experiment or lift-test calibration evidence is supplied.</li>"
                "<li>Smoke sampling is a plumbing check and is not decision-grade.</li>"
                "<li>Standard sampling and passing health checks still require independent "
                "diagnostic and sensitivity review.</li>"
                "<li>Optimization cannot guarantee an intervention effect or future outcome.</li>"
                "</ul>"
            ), "limitations"),
        ]
    )

    document = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MMM Decision Lab — Stakeholder Report</title>
<style>
:root{color-scheme:light;--ink:#182230;--muted:#5b6675;--line:#dce2e9;--paper:#f5f7fa;--accent:#245b9e}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1180px;margin:0 auto;padding:36px 24px 64px}
header{padding:32px;border-radius:18px;background:#142b47;color:#fff;margin-bottom:20px}
header h1{font-size:clamp(28px,4vw,42px);line-height:1.15;margin:0 0 10px}
header p{margin:0;color:#d7e3f0;max-width:800px}
section,.status-grid{background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px;margin:16px 0}
h2{font-size:21px;margin:0 0 14px}
h3{font-size:16px;margin:20px 0 8px}
p{margin:8px 0 12px}
.metric-grid,.status-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.status-grid{padding:0;border:0;background:transparent}
.metric-card{min-width:0;border:1px solid var(--line);border-radius:11px;padding:14px;background:#fff}
.metric-label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.05em}
.metric-value{font-size:21px;font-weight:700;overflow-wrap:anywhere;margin-top:5px}
.metric-note,.note,.empty{color:var(--muted);font-size:13px}
.warning{padding:16px 18px;background:#fff5df;border:1px solid #ead7a5;border-radius:12px;margin:18px 0}
.table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:13px;background:#fff}
th,td{padding:9px 11px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{background:#f0f3f7;font-weight:650}
tr:last-child td{border-bottom:0}
ul{padding-left:22px}
footer{color:var(--muted);font-size:12px;margin-top:28px}
@media(max-width:640px){main{padding:14px}header,section{padding:18px}}
</style>
</head>
<body>
<main>
<header>
<h1>MMM Decision Lab</h1>
<p>Marketing Mix Modelling and Budget Allocation — evidence-led stakeholder report</p>
</header>
""" + content + """
<footer>Generated from local run artifacts. The report does not replace independent model validation, causal review or business approval.</footer>
</main>
</body>
</html>
"""
    target.write_text(document, encoding="utf-8")
    return target


def main() -> int:
    """Build the stakeholder report as a lightweight module command."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    report_path = generate_stakeholder_report(args.artifacts, args.output)
    print(f"Stakeholder report written to {report_path}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
