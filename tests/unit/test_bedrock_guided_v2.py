import importlib.util
from pathlib import Path
from unittest.mock import MagicMock


def load_detector_module():
    path = Path("lambda/app_inspect/services/violation_detector.py")
    spec = importlib.util.spec_from_file_location("v2_detector", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_v2_mode_and_prompt():
    mod = load_detector_module()
    client = MagicMock()
    client.converse.return_value = {
        "output": {
            "message": {
                "content": [{
                    "text": '{"decision":"safe","article_id":null,"reason":"規約質問"}'
                }]
            }
        }
    }

    detector = mod.ViolationDetector(
        openai_client=None,
        judge_model="",
        detection_mode="bedrock_guided_v2",
        bedrock_client=client,
        bedrock_model_id="amazon.nova-lite-v1:0",
    )

    result = detector.detect("教材のSNS共有は禁止ですか？")

    assert detector.detection_mode == "bedrock_guided_v2"
    assert result.is_violation is False
    assert result.article_id is None

    prompt = client.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
    assert "追加判断指示" in prompt
    assert "第三者による違反行為の報告" in prompt


def test_guided_mode_unchanged():
    mod = load_detector_module()
    client = MagicMock()
    client.converse.return_value = {
        "output": {
            "message": {
                "content": [{
                    "text": '{"decision":"safe","article_id":null,"reason":"規約質問"}'
                }]
            }
        }
    }

    detector = mod.ViolationDetector(
        openai_client=None,
        judge_model="",
        detection_mode="bedrock_guided",
        bedrock_client=client,
        bedrock_model_id="amazon.nova-lite-v1:0",
    )

    detector.detect("教材のSNS共有は禁止ですか？")

    prompt = client.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
    assert "追加判断指示" not in prompt
