from typing import TypedDict, List, Optional, Literal, Annotated
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage

class OrderItem(TypedDict):
    name: str
    quantity: int

class OrderState(TypedDict):
    # Conversation & Input (Layer 1)
    user_query: str
    messages: Annotated[List[BaseMessage], add_messages]
    response: str

    # Intent Classification (Layer 2)
    is_food_relevant: bool
    intent_type: Optional[
        Literal[
            "general_qa",
            "place_order",
            "confirm_order",
            "cancel_order",
            "recover_remake",
            "recover_refund",
            "off_topic",
        ]
    ]

    # Order Intake & Inventory (Layer 3)
    requested_items: List[OrderItem]
    pending_order: Optional[List[OrderItem]]
    availability_status: Optional[Literal["FULL", "PARTIAL", "NONE"]]
    confirmed_items: List[OrderItem]
    unavailable_items: List[str]
    total_bill: float
    order_id: Optional[int]

    # Fulfillment & Recovery (Layers 4 & 5)
    cook_status: Optional[Literal["PASS", "FAIL"]]
    serve_status: Optional[Literal["PASS", "FAIL"]]
    pending_action: Optional[Literal["RECOVERY"]]
    error_reason: Optional[str]

    # Observability
    node_trace: List[str]