"""
Lab | Your First Agent
======================
An ADK agent that uses two tools (lookup_order + calculate) and an Ollama
model (gemma4:e4b or minimax-m3:cloud) to answer a multi-step question about
orders — no Gemini / Google API key required.

Run:
    python agent.py
"""

import asyncio
import json
import os
from pathlib import Path

# ── ADK imports ──────────────────────────────────────────────────────────────
from google.adk.agents import Agent
# pyrefly: ignore [missing-import]
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai.types import Content, Part

# ─────────────────────────────────────────────────────────────────────────────
# 1. Load the orders database
# ─────────────────────────────────────────────────────────────────────────────
ORDERS_FILE = Path(__file__).parent / "orders.json"
with open(ORDERS_FILE) as f:
    ORDERS: dict = json.load(f)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Tool definitions
# ─────────────────────────────────────────────────────────────────────────────

def lookup_order(order_id: str) -> dict:
    """Look up an order by its ID.

    Args:
        order_id: The order identifier (e.g. 'A1001').

    Returns:
        A dict with keys item, price, purchased, warranty_months — or a
        'not_found' dict if the order does not exist.
    """
    if order_id in ORDERS:
        record = ORDERS[order_id]
        return {
            "order_id": order_id,
            "item": record["item"],
            "price": record["price"],
            "purchased": record["purchased"],
            "warranty_months": record["warranty_months"],
        }
    return {"not_found": True, "order_id": order_id}


def calculate(expression: str) -> dict:
    """Evaluate a simple arithmetic expression (Python eval with math ops only).

    Args:
        expression: A mathematical expression string, e.g. '1200 * 2'.

    Returns:
        A dict with key 'result' containing the numeric answer, or
        'error' if evaluation fails.
    """
    import re
    if not re.fullmatch(r"[\d\s\+\-\*\/\.\(\)]+", expression):
        return {"error": f"Expression '{expression}' contains disallowed characters."}
    try:
        result = eval(expression, {"__builtins__": {}})  # noqa: S307
        return {"result": result}
    except Exception as exc:
        return {"error": str(exc)}


# ─────────────────────────────────────────────────────────────────────────────
# 3. Build the agent
# ─────────────────────────────────────────────────────────────────────────────

# Use the ollama_chat/ prefix so LiteLLM routes to the local Ollama server
# and handles tool-calling correctly.
MODEL = "ollama_chat/gemma4:e4b"   # swap to "ollama_chat/minimax-m3:cloud" if preferred

AGENT_INSTRUCTIONS = """
You are a helpful orders assistant for an online store.

You have access to two tools:
- lookup_order(order_id): given an order ID (like A1001) returns the item name,
  unit price, purchase date, and warranty length in months.
- calculate(expression): evaluates a simple arithmetic expression and returns
  the numeric result.

When the user asks about an order:
1. Always call lookup_order first to fetch the real data — never guess.
2. If the order is not found (the response contains 'not_found'), tell the user
   clearly that the order could not be located. Do NOT invent an answer.
3. If a calculation is needed (e.g., total cost for multiple units, or
   remaining warranty days), use the calculate tool with the correct expression.
4. After gathering all information, give a clear, friendly final answer that
   addresses every part of the user's question.

Today's date is 2026-06-25.
"""

order_agent = Agent(
    name="orders_assistant",
    model=LiteLlm(model=MODEL),
    description="An agent that looks up orders and performs calculations.",
    instruction=AGENT_INSTRUCTIONS,
    tools=[lookup_order, calculate],
)


# ─────────────────────────────────────────────────────────────────────────────
# 4. Run the agent and capture the trace
# ─────────────────────────────────────────────────────────────────────────────

APP_NAME = "orders_lab"
USER_ID = "student_01"

# The multi-step goal described in the README
MULTI_STEP_GOAL = (
    "I'm thinking of buying two more of order A1001. "
    "What would those two cost in total, and is the original still under warranty?"
)

# Optional stretch goal — an order that does not exist
STRETCH_GOAL = "Can you tell me about order A9999?"


async def run_agent(goal: str, session_id: str) -> None:
    print("\n" + "=" * 70)
    print(f"GOAL: {goal}")
    print("=" * 70)

    session_service = InMemorySessionService()
    runner = Runner(
        agent=order_agent,
        app_name=APP_NAME,
        session_service=session_service,
    )

    # Create a fresh session for this run
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=session_id,
    )


    user_message = Content(role="user", parts=[Part(text=goal)])

    step = 0
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session_id,
        new_message=user_message,
    ):
        step += 1
        # ── Print every event so we can see the loop running ─────────────
        author = getattr(event, "author", "?")
        is_final = getattr(event, "is_final_response", lambda: False)
        if callable(is_final):
            is_final = is_final()

        # Tool call events
        if hasattr(event, "content") and event.content:
            for part in event.content.parts or []:
                if hasattr(part, "function_call") and part.function_call:
                    fc = part.function_call
                    print(f"\n[Step {step}] TOOL CALL  [{author}]")
                    print(f"   Function : {fc.name}")
                    print(f"   Arguments: {dict(fc.args)}")

                elif hasattr(part, "function_response") and part.function_response:
                    fr = part.function_response
                    print(f"\n[Step {step}] TOOL RESULT [{author}]")
                    print(f"   Function : {fr.name}")
                    print(f"   Response : {dict(fr.response)}")

                elif hasattr(part, "text") and part.text:
                    label = "FINAL ANSWER" if is_final else "REASONING"
                    print(f"\n[Step {step}] {label} [{author}]")
                    print(f"   {part.text.strip()}")


async def main() -> None:
    # Primary multi-step goal
    await run_agent(MULTI_STEP_GOAL, session_id="session_multi_step")

    # Optional stretch goal
    await run_agent(STRETCH_GOAL, session_id="session_stretch")


if __name__ == "__main__":
    # Ensure Ollama is reachable on the default port
    os.environ.setdefault("OLLAMA_API_BASE", "http://localhost:11434")
    asyncio.run(main())
