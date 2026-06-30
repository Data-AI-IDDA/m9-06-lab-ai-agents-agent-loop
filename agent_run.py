import os
import json
import asyncio
from google.adk.agents import Agent
from google.adk.models.google_llm import Gemini
from google.adk.runners import InMemoryRunner

# 1. Define tools
def lookup_order(order_id: str) -> dict:
    """Look up order details in the database by its order ID.
    
    Args:
        order_id: The ID of the order to look up (e.g. 'A1001').
        
    Returns:
        A dictionary containing the order details (item, price, purchased date, warranty_months).
    """
    try:
        with open("orders.json", "r", encoding="utf-8") as f:
            orders = json.load(f)
        if order_id in orders:
            return orders[order_id]
        else:
            return {"error": f"Order {order_id} not found."}
    except Exception as e:
        return {"error": f"Failed to read orders: {str(e)}"}

def calculate(expression: str) -> str:
    """Perform basic arithmetic calculations.
    
    Args:
        expression: A math expression string to evaluate (e.g. '1200 * 2').
        
    Returns:
        The evaluated result as a string.
    """
    import re
    # Allow only safe arithmetic characters
    if not re.match(r"^[0-9+\-*/().\s]+$", expression):
        return "Error: Invalid characters in expression."
    try:
        # Evaluate safely without globals or builtins
        result = eval(expression, {"__builtins__": None}, {})
        return str(result)
    except Exception as e:
        return f"Error: {str(e)}"

# 2. Main async runner helper
async def run_goal(runner: InMemoryRunner, goal: str, output_file):
    header = f"\n==================================================\nGoal: {goal}\n==================================================\n"
    print(header, end="")
    output_file.write(header)
    
    events = await runner.run_debug(goal)
    
    # Process events and print/save the trace
    for i, ev in enumerate(events):
        trace_line = ""
        # Check event content and roles
        if hasattr(ev, 'content') and ev.content:
            for part in ev.content.parts:
                if part.function_call:
                    name = part.function_call.name
                    args = part.function_call.args
                    trace_line += f"[Action/Tool Call] Agent called tool '{name}' with args {args}\n"
                elif part.function_response:
                    name = part.function_response.name
                    resp = part.function_response.response
                    trace_line += f"[Observation/Tool Response] Tool '{name}' returned: {resp}\n"
                elif part.text:
                    text = part.text.strip()
                    if text:
                        trace_line += f"[Reasoning/Response] Agent: {text}\n"
        if trace_line:
            print(trace_line, end="")
            output_file.write(trace_line)

async def main():
    # Check if key exists in env
    if not os.environ.get("GOOGLE_API_KEY") and not os.environ.get("GEMINI_API_KEY"):
        print("Error: Please set GOOGLE_API_KEY or GEMINI_API_KEY in your environment.")
        return

    # 3. Create the ADK Agent using gemini-2.5-flash
    agent = Agent(
        name="orders_assistant",
        model=Gemini(model="gemini-2.5-flash"),
        instruction=(
            "You are a helpful orders assistant.\n"
            "Today's date is Tuesday, June 30, 2026.\n"
            "You have access to two tools:\n"
            "1. lookup_order(order_id): Retrieve order details like item name, price, purchase date, and warranty duration.\n"
            "2. calculate(expression): Perform basic math calculations.\n\n"
            "Rules:\n"
            "- To check if an order is still under warranty, compare the current date (June 30, 2026) with the purchase date and warranty duration.\n"
            "- If an order cannot be found, state that clearly and honestly. Do not hallucinate or make up details.\n"
            "- Always explain your reasoning clearly."
        ),
        tools=[lookup_order, calculate]
    )

    runner = InMemoryRunner(agent=agent)

    # 4. Execute goals and capture trace
    with open("run_trace.txt", "w", encoding="utf-8") as f:
        # Query 1: Multi-step goal
        goal_1 = "I'm thinking of buying two more of order A1001. What would those two cost, and is the original still under warranty?"
        await run_goal(runner, goal_1, f)

        # Query 2: Non-existent order (Stretch Goal)
        goal_2 = "What is the status of order A9999?"
        await run_goal(runner, goal_2, f)

if __name__ == "__main__":
    asyncio.run(main())
