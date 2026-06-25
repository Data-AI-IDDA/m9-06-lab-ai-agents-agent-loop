import json
import ollama
from datetime import datetime, timedelta


# ----------------------
# TOOL 1
# ----------------------
def lookup_order(order_id):
    with open("orders.json", "r") as f:
        orders = json.load(f)

    if order_id in orders:
        return orders[order_id]

    return {"error": "Order not found"}


# ----------------------
# TOOL 2
# ----------------------
def calculate(expression):
    try:
        return {"result": eval(expression)}
    except:
        return {"error": "Invalid expression"}


# ----------------------
# Agent Loop
# ----------------------
messages = [
    {
        "role": "system",
        "content": """
You are an order assistant.

You have two tools:
1. lookup_order(order_id)
2. calculate(expression)

Rules:
- Use lookup_order when asked about orders
- Use calculate for math
- If order not found, say clearly
- Think step by step
"""
    }
]

user_input = """
I'm thinking of buying two more of order A1001.
What would those two cost and is the original still under warranty?
"""

messages.append({"role": "user", "content": user_input})


while True:
    response = ollama.chat(
        model="llama3.2",
        messages=messages
    )

    reply = response["message"]["content"]

    print("\nMODEL THINKING:")
    print(reply)

    # Tool detection
    if "lookup_order(" in reply:
        order_id = reply.split("lookup_order(")[1].split(")")[0].replace('"', '').replace("'", "")
        result = lookup_order(order_id)

        print("\nTOOL CALLED: lookup_order")
        print(result)

        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "tool", "content": str(result)})

    elif "calculate(" in reply:
        expression = reply.split("calculate(")[1].split(")")[0].replace('"', '').replace("'", "")
        result = calculate(expression)

        print("\nTOOL CALLED: calculate")
        print(result)

        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "tool", "content": str(result)})

    else:
        print("\nFINAL ANSWER:")
        print(reply)
        break