# Retrying an expense upload on AWS

A Flutter user saves a ₦150 expense on a weak connection. The server writes the record but the response never reaches the phone. How can the app retry without doubling that day's spending?

This is a reference design with a locally tested Python handler. It has not been deployed. It does not process payments.

```mermaid
flowchart LR
  A[Flutter offline queue] -->|POST /expenses| B[API Gateway HTTP API]
  B -->|Validated claims| C[Lambda]
  C -->|Conditional write| D[(DynamoDB)]
```

## Design decisions

1. The phone creates a UUID once and persists it with the expense before sending. Every retry uses the same ID and integer amount in kobo. Two real purchases of the same value have different IDs.
2. Configure a single trusted JWT issuer, audience and required scope `expenses:write` on the route. Use payload format 2.0. Lambda gets the owner from the validated subject. No owner field is accepted in the request. Restrict invocation to this route.
3. Use string keys `owner` (partition) and `expense` (sort). A conditional PutItem avoids the race between checking for a row and inserting it. A second write for the same key triggers a strongly consistent read to compare amounts.
4. Grant the Lambda role only GetItem and PutItem on the designated table, plus the necessary logging permissions. Set TABLE_NAME in the function environment. Keep tokens and request bodies out of logs.

## What the client should do

| HTTP result | Action |
| --- | --- |
| 201 or 200 | Mark the queued expense as synced. |
| 409 | Show the conflicting amount for review. Never overwrite silently. |
| 400 or 403 | Correct the input or resolve access before trying again. |
| Timeout or 5xx | Retry with capped exponential backoff and jitter, retaining the original ID. |

## Reproduce locally

From this directory run `python -m unittest -v` with Python 3.10 or later. No AWS credentials are required. [The tests](test_handler.py) use an in-memory stand-in for the table. [The handler](handler.py) loads boto3 only inside the Lambda entry point.

## Limits and next validation

This models immutable records in one region. Deleting a row removes its duplicate protection. A separate idempotency record would allow a different retention period at the cost of another write and expiry policy. Before deployment, test real concurrent requests against DynamoDB, verify rejected tokens at the gateway and measure throttling and duplicate rates.

[AWS JWT authorizers](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html) · [DynamoDB conditional writes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html)
