# McDonald's AI Food Ordering Agent

A full-stack, stateful restaurant ordering AI agent built with **Python**, **LangGraph**, **Groq API**, **SQLite**, and **FastAPI**. It combines a conversational multi-turn chatbot with a modern McDonald's-themed ordering UI, live inventory management, and failure recovery.

## Features
- **Intent Classification & Guardrails:** Filters off-topic queries, answers menu Q&A, handles order placement, confirmations (`yes`/`no`), and recovery actions (`remake`/`refund`).
- **Multi-Turn Memory:** Uses LangGraph's `MemorySaver` checkpointer and conversation history to track pending partial orders and follow-up modifications.
- **Smart Inventory & Atomic Checkout:** SQLite-backed menu (`restaurant.db`) with atomic stock reservation to prevent overselling, plus LLM-generated substitution suggestions when items are out of stock or partially available.
- **Kitchen & Serve Pipeline with Recovery:** Simulates cooking and serving with Pass/Fail branching and user-driven recovery (remake or instant refund with stock release).
- **FastAPI Web UI:** Responsive McDonald's-themed interface featuring a live chatbot with node-trace observability, categorized menu cards, item customizations, cart with coupon support (`MCD20` for 20% off) and 5% GST, real-time order tracking, and order history with one-click reorder.

## Tech Stack
- **Backend:** Python, FastAPI, Uvicorn, LangGraph, LangChain-Groq, Pydantic
- **Database:** SQLite (`sqlite3`)
- **Frontend:** HTML, CSS, JavaScript (served statically via FastAPI)
- **Package Manager:** `uv`

## Project Structure
```text
resto/
├── static/
│   └── index.html       # McDonald's AI Ordering Web UI
├── nodes/
│   ├── intent.py        # Layer 2: Intent & Guardrail node
│   ├── order.py         # Layer 3: Order intake, substitutions & inventory check
│   ├── kitchen.py       # Layer 4: Cook node (Pass/Fail)
│   └── serve.py         # Layer 5: Serve node (Pass/Fail)
├── db.py                # SQLite setup, atomic stock reservation & order logging
├── state.py             # Shared LangGraph OrderState schema
├── main.py              # LangGraph workflow & CLI runner
├── server.py            # FastAPI server wrapping the agent & DB
├── pyproject.toml
└── .env                 # GROQ_API_KEY (not committed)