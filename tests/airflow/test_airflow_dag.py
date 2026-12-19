from __future__ import annotations

from pathlib import Path

import pytest

try:
    from airflow.dag_processing.dagbag import DagBag
except ImportError:
    pytest.skip("Apache Airflow 3 is not installed", allow_module_level=True)


def _load_dag():
    project_root = Path(__file__).resolve().parents[2]
    dag_bag = DagBag(
        dag_folder=str(project_root / "dags"),
        include_examples=False,
        safe_mode=False,
    )
    assert dag_bag.import_errors == {}
    dag = dag_bag.dags.get("mmm_spark_pipeline")
    assert dag is not None
    return dag


def test_mmm_spark_dag_has_ordered_tasks_and_retries() -> None:
    dag = _load_dag()

    assert dag.schedule is None
    assert dag.catchup is False
    assert dag.max_active_runs == 1

    expected_dependencies = {
        "verify_source": {"run_spark_etl", "write_run_manifest"},
        "run_spark_etl": {"run_chronological_baseline", "write_run_manifest"},
        "run_chronological_baseline": {"write_run_manifest"},
        "write_run_manifest": set(),
    }
    for task_id, downstream_ids in expected_dependencies.items():
        task = dag.get_task(task_id)
        assert task.downstream_task_ids == downstream_ids
        assert task.retries == 2
