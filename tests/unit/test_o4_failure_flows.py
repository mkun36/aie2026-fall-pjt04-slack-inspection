from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app_inspect.services.inspection_flow import (
    handle_new_message,
    handle_edited_message,
)
from app_inspect.services.models import ModerationResult


def failed_result():
    return ModerationResult(
        is_violation=False,
        severity="low",
        categories=[],
        rationale="LLM判定エラー: Invalid Bedrock article_id",
        recommended_reply="",
        status="error",
    )


def make_event():
    return SimpleNamespace(
        text="test",
        message_ts="123.456",
        previous_text="previous",
    )


def test_new_message_failure_does_not_alert():
    notion = MagicMock()
    slack = MagicMock()

    response = handle_new_message(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(min_severity_to_alert="low"),
        inspect_event=make_event(),
        slack_client=slack,
        notion=notion,
        moderate_text=lambda text: failed_result(),
    )

    assert response["body"] == "moderation_pending"
    notion.create_violation_log.assert_not_called()
    slack.chat_postMessage.assert_not_called()


def test_edited_message_failure_does_not_modify_record():
    notion = MagicMock()
    slack = MagicMock()

    response = handle_edited_message(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(min_severity_to_alert="low"),
        inspect_event=make_event(),
        slack_client=slack,
        notion=notion,
        moderate_text=lambda text: failed_result(),
    )

    assert response["body"] == "moderation_pending"
    notion.find_violation_by_message_ts.assert_not_called()
    notion.mark_closed_by_edit.assert_not_called()
    slack.chat_postMessage.assert_not_called()


@pytest.mark.parametrize(
    "mode", ["bedrock_guided_v2", "bedrock_guided_v3"]
)
def test_batch_v2_v3_use_bedrock(mocker, mode):
    from app_batch.handler import _moderate

    run = mocker.patch("app_batch.handler.run_moderation")
    run.return_value = failed_result()

    cfg = SimpleNamespace(
        use_mock_openai=False,
        detection_mode=mode,
        openai_model="gpt-4o-mini",
        bedrock_model_id="amazon.nova-lite-v1:0",
    )

    client = MagicMock()
    result = _moderate(cfg, None, "test", client)

    assert result.status == "error"
    assert run.call_args.kwargs["bedrock_client"] is client
    assert run.call_args.kwargs["bedrock_model_id"] == "amazon.nova-lite-v1:0"


def test_batch_failure_skips_record_and_continues(mocker):
    from app_batch.handler import lambda_handler

    cfg = SimpleNamespace(
        use_mock_openai=True,
        max_messages_per_invoke=10,
        sleep_ms=0,
        slack_bot_token="xoxb-test",
        notion_api_key="test",
        notion_db_id="db",
        notion_articles_db_id="articles",
    )

    mocker.patch("app_batch.handler.load_config", return_value=cfg)
    mocker.patch("app_batch.handler.WebClient")

    notion = mocker.patch("app_batch.handler.NotionClient")
    mocker.patch(
        "app_batch.handler.iter_channel_messages",
        return_value=iter([
            {"ts": "1.0", "text": "投稿1", "user": "U1"},
            {"ts": "2.0", "text": "投稿2", "user": "U2"},
        ]),
    )

    moderate = mocker.patch("app_batch.handler._moderate")
    moderate.side_effect = [
        failed_result(),
        ModerationResult(
            is_violation=False,
            severity="low",
            categories=[],
            rationale="問題なし",
            recommended_reply="",
            status="safe",
        ),
    ]

    log_error = mocker.patch("app_batch.handler.log_error")

    context = SimpleNamespace(
        aws_request_id="req-test",
        function_name="batch-test",
    )

    result = lambda_handler(
        {"team_id": "T1", "channel_id": "C1"},
        context,
    )

    assert result["ok"] is True
    assert result["scanned"] == 2
    assert result["violations"] == 0
    assert moderate.call_count == 2
    notion.return_value.create_violation_log.assert_not_called()

    assert any(
        call.kwargs.get("action") == "moderation_failed"
        for call in log_error.call_args_list
    )


@pytest.mark.parametrize(
    "handler,event_kind",
    [
        (handle_new_message, "new_message"),
        (handle_edited_message, "edited_message"),
    ],
)
def test_o4_failure_sends_admin_notification(
    mocker, handler, event_kind
):
    notion = MagicMock()
    slack = MagicMock()

    notify = mocker.patch(
        "app_inspect.services.inspection_flow."
        "send_moderation_failure_alert"
    )

    event = make_event()
    event.kind = event_kind

    response = handler(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(
            min_severity_to_alert="low",
            alert_private_channel_id="C_ADMIN",
        ),
        inspect_event=event,
        slack_client=slack,
        notion=notion,
        moderate_text=lambda text: failed_result(),
    )

    assert response["body"] == "moderation_pending"

    notify.assert_called_once()
    assert notify.call_args.kwargs["inspect_event"] is event

    notion.create_violation_log.assert_not_called()
    notion.mark_closed_by_edit.assert_not_called()
    slack.chat_postMessage.assert_not_called()


def test_o4_failure_notification_payload():
    from app_inspect.components.slack_notifier import (
        send_moderation_failure_alert,
    )

    slack = MagicMock()
    cfg = SimpleNamespace(alert_private_channel_id="C_ADMIN")

    event = make_event()
    event.kind = "new_message"
    event.channel_id = "C_ORIGIN"

    send_moderation_failure_alert(
        slack_client=slack,
        cfg=cfg,
        inspect_event=event,
    )

    kwargs = slack.chat_postMessage.call_args.kwargs

    assert kwargs["channel"] == "C_ADMIN"
    assert "判定不能" in kwargs["text"]
    assert "C_ORIGIN" in kwargs["text"]
    assert "123.456" in kwargs["text"]


def test_o4_notification_failure_is_handled(mocker):
    notion = MagicMock()
    slack = MagicMock()

    notify = mocker.patch(
        "app_inspect.services.inspection_flow."
        "send_moderation_failure_alert",
        side_effect=RuntimeError("Slack API failure"),
    )

    log_error = mocker.patch(
        "app_inspect.services.inspection_flow.log_error"
    )

    response = handle_new_message(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(
            min_severity_to_alert="low",
            alert_private_channel_id="C_ADMIN",
        ),
        inspect_event=make_event(),
        slack_client=slack,
        notion=notion,
        moderate_text=lambda text: failed_result(),
    )

    assert response["body"] == "moderation_pending"
    notify.assert_called_once()

    assert any(
        call.kwargs.get("action")
        == "moderation_failure_alert_failed"
        for call in log_error.call_args_list
    )

    notion.create_violation_log.assert_not_called()


@pytest.mark.parametrize(
    "handler,event_kind",
    [
        (handle_new_message, "new_message"),
        (handle_edited_message, "edited_message"),
    ],
)
def test_o4_pending_saved_on_failure(mocker, handler, event_kind):
    store = MagicMock()
    store.save_pending.return_value = True

    slack = MagicMock()
    notion = MagicMock()

    notify = mocker.patch(
        "app_inspect.services.inspection_flow."
        "send_moderation_failure_alert"
    )

    event = make_event()
    event.kind = event_kind
    event.team_id = "T1"
    event.channel_id = "C1"
    event.event_ts = "123.789"

    response = handler(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(
            min_severity_to_alert="low",
            alert_private_channel_id="C_ADMIN",
        ),
        inspect_event=event,
        slack_client=slack,
        notion=notion,
        moderate_text=lambda text: failed_result(),
        pending_store=store,
    )

    assert response["body"] == "moderation_pending"

    store.save_pending.assert_called_once()
    item = store.save_pending.call_args.args[0]

    assert item.team_id == "T1"
    assert item.channel_id == "C1"
    assert item.event_ts == "123.789"
    assert item.event_kind == event_kind
    assert item.status == "pending"

    notify.assert_called_once()
    notion.create_violation_log.assert_not_called()


def test_o4_duplicate_pending_does_not_notify(mocker):
    store = MagicMock()
    store.save_pending.return_value = False

    notify = mocker.patch(
        "app_inspect.services.inspection_flow."
        "send_moderation_failure_alert"
    )

    event = make_event()
    event.kind = "new_message"
    event.team_id = "T1"
    event.channel_id = "C1"
    event.event_ts = "123.789"

    response = handle_new_message(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(min_severity_to_alert="low"),
        inspect_event=event,
        slack_client=MagicMock(),
        notion=MagicMock(),
        moderate_text=lambda text: failed_result(),
        pending_store=store,
    )

    assert response["body"] == "moderation_pending"
    store.save_pending.assert_called_once()
    notify.assert_not_called()


def test_o4_pending_save_failure_keeps_notification(mocker):
    store = MagicMock()
    store.save_pending.side_effect = RuntimeError("DynamoDB error")

    notify = mocker.patch(
        "app_inspect.services.inspection_flow."
        "send_moderation_failure_alert"
    )

    event = make_event()
    event.kind = "new_message"
    event.team_id = "T1"
    event.channel_id = "C1"
    event.event_ts = "123.789"

    response = handle_new_message(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(min_severity_to_alert="low"),
        inspect_event=event,
        slack_client=MagicMock(),
        notion=MagicMock(),
        moderate_text=lambda text: failed_result(),
        pending_store=store,
    )

    assert response["body"] == "moderation_pending"
    notify.assert_called_once()


def test_o4_missing_event_ts_skips_persistence(mocker):
    store = MagicMock()

    notify = mocker.patch(
        "app_inspect.services.inspection_flow."
        "send_moderation_failure_alert"
    )

    event = make_event()
    event.kind = "new_message"
    event.team_id = "T1"
    event.channel_id = "C1"
    event.event_ts = None

    response = handle_new_message(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(min_severity_to_alert="low"),
        inspect_event=event,
        slack_client=MagicMock(),
        notion=MagicMock(),
        moderate_text=lambda text: failed_result(),
        pending_store=store,
    )

    assert response["body"] == "moderation_pending"
    store.save_pending.assert_not_called()
    notify.assert_called_once()


def test_o4_safe_result_does_not_save_pending():
    store = MagicMock()

    event = make_event()
    event.kind = "new_message"

    safe = ModerationResult(
        is_violation=False,
        severity="low",
        categories=[],
        rationale="問題なし",
        recommended_reply="",
        status="safe",
    )

    response = handle_new_message(
        context=SimpleNamespace(
            service="test",
            trace_id="test",
            request_id=None,
            function_name=None,
            slack_event_id=None,
            slack_team_id=None,
            slack_channel_id=None,
            slack_message_ts=None,
            slack_action_id=None,
        ),
        cfg=SimpleNamespace(min_severity_to_alert="low"),
        inspect_event=event,
        slack_client=MagicMock(),
        notion=MagicMock(),
        moderate_text=lambda text: safe,
        pending_store=store,
    )

    assert response["body"] == "ok"
    store.save_pending.assert_not_called()
