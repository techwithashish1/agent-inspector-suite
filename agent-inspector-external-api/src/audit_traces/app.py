import os

from common.dynamodb_helpers import (
    encode_next_token,
    error_response,
    get_path_param,
    get_query_param,
    get_table,
    get_table_name,
    json_response,
    parse_limit,
    parse_next_token,
)


def lambda_handler(event, context):
    try:
        resource = event.get("resource") or ""
        table = get_table(get_table_name("AUDIT_TRACE_TABLE_NAME", "agent-inspector-data-store-audit-trace"))

        if resource == "/audit-traces":
            org_id = get_query_param(event, "org_id")
            if not org_id:
                return error_response(400, "INVALID_REQUEST", "org_id is required")

            limit = parse_limit(event, default=20)
            next_token = parse_next_token(event)
            query_kwargs = {
                "KeyConditionExpression": "pk = :pk",
                "ExpressionAttributeValues": {":pk": org_id},
                "Limit": limit,
                "ScanIndexForward": False,
            }
            if next_token:
                query_kwargs["ExclusiveStartKey"] = next_token

            trace_status = get_query_param(event, "trace_status")
            if trace_status:
                query_kwargs["FilterExpression"] = "trace_status = :trace_status"
                query_kwargs["ExpressionAttributeValues"][":trace_status"] = trace_status

            response = table.query(**query_kwargs)
            items = response.get("Items", [])
            return json_response(
                200,
                {
                    "items": items,
                    "next_token": encode_next_token(response.get("LastEvaluatedKey")),
                    "item_count": len(items),
                },
            )

        if resource == "/audit-traces/{trace_id}":
            org_id = get_query_param(event, "org_id")
            trace_id = get_path_param(event, "trace_id")
            if not org_id or not trace_id:
                return error_response(400, "INVALID_REQUEST", "org_id and trace_id are required")
            item = table.get_item(Key={"pk": org_id, "sk": trace_id}).get("Item")
            if not item:
                return error_response(404, "NOT_FOUND", "Audit trace not found")
            return json_response(200, item)

        if resource == "/audit-traces/by-transaction/{transaction_id}":
            transaction_id = get_path_param(event, "transaction_id")
            if not transaction_id:
                return error_response(400, "INVALID_REQUEST", "transaction_id is required")
            limit = parse_limit(event, default=20)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="TransactionTraceIndex",
                KeyConditionExpression="transaction_id = :transaction_id",
                ExpressionAttributeValues={":transaction_id": transaction_id},
                Limit=limit,
                ScanIndexForward=False,
                **({"ExclusiveStartKey": next_token} if next_token else {}),
            )
            items = response.get("Items", [])
            return json_response(
                200,
                {
                    "items": items,
                    "next_token": encode_next_token(response.get("LastEvaluatedKey")),
                    "item_count": len(items),
                },
            )

        return error_response(404, "NOT_FOUND", "Route not found")

    except ValueError as exc:
        return error_response(400, "INVALID_REQUEST", str(exc))
    except Exception as exc:  # pragma: no cover - defensive path
        return error_response(500, "INTERNAL_ERROR", "Unexpected error", {"detail": str(exc)})
