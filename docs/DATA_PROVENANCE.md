# Data provenance

## Source

- Repository: Link: https://github.com/google/meridian
- Dataset path: meridian/data/simulated_data/csv/geo_all_channels.csv
- Immutable source commit: 4229a279581b11ee09ad6f616324f90778480a25
- Source commit date: 2025-05-09
- Git blob SHA-1: 855e25fe5f76cc895d458f456f7a1d45ba5d87b8
- Licence: source repository includes Apache License 2.0
- Raw URL: Link: https://raw.githubusercontent.com/google/meridian/4229a279581b11ee09ad6f616324f90778480a25/meridian/data/simulated_data/csv/geo_all_channels.csv

## Verification procedure

The acquisition module:
1. Downloads from the raw URL containing the immutable commit SHA.
2. Computes the Git blob hash using the standard Git blob-object header followed by the downloaded payload.
3. Rejects the file if the computed SHA-1 differs from the pinned value.
4. Writes accepted bytes atomically to the local raw-data folder.

The raw CSV is excluded from Git. The typed Parquet caches/datasets are also excluded from Git. A fresh run can repeat the download and checksum verification.

## Preparation and independent validation

The default Polars path remains unchanged. The optional PySpark path reads the same checksum-verified CSV, removes only the leading export row index, parses the weekly date, casts numeric inputs and writes a local Parquet dataset. DuckDB validates that dataset directly from Parquet. Before promotion, a cross-engine comparison checks all required values against the established Polars path (exact nonnumeric values and floating-point values within rtol=1e-9, atol=1e-9). Neither path imputes missing values or performs Meridian's adstock/Hill transformations.

## Inspected dataset profile

- 6,240 observations.
- 40 geographies.
- 156 weekly time periods.
- Date range 2021-01-25 to 2024-01-15.
- Five paid-media channels with spend and impression columns.
- One organic-media impression column.
- Conversion KPI, revenue per conversion, population, two controls and one promotion field.
- No missing cells in the inspected file; duplicate, weekly-continuity and panel-balance checks are repeated by DuckDB at runtime.

The file is a simulated example supplied by Google's Meridian project. It is not observed customer or advertiser data. The source can change in later commits; this project intentionally pins the exact reviewed file.
