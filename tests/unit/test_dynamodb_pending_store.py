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

    table.scan.side_effect = [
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
    assert table.scan.call_count == 2
    assert results[0].key == item1.key
    assert results[1].key == item2.key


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
