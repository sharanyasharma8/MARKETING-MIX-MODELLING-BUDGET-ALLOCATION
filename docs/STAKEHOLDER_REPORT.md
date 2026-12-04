# Stakeholder reporting

## Purpose

The reporting module creates one self-contained HTML report from an existing run
artifacts directory. It uses only the Python standard library and has no frontend,
JavaScript, CDN, tracking or hosted-service dependency.

The report is intended for marketing, analytics and model-risk stakeholders. It
summarises what the run actually recorded and highlights what is missing.

## Run

Run governance first, then generate the report:

    python -m mmm_decision_lab.governance --artifacts artifacts
    python -m mmm_decision_lab.reporting --artifacts artifacts

The default output is:

    artifacts/stakeholder_report.html

A custom location can be supplied:

    python -m mmm_decision_lab.reporting \
        --artifacts artifacts \
        --output reports/stakeholder_report.html

The Python API is:

    from mmm_decision_lab.reporting import generate_stakeholder_report
    path = generate_stakeholder_report("artifacts")

## Report contents

- Executive evidence and readiness status.
- Dataset dimensions, date window and source provenance.
- Data-quality gate results.
- OLS benchmark metrics and split dates.
- Meridian sampling configuration and native model-health status.
- Channel-level profiles and summaries when exported.
- Historical and optimized allocation tables when exported.
- Governance gates, findings and missing evidence.
- Scope, causal assumptions and interpretation limitations.

CSV and JSON values are read from the selected run directory. Tables are HTML-escaped
and bounded to a sample of rows so unexpected source values are not interpreted as
markup and large exports do not create unbounded reports.

## Interpretation rules

- Missing output is labelled unavailable; it is never imputed or fabricated.
- Monetary-looking values are shown without inventing a currency.
- OLS metrics are explicitly predictive and not causal estimates.
- The source dataset is always identified as simulated.
- Smoke sampling is not described as decision-grade.
- Model-conditional allocations are not presented as guaranteed outcomes.
- Governance review status is not equivalent to business or model-use approval.

Generate a report from one coherent run directory. Mixing baseline, Meridian and
governance files from different runs can create a misleading narrative.
