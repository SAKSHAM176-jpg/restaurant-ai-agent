from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import List
from langchain_groq import ChatGroq
from state import OrderState, OrderItem
from db import get_menu_dict, get_menu_text, reserve_stock, log_order

load_dotenv()

llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0)

class ExtractedItem(BaseModel):
    name: str = Field(description="Lowercase menu item name.")
    quantity: int = Field(description="Quantity requested.", ge=1)

class OrderExtraction(BaseModel):
    items: List[ExtractedItem]

structured_order_llm = llm.with_structured_output(OrderExtraction)

def _suggest_substitutes(unavailable: List[str], menu: dict) -> str:
    in_stock = [
        f"{name.title()} (₹{info['price']}, {info['stock']} left)"
        for name, info in menu.items()
        if info["stock"] > 0
    ]
    if not in_stock:
        return "Currently all items are out of stock."
    prompt = (
        f"These requested items are unavailable/short: {', '.join(unavailable)}.\n"
        f"In-stock items: {', '.join(in_stock)}.\n"
        "In 1 short sentence, suggest 1-2 best in-stock alternatives."
    )
    return llm.invoke(prompt).content.strip()

def order_intake_node(state: OrderState) -> OrderState:
    recent_msgs = state.get("messages", [])[-6:]
    history_text = "\n".join(f"{m.type.upper()}: {m.content}" for m in recent_msgs) or "None"

    prompt = f"""Extract the exact food items and quantities the user wants to order.
Use conversation history if the user says things like "add 1 more" or "make it 2 instead".

Current Menu:
{get_menu_text()}

Recent Conversation:
{history_text}

Latest User message: "{state['user_query']}"
"""
    result = structured_order_llm.invoke(prompt)
    state["requested_items"] = [
        {"name": item.name.strip().lower(), "quantity": item.quantity}
        for item in result.items
    ]
    state["node_trace"] = state.get("node_trace", []) + ["order_intake"]
    return state

def inventory_check_node(state: OrderState) -> OrderState:
    menu = get_menu_dict()
    requested = state.get("requested_items", [])
    confirmed: List[OrderItem] = []
    unavailable: List[str] = []
    total_bill = 0.0
    any_shortage = False

    for req in requested:
        name = req["name"]
        qty = req["quantity"]

        if name not in menu:
            unavailable.append(f"{name.title()} (not on menu)")
            any_shortage = True
            continue

        stock = menu[name]["stock"]
        price = menu[name]["price"]

        if stock >= qty:
            confirmed.append({"name": name, "quantity": qty})
            total_bill += qty * price
        elif stock > 0:
            confirmed.append({"name": name, "quantity": stock})
            total_bill += stock * price
            unavailable.append(f"{name.title()} (only {stock} of {qty} available)")
            any_shortage = True
        else:
            unavailable.append(f"{name.title()} (out of stock)")
            any_shortage = True

    if not confirmed:
        status = "NONE"
        suggestion = _suggest_substitutes(unavailable, menu)
        response = (
            f"Sorry, we can't fulfill that order.\n"
            f"Unavailable: {', '.join(unavailable)}\n"
            f"Suggestion: {suggestion}"
        )
    elif any_shortage:
        status = "PARTIAL"
        confirmed_text = ", ".join(f"{i['quantity']}x {i['name'].title()}" for i in confirmed)
        suggestion = _suggest_substitutes(unavailable, menu)
        response = (
            f"We can partially fulfill your order.\n"
            f"Available: {confirmed_text} (Subtotal: ₹{total_bill:.2f})\n"
            f"Unavailable/Short: {', '.join(unavailable)}\n"
            f"Suggestion: {suggestion}\n"
            f"Reply 'yes' to confirm the available items, or tell me what to change."
        )
    else:
        # Atomically reserve stock right at confirmation
        if not reserve_stock(confirmed):
            status = "NONE"
            response = "Sorry, stock just changed and we couldn't reserve those items. Please try again."
        else:
            status = "FULL"
            order_id = log_order(confirmed, total_bill, "CONFIRMED")
            state["order_id"] = order_id
            confirmed_text = ", ".join(f"{i['quantity']}x {i['name'].title()}" for i in confirmed)
            response = f"Order #{order_id} Confirmed & Stock Reserved! {confirmed_text} (Total: ₹{total_bill:.2f})"

    state["confirmed_items"] = confirmed
    state["unavailable_items"] = unavailable
    state["total_bill"] = total_bill
    state["availability_status"] = status
    state["response"] = response
    state["node_trace"] = state.get("node_trace", []) + ["inventory_check"]
    return state