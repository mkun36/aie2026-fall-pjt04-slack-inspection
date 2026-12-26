from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from app_inspect.services.dynamodb_pending_store import (
    DynamoDBPendingModerationStore,
)
from app_inspect.services.pending_moderation import (
    PendingModeration,
)


def make_item(event_ts="123.456"):
    return PendingModeration(
        team_id="T1",
        channel_id="C1",
        message_ts="123.000",
        event_ts=event_ts,
        event_kind="new_message",
        reason="LLM判定不能",
    )


def conditional_error():
    return ClientError(
        {
            "Error": {
                "Code": "ConditionalCheckFailedException",
                "Message": "Condition failed",
            }
        },
        "UpdateItem",
    )


def test_save_pending_uses_conditional_write():
    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)
    item = make_item()

    assert store.save_pending(item) is True

    kwargs = table.put_item.call_args.kwargs

    assert kwargs["Item"]["pk"] == item.key
    assert kwargs["Item"]["status"] == "pending"
    assert kwargs["ConditionExpression"] == (
        "attribute_not_exists(pk)"
    )


def test_duplicate_returns_false():
    table = MagicMock()
    table.put_item.side_effect = conditional_error()

    store = DynamoDBPendingModerationStore(table)

    assert store.save_pending(make_item()) is False


def test_missing_event_ts_is_rejected():
    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)

    with pytest.raises(ValueError):
        store.save_pending(make_item(event_ts=""))

    table.put_item.assert_not_called()


def test_get_pending():
    table = MagicMock()
    item = make_item()

    table.get_item.return_value = {
        "Item": {
            **item.__dict__,
            "pk": item.key,
        }
    }

    store = DynamoDBPendingModerationStore(table)

    assert store.get_pending(item.key) == item


def test_get_resolved_returns_none():
    table = MagicMock()
    table.get_item.return_value = {
        "Item": {"status": "resolved"}
    }

    store = DynamoDBPendingModerationStore(table)

    assert store.get_pending("key") is None


def test_mark_resolved():
    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)

    assert store.mark_resolved("key") is True

    kwargs = table.update_item.call_args.kwargs
    assert kwargs["ConditionExpression"] == (
        "#status = :pending"
    )


def test_mark_resolved_condition_failure():
    table = MagicMock()
    table.update_item.side_effect = conditional_error()

    store = DynamoDBPendingModerationStore(table)

    assert store.mark_resolved("key") is False


def test_increment_retry():
    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)

    assert store.increment_retry("key") is True

    kwargs = table.update_item.call_args.kwargs

    assert "retry_count + :one" in (
        kwargs["UpdateExpression"]
    )


def test_list_pending_with_pagination():
    table = MagicMock()
    item1 = make_item("123.456")
    item2 = make_item("124.000")

    table.query.side_effect = [
        {
            "Items": [{**item1.__dict__, "pk": item1.key}],
            "LastEvaluatedKey": {"pk": item1.key},
        },
        {
            "Items": [{**item2.__dict__, "pk": item2.key}],
        },
    ]

    store = DynamoDBPendingModerationStore(table)
    results = store.list_pending()

    assert len(results) == 2
    assert table.query.call_count == 2

    first = table.query.call_args_list[0].kwargs
    second = table.query.call_args_list[1].kwargs

    assert first["IndexName"] == "status-created_at-index"
    assert second["ExclusiveStartKey"] == {"pk": item1.key}

    table.scan.assert_not_called()



def test_unexpected_aws_error_propagates():
    table = MagicMock()
    table.put_item.side_effect = ClientError(
        {
            "Error": {
                "Code": "AccessDeniedException",
                "Message": "Denied",
            }
        },
        "PutItem",
    )

    store = DynamoDBPendingModerationStore(table)

    with pytest.raises(ClientError):
        store.save_pending(make_item())


def test_pending_record_has_no_ttl():
    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)

    store.save_pending(make_item())

    item = table.put_item.call_args.kwargs["Item"]

    assert "created_at" in item
    assert "expires_at" not in item


def test_resolved_record_gets_ttl():
    from datetime import datetime, timezone

    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)

    before = datetime.now(timezone.utc).timestamp()

    assert store.mark_resolved("key") is True

    after = datetime.now(timezone.utc).timestamp()

    kwargs = table.update_item.call_args.kwargs
    values = kwargs["ExpressionAttributeValues"]

    ttl = values[":expires_at"]

    assert before + 7 * 86400 - 1 <= ttl
    assert ttl <= after + 7 * 86400 + 1

    assert "expires_at" in kwargs["UpdateExpression"]


def test_list_pending_empty():
    table = MagicMock()
    table.query.return_value = {"Items": []}

    store = DynamoDBPendingModerationStore(table)

    assert store.list_pending() == []
    table.query.assert_called_once()


def test_notification_initial_state():
    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)

    store.save_pending(make_item())

    item = table.put_item.call_args.kwargs["Item"]

    assert item["notification_status"] == "pending"
    assert item["notification_attempts"] == 0


def test_mark_notification_sent():
    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)

    assert store.mark_notification_sent("key") is True

    kwargs = table.update_item.call_args.kwargs

    assert kwargs["ExpressionAttributeValues"][":sent"] == "sent"
    assert "notification_sent_at" in kwargs["UpdateExpression"]


def test_mark_notification_sent_condition_failure():
    table = MagicMock()
    table.update_item.side_effect = conditional_error()

    store = DynamoDBPendingModerationStore(table)

    assert store.mark_notification_sent("key") is False


def test_notification_attempt_increment():
    table = MagicMock()
    store = DynamoDBPendingModerationStore(table)

    assert store.record_notification_attempt("key") is True

    kwargs = table.update_item.call_args.kwargs

    assert "if_not_exists" in kwargs["UpdateExpression"]


def test_notification_status_read():
    table = MagicMock()
    table.get_item.return_value = {
        "Item": {"notification_status": "sent"}
    }

    store = DynamoDBPendingModerationStore(table)

    assert store.get_notification_status("key") == "sent"
    assert table.get_item.call_args.kwargs["ConsistentRead"] is True


def test_notification_status_missing_record():
    table = MagicMock()
    table.get_item.return_value = {}

    store = DynamoDBPendingModerationStore(table)

    assert store.get_notification_status("missing") is None
