import json
import re
from google.adk.agents import Agent
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import InMemoryRunner
from google.genai import types

# ---------- Tools ----------

def lookup_order(order_id: str) -> dict:
    """Look up an order by its ID and return item, price, purchase date, and warranty months.

    Args:
        order_id: The order ID, e.g. 'A1001'.

    Returns:
        A dict with order details, or an error message if not found.
    """
    with open("orders.json", "r") as f:
        orders = json.load(f)

    order = orders.get(order_id)
    if not order:
        return {"status": "not_found", "message": f"No order found with ID {order_id}."}

    return {"status": "success", **order}


def calculate(expression: str) -> dict:
    """Evaluate a simple arithmetic expression like '49.99 * 2'.

    Args:
        expression: A basic arithmetic expression using +, -, *, /, parentheses, and numbers.

    Returns:
        A dict with the result, or an error if the expression is invalid.
    """
    if not re.fullmatch(r"[0-9\.\+\-\*\/\(\)\s]+", expression):
        return {"status": "error", "message": "Invalid characters in expression."}
    try:
        result = eval(expression)  # safe-ish: input already regex-restricted
        return {"status": "success", "result": result}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ---------- Agent ----------

# Point ADK's model at a local Ollama model via LiteLLM.
# Make sure this model is pulled: `ollama pull llama3.2`
model = LiteLlm(model="ollama_chat/llama3.2")

orders_agent = Agent(
    name="orders_assistant",
    model=model,
    description="A helpful assistant for answering questions about customer orders.",
    instruction=(
        "You are a helpful orders assistant. "
        "Use the `lookup_order` tool whenever the user mentions an order ID, to get its "
        "item, price, purchase date, and warranty months. "
        "Use the `calculate` tool whenever you need to do arithmetic (totals, multiples, etc.) "
        "instead of computing it yourself. "
        "To judge whether an order is still under warranty, compare today's date to the "
        "purchase date plus the warranty months. "
        "If `lookup_order` returns status 'not_found', say so clearly and honestly — "
        "never invent order details, prices, or dates."
    ),
    tools=[lookup_order, calculate],
)


# ---------- Runner ----------

def run_goal(goal: str):
    runner = InMemoryRunner(agent=orders_agent, app_name="orders_app")
    session = runner.session_service.create_session_sync(
        app_name="orders_app", user_id="user_1"
    )

    print(f"\n=== GOAL: {goal} ===\n")

    for event in runner.run(
        user_id="user_1",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=goal)]),
    ):
        # Tool call requests
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.function_call:
                    print(f"[TOOL CALL] {part.function_call.name}({dict(part.function_call.args)})")
                if part.function_response:
                    print(f"[TOOL RESULT] {part.function_response.name} -> {part.function_response.response}")
                if part.text:
                    print(f"[AGENT] {part.text}")


if __name__ == "__main__":
    run_goal(
        "I'm thinking of buying two more of order A1001. "
        "What would those two cost, and is the original still under warranty?"
    )

    # Optional stretch: unknown order
    run_goal("Can you tell me about order A9999?")