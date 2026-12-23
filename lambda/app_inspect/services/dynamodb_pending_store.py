"""DynamoDB-backed pending moderation store.

No AWS resources are created by this module.
The caller supplies an existing boto3 DynamoDB Table object.
"""

from __future__ import annotations

from typing import Any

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

        try:
            self.table.put_item(
                Item={
                    "pk": item.key,
                    "team_id": item.team_id,
                    "channel_id": item.channel_id,
                    "message_ts": item.message_ts,
                    "event_ts": item.event_ts,
                    "event_kind": item.event_kind,
                    "reason": item.reason,
                    "status": "pending",
                    "retry_count": 0,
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
        try:
            self.table.update_item(
                Key={"pk": key},
                UpdateExpression="SET #status = :resolved",
                ConditionExpression="#status = :pending",
                ExpressionAttributeNames={
                    "#status": "status",
                },
                ExpressionAttributeValues={
                    ":pending": "pending",
                    ":resolved": "resolved",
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

    def list_pending(self) -> list[PendingModeration]:
        """暫定実装。大規模運用ではGSI Queryへ変更する。"""
        items = []
        scan_args = {
            "FilterExpression": "#status = :pending",
            "ExpressionAttributeNames": {
                "#status": "status",
            },
            "ExpressionAttributeValues": {
                ":pending": "pending",
            },
        }

        while True:
            response = self.table.scan(**scan_args)

            items.extend(
                self._to_model(raw)
                for raw in response.get("Items", [])
                if raw.get("status") == "pending"
            )

            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break

            scan_args["ExclusiveStartKey"] = last_key

        return items
