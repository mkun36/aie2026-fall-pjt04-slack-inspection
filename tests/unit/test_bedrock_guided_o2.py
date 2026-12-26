import importlib.util
from pathlib import Path
from unittest.mock import MagicMock


def test_o2_prompt():
    path = Path("lambda/app_inspect/services/violation_detector.py")
    spec = importlib.util.spec_from_file_location("o2_detector", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    client = MagicMock()
    client.converse.return_value = {
        "output": {"message": {"content": [{
            "text": '{"decision":"warn","article_id":"11-v",'
                    '"reason":"宗教勧誘"}'
        }]}}
    }

    detector = mod.ViolationDetector(
        openai_client=None,
        judge_model="",
        detection_mode="bedrock_guided_o2",
        bedrock_client=client,
        bedrock_model_id="amazon.nova-lite-v1:0",
    )

    result = detector.detect("宗教の勧誘")
    assert result.is_violation is True
    assert result.article_id == "11-v"

    prompt = client.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
    assert "O-2：条文選択の補足指針" in prompt
    assert "具体的な禁止行為を優先する" in prompt
