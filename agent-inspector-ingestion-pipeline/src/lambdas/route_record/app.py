def handler(event, context):
    record = event.get("record", {})

    has_decision = bool(record.get("decision_points"))
    has_violation = bool(record.get("violations"))

    return {
        "should_write_decision": has_decision,
        "should_write_violation": has_violation,
    }
