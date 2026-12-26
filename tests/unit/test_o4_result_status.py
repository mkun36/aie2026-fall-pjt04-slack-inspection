import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "o4_models", Path("lambda/app_inspect/services/models.py")
)
mod = importlib.util.module_from_spec(spec)
import sys
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ({"is_violation": True}, "violation"),
        ({"is_violation": False}, "safe"),
        ({"is_violation": False, "status": "error"}, "error"),
    ],
)
def test_normalize_status(raw, expected):
    result = mod.normalize_result(raw)
    assert result.status == expected


def test_direct_construction_compatibility():
    result = mod.ModerationResult(
        is_violation=True,
        severity="high",
        categories=[],
        rationale="test",
        recommended_reply="",
    )
    assert result.status == "violation"


def test_moderation_error_status(monkeypatch):
    import importlib.util
    import sys
    from pathlib import Path
    from types import SimpleNamespace

    root = Path("lambda").resolve()
    sys.path.insert(0, str(root))

    from app_inspect.services import moderation

    class FakeDetector:
        def __init__(self, **kwargs):
            pass

        def detect(self, text, extra_articles=None):
            return SimpleNamespace(
                is_violation=False,
                confidence=0.0,
                category=None,
                reason="LLM判定エラー: Invalid Bedrock article_id",
                article_id=None,
                method="Bedrock-guided-v3",
            )

    monkeypatch.setattr(moderation, "ViolationDetector", FakeDetector)

    result = moderation.run_moderation(None, "", "test")

    assert result.status == "error"
    assert result.is_violation is False


def test_moderation_safe_status(monkeypatch):
    import sys
    from pathlib import Path
    from types import SimpleNamespace

    sys.path.insert(0, str(Path("lambda").resolve()))

    from app_inspect.services import moderation

    class FakeDetector:
        def __init__(self, **kwargs):
            pass

        def detect(self, text, extra_articles=None):
            return SimpleNamespace(
                is_violation=False,
                confidence=0.2,
                category=None,
                reason="問題なし",
                article_id=None,
                method="Bedrock-guided",
            )

    monkeypatch.setattr(moderation, "ViolationDetector", FakeDetector)

    result = moderation.run_moderation(None, "", "test")

    assert result.status == "safe"
    assert result.is_violation is False
