import json
import unittest
from types import SimpleNamespace
from handler import create


class Duplicate(Exception):
    pass


class FakeTable:
    meta = SimpleNamespace(client=SimpleNamespace(
        exceptions=SimpleNamespace(ConditionalCheckFailedException=Duplicate)))

    def __init__(self):
        self.rows = {}

    def put_item(self, Item, ConditionExpression, ExpressionAttributeNames):
        assert ConditionExpression == "attribute_not_exists(#owner)"
        assert ExpressionAttributeNames == {"#owner": "owner"}
        key = Item["owner"], Item["expense"]
        if key in self.rows:
            raise Duplicate()
        self.rows[key] = Item

    def get_item(self, Key, ConsistentRead):
        assert ConsistentRead
        return {"Item": self.rows[Key["owner"], Key["expense"]]}


class ExpenseTests(unittest.TestCase):
    def setUp(self):
        self.table = FakeTable()

    def send(self, user="a", amount=15000, scopes=("expenses:write",), **extra):
        jwt = {"claims": {"sub": user}, "scopes": list(scopes)}
        body = {"id": "7f8da474-ad49-434b-8f6a-0a39ed64570a", "amountKobo": amount, **extra}
        event = {"requestContext": {"authorizer": {"jwt": jwt}}, "body": json.dumps(body)}
        return create(event, self.table)["statusCode"]

    def test_lost_response_and_retry(self):
        self.assertEqual(self.send(), 201)
        self.assertEqual(self.send(), 200)
        self.assertEqual(len(self.table.rows), 1)

    def test_conflicting_amount(self):
        self.send()
        self.assertEqual(self.send(amount=120), 409)
        self.assertEqual(self.send(), 200)

    def test_distinct_users(self):
        self.send()
        self.assertEqual(self.send(user="b"), 201)
        self.assertEqual(len(self.table.rows), 2)

    def test_invalid_inputs(self):
        for amount in (True, 0, -1, 1.5, "100"):
            self.assertEqual(self.send(amount=amount), 400)
        self.assertEqual(self.send(id="invalid"), 400)
        self.assertEqual(self.send(owner="b"), 400)
        self.assertFalse(self.table.rows)

    def test_access(self):
        self.assertEqual(create({}, self.table)["statusCode"], 403)
        self.assertEqual(self.send(scopes=()), 403)
        self.assertEqual(self.send(user=""), 403)
        self.assertFalse(self.table.rows)
