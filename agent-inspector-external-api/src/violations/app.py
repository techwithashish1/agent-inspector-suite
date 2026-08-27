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
        table = get_table(get_table_name("GOVERNANCE_VIOLATION_TABLE_NAME", "agent-inspector-data-store-governance-violation"))

        if resource == "/violations":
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

            violation_type = get_query_param(event, "violation_type")
            if violation_type:
                query_kwargs["FilterExpression"] = "violation_type = :violation_type"
                query_kwargs["ExpressionAttributeValues"][":violation_type"] = violation_type

            is_resolved = get_query_param(event, "is_resolved")
            if is_resolved is not None:
                if "FilterExpression" in query_kwargs:
                    query_kwargs["FilterExpression"] += " AND is_resolved = :is_resolved"
                else:
                    query_kwargs["FilterExpression"] = "is_resolved = :is_resolved"
                query_kwargs["ExpressionAttributeValues"][":is_resolved"] = is_resolved.lower() == "true"

            response = table.query(**query_kwargs)
            items = response.get("Items", [])
            return json_response(200, {"items": items, "next_token": encode_next_token(response.get("LastEvaluatedKey")), "item_count": len(items)})

        if resource == "/violations/by-type/{org_id}/{violation_type}":
            org_id = get_path_param(event, "org_id")
            violation_type = get_path_param(event, "violation_type")
            if not org_id or not violation_type:
                return error_response(400, "INVALID_REQUEST", "org_id and violation_type are required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="ViolationTypeIndex",
                KeyConditionExpression="org_violation_type = :org_violation_type",
                ExpressionAttributeValues={":org_violation_type": f"{org_id}#{violation_type}"},
                Limit=limit,
                ScanIndexForward=False,
                **({"ExclusiveStartKey": next_token} if next_token else {}),
            )
            items = response.get("Items", [])
            return json_response(200, {"items": items, "next_token": encode_next_token(response.get("LastEvaluatedKey")), "item_count": len(items)})

        if resource == "/violations/by-team/{org_id}/{team_id}":
            org_id = get_path_param(event, "org_id")
            team_id = get_path_param(event, "team_id")
            if not org_id or not team_id:
                return error_response(400, "INVALID_REQUEST", "org_id and team_id are required")
            limit = parse_limit(event, default=50, max_limit=100)
            next_token = parse_next_token(event)
            response = table.query(
                IndexName="TeamViolationIndex",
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
