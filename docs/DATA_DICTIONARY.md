# Data dictionary

The following fields describe the selected Google Meridian simulated CSV. Its immutable identity is recorded in DATA_PROVENANCE.md.

| Field | Meaning | Handling |
|---|---|---|
| geo | Simulated geography label | Geo coordinate; not an actual state or market |
| time | Weekly start date | Parsed to a timestamp and sorted within geography |
| Channel0_impression … Channel4_impression | Paid-channel exposure proxy | Meridian paid-media input |
| Channel0_spend … Channel4_spend | Paid-channel spend proxy | Meridian paid-media spend input |
| Organic_channel0_impression | Organic-media exposure proxy | Meridian organic-media input; not optimized as paid spend |
| conversions | Outcome KPI | Meridian non-revenue KPI |
| revenue_per_conversion | Revenue multiplier per KPI unit | Meridian revenue-per-KPI input |
| population | Geography population | Meridian population input |
| competitor_sales_control | Simulated continuous control | Meridian control |
| sentiment_score_control | Simulated continuous control | Meridian control |
| Promo | Promotion treatment variable | Meridian non-media treatment |
| unnamed first CSV field | Export row index | Dropped by both Polars and PySpark before model processing |

## Observed source structure

6,240 rows; 40 unique geographies; 156 weekly time points; 25 January 2021 through 15 January 2024; one record per geo-week; no missing cells in the inspected source.

## Important distinctions

- Impressions are exposure measures, not spend.
- Spend is a distinct field and is required for spend-based return metrics.
- Revenue per conversion is supplied, but the dataset has no explicit currency metadata. Do not add a currency symbol or imply USD.
- The row-index field is export metadata, not a feature.
- The data is simulated and cannot be cited as empirical campaign evidence.
