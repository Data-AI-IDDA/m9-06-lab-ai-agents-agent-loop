import json
import os
import sys
import requests

def lookup_order(order_id: str) -> str:
    try:
        with open("orders.json", "r") as f:
            orders = json.load(f)
        if order_id in orders:
            return json.dumps(orders[order_id])
        else:
            return f"Error: Order {order_id} not found."
    except Exception as e:
        return f"Error reading database: {str(e)}"

def calculate(expression: str) -> str:
    allowed_chars = "0123456789+-*/(). "
    if not all(char in allowed_chars for char in expression):
        return "Error: Invalid characters in mathematical expression."
    try:
        result = eval(expression, {"__builtins__": None}, {})
        return str(result)
    except Exception as e:
        return f"Error calculating expression: {str(e)}"

def call_ollama(prompt: str, system_instruction: str) -> str:
    url = "http://localhost:11434/api/generate"
    payload = {
        "model": "qwen2.5",
        "prompt": prompt,
        "system": system_instruction,
        "stream": False,
        "options": {
            "temperature": 0.0,
            "stop": ["Observation:", "\nObservation:"]
        }
    }
    try:
        response = requests.post(url, json=payload)
        return response.json().get("response", "")
    except Exception as e:
        return f"Local Ollama connection error: {str(e)}"

SYSTEM_PROMPT = """
You are a precise orders assistant operating in a strict Thought -> Action -> Observation loop.
Current Date: June 29, 2026.

Available Tools:
1. lookup_order(order_id) - Returns item, price, purchase date, and warranty from the database.
2. calculate(expression) - Evaluates simple arithmetic.

CRITICAL: You must execute exactly ONE step at a time. 
If you need data from a tool, output a Thought and an Action line, then STOP completely. Do not write the Observation or Final Answer yet.

Format your responses exactly like this:
Thought: <your short reasoning about what to do next>
Action: <tool_name>(<argument>)

Once you receive the Observation containing the data, use it in your next step.
When you have all the final information to answer the user completely, output:
Final Answer: <your definitive response>
"""

def run_agent_loop(user_goal: str):
    print(f"\n[User Goal]: {user_goal}\n")
    print("-" * 50)
    print("Running Agent Loop (Thought -> Action -> Observation)...")
    print("-" * 50)
    
    current_prompt = f"User Goal: {user_goal}"
    step = 1
    
    while step <= 5:
        response_text = call_ollama(current_prompt, SYSTEM_PROMPT).strip()
        print(f"\n[Step {step}]")
        print(response_text)
        
        if "Final Answer:" in response_text:
            break
            
        if "Action:" in response_text:
            try:
                action_line = [line for line in response_text.split('\n') if "Action:" in line][0]
                tool_part = action_line.replace("Action:", "").strip()
                tool_name = tool_part.split('(')[0]
                tool_arg = tool_part.split('(')[1].split(')')[0].replace('"', '').replace("'", "").strip()
                
                if "=" in tool_arg:
                    tool_arg = tool_arg.split("=")[1].strip()
                
                if tool_name == "lookup_order":
                    obs = lookup_order(tool_arg)
                elif tool_name == "calculate":
                    obs = calculate(tool_arg)
                else:
                    obs = "Unknown tool"
            except Exception:
                obs = "Failed to parse tool call arguments."
                
            print(f"Observation: {obs}")
            current_prompt += f"\n{response_text}\nObservation: {obs}"
        else:
            break
        
        step += 1

def main():
    run_agent_loop("I'm thinking of buying two more of order A1001. What would those two cost, and is the original still under warranty?")
    print("\n" + "="*50 + "\n")
    run_agent_loop("Can you check the details and total cost for 3 items of order A9999?")

if __name__ == "__main__":
    main()