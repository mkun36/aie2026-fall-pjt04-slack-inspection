from app_inspect.services.pending_moderation import (
    InMemoryPendingModerationStore,
    PendingModeration,
)


def make_item(
    event_ts="123.456",
    event_kind="new_message",
):
    return PendingModeration(
        team_id="T1",
        channel_id="C1",
        message_ts="123.000",
        event_ts=event_ts,
        event_kind=event_kind,
        reason="LLM判定不能",
    )


def test_save_and_get_pending():
    store = InMemoryPendingModerationStore()
    item = make_item()

    assert store.save_pending(item) is True
    assert store.get_pending(item.key) == item


def test_duplicate_is_rejected():
    store = InMemoryPendingModerationStore()
    item = make_item()

    assert store.save_pending(item) is True
    assert store.save_pending(item) is False
    assert len(store.list_pending()) == 1


def test_edited_event_has_distinct_key():
    store = InMemoryPendingModerationStore()

    original = make_item("123.456")
    edited = make_item("124.000", "edited_message")

    assert store.save_pending(original)
    assert store.save_pending(edited)
    assert len(store.list_pending()) == 2


def test_mark_resolved():
    store = InMemoryPendingModerationStore()
    item = make_item()

    store.save_pending(item)

    assert store.mark_resolved(item.key) is True
    assert store.get_pending(item.key) is None
    assert store.list_pending() == []
    assert store.mark_resolved(item.key) is False


def test_increment_retry():
    store = InMemoryPendingModerationStore()
    item = make_item()

    store.save_pending(item)

    assert store.increment_retry(item.key) is True
    assert store.increment_retry(item.key) is True

    saved = store.get_pending(item.key)
    assert saved is not None
    assert saved.retry_count == 2


def test_retry_not_allowed_after_resolution():
    store = InMemoryPendingModerationStore()
    item = make_item()

    store.save_pending(item)
    store.mark_resolved(item.key)

    assert store.increment_retry(item.key) is False


def test_unknown_key_returns_false():
    store = InMemoryPendingModerationStore()

    assert store.get_pending("missing") is None
    assert store.mark_resolved("missing") is False
    assert store.increment_retry("missing") is False
