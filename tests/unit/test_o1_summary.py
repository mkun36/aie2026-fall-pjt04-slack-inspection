import importlib.util

import pytest
import yaml


spec = importlib.util.spec_from_file_location(
    "o1_summary", "evals/promptfoo/summarize.py"
)
summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)


@pytest.fixture
def expected_ids(tmp_path):
    ids = {f"O1-{i:03d}" for i in range(42)}
    dataset = tmp_path / "o1_testcases.yaml"
    dataset.write_text(
        yaml.safe_dump([
            {"vars": {"id": i}} for i in sorted(ids)
        ]),
        encoding="utf-8",
    )
    return summary.load_expected_ids(dataset)


def test_o1_expected_ids(expected_ids):
    assert len(expected_ids) == 42


def test_o1_complete_run(expected_ids):
    summary.validate_run(
        {i: {} for i in expected_ids},
        expected_count=42,
        expected_ids=expected_ids,
    )


def test_o1_incomplete_run(expected_ids):
    run = {i: {} for i in sorted(expected_ids)[:41]}
    with pytest.raises(ValueError, match="Incomplete evaluation"):
        summary.validate_run(
            run,
            expected_count=42,
            expected_ids=expected_ids,
        )


def test_o1_wrong_ids(expected_ids):
    wrong = (expected_ids - {sorted(expected_ids)[0]}) | {"wrong-id"}
    with pytest.raises(ValueError, match="Evaluation ID mismatch"):
        summary.validate_run(
            {i: {} for i in wrong},
            expected_count=42,
            expected_ids=expected_ids,
        )
