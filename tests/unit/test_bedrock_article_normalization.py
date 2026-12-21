import importlib.util
from pathlib import Path
from unittest.mock import MagicMock
import json

import pytest


def load_module():
    path = Path("lambda/app_inspect/services/violation_detector.py")
    spec = importlib.util.spec_from_file_location("article_norm", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize(
    "article_id, expected",
    [
        ("community-4", "community-4"),
        (" community-4 ", "community-4"),
        ("community-4 AI Community参加規約 第4条", "community-4"),
        ("invalid-article", None),
    ],
)
def test_bedrock_article_id_normalization(article_id, expected):
    mod = load_module()
    client = MagicMock()
    client.converse.return_value = {
        "output": {
            "message": {
                "content": [{
                    "text": json.dumps({
                        "decision": "warn",
                        "article_id": article_id,
                        "reason": "侮辱・嫌がらせ",
                    })
                }]
            }
        }
    }

    detector = mod.ViolationDetector(
        openai_client=None,
        judge_model="",
        detection_mode="bedrock_guided_v3",
        bedrock_client=client,
        bedrock_model_id="amazon.nova-lite-v1:0",
    )

    result = detector.detect("他の受講生への侮辱")

    if expected is None:
        assert result.is_violation is False
        assert "Invalid Bedrock article_id" in result.reason
    else:
        assert result.is_violation is True
        assert result.article_id == expected
