"""Export geography-level and national predictions from a saved Meridian model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from mmm_decision_lab.predictive_validation import summarize_predictive_validation


def _write_dataset(dataset: Any, path: Path) -> None:
    """Write an xarray model-fit dataset as a flat CSV."""
    dataset.to_dataframe().reset_index().to_csv(path, index=False)


def export_geo_predictive_validation(
    model_path: Path,
    output_dir: Path,
    *,
    training_end: str | None = None,
    confidence_level: float = 0.90,
) -> dict[str, Any]:
    """Restore a saved posterior and export per-geo and aggregate-national predictions."""
    try:
        import meridian
        from meridian.analysis import analyzer, visualizer
        from meridian.schema.serde import meridian_serde
    except ImportError as exc:  # pragma: no cover - optional heavy dependency
        raise RuntimeError(
            "Google Meridian is required. Install the project with "
            "python -m pip install -e '.[mmm]'."
        ) from exc

    if meridian.__version__ != "2.2.2":
        raise RuntimeError(
            f"This exporter is pinned to Meridian 2.2.2, found {meridian.__version__}."
        )
    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be strictly between zero and one.")

    model_path = Path(model_path)
    if not model_path.is_file() or model_path.suffix != ".binpb":
        raise FileNotFoundError(f"Expected a saved Meridian .binpb model: {model_path}")

    manifest_path = model_path.parent / "run_manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    meridian_manifest = manifest.get("meridian") or {}
    resolved_training_end = training_end or meridian_manifest.get("training_end")
    if not resolved_training_end:
        raise ValueError(
            "training_end was not supplied and is absent from run_manifest.json."
        )

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    mmm = meridian_serde.load_meridian(str(model_path))
    geo_fit = visualizer.ModelFit(mmm, confidence_level=confidence_level).model_fit_data
    _write_dataset(geo_fit, output_dir / "geo_week_model_fit.csv")

    national_fit = analyzer.Analyzer(mmm).expected_vs_actual_data(
        aggregate_geos=True,
        aggregate_times=False,
        use_kpi=False,
        split_by_holdout_id=False,
        confidence_level=confidence_level,
    )
    if "evaluation_set" in national_fit.dims:
        national_fit = national_fit.sel(evaluation_set="All Data", drop=True)
    _write_dataset(national_fit, output_dir / "national_model_fit.csv")

    report = summarize_predictive_validation(
        output_dir / "geo_week_model_fit.csv",
        output_dir / "national_model_fit.csv",
        output_dir,
        training_end=resolved_training_end,
    )
    report["model_file"] = model_path.name
    report["meridian_version"] = meridian.__version__
    report["confidence_level"] = confidence_level
    (output_dir / "predictive_validation_summary.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="Saved Meridian .binpb file.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Output directory. Defaults to a geo_predictive_validation folder beside the model.",
    )
    parser.add_argument(
        "--training-end",
        help="Last training date. Read from the adjacent run_manifest.json when omitted.",
    )
    parser.add_argument("--confidence-level", type=float, default=0.90)
    args = parser.parse_args()

    output_dir = args.output_dir or args.model.parent / "geo_predictive_validation"
    report = export_geo_predictive_validation(
        args.model,
        output_dir,
        training_end=args.training_end,
        confidence_level=args.confidence_level,
    )
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
