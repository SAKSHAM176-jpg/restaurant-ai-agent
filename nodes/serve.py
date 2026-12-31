import random
from state import OrderState
from db import update_order_status

def serve_node(state: OrderState) -> OrderState:
    order_id = state.get("order_id")
    passed = random.random() < 0.90

    if passed:
        if order_id:
            update_order_status(order_id, "SERVED")
        state["serve_status"] = "PASS"
        state["pending_action"] = None
        state["response"] += "\n[Serve] PASS - Served! Enjoy your meal."
    else:
        reason = random.choice([
            "Order spilled during delivery",
            "Table mix-up detected at drop-off",
        ])
        if order_id:
            update_order_status(order_id, "SERVE_FAILED", reason)
        state["serve_status"] = "FAIL"
        state["error_reason"] = reason
        state["pending_action"] = "RECOVERY"
        state["response"] += (
            f"\n[Serve] FAIL - {reason}.\n"
            "Would you like us to 'remake' it immediately or issue a 'refund'?"
        )

    state["node_trace"] = state.get("node_trace", []) + ["serve"]
    return state