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
        table = get_table(get_table_name("AGENT_INVOCATION_TABLE_NAME", "agent-inspector-data-store-agent-invocation"))

        if resource == "/invocations/by-trace/{trace_id}":
            trace_id = get_path_param(event, "trace_id")
            if not trace_id:
                return error_response(400, "INVALID_REQUEST", "trace_id is required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="TraceIndex",
                KeyConditionExpression="audit_trace_id = :trace_id",
                ExpressionAttributeValues={":trace_id": trace_id},
                Limit=limit,
                ScanIndexForward=False,
                **({"ExclusiveStartKey": next_token} if next_token else {}),
            )
            items = response.get("Items", [])
            return json_response(200, {"items": items, "next_token": encode_next_token(response.get("LastEvaluatedKey")), "item_count": len(items)})

        if resource == "/invocations/by-agent/{agent_id}":
            agent_id = get_path_param(event, "agent_id")
            if not agent_id:
                return error_response(400, "INVALID_REQUEST", "agent_id is required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="AgentTimeIndex",
                KeyConditionExpression="agent_id = :agent_id",
                ExpressionAttributeValues={":agent_id": agent_id},
                Limit=limit,
                ScanIndexForward=False,
                **({"ExclusiveStartKey": next_token} if next_token else {}),
            )
            items = response.get("Items", [])
            return json_response(200, {"items": items, "next_token": encode_next_token(response.get("LastEvaluatedKey")), "item_count": len(items)})

        if resource == "/invocations/by-session/{session_id}":
            session_id = get_path_param(event, "session_id")
            if not session_id:
                return error_response(400, "INVALID_REQUEST", "session_id is required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="SessionIndex",
                KeyConditionExpression="session_id = :session_id",
                ExpressionAttributeValues={":session_id": session_id},
                Limit=limit,
                ScanIndexForward=False,
                **({"ExclusiveStartKey": next_token} if next_token else {}),
            )
            items = response.get("Items", [])
            return json_response(200, {"items": items, "next_token": encode_next_token(response.get("LastEvaluatedKey")), "item_count": len(items)})

        if resource == "/invocations/by-transaction/{transaction_id}":
            transaction_id = get_path_param(event, "transaction_id")
            if not transaction_id:
                return error_response(400, "INVALID_REQUEST", "transaction_id is required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="TransactionIndex",
                KeyConditionExpression="transaction_id = :transaction_id",
                ExpressionAttributeValues={":transaction_id": transaction_id},
                Limit=limit,
                ScanIndexForward=False,
                **({"ExclusiveStartKey": next_token} if next_token else {}),
            )
            items = response.get("Items", [])
            return json_response(200, {"items": items, "next_token": encode_next_token(response.get("LastEvaluatedKey")), "item_count": len(items)})

        if resource == "/invocations/by-team/{org_id}/{team_id}":
            org_id = get_path_param(event, "org_id")
            team_id = get_path_param(event, "team_id")
            if not org_id or not team_id:
                return error_response(400, "INVALID_REQUEST", "org_id and team_id are required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="OrgTeamIndex",
                KeyConditionExpression="org_team_id = :org_team_id",
                ExpressionAttributeValues={":org_team_id": f"{org_id}#{team_id}"},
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
