import os
import json
import asyncio
from dotenv import load_dotenv

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# Load the .env file so the API key is accessible
load_dotenv()

# --- Section 1: The Tools ---
def load_orders(filepath: str = "orders.json") -> dict:
    try:
        with open(filepath, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: Could not find {filepath}.")
        return {}

ORDERS_DB = load_orders()

def lookup_order(order_id: str) -> str:
    """
    Looks up an order by its ID and returns its details.
    Use this tool whenever you need to find the item name, price, purchase date, or warranty duration of a specific order.
    
    Args:
        order_id: The ID of the order to look up (e.g., 'A1001').
        
    Returns:
        A JSON string containing the order details, or a "not found" message.
    """
    order = ORDERS_DB.get(order_id)
    if order:
        return json.dumps(order)
    return f"Order {order_id} not found."

def calculate(expression: str) -> str:
    """
    Evaluates a mathematical expression and returns the result.
    Use this tool to perform arithmetic calculations, such as calculating total costs.
    
    Args:
        expression: A valid mathematical expression as a string (e.g., '1200 * 2').
        
    Returns:
        The calculated result as a string, or an error message if the expression is invalid.
    """
    try:
        result = eval(expression, {"__builtins__": None}, {})
        return str(result)
    except Exception as e:
        return f"Error evaluating expression: {str(e)}"

# --- Section 2: Agent Instructions ---
AGENT_INSTRUCTIONS = """
You are a helpful, precise orders assistant. Your job is to answer customer questions about their past orders.

Today's date is strictly: June 28, 2026. You must use this exact date for all time-based reasoning.

You have access to two tools. Use them according to these rules:
1. lookup_order: Use this to retrieve details for a specific Order ID. It will return the item name, price, purchase date, and warranty duration in months.
2. calculate: Use this to perform any arithmetic (e.g., calculating the cost of multiple items). Do not do math in your head; always use this tool.

CRITICAL INSTRUCTIONS:
- If you cannot find an order (the tool returns a "not found" message), you must clearly and honestly state that the order cannot be found. Do NOT invent prices, dates, or warranty statuses for missing orders.
- To determine warranty status, add the warranty_months to the purchased date and compare it against today's date (June 28, 2026). If today's date is past the expiration date, the warranty is expired.
"""

# --- Section 3 & 4: Initialize and Run (Async) ---
async def main():
    if "GOOGLE_API_KEY" not in os.environ:
        print("Warning: GOOGLE_API_KEY not found in environment variables. Agent execution will fail.")

    agent = Agent(
        name="orders_assistant",
        model="gemini-2.5-flash",
        instruction=AGENT_INSTRUCTIONS,
        tools=[lookup_order, calculate]
    )

    sessions = InMemorySessionService()
    
    # 1. create_session is an async coroutine; requires app_name and user_id
    session = await sessions.create_session(app_name="orders_app", user_id="user_1")
    
    # 2. Runner requires app_name when an explicit App object is not passed
    runner = Runner(agent=agent, session_service=sessions, app_name="orders_app")

    goal = "I'm thinking of buying two more of order A1001. What would those two cost, and is the original still under warranty?"

    print("\n=== MULTI-STEP GOAL ===")
    print(f"User: {goal}\n")
    print("--- Agent Trace ---")

    # 3. Wrap the input text in the GenAI types expected by ADK
    content = types.Content(role="user", parts=[types.Part(text=goal)])

    # 4. Asynchronously iterate the runner to expose the thought/action/observation trace
    async for event in runner.run_async(user_id="user_1", session_id=session.id, new_message=content):
        print(event)
        
        # Check for API errors gracefully
        if hasattr(event, 'error_message') and event.error_message:
            print(f"\n[!] API Error Encountered: {event.error_message}")
            
        # Extract final answer safely
        if hasattr(event, 'is_final_response') and event.is_final_response():
            print("\n--- Final Output ---")
            if hasattr(event, 'content') and event.content and getattr(event.content, 'parts', None):
                print(event.content.parts[0].text)
            else:
                print("No text content returned (see trace above for errors).")

if __name__ == "__main__":
    # Boot the async event loop
    asyncio.run(main())