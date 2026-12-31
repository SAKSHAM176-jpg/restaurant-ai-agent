import json
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from state import OrderState
from db import get_menu_dict, reserve_stock, release_stock, log_order, update_order_status, get_recent_orders
from nodes.intent import intent_guardrail_node
from nodes.order import order_intake_node, inventory_check_node
from nodes.kitchen import cook_node
from nodes.serve import serve_node

# --- Helper & Recovery Nodes ---
def save_pending_node(state: OrderState) -> OrderState:
    state["pending_order"] = state.get("confirmed_items", [])
    state["node_trace"] = state.get("node_trace", []) + ["save_pending"]
    return state

def confirm_pending_node(state: OrderState) -> OrderState:
    pending = state.get("pending_order") or []
    menu = get_menu_dict()
    total_bill = sum(menu[i["name"]]["price"] * i["quantity"] for i in pending if i["name"] in menu)

    if not reserve_stock(pending):
        state["availability_status"] = "NONE"
        state["pending_order"] = None
        state["response"] = "Sorry, those items just sold out before we could confirm."
    else:
        order_id = log_order(pending, total_bill, "CONFIRMED")
        state["order_id"] = order_id
        state["confirmed_items"] = pending
        state["total_bill"] = total_bill
        state["availability_status"] = "FULL"
        state["pending_order"] = None
        state["response"] = f"Order #{order_id} Confirmed & Stock Reserved! Total: ₹{total_bill:.2f}"

    state["node_trace"] = state.get("node_trace", []) + ["confirm_pending"]
    return state

def recovery_refund_node(state: OrderState) -> OrderState:
    items = state.get("confirmed_items", [])
    order_id = state.get("order_id")
    if items:
        release_stock(items)
    if order_id:
        update_order_status(order_id, "REFUNDED", state.get("error_reason"))
    state["pending_action"] = None
    state["response"] = f"Refund of ₹{state.get('total_bill', 0):.2f} processed and stock released. Sorry for the trouble!"
    state["node_trace"] = state.get("node_trace", []) + ["recovery_refund"]
    return state

def recovery_remake_node(state: OrderState) -> OrderState:
    state["pending_action"] = None
    state["response"] = f"Remaking Order #{state.get('order_id')} now..."
    state["node_trace"] = state.get("node_trace", []) + ["recovery_remake"]
    return state

def append_ai_message_node(state: OrderState) -> OrderState:
    return {"messages": [AIMessage(content=state.get("response", ""))]}

# --- Routing Functions ---
def route_after_intent(state: OrderState) -> str:
    intent = state.get("intent_type")
    if intent == "place_order":
        return "order_intake"
    if intent == "confirm_order":
        return "confirm_pending"
    if intent == "recover_remake":
        return "recovery_remake"
    if intent == "recover_refund":
        return "recovery_refund"
    return "append_ai"

def route_after_inventory(state: OrderState) -> str:
    status = state.get("availability_status")
    if status == "FULL":
        return "cook"
    if status == "PARTIAL":
        return "save_pending"
    return "append_ai"

def route_after_confirm(state: OrderState) -> str:
    return "cook" if state.get("availability_status") == "FULL" else "append_ai"

def route_after_cook(state: OrderState) -> str:
    return "serve" if state.get("cook_status") == "PASS" else "append_ai"

# --- Build Graph ---
workflow = StateGraph(OrderState)

workflow.add_node("intent_guardrail", intent_guardrail_node)
workflow.add_node("order_intake", order_intake_node)
workflow.add_node("inventory_check", inventory_check_node)
workflow.add_node("save_pending", save_pending_node)
workflow.add_node("confirm_pending", confirm_pending_node)
workflow.add_node("cook", cook_node)
workflow.add_node("serve", serve_node)
workflow.add_node("recovery_remake", recovery_remake_node)
workflow.add_node("recovery_refund", recovery_refund_node)
workflow.add_node("append_ai", append_ai_message_node)

workflow.set_entry_point("intent_guardrail")
workflow.add_conditional_edges(
    "intent_guardrail",
    route_after_intent,
    {
        "order_intake": "order_intake",
        "confirm_pending": "confirm_pending",
        "recovery_remake": "recovery_remake",
        "recovery_refund": "recovery_refund",
        "append_ai": "append_ai",
    },
)
workflow.add_edge("order_intake", "inventory_check")
workflow.add_conditional_edges(
    "inventory_check",
    route_after_inventory,
    {"cook": "cook", "save_pending": "save_pending", "append_ai": "append_ai"},
)
workflow.add_edge("save_pending", "append_ai")
workflow.add_conditional_edges(
    "confirm_pending",
    route_after_confirm,
    {"cook": "cook", "append_ai": "append_ai"},
)
workflow.add_edge("recovery_remake", "cook")
workflow.add_edge("recovery_refund", "append_ai")
workflow.add_conditional_edges("cook", route_after_cook, {"serve": "serve", "append_ai": "append_ai"})
workflow.add_edge("serve", "append_ai")
workflow.add_edge("append_ai", END)

app = workflow.compile(checkpointer=MemorySaver())

# --- Reusable Structured JSON API Function (CLI + Future Web UI) ---
def run_agent_turn(user_query: str, thread_id: str = "customer_1") -> dict:
    config = {"configurable": {"thread_id": thread_id}}
    res = app.invoke(
        {
            "user_query": user_query,
            "messages": [HumanMessage(content=user_query)],
            "availability_status": None,
            "cook_status": None,
            "serve_status": None,
            "node_trace": [],
        },
        config=config,
    )
    return {
        "reply": res.get("response", ""),
        "intent": res.get("intent_type"),
        "order_id": res.get("order_id"),
        "availability": res.get("availability_status"),
        "pending_order": res.get("pending_order"),
        "pending_action": res.get("pending_action"),
        "node_trace": res.get("node_trace", []),
        "menu_snapshot": get_menu_dict(),
        "recent_orders": get_recent_orders(5),
    }

if __name__ == "__main__":
    print("Restaurant AI Agent v2 (SQLite + Memory + Recovery) ready! Type 'exit' to quit.")
    while True:
        query = input("\nYou: ")
        if query.lower() in ("exit", "quit"):
            break
        payload = run_agent_turn(query)
        print(f"[Trace: {' -> '.join(payload['node_trace'])} | Order #{payload['order_id']}]")
        print(f"Bot: {payload['reply']}")