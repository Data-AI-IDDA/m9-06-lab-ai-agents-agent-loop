import json
from pathlib import Path

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

ORDERS_PATH = Path(__file__).with_name("orders.json")
MODEL = "gemini-2.5-flash"
APP_NAME = "orders-assistant"
USER_ID = "shopper"
SESSION_ID = "session-1"


def lookup_order(order_id: str) -> dict:
    orders = json.loads(ORDERS_PATH.read_text())
    order = orders.get(order_id.strip().upper())
    if order is None:
        return {"found": False, "order_id": order_id}
    return {"found": True, "order_id": order_id.strip().upper(), **order}


def calculate(expression: str) -> dict:
    allowed = set("0123456789+-*/(). %")
    if not expression or set(expression) - allowed:
        return {"error": f"unsafe expression: {expression!r}"}
    try:
        return {"result": eval(expression, {"__builtins__": {}}, {})}
    except Exception as exc:
        return {"error": str(exc)}


INSTRUCTION = (
    "You are a helpful orders assistant. Today's date is 2026-06-28.\n"
    "Use lookup_order(order_id) to fetch an order's item, price, purchase date "
    "and warranty length in months. Use calculate(expression) for any exact "
    "arithmetic instead of doing the math yourself.\n"
    "To decide whether an order is still under warranty, look up its purchase "
    "date and warranty months, work out when the warranty ends, and compare "
    "that to today.\n"
    "If lookup_order reports the order was not found, say so plainly and do not "
    "invent an answer."
)

agent = Agent(
    name="orders_assistant",
    model=MODEL,
    instruction=INSTRUCTION,
    tools=[lookup_order, calculate],
)


def run_goal(runner, text):
    print("=" * 78)
    print(f"USER: {text}")
    message = types.Content(role="user", parts=[types.Part(text=text)])
    for event in runner.run(user_id=USER_ID, session_id=SESSION_ID, new_message=message):
        for part in event.content.parts if event.content else []:
            if part.function_call:
                call = part.function_call
                print(f"  -> tool call: {call.name}({dict(call.args)})")
            if part.function_response:
                print(f"     tool result: {part.function_response.response}")
        if event.is_final_response() and event.content:
            print(f"AGENT: {event.content.parts[0].text}")


def main():
    session_service = InMemorySessionService()
    session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=SESSION_ID
    )
    runner = Runner(agent=agent, app_name=APP_NAME, session_service=session_service)

    run_goal(
        runner,
        "I'm thinking of buying two more of order A1001. What would those two "
        "cost, and is the original still under warranty?",
    )

    run_goal(runner, "What's the warranty status on order A9999?")


if __name__ == "__main__":
    main()
