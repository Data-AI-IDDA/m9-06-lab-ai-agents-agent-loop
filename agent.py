import json
import os

if "GEMINI_API" in os.environ:
    os.environ["GOOGLE_API_KEY"] = os.environ["GEMINI_API"]

from google.adk import Agent, Runner

def lookup_order(order_id: str) -> dict:
    try:
        with open("orders.json", "r") as f:
            orders = json.load(f)
        if order_id in orders:
            order_data = orders[order_id]
            order_data["order_id"] = order_id
            return order_data
        return {"error": "not found"}
    except Exception as e:
        return {"error": str(e)}

def calculate(expression: str) -> float:
    try:
        return float(eval(expression, {"__builtins__": None}, {}))
    except Exception as e:
        return 0.0

agent = Agent(
    name="order_assistant",
    model="gemini-2.0-flash",
    instruction="You are a helpful orders assistant. Use lookup_order to find orders. Use calculate to do arithmetic. If you cannot find an order, say so clearly and do not invent an answer.",
    tools=[lookup_order, calculate]
)

from google.adk.sessions import InMemorySessionService
runner = Runner(agent=agent, session_service=InMemorySessionService(), app_name="order_app")
from google.genai import types
runner.session_service.create_session_sync(user_id="u1", session_id="s1", app_name="order_app")
def run_agent_and_save(prompt, title):
    with open("trace.txt", "a") as f:
        f.write(f"\n=== {title} ===\n")
        f.write(f"PROMPT: {prompt}\n")
        
        msg = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        events = runner.run(user_id="u1", session_id="s1", new_message=msg)
        for event in events:
            f.write(str(event) + "\n")

if os.path.exists("trace.txt"):
    os.remove("trace.txt")

run_agent_and_save(
    "I'm thinking of buying two more of order A1001. What would those two cost, and is the original still under warranty?",
    "RUN 1 (Valid Order)"
)

run_agent_and_save(
    "I'm thinking of buying two more of order A9999. What would those two cost, and is the original still under warranty?",
    "RUN 2 (Invalid Order)"
)
