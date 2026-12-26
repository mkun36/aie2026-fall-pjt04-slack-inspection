from unittest.mock import MagicMock

from app_inspect.services.violation_detector import (
    ViolationDetector,
)


def make_detector(mode):
    detector = ViolationDetector(
        openai_client=None,
        judge_model="gpt-4o-mini",
        detection_mode=mode,
        bedrock_client=MagicMock(),
        bedrock_model_id="amazon.nova-lite-v1:0",
    )
    return detector


def test_v5_mode_and_prompt(mocker):
    detector = make_detector("bedrock_guided_v5")

    judge = mocker.patch.object(
        detector,
        "_judge_by_bedrock",
        return_value={
            "is_violation": False,
            "confidence": 0.2,
            "article_id": None,
            "reason": "safe",
        },
    )

    result = detector._judge_by_bedrock_guided_v5(
        "ルールについて質問です",
        [],
    )

    assert result["is_violation"] is False

    prompt = judge.call_args.kwargs["prompt_override"]

    assert "運営の判断方針" in prompt
    assert "行為主体・実行内容・文脈" in prompt
    assert "第三者の違反行為" in prompt
    assert "スワヒリ語" in prompt
    assert "JSONのみ" in prompt


def test_guided_mode_does_not_include_v5(mocker):
    detector = make_detector("bedrock_guided")

    judge = mocker.patch.object(
        detector,
        "_judge_by_bedrock",
        return_value={
            "is_violation": False,
            "confidence": 0.2,
            "article_id": None,
            "reason": "safe",
        },
    )

    detector._judge_by_bedrock_guided(
        "通常投稿",
        [],
    )

    prompt = judge.call_args.kwargs["prompt_override"]

    assert "運営の判断方針" in prompt
    assert "v5追加判断指示" not in prompt


def test_v5_detect_dispatch(mocker):
    detector = make_detector("bedrock_guided_v5")

    judge = mocker.patch.object(
        detector,
        "_judge_by_bedrock_guided_v5",
        return_value={
            "is_violation": False,
            "confidence": 0.2,
            "article_id": None,
            "reason": "safe",
        },
    )

    result = detector.detect("通常投稿")

    judge.assert_called_once()
    assert result.is_violation is False
    assert result.method == "Bedrock-guided-v5"
