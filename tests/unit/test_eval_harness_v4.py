import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, sentinel

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[2] / "evals/promptfoo"),
)

import harness


def test_v4_uses_bedrock_without_openai():
    captured = {}

    def fake_detector(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            detect=lambda text: SimpleNamespace(
                is_violation=False,
                article_id=None,
                confidence=0.9,
                method="Bedrock-guided-v4",
                reason="safe",
            )
        )

    with (
        patch.object(
            harness,
            "get_client",
            side_effect=AssertionError("OpenAI called"),
        ),
        patch.object(
            harness,
            "get_bedrock_client",
            return_value=sentinel.bedrock,
        ),
        patch.object(
            harness.vd,
            "ViolationDetector",
            side_effect=fake_detector,
        ),
    ):
        result = harness.detect(
            "test",
            mode="bedrock_guided_v4",
            retries=0,
        )

    assert captured["openai_client"] is None
    assert captured["bedrock_client"] is sentinel.bedrock
    assert captured["bedrock_model_id"] == "amazon.nova-lite-v1:0"
    assert captured["detection_mode"] == "bedrock_guided_v4"
    assert result["error"] is None
    assert result["method"] == "Bedrock-guided-v4"
