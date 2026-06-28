"""
agent.py
--------
Google ADK agent — orders assistant.
The agent owns the reason→act→observe loop; we just give it tools and a goal.

Usage:
    cp .env.example .env     # add GOOGLE_API_KEY
    python agent.py
"""

import asyncio
import json
import os
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# ── API key ───────────────────────────────────────────────────────────────────
load_dotenv()
if not os.getenv("GOOGLE_API_KEY"):
    raise EnvironmentError(
        "GOOGLE_API_KEY tapılmadı.\n"
        "  1. cp .env.example .env\n"
        "  2. .env faylına key-i yaz\n"
        "  3. Yenidən işlət."
    )

# ── Order data ────────────────────────────────────────────────────────────────
ORDERS_FILE = Path(__file__).parent / "orders.json"
with ORDERS_FILE.open() as f:
    ORDERS: dict = json.load(f)


# ── Tools (plain Python functions — ADK wraps them automatically) ─────────────

def lookup_order(order_id: str) -> dict:
    """
    Look up an order by its ID and return item name, price,
    purchase date, and warranty length in months.

    Args:
        order_id: The order ID, e.g. A1001.

    Returns:
        A dict with order details, or an error message if not found.
    """
    order = ORDERS.get(order_id.upper())
    if not order:
        return {"error": f"Order '{order_id}' not found. Please check the ID."}
    return {
        "order_id":        order_id.upper(),
        "item":            order["item"],
        "price":           order["price"],
        "purchased":       order["purchased"],
        "warranty_months": order["warranty_months"],
    }


def calculate(expression: str) -> dict:
    """
    Evaluate a simple arithmetic expression and return the result.

    Args:
        expression: A safe arithmetic expression, e.g. '1200 * 2'.

    Returns:
        A dict with the expression and its numeric result.
    """
    allowed = set("0123456789+-*/().% ")
    if not all(c in allowed for c in expression):
        return {"error": "Unsafe expression — only basic arithmetic allowed."}
    try:
        result = eval(expression, {"__builtins__": {}})   # noqa: S307
        return {"expression": expression, "result": result}
    except Exception as exc:
        return {"error": str(exc)}


# ── Agent ─────────────────────────────────────────────────────────────────────

INSTRUCTIONS = """
You are a helpful orders assistant. You help customers look up their orders
and answer questions about pricing and warranty coverage.

Rules:
- Always use lookup_order to fetch order details before answering anything
  about a specific order. Never invent prices or dates.
- Use calculate for any arithmetic (totals, multiples, etc.).
- To check warranty: compare today's date with the purchase date plus the
  warranty_months. Tell the user clearly whether it is still covered.
- If an order is not found, say so honestly. Never make up an answer.
- Keep answers concise and friendly.
""".strip()

agent = LlmAgent(
    name="orders_assistant",
    model="gemini-2.5-flash",
    instruction=INSTRUCTIONS,
    tools=[lookup_order, calculate],
)


# ── Runner ────────────────────────────────────────────────────────────────────

APP_NAME = "orders_demo"
USER_ID  = "student"

async def run_goal(goal: str) -> None:
    """Create a fresh session, send one goal, print the full trace."""
    session_service = InMemorySessionService()
    session = await session_service.create_session(app_name=APP_NAME, user_id=USER_ID)

    runner = Runner(
        agent=agent,
        session_service=session_service,
        app_name=APP_NAME,
    )

    print(f"\n{'═'*64}")
    print(f"  GOAL: {goal}")
    print(f"{'═'*64}")

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=goal)],
    )

    step = 0
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session.id,
        new_message=user_message,
    ):
        # ── Print every event in the trace ────────────────────────────────────
        author  = event.author or "?"
        content = event.content

        if content and content.parts:
            for part in content.parts:

                # Tool call
                if part.function_call:
                    step += 1
                    fn   = part.function_call
                    args = dict(fn.args) if fn.args else {}
                    print(f"\n  [{step}] {author} → tool call : {fn.name}({args})")

                # Tool result
                elif part.function_response:
                    fr = part.function_response
                    print(f"  [{step}] tool result  : {dict(fr.response)}")

                # Text (reasoning or final answer)
                elif part.text and part.text.strip():
                    tag = "FINAL ANSWER" if event.is_final_response() else "thinking"
                    print(f"\n  [{step or '·'}] {author} [{tag}]:\n      {part.text.strip()}")

    print(f"\n{'─'*64}\n")


async def main() -> None:
    today = date.today().isoformat()
    print(f"\n{'━'*64}")
    print(f"  ADK Orders Assistant  |  today = {today}")
    print(f"{'━'*64}")

    # ── Goal 1: multi-step (lookup + calculate + warranty check) ──────────────
    await run_goal(
        "I'm thinking of buying two more of order A1001. "
        "What would those two cost, and is the original still under warranty?"
    )

    # ── Goal 2 (optional stretch): order that doesn't exist ───────────────────
    await run_goal(
        "Can you tell me about order A9999?"
    )


if __name__ == "__main__":
    asyncio.run(main())
