from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional

from main import run_agent_turn
from db import (
    get_menu_dict,
    get_recent_orders,
    reserve_stock,
    log_order,
)

app = FastAPI(title="McDonald's AI Food Ordering")
app.mount("/static", StaticFiles(directory="static"), name="static")

# --- Request Models ---
class ChatRequest(BaseModel):
    message: str
    thread_id: str = "customer_1"

class CartItem(BaseModel):
    name: str
    quantity: int
    unit_price: float
    customization: Optional[str] = None

class CheckoutRequest(BaseModel):
    items: List[CartItem]
    fulfillment: str = "delivery"  # delivery | takeaway
    payment_method: str = "upi"    # upi | card | cod
    coupon: Optional[str] = None

# --- Routes ---
@app.get("/")
def serve_ui():
    return FileResponse("static/index.html")

@app.get("/api/menu")
def api_menu():
    return {"menu": get_menu_dict()}

@app.get("/api/orders")
def api_orders():
    return {"orders": get_recent_orders(10)}

@app.post("/api/chat")
def api_chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    result = run_agent_turn(req.message, thread_id=req.thread_id)
    return result

@app.post("/api/checkout")
def api_checkout(req: CheckoutRequest):
    if not req.items:
        raise HTTPException(status_code=400, detail="Cart is empty.")

    # Reserve stock for items that exist in SQLite menu
    db_menu = get_menu_dict()
    reservable = [
        {"name": item.name.lower(), "quantity": item.quantity}
        for item in req.items
        if item.name.lower() in db_menu
    ]
    if reservable and not reserve_stock(reservable):
        raise HTTPException(status_code=409, detail="Insufficient stock for one or more items.")

    subtotal = sum(i.unit_price * i.quantity for i in req.items)
    discount = round(subtotal * 0.20, 2) if (req.coupon or "").strip().upper() == "MCD20" else 0.0
    tax = round((subtotal - discount) * 0.05, 2)
    final_total = round(subtotal - discount + tax, 2)

    order_items = [
        {"name": i.name, "quantity": i.quantity, "customization": i.customization}
        for i in req.items
    ]
    order_id = log_order(order_items, final_total, "CONFIRMED")

    return {
        "order_id": order_id,
        "status": "CONFIRMED",
        "fulfillment": req.fulfillment,
        "payment_method": req.payment_method,
        "subtotal": round(subtotal, 2),
        "discount": discount,
        "tax": tax,
        "total": final_total,
        "menu_snapshot": get_menu_dict(),
        "recent_orders": get_recent_orders(10),
    }