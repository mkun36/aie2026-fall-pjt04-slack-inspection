"""判定不能投稿の保留状態を管理する。

現段階では保存インターフェースとテスト用メモリ実装のみ。
AWS・Notionへの接続は行わない。
"""

from dataclasses import dataclass, replace
from typing import Literal, Protocol


PendingStatus = Literal["pending", "resolved"]


@dataclass(frozen=True)
class PendingModeration:
    team_id: str
    channel_id: str
    message_ts: str
    event_ts: str
    event_kind: Literal["new_message", "edited_message"]
    reason: str
    status: PendingStatus = "pending"
    retry_count: int = 0

    @property
    def key(self) -> str:
        return (
            f"{self.team_id}:"
            f"{self.channel_id}:"
            f"{self.message_ts}:"
            f"{self.event_ts}"
        )


class PendingModerationStore(Protocol):
    def save_pending(self, item: PendingModeration) -> bool:
        """新規保存した場合True。重複ならFalse。"""
        ...

    def get_pending(self, key: str) -> PendingModeration | None:
        ...

    def mark_resolved(self, key: str) -> bool:
        ...

    def list_pending(self) -> list[PendingModeration]:
        ...

    def increment_retry(self, key: str) -> bool:
        ...


class InMemoryPendingModerationStore:
    """単体テスト用。プロセス終了時にデータは失われる。"""

    def __init__(self):
        self._items: dict[str, PendingModeration] = {}

    def save_pending(self, item: PendingModeration) -> bool:
        if item.key in self._items:
            return False

        self._items[item.key] = item
        return True

    def get_pending(self, key: str) -> PendingModeration | None:
        item = self._items.get(key)

        if item is None or item.status != "pending":
            return None

        return item

    def mark_resolved(self, key: str) -> bool:
        item = self.get_pending(key)

        if item is None:
            return False

        self._items[key] = replace(item, status="resolved")
        return True

    def list_pending(self) -> list[PendingModeration]:
        return [
            item
            for item in self._items.values()
            if item.status == "pending"
        ]

    def increment_retry(self, key: str) -> bool:
        item = self.get_pending(key)

        if item is None:
            return False

        self._items[key] = replace(
            item,
            retry_count=item.retry_count + 1,
        )
        return True
