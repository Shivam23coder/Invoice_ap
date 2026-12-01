ORDER = ["REJECT", "REQUEST_INFO", "REVIEW"]
DECISION = {"REJECT": "REJECT", "REQUEST_INFO": "REQUEST_INFO", "REVIEW": "ROUTE_TO_REVIEW"}
ACTION = {
    "AUTO_APPROVE": "Post for payment under standard terms.",
    "REJECT": "Return to vendor with the reason below. Do not pay.",
    "REQUEST_INFO": "Email the vendor asking for the missing/incorrect information, then resubmit.",
    "ROUTE_TO_REVIEW": "Assign to an AP analyst/buyer. The specific question to resolve is listed below.",
}


def decide(checks):
    flags = [c for c in checks if c.status == "FLAG"]
    if not flags:
        decision, primary, other = "AUTO_APPROVE", [], []
    else:
        top = next(r for r in ORDER if any(f.route == r for f in flags))
        decision = DECISION[top]
        primary = [f for f in flags if f.route == top]
        other = [f for f in flags if f.route != top]
    notes = [c for c in checks if c.status == "INFO"]
    return {
        "decision": decision,
        "action": ACTION[decision],
        "reasons": [{"check": c.id, "message": c.message} for c in primary],
        "also_flagged": [{"check": c.id, "message": c.message} for c in other],
        "conditions_notes": [{"check": c.id, "message": c.message} for c in notes],
    }
