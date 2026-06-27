import json
from datetime import datetime
from dateutil.relativedelta import relativedelta

from google.adk.agents import Agent

with open("orders.json", "r") as f:
    ORDERS = json.load(f)

def lookup_order(order_id: str) -> dict:
    """
    Look up an order by its ID.
    """

    if order_id not in ORDERS:
        return {
            "status": "error",
            "message": "Order not found"
        }

    return {
        "status": "success",
        **ORDERS[order_id]
    }

def calculate(expression: str) -> dict:
    """
    Evaluate a simple arithmetic expression.
    """

    result = eval(expression)

    return {
        "result": result
    }

root_agent = Agent(
    name="orders_assistant",
    model="gemini-2.5-flash",
    description="Helpful order assistant",
    instruction="""
You are a helpful order assistant.

Always use lookup_order when the user asks about an order.

Use calculate whenever arithmetic is required.

If lookup_order returns an error,
tell the user that the order does not exist.

Never invent order information.
""",
    tools=[
        lookup_order,
        calculate,
    ],
)

