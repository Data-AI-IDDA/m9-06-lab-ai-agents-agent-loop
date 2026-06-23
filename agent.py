"""
Lab | Your First Agent
Google ADK agent with two tools: lookup_order + calculate
"""

import json
import asyncio
from datetime import date, datetime
from google.adk.agents import Agent
from google.adk.sessions import InMemorySessionService
from google.adk.runners import Runner
from google.genai import types

# ─────────────────────────────────────────
# Load orders data
# ─────────────────────────────────────────
with open("orders.json") as f:"""
Lab | Your First Agent
Google ADK agent with two tools: lookup_order + calculate
"""

import json
import asyncio
import warnings
warnings.filterwarnings("ignore")

from datetime import date, datetime
from google.adk.agents import Agent
from google.adk.sessions import InMemorySessionService
from google.adk.runners import Runner
from google.genai import types
from google.genai.errors import ServerError, ClientError

# ─────────────────────────────────────────
# Load orders data
# ─────────────────────────────────────────
with open("orders.json") as f:
    ORDERS = json.load(f)

# ─────────────────────────────────────────
# TOOL 1 — lookup_order
# ─────────────────────────────────────────
def lookup_order(order_id: str) -> dict:
    """
    Look up an order by its ID.
    Returns item name, price, purchase date, warranty months,
    warranty expiry date, and whether warranty is still active.

    Args:
        order_id: The order ID to look up (e.g. 'A1001').
    """
    order = ORDERS.get(order_id.upper())
    if not order:
        return {"error": f"Order {order_id} not found."}

    purchased = datetime.strptime(order["purchased"], "%Y-%m-%d").date()
    warranty_months = order["warranty_months"]

    exp_month = purchased.month + warranty_months
    exp_year  = purchased.year + (exp_month - 1) // 12
    exp_month = (exp_month - 1) % 12 + 1
    warranty_expires = date(exp_year, exp_month, purchased.day)
    today = date.today()

    return {
        "order_id":         order_id.upper(),
        "item":             order["item"],
        "price":            order["price"],
        "purchased":        order["purchased"],
        "warranty_months":  warranty_months,
        "warranty_expires": str(warranty_expires),
        "under_warranty":   today <= warranty_expires,
        "today":            str(today),
    }

# ─────────────────────────────────────────
# TOOL 2 — calculate
# ─────────────────────────────────────────
def calculate(expression: str) -> dict:
    """
    Evaluate a simple arithmetic expression and return the result.
    Supports +, -, *, / and parentheses.

    Args:
        expression: A math expression string, e.g. '1200 * 2'.
    """
    try:
        allowed = set("0123456789+-*/(). ")
        if not all(c in allowed for c in expression):
            return {"error": "Invalid characters in expression."}
        result = eval(expression, {"__builtins__": {}})
        return {"expression": expression, "result": result}
    except Exception as e:
        return {"error": str(e)}

# ─────────────────────────────────────────
# AGENT
# ─────────────────────────────────────────
INSTRUCTIONS = """
You are a helpful customer-orders assistant.

Your capabilities:
- Use lookup_order(order_id) to fetch details about any order.
- Use calculate(expression) to perform arithmetic.

Rules:
1. Always call lookup_order before answering anything about a specific order.
2. When asked about cost of multiple units, call calculate with the right expression.
3. When asked about warranty, explain clearly when it expires and if it is still active.
4. If lookup_order returns an error, tell the user honestly the order does not exist. Never invent details.
5. Be concise and friendly. Briefly show your reasoning.
"""

agent = Agent(
    model="gemini-2.5-flash-lite",
    name="orders_assistant",
    description="Looks up orders and does calculations for the customer.",
    instruction=INSTRUCTIONS,
    tools=[lookup_order, calculate],
)

# ─────────────────────────────────────────
# ASYNC MAIN
# ─────────────────────────────────────────
APP_NAME   = "orders_lab"
USER_ID    = "student_1"
SESSION_ID = "session_1"

async def run_goal(runner: Runner, goal: str, delay_before: int = 0):
    if delay_before:
        print(f"\n  ⏳ Waiting {delay_before}s before next request...")
        await asyncio.sleep(delay_before)

    print("\n" + "═" * 60)
    print(f"GOAL: {goal}")
    print("═" * 60)

    message = types.Content(
        role="user",
        parts=[types.Part(text=goal)],
    )

    # retry up to 5 times on 503
    for attempt in range(1, 6):
        try:
            async for event in runner.run_async(
                user_id=USER_ID,
                session_id=SESSION_ID,
                new_message=message,
            ):
                if event.content and event.content.parts:
                    for part in event.content.parts:
                        if hasattr(part, "function_call") and part.function_call:
                            fc = part.function_call
                            print(f"\n  🔧 TOOL CALL   → {fc.name}({dict(fc.args)})")
                        elif hasattr(part, "function_response") and part.function_response:
                            fr = part.function_response
                            print(f"  📦 TOOL RESULT ← {fr.name}: {dict(fr.response)}")

                if event.is_final_response():
                    final = ""
                    if event.content and event.content.parts:
                        final = event.content.parts[0].text
                    print(f"\n  ✅ FINAL ANSWER:\n{final}")
            break  # success — exit retry loop

        except ServerError as e:
            wait = 20 * attempt
            print(f"\n  ⚠️  503 Server busy (attempt {attempt}/5). Retrying in {wait}s...")
            await asyncio.sleep(wait)
        except ClientError as e:
            print(f"\n  ❌ Client error: {e}")
            break

async def main():
    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )

    runner = Runner(
        agent=agent,
        app_name=APP_NAME,
        session_service=session_service,
    )

    # Multi-step goal
    await run_goal(
        runner,
        "I'm thinking of buying two more of order A1001. "
        "What would those two cost, and is the original still under warranty?"
    )

    # Stretch: non-existent order
    await run_goal(
        runner,
        "Can you tell me the details of order A9999?",
        delay_before=30,
    )

if __name__ == "__main__":
    asyncio.run(main())
    ORDERS = json.load(f)

# ─────────────────────────────────────────
# TOOL 1 — lookup_order
# ─────────────────────────────────────────
def lookup_order(order_id: str) -> dict:
    """
    Look up an order by its ID.
    Returns item name, price, purchase date, warranty months,
    warranty expiry date, and whether warranty is still active.

    Args:
        order_id: The order ID to look up (e.g. 'A1001').
    """
    order = ORDERS.get(order_id.upper())
    if not order:
        return {"error": f"Order {order_id} not found."}

    purchased = datetime.strptime(order["purchased"], "%Y-%m-%d").date()
    warranty_months = order["warranty_months"]

    exp_month = purchased.month + warranty_months
    exp_year  = purchased.year + (exp_month - 1) // 12
    exp_month = (exp_month - 1) % 12 + 1
    warranty_expires = date(exp_year, exp_month, purchased.day)
    today = date.today()

    return {
        "order_id":         order_id.upper(),
        "item":             order["item"],
        "price":            order["price"],
        "purchased":        order["purchased"],
        "warranty_months":  warranty_months,
        "warranty_expires": str(warranty_expires),
        "under_warranty":   today <= warranty_expires,
        "today":            str(today),
    }

# ─────────────────────────────────────────
# TOOL 2 — calculate
# ─────────────────────────────────────────
def calculate(expression: str) -> dict:
    """
    Evaluate a simple arithmetic expression and return the result.
    Supports +, -, *, / and parentheses.

    Args:
        expression: A math expression string, e.g. '1200 * 2'.
    """
    try:
        allowed = set("0123456789+-*/(). ")
        if not all(c in allowed for c in expression):
            return {"error": "Invalid characters in expression."}
        result = eval(expression, {"__builtins__": {}})
        return {"expression": expression, "result": result}
    except Exception as e:
        return {"error": str(e)}

# ─────────────────────────────────────────
# AGENT
# ─────────────────────────────────────────
INSTRUCTIONS = """
You are a helpful customer-orders assistant.

Your capabilities:
- Use lookup_order(order_id) to fetch details about any order.
- Use calculate(expression) to perform arithmetic.

Rules:
1. Always call lookup_order before answering anything about a specific order.
2. When asked about cost of multiple units, call calculate with the right expression.
3. When asked about warranty, explain clearly when it expires and if it is still active.
4. If lookup_order returns an error, tell the user honestly the order does not exist. Never invent details.
5. Be concise and friendly. Briefly show your reasoning.
"""

agent = Agent(
    model="gemini-2.5-flash-lite",
    name="orders_assistant",
    description="Looks up orders and does calculations for the customer.",
    instruction=INSTRUCTIONS,
    tools=[lookup_order, calculate],
)

# ─────────────────────────────────────────
# ASYNC MAIN
# ─────────────────────────────────────────
APP_NAME   = "orders_lab"
USER_ID    = "student_1"
SESSION_ID = "session_1"

async def run_goal(runner: Runner, goal: str, delay_before: int = 0):
    if delay_before:
        print(f"\n  ⏳ Waiting {delay_before}s before next request (rate limit)...")
        await asyncio.sleep(delay_before)

    print("\n" + "═" * 60)
    print(f"GOAL: {goal}")
    print("═" * 60)

    message = types.Content(
        role="user",
        parts=[types.Part(text=goal)],
    )

    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=SESSION_ID,
        new_message=message,
    ):
        if event.content and event.content.parts:
            for part in event.content.parts:
                if hasattr(part, "function_call") and part.function_call:
                    fc = part.function_call
                    print(f"\n  🔧 TOOL CALL   → {fc.name}({dict(fc.args)})")
                elif hasattr(part, "function_response") and part.function_response:
                    fr = part.function_response
                    print(f"  📦 TOOL RESULT ← {fr.name}: {dict(fr.response)}")

        if event.is_final_response():
            final = ""
            if event.content and event.content.parts:
                final = event.content.parts[0].text
            print(f"\n  ✅ FINAL ANSWER:\n{final}")

async def main():
    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
    )

    runner = Runner(
        agent=agent,
        app_name=APP_NAME,
        session_service=session_service,
    )

    # Multi-step goal
    await run_goal(
        runner,
        "I'm thinking of buying two more of order A1001. "
        "What would those two cost, and is the original still under warranty?"
    )

    # 30 saniyə gözlə, sonra stretch goal-u işlət
    await run_goal(
        runner,
        "Can you tell me the details of order A9999?",
        delay_before=30,
    )

if __name__ == "__main__":
    asyncio.run(main())