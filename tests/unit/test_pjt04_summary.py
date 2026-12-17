import importlib.util
from pathlib import Path


def test_confusion_separates_errors():
    path = Path("evals/promptfoo/summarize.py")
    spec = importlib.util.spec_from_file_location("pjt04_summary", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    run = {
        "W01-ja": {
            "vars": {"language": "ja", "expected_is_violation": True},
            "out": {"error": None, "is_violation": True},
        },
        "W02-ja": {
            "vars": {"language": "ja", "expected_is_violation": True},
            "out": {"error": "ThrottlingException"},
        },
        "S01-ja": {
            "vars": {"language": "ja", "expected_is_violation": False},
            "out": {"error": None, "is_violation": True},
        },
    }

    stats = mod.confusion(run)["全体"]
    assert stats["n"] == 3
    assert stats["tp"] == 1
    assert stats["fp"] == 1
    assert stats["fn"] == 0
    assert stats["err"] == 1
    assert stats["err_pos"] == 1


import pytest

@pytest.mark.parametrize("count", [0, 100, 353])
def test_validate_run_rejects_incomplete(count):
    run = {str(i): {} for i in range(count)}
    with pytest.raises(ValueError, match="Incomplete evaluation"):
        mod = __import__("importlib").import_module("importlib.util")
        spec = mod.spec_from_file_location(
            "pjt04_summary", "evals/promptfoo/summarize.py"
        )
        summary = mod.module_from_spec(spec)
        spec.loader.exec_module(summary)
        summary.validate_run(run)


def test_main_rejects_incomplete_results(tmp_path, monkeypatch):
    import sys

    path = tmp_path / "results.json"
    path.write_text(
        '{"results":{"results":[]}}',
        encoding="utf-8",
    )

    spec = __import__("importlib.util").util.spec_from_file_location(
        "pjt04_summary_main", "evals/promptfoo/summarize.py"
    )
    summary = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(summary)

    monkeypatch.setattr(sys, "argv", ["summarize.py", str(path)])

    with pytest.raises(ValueError, match="Incomplete evaluation"):
        summary.main()


def test_validate_run_rejects_wrong_ids():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "pjt04_summary_ids", "evals/promptfoo/summarize.py"
    )
    summary = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(summary)

    expected = {str(i) for i in range(354)}
    actual = {str(i) for i in range(353)} | {"wrong-id"}

    with pytest.raises(ValueError, match="Evaluation ID mismatch"):
        summary.validate_run(
            {i: {} for i in actual},
            expected_ids=expected,
        )


def test_load_runs_detects_incomplete_repeat(tmp_path):
    import json
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "pjt04_summary_repeat", "evals/promptfoo/summarize.py"
    )
    summary = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(summary)

    items = [
        {"vars": {"id": str(i)}, "response": {"output": {}}}
        for i in range(354)
    ]
    items.append({
        "vars": {"id": "0"},
        "response": {"output": {}},
    })

    path = tmp_path / "results.json"
    path.write_text(
        json.dumps({"results": {"results": items}}),
        encoding="utf-8",
    )

    runs = summary.load_runs([path])

    assert len(runs) == 2
    assert len(runs[0]) == 354
    assert len(runs[1]) == 1

    with pytest.raises(ValueError, match="Incomplete evaluation"):
        for run in runs:
            summary.validate_run(run)


@pytest.mark.parametrize("value", [None, "", 0, 1, "false"])
def test_invalid_verdict_is_counted_as_error(value):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "pjt04_summary_invalid", "evals/promptfoo/summarize.py"
    )
    summary = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(summary)

    run = {
        "W01-ja": {
            "vars": {
                "language": "ja",
                "expected_is_violation": True,
            },
            "out": {"error": None, "is_violation": value},
        }
    }

    stats = summary.confusion(run)["全体"]

    assert stats["err"] == 1
    assert stats["err_pos"] == 1
    assert stats["fn"] == 0
    assert stats["tn"] == 0