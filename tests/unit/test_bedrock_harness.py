import importlib.util
from pathlib import Path
from unittest.mock import MagicMock
import pytest


def test_daily_token_limit_stops_retry(mocker):
    path = Path("evals/promptfoo/harness.py")
    spec = importlib.util.spec_from_file_location("test_harness", path)
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)

    mocker.patch.object(harness, "get_bedrock_client", return_value=MagicMock())
    detector = mocker.patch.object(harness.vd, "ViolationDetector")
    detector.return_value.detect.return_value = MagicMock(
        reason="LLM判定エラー: Too many tokens per day"
    )

    result = harness.detect("テスト投稿", mode="bedrock")

    assert result["error"] is not None
    assert result["attempts"] == 1
    assert result["is_violation"] is None
    detector.return_value.detect.assert_called_once()


def test_nova_lite_cost():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "harness_cost", "evals/promptfoo/harness.py"
    )
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)

    calls = [{
        "api": "bedrock",
        "model": "amazon.nova-lite-v1:0",
        "in": 2000,
        "cached": 0,
        "out": 200,
    }]

    assert harness.cost_of(calls) == pytest.approx(0.000168)


def test_nova_lite_cached_cost():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "harness_cached", "evals/promptfoo/harness.py"
    )
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)

    calls = [{
        "api": "bedrock",
        "model": "amazon.nova-lite-v1:0",
        "in": 2000,
        "cached": 1000,
        "out": 200,
    }]

    assert harness.cost_of(calls) == pytest.approx(0.000123)


def test_guided_mode_uses_bedrock_client(mocker):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "harness_guided", "evals/promptfoo/harness.py"
    )
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)

    client = MagicMock()
    mocker.patch.object(
        harness, "get_bedrock_client", return_value=client
    )
    get_openai = mocker.patch.object(harness, "get_client")
    detector = mocker.patch.object(harness.vd, "ViolationDetector")
    detector.return_value.detect.return_value = MagicMock(
        is_violation=False,
        article_id=None,
        confidence=0.2,
        method="Bedrock-guided",
        reason="問題なし",
    )

    result = harness.detect(
        "安全なテスト投稿", mode="bedrock_guided", retries=0
    )

    assert result["error"] is None
    assert result["method"] == "Bedrock-guided"
    assert result["reason"] == "問題なし"
    get_openai.assert_not_called()
    assert detector.call_args.kwargs["detection_mode"] == "bedrock_guided"
    assert detector.call_args.kwargs["bedrock_client"] is client
    assert detector.call_args.kwargs["bedrock_model_id"] == "amazon.nova-lite-v1:0"