"""Project contracts and immutable source-data provenance."""

from __future__ import annotations

from dataclasses import dataclass

DATASET_URL = (
    "https://raw.githubusercontent.com/google/meridian/"
    "4229a279581b11ee09ad6f616324f90778480a25/"
    "meridian/data/simulated_data/csv/geo_all_channels.csv"
)
SOURCE_REPOSITORY = "google/meridian"
SOURCE_COMMIT = "4229a279581b11ee09ad6f616324f90778480a25"
SOURCE_PATH = "meridian/data/simulated_data/csv/geo_all_channels.csv"
SOURCE_GIT_BLOB_SHA1 = "855e25fe5f76cc895d458f456f7a1d45ba5d87b8"
SOURCE_LICENSE = "Apache-2.0 (as stated by the Google Meridian source repository)"

GEO_COLUMN = "geo"
TIME_COLUMN = "time"
KPI_COLUMN = "conversions"
REVENUE_PER_KPI_COLUMN = "revenue_per_conversion"
POPULATION_COLUMN = "population"
CHANNELS = tuple(f"Channel{i}" for i in range(5))
MEDIA_COLUMNS = tuple(f"{channel}_impression" for channel in CHANNELS)
SPEND_COLUMNS = tuple(f"{channel}_spend" for channel in CHANNELS)
ORGANIC_MEDIA_COLUMNS = ("Organic_channel0_impression",)
CONTROL_COLUMNS = ("competitor_sales_control", "sentiment_score_control")
NON_MEDIA_TREATMENTS = ("Promo",)

REQUIRED_COLUMNS = (
    GEO_COLUMN,
    TIME_COLUMN,
    KPI_COLUMN,
    REVENUE_PER_KPI_COLUMN,
    POPULATION_COLUMN,
    *MEDIA_COLUMNS,
    *SPEND_COLUMNS,
    *ORGANIC_MEDIA_COLUMNS,
    *CONTROL_COLUMNS,
    *NON_MEDIA_TREATMENTS,
)

EXPECTED_GEOS = 40
EXPECTED_WEEKS = 156
EXPECTED_ROWS = EXPECTED_GEOS * EXPECTED_WEEKS
DEFAULT_HOLDOUT_WEEKS = 13
DEFAULT_MAX_LAG_WEEKS = 8


@dataclass(frozen=True)
class SamplingProfile:
    """MCMC settings. Smoke settings are for plumbing only, never decision use."""

    chains: int
    adapt: int
    burnin: int
    draws: int
    prior_draws: int
    decision_grade: bool


PROFILES = {
    "smoke": SamplingProfile(
        chains=2,
        adapt=100,
        burnin=100,
        draws=200,
        prior_draws=200,
        decision_grade=False,
    ),
    "standard": SamplingProfile(
        chains=4,
        adapt=1000,
        burnin=500,
        draws=1000,
        prior_draws=500,
        decision_grade=True,
    ),
}
