"""DynamoDB-backed pending moderation store.

No AWS resources are created by this module.
The caller supplies an existing boto3 DynamoDB Table object.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from boto3.dynamodb.conditions import Key

from botocore.exceptions import ClientError

from .pending_moderation import PendingModeration


def _is_conditional_failure(exc: ClientError) -> bool:
    return (
        exc.response.get("Error", {}).get("Code")
        == "ConditionalCheckFailedException"
    )


class DynamoDBPendingModerationStore:
    def __init__(self, table: Any):
        self.table = table

    def save_pending(self, item: PendingModeration) -> bool:
        if not all((
            item.team_id,
            item.channel_id,
            item.message_ts,
            item.event_ts,
        )):
            raise ValueError(
                "Pending moderation requires stable event identifiers"
            )

        if item.status != "pending" or item.retry_count != 0:
            raise ValueError(
                "Only new pending records can be inserted"
            )

        now = datetime.now(timezone.utc)
        created_at = now.isoformat()

        try:
            self.table.put_item(
                Item={
                    "created_at": created_at,
                    "pk": item.key,
                    "team_id": item.team_id,
                    "channel_id": item.channel_id,
                    "message_ts": item.message_ts,
                    "event_ts": item.event_ts,
                    "event_kind": item.event_kind,
                    "reason": item.reason,
                    "status": "pending",
                    "retry_count": 0,
                    "notification_status": "pending",
                    "notification_attempts": 0,
                },
                ConditionExpression="attribute_not_exists(pk)",
            )
            return True
        except ClientError as exc:
            if _is_conditional_failure(exc):
                return False
            raise

    @staticmethod
    def _to_model(raw: dict) -> PendingModeration:
        return PendingModeration(
            team_id=raw["team_id"],
            channel_id=raw["channel_id"],
            message_ts=raw["message_ts"],
            event_ts=raw["event_ts"],
            event_kind=raw["event_kind"],
            reason=raw["reason"],
            status=raw["status"],
            retry_count=int(raw.get("retry_count", 0)),
        )

    def get_pending(self, key: str) -> PendingModeration | None:
        response = self.table.get_item(
            Key={"pk": key},
            ConsistentRead=True,
        )

        raw = response.get("Item")
        if not raw or raw.get("status") != "pending":
            return None

        return self._to_model(raw)

    def mark_resolved(self, key: str) -> bool:
        expires_at = int(
            (datetime.now(timezone.utc) + timedelta(days=7)).timestamp()
        )

        try:
            self.table.update_item(
                Key={"pk": key},
                UpdateExpression=(
                    "SET #status = :resolved, expires_at = :expires_at"
                ),
                ConditionExpression="#status = :pending",
                ExpressionAttributeNames={
                    "#status": "status",
                },
                ExpressionAttributeValues={
                    ":pending": "pending",
                    ":resolved": "resolved",
                    ":expires_at": expires_at,
                },
            )
            return True
        except ClientError as exc:
            if _is_conditional_failure(exc):
                return False
            raise

    def increment_retry(self, key: str) -> bool:
        try:
            self.table.update_item(
                Key={"pk": key},
                UpdateExpression=(
                    "SET retry_count = retry_count + :one"
                ),
                ConditionExpression="#status = :pending",
                ExpressionAttributeNames={
                    "#status": "status",
                },
                ExpressionAttributeValues={
                    ":pending": "pending",
                    ":one": 1,
                },
            )
            return True
        except ClientError as exc:
            if _is_conditional_failure(exc):
                return False
            raise

    def mark_notification_sent(self, key: str) -> bool:
        """保留中の通知を送信済みにする。"""
        sent_at = datetime.now(timezone.utc).isoformat()

        try:
            self.table.update_item(
                Key={"pk": key},
                UpdateExpression=(
                    "SET notification_status = :sent, "
                    "notification_sent_at = :sent_at"
                ),
                ConditionExpression=(
                    "#status = :pending AND "
                    "(attribute_not_exists(notification_status) "
                    "OR notification_status = :notification_pending)"
                ),
                ExpressionAttributeNames={
                    "#status": "status",
                },
                ExpressionAttributeValues={
                    ":pending": "pending",
                    ":notification_pending": "pending",
                    ":sent": "sent",
                    ":sent_at": sent_at,
                },
            )
            return True
        except ClientError as exc:
            if _is_conditional_failure(exc):
                return False
            raise

    def record_notification_attempt(self, key: str) -> bool:
        """通知試行回数を原子的に加算する。"""
        try:
            self.table.update_item(
                Key={"pk": key},
                UpdateExpression=(
                    "SET notification_attempts = "
                    "if_not_exists(notification_attempts, :zero) + :one"
                ),
                ConditionExpression="#status = :pending",
                ExpressionAttributeNames={
                    "#status": "status",
                },
                ExpressionAttributeValues={
                    ":pending": "pending",
                    ":zero": 0,
                    ":one": 1,
                },
            )
            return True
        except ClientError as exc:
            if _is_conditional_failure(exc):
                return False
            raise

    def get_notification_status(self, key: str) -> str | None:
        """通知状態を強整合読み取りで取得する。"""
        response = self.table.get_item(
            Key={"pk": key},
            ConsistentRead=True,
        )
        item = response.get("Item")
        if not item:
            return None
        return item.get("notification_status", "pending")

    def list_pending(self) -> list[PendingModeration]:
        """GSIを使用して保留レコードを取得する。

        GSIは結果整合性のため、直近の書き込みが
        一時的に反映されない場合がある。
        """
        items = []

        query_args = {
            "IndexName": "status-created_at-index",
            "KeyConditionExpression": Key("status").eq("pending"),
        }

        while True:
            response = self.table.query(**query_args)

            items.extend(
                self._to_model(raw)
                for raw in response.get("Items", [])
                if raw.get("status") == "pending"
            )

            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break

            query_args["ExclusiveStartKey"] = last_key

        return items
