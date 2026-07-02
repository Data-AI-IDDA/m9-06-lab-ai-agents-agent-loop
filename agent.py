"""
Lab | Your First Agent
======================
A single Google ADK agent that solves multi-step order-management goals.

Tools
-----
- lookup_order(order_id)   → item, price, purchase date, warranty months
- calculate(expression)    → evaluates simple arithmetic

Usage
-----
    export GOOGLE_API_KEY="your-key"
    python agent.py
"""

import asyncio
import json
import math
from datetime import date, datetime
from pathlib import Path

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# ---------------------------------------------------------------------------
# Load orders data
# ---------------------------------------------------------------------------
ORDERS_FILE = Path(__file__).parent / "orders.json"
with open(ORDERS_FILE) as f:
    ORDERS: dict = json.load(f)

TODAY = date.today()

# ---------------------------------------------------------------------------
# Tool 1 – lookup_order
# ---------------------------------------------------------------------------
def lookup_order(order_id: str) -> dict:
    """Look up an order by its ID and return its details, including whether
    the warranty is still active.

    Args:
        order_id: The order identifier, e.g. 'A1001'.

    Returns:
        A dict with keys item, price, purchased, warranty_months,
        warranty_expires, warranty_active — or an error key if not found.
    """
    record = ORDERS.get(order_id.strip().upper())
    if record is None:
        return {"error": f"Order '{order_id}' not found in the system."}

    purchased = datetime.strptime(record["purchased"], "%Y-%m-%d").date()
    warranty_months = record["warranty_months"]

    # Calculate expiry month (simple month arithmetic)
    exp_month = purchased.month + warranty_months
    exp_year = purchased.year + (exp_month - 1) // 12
    exp_month = (exp_month - 1) % 12 + 1
    try:
        warranty_expires = date(exp_year, exp_month, purchased.day)
    except ValueError:
        import calendar
        last_day = calendar.monthrange(exp_year, exp_month)[1]
        warranty_expires = date(exp_year, exp_month, last_day)

    warranty_active = TODAY <= warranty_expires

    return {
        "order_id": order_id.upper(),
        "item": record["item"],
        "price": record["price"],
        "purchased": record["purchased"],
        "warranty_months": warranty_months,
        "warranty_expires": str(warranty_expires),
        "warranty_active": warranty_active,
    }


# ---------------------------------------------------------------------------
# Tool 2 – calculate
# ---------------------------------------------------------------------------
def calculate(expression: str) -> dict:
    """Evaluate a simple arithmetic expression and return the result.

    Supports +, -, *, /, ** and basic math functions (sqrt, abs, round).

    Args:
        expression: A string like '2 * 1200' or 'sqrt(144)'.

    Returns:
        A dict with key 'result' (float/int) or 'error' (str).
    """
    safe_globals = {
        "__builtins__": {},
        "sqrt": math.sqrt,
        "abs": abs,
        "round": round,
        "pow": pow,
    }
    try:
        result = eval(expression, safe_globals)  # noqa: S307
        return {"result": result}
    except ZeroDivisionError:
        return {"error": "Division by zero."}
    except Exception as exc:
        return {"error": f"Could not evaluate expression: {exc}"}


# ---------------------------------------------------------------------------
# Agent definition
# ---------------------------------------------------------------------------
INSTRUCTIONS = """
You are a helpful orders assistant for an online store.

You have access to two tools:

1. lookup_order(order_id)
   Use this to fetch details about any order: item name, unit price,
   purchase date, warranty duration, warranty expiry date, and whether
   the warranty is still active today.
   Always call this tool when the user asks about an order.
   If the tool returns an error (order not found), tell the user clearly
   that the order does not exist — do NOT invent or guess order details.

2. calculate(expression)
   Use this to do arithmetic (e.g. multiply a price by a quantity).
   Always use this tool for any numbers calculation instead of doing
   mental arithmetic, so the user can see the step.

Workflow for a typical multi-step question:
- Step 1: Look up the order to get its price and warranty info.
- Step 2: Use calculate() for any arithmetic the user needs.
- Step 3: Answer clearly, summarising the tool results.

Be concise but complete. Always show the results of tool calls in your reply
so the user can follow your reasoning.
"""

agent = Agent(
    name="orders_assistant",
    model="gemini-2.5-flash",
    description="Helps users look up orders, check warranties, and calculate costs.",
    instruction=INSTRUCTIONS,
    tools=[lookup_order, calculate],
)

# ---------------------------------------------------------------------------
# Async helpers
# ---------------------------------------------------------------------------
APP_NAME = "orders_lab"
USER_ID  = "user_01"


async def run_goal(runner: Runner, session_id: str, goal: str) -> None:
    """Run a single turn and print the full trace."""
    print("\n" + "=" * 70)
    print(f"GOAL: {goal}")
    print("=" * 70)

    message = types.Content(
        role="user",
        parts=[types.Part(text=goal)],
    )

    final_answer = ""
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session_id,
        new_message=message,
    ):
        # Tool calls made by the agent
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.function_call:
                    fc = part.function_call
                    print(f"\n[TOOL CALL]   {fc.name}({dict(fc.args)})")
                if part.function_response:
                    fr = part.function_response
                    print(f"[TOOL RESULT] {fr.name} → {fr.response}")

        # Capture final answer text
        if event.is_final_response():
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        final_answer += part.text

    print("\n--- FINAL ANSWER ---")
    print(final_answer)


async def main() -> None:
    session_service = InMemorySessionService()

    # Goal 1 – multi-step (required)
    session1 = await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
    )
    runner1 = Runner(agent=agent, app_name=APP_NAME, session_service=session_service)
    await run_goal(
        runner1,
        session1.id,
        "I'm thinking of buying two more of order A1001. "
        "What would those two cost, and is the original still under warranty?",
    )

    # Goal 2 – stretch: order that doesn't exist
    session2 = await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
    )
    runner2 = Runner(agent=agent, app_name=APP_NAME, session_service=session_service)
    await run_goal(
        runner2,
        session2.id,
        "Can you tell me about order A9999? What item is it and is it under warranty?",
    )


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    asyncio.run(main())
