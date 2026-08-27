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
        table = get_table(get_table_name("DECISION_EVENT_TABLE_NAME", "agent-inspector-data-store-decision-event"))

        if resource == "/decisions/by-trace/{trace_id}":
            trace_id = get_path_param(event, "trace_id")
            if not trace_id:
                return error_response(400, "INVALID_REQUEST", "trace_id is required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="TraceDecisionIndex",
                KeyConditionExpression="audit_trace_id = :trace_id",
                ExpressionAttributeValues={":trace_id": trace_id},
                Limit=limit,
                ScanIndexForward=False,
                **({"ExclusiveStartKey": next_token} if next_token else {}),
            )
            items = response.get("Items", [])
            return json_response(200, {"items": items, "next_token": encode_next_token(response.get("LastEvaluatedKey")), "item_count": len(items)})

        if resource == "/decisions/by-org-env/{org_id}/{env}":
            org_id = get_path_param(event, "org_id")
            env = get_path_param(event, "env")
            if not org_id or not env:
                return error_response(400, "INVALID_REQUEST", "org_id and env are required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="OrgEnvDecisionIndex",
                KeyConditionExpression="org_env = :org_env",
                ExpressionAttributeValues={":org_env": f"{org_id}#{env}"},
                Limit=limit,
                ScanIndexForward=False,
                **({"ExclusiveStartKey": next_token} if next_token else {}),
            )
            items = response.get("Items", [])
            return json_response(200, {"items": items, "next_token": encode_next_token(response.get("LastEvaluatedKey")), "item_count": len(items)})

        return error_response(404, "NOT_FOUND", "Route not found")
    except ValueError as exc:
        return error_response(400, "INVALID_REQUEST", str(exc))
    except Exception as exc:  # pragma: no cover - defensive path
        return error_response(500, "INTERNAL_ERROR", "Unexpected error", {"detail": str(exc)})
