"""Expense creation for an HTTP API v2 route protected by a JWT authorizer."""
import json
import os
from uuid import UUID


def reply(status, message):
    return {"statusCode": status, "body": json.dumps({"result": message})}


def create(event, table):
    try:
        auth = event["requestContext"]["authorizer"]["jwt"]
        subject = auth["claims"]["sub"]
        if not isinstance(subject, str) or not subject or "expenses:write" not in (auth.get("scopes") or []):
            return reply(403, "forbidden")
    except (KeyError, TypeError):
        return reply(403, "forbidden")

    try:
        data = json.loads(event["body"])
        if not isinstance(data, dict) or set(data) != {"id", "amountKobo"}:
            raise ValueError
        amount = data["amountKobo"]
        if type(amount) is not int or not 0 < amount <= 10**12:
            raise ValueError
        if not isinstance(data["id"], str):
            raise ValueError
        expense = str(UUID(data["id"]))
    except (KeyError, TypeError, ValueError):
        return reply(400, "invalid expense")

    key = {"owner": subject, "expense": expense}
    try:
        table.put_item(Item={**key, "amountKobo": amount},
                       ConditionExpression="attribute_not_exists(#owner)",
                       ExpressionAttributeNames={"#owner": "owner"})
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        saved = table.get_item(Key=key, ConsistentRead=True).get("Item")
        if saved is None:
            return reply(503, "retry")
        if saved["amountKobo"] != amount:
            return reply(409, "id already used with different amount")
        return reply(200, "already saved")
    return reply(201, "saved")


def lambda_handler(event, context):
    import boto3
    return create(event, boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"]))
