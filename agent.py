"""
Lab | Your First Agent -- Google ADK
=====================================
An orders-assistant agent with two tools (lookup_order, calculate).
It is given a multi-step goal and runs the reason->act->observe loop
entirely on its own via ADK's built-in agent loop.

Run:
    export GOOGLE_API_KEY="your-free-gemini-key"
    python agent.py
"""

import json
import math
import os
from datetime import date

# -- Google ADK imports --------------------------------------------------------
from google.adk.agents import Agent
from google.adk.sessions import InMemorySessionService
from google.adk.runners import Runner
from google.genai import types

# -- Order data ----------------------------------------------------------------

ORDERS_FILE = os.path.join(os.path.dirname(__file__), "orders.json")

with open(ORDERS_FILE) as _f:
    _ORDERS: dict = json.load(_f)

# -- Tools ---------------------------------------------------------------------

def lookup_order(order_id: str) -> dict:
    """
    Look up an order by its ID.

    Returns a dict with keys: order_id, item, price, purchased, warranty_months
    or {"error": "..."} if the order is not found.

    Args:
        order_id: The order ID to look up, e.g. "A1001".
    """
    record = _ORDERS.get(order_id.strip().upper())
    if record is None:
        return {"error": f"Order '{order_id}' not found. Please check the ID and try again."}
    return {"order_id": order_id.upper(), **record}


def calculate(expression: str) -> dict:
    """
    Evaluate a numeric expression and return the result.

    Supports standard Python arithmetic (+, -, *, /, **, ())
    and all functions from the math module (e.g. sqrt, ceil).

    Args:
        expression: A numeric expression string, e.g. "1200 * 2".
    """
    try:
        allowed_names = {k: v for k, v in math.__dict__.items() if not k.startswith("_")}
        result = eval(expression, {"__builtins__": {}}, allowed_names)
        return {"expression": expression, "result": result}
    except Exception as exc:
        return {"error": f"Could not evaluate '{expression}': {exc}"}


# -- Agent definition ----------------------------------------------------------

_today = str(date.today())

INSTRUCTIONS = (
    "You are a helpful customer-service assistant for an online store.\n"
    "You have access to two tools:\n"
    "\n"
    "1. lookup_order(order_id)\n"
    "   Use this to retrieve details about any order: the item name, price,\n"
    "   purchase date, and warranty period in months.\n"
    "   ALWAYS call this tool when the user mentions an order ID.\n"
    "\n"
    "2. calculate(expression)\n"
    "   Use this to perform arithmetic (e.g. multiply a price by a quantity,\n"
    "   check how many months have elapsed, etc.).\n"
    "   Write expressions in standard Python syntax, e.g. \"1200 * 2\".\n"
    "\n"
    "When answering multi-part questions:\n"
    "  - Use lookup_order first to get the facts.\n"
    "  - Then use calculate for any arithmetic.\n"
    "  - Finally, reason about the results and give a clear, friendly summary.\n"
    "\n"
    f"Warranty check: today's date is {_today}.\n"
    "To check warranty status, calculate elapsed months since purchase_date\n"
    "and compare to warranty_months.\n"
    "\n"
    "If an order is NOT found, say so clearly and do NOT invent any details."
)

orders_agent = Agent(
    name="orders_assistant",
    model="gemini-2.0-flash",
    description="A customer-service agent that looks up orders and performs calculations.",
    instruction=INSTRUCTIONS,
    tools=[lookup_order, calculate],
)

# -- Session & Runner ----------------------------------------------------------

APP_NAME   = "orders_lab"
USER_ID    = "student_01"
SESSION_ID = "session_01"

session_service = InMemorySessionService()
session_service.create_session(
    app_name=APP_NAME,
    user_id=USER_ID,
    session_id=SESSION_ID,
)

runner = Runner(
    agent=orders_agent,
    app_name=APP_NAME,
    session_service=session_service,
)

# -- Helper: run one turn and print the full trace ----------------------------

def run_goal(goal: str) -> None:
    print("\n" + "=" * 60)
    print(f"GOAL: {goal}")
    print("=" * 60)

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=goal)],
    )

    for event in runner.run(
        user_id=USER_ID,
        session_id=SESSION_ID,
        new_message=user_message,
    ):
        if event.is_final_response():
            print(f"\n[FINAL ANSWER]\n{event.content.parts[0].text}")
        elif hasattr(event, "content") and event.content:
            for part in event.content.parts:
                if hasattr(part, "function_call") and part.function_call:
                    fc = part.function_call
                    print(f"\n[TOOL CALL]   {fc.name}({dict(fc.args)})")
                elif hasattr(part, "function_response") and part.function_response:
                    fr = part.function_response
                    print(f"[TOOL RESULT] {fr.name} -> {fr.response}")
                elif hasattr(part, "text") and part.text:
                    print(f"[REASONING]   {part.text[:300]}")


# -- Main: multi-step goal + optional stretch (bad order) ---------------------

def main() -> None:
    if not os.environ.get("GOOGLE_API_KEY"):
        raise EnvironmentError("Set GOOGLE_API_KEY before running.")

    # Primary multi-step goal: requires lookup + calculate + warranty reasoning
    run_goal(
        "I'm thinking of buying two more of order A1001. "
        "What would those two cost, and is the original still under warranty?"
    )

    # Optional stretch: order that does not exist
    run_goal("Can you tell me about order A9999?")


if __name__ == "__main__":
    main()
