import importlib.util
from pathlib import Path
from unittest.mock import MagicMock


def test_v3_prompt():
    path = Path("lambda/app_inspect/services/violation_detector.py")
    spec = importlib.util.spec_from_file_location("v3_detector", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    client = MagicMock()
    client.converse.return_value = {
        "output": {"message": {"content": [{
            "text": '{"decision":"warn","article_id":"community-4",'
                    '"reason":"侮辱・嫌がらせ"}'
        }]}}
    }

    detector = mod.ViolationDetector(
        openai_client=None,
        judge_model="",
        detection_mode="bedrock_guided_v3",
        bedrock_client=client,
        bedrock_model_id="amazon.nova-lite-v1:0",
    )

    result = detector.detect("他の受講生への侮辱")
    assert result.is_violation is True
    assert result.article_id == "community-4"

    prompt = client.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
    assert "v3追加判断指示" in prompt
    assert "侮辱・嫌がらせ" in prompt
