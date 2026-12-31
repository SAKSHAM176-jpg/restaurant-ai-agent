import random
from state import OrderState
from db import update_order_status

def cook_node(state: OrderState) -> OrderState:
    order_id = state.get("order_id")
    passed = random.random() < 0.85

    if passed:
        if order_id:
            update_order_status(order_id, "COOKED")
        state["cook_status"] = "PASS"
        state["error_reason"] = None
        state["pending_action"] = None
        state["response"] += "\n[Kitchen] PASS - Freshly prepared and ready to serve!"
    else:
        reason = random.choice([
            "Oven malfunction during preparation",
            "Quality check failed (dish got burnt)",
        ])
        if order_id:
            update_order_status(order_id, "COOK_FAILED", reason)
        state["cook_status"] = "FAIL"
        state["error_reason"] = reason
        state["pending_action"] = "RECOVERY"
        state["response"] += (
            f"\n[Kitchen] FAIL - {reason}.\n"
            "Would you like us to 'remake' it or issue a 'refund'?"
        )

    state["node_trace"] = state.get("node_trace", []) + ["cook"]
    return state