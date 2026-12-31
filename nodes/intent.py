from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import Literal
from langchain_groq import ChatGroq
from state import OrderState
from db import get_menu_text

load_dotenv()

llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0)

class IntentOutput(BaseModel):
    is_food_relevant: bool = Field(description="True if query is about food, menu, ordering, confirming/canceling, or recovery.")
    intent_type: Literal[
        "general_qa",
        "place_order",
        "confirm_order",
        "cancel_order",
        "recover_remake",
        "recover_refund",
        "off_topic",
    ]
    reply: str = Field(description="Reply for general_qa, cancel_order, or off_topic. Empty string otherwise.")

structured_intent_llm = llm.with_structured_output(IntentOutput)

def intent_guardrail_node(state: OrderState) -> OrderState:
    pending = state.get("pending_order")
    pending_text = (
        ", ".join(f"{i['quantity']}x {i['name'].title()}" for i in pending)
        if pending else "None"
    )
    pending_action = state.get("pending_action") or "None"

    # Last 6 messages for multi-turn context ("add 1 coffee to that", etc.)
    recent_msgs = state.get("messages", [])[-6:]
    history_text = "\n".join(
        f"{m.type.upper()}: {m.content}" for m in recent_msgs
    ) or "None"

    prompt = f"""You are a restaurant AI assistant.
Current Menu:
{get_menu_text()}

Recent Conversation:
{history_text}

Pending Order awaiting confirmation: {pending_text}
Pending Failure Recovery: {pending_action}
Latest User query: "{state['user_query']}"

Rules:
1. If Pending Failure Recovery is "RECOVERY":
   - If user asks to remake/retry/try again -> intent_type = 'recover_remake', is_food_relevant = True, reply = ''.
   - If user asks for refund/cancel -> intent_type = 'recover_refund', is_food_relevant = True, reply = ''.
2. If Pending Order is NOT "None":
   - If user agrees/confirms ("yes", "ok", "confirm", "go ahead") -> intent_type = 'confirm_order', is_food_relevant = True, reply = ''.
   - If user rejects/cancels ("no", "cancel", "leave it") -> intent_type = 'cancel_order', is_food_relevant = True, reply = 'Okay, I have canceled the pending order. Let me know what you would like instead!'.
3. If user wants to order or modify specific items/quantities -> intent_type = 'place_order', is_food_relevant = True, reply = ''.
4. If asking general questions about menu/prices/availability -> intent_type = 'general_qa', is_food_relevant = True, answer concisely.
5. Otherwise -> intent_type = 'off_topic', is_food_relevant = False, politely redirect to food/restaurant topics.
"""
    result = structured_intent_llm.invoke(prompt)

    state["is_food_relevant"] = result.is_food_relevant
    state["intent_type"] = result.intent_type
    state["response"] = result.reply
    state["node_trace"] = state.get("node_trace", []) + ["intent_guardrail"]

    if result.intent_type == "cancel_order":
        state["pending_order"] = None

    return state