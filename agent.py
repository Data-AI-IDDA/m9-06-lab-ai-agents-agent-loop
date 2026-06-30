"""
M9-06 Lab: Your First Agent
============================
Google ADK agent that solves a multi-step order-support goal:
  - Looks up order details from orders.json
  - Performs safe arithmetic via a calculator tool
  - Reasons about warranty expiry and cost entirely on its own

Run modes:
  python agent.py               # main A1001 goal (requires GOOGLE_API_KEY)
  python agent.py --stretch     # optional A9999 invalid-order run
  python agent.py --offline-test  # tool unit tests – no API key needed
"""

from __future__ import annotations

import ast
import asyncio
import json
import operator
import os
import sys

from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
ORDERS_FILE = HERE / "orders.json"

# ---------------------------------------------------------------------------
# Tee helper: write to stdout AND a file simultaneously
# ---------------------------------------------------------------------------
class _Tee:
    """Write every line to both the terminal and a file."""

    def __init__(self, filepath: str | Path) -> None:
        self._file = open(filepath, "w", encoding="utf-8")
        self._terminal = sys.stdout

    def write(self, text: str) -> int:
        self._terminal.write(text)
        self._file.write(text)
        return len(text)

    def flush(self) -> None:
        self._terminal.flush()
        self._file.flush()

    def close(self) -> None:
        self._file.close()


# ---------------------------------------------------------------------------
# Tool 1: lookup_order
# ---------------------------------------------------------------------------

def lookup_order(order_id: str) -> dict[str, Any]:
    """Return order details for *order_id* from orders.json.

    Args:
        order_id: The order identifier (e.g. "A1001").

    Returns:
        A dict with keys ``order_id``, ``item``, ``price``,
        ``purchased``, ``warranty_months`` on success, or a dict with
        key ``error`` describing the problem.
    """
    try:
        with ORDERS_FILE.open(encoding="utf-8") as fh:
            orders: dict[str, Any] = json.load(fh)
    except FileNotFoundError:
        return {"error": f"orders.json not found at {ORDERS_FILE}"}
    except json.JSONDecodeError as exc:
        return {"error": f"orders.json is malformed: {exc}"}

    order = orders.get(order_id)
    if order is None:
        return {"error": f"Order '{order_id}' was not found in the system."}

    return {
        "order_id": order_id,
        "item": order["item"],
        "price": order["price"],
        "purchased": order["purchased"],
        "warranty_months": order["warranty_months"],
    }


# ---------------------------------------------------------------------------
# Tool 2: calculate  (safe AST-based evaluator)
# ---------------------------------------------------------------------------

# Whitelist of AST node types that are safe to evaluate
_SAFE_NODES = {
    ast.Module,
    ast.Expr,
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    # operators
    ast.Add, ast.Sub, ast.Mult, ast.Div,
    ast.FloorDiv, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd,
}

_BINARY_OPS: dict[type, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type, Any] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval(node: ast.AST) -> float:
    """Recursively evaluate a whitelisted AST node."""
    if type(node) not in _SAFE_NODES:
        raise ValueError(f"Unsupported expression node: {type(node).__name__}")

    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)):
            raise ValueError(f"Non-numeric constant: {node.value!r}")
        return float(node.value)
    if isinstance(node, ast.BinOp):
        op_fn = _BINARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        left = _safe_eval(node.left)
        right = _safe_eval(node.right)
        if isinstance(node.op, ast.Div) and right == 0:
            raise ZeroDivisionError("Division by zero")
        if isinstance(node.op, ast.FloorDiv) and right == 0:
            raise ZeroDivisionError("Division by zero")
        return op_fn(left, right)
    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_safe_eval(node.operand))

    raise ValueError(f"Unexpected node type: {type(node).__name__}")


def calculate(expression: str) -> dict[str, Any]:
    """Safely evaluate a simple arithmetic expression.

    Supported: +, -, *, /, //, %, ** and parentheses.
    Rejects function calls, attribute access, comprehensions, and
    anything that is not pure numeric arithmetic.

    Args:
        expression: A string such as ``"1200 * 2"`` or ``"(10 + 5) / 3"``.

    Returns:
        A dict with key ``result`` (float) on success, or
        ``error`` (str) on failure.
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        return {"error": f"Syntax error in expression: {exc}"}

    # Walk the entire tree and reject any forbidden node type
    for node in ast.walk(tree):
        if type(node) not in _SAFE_NODES:
            return {
                "error": (
                    f"Expression contains a forbidden construct "
                    f"({type(node).__name__}). "
                    "Only numeric arithmetic is allowed."
                )
            }

    try:
        result = _safe_eval(tree)
    except ZeroDivisionError:
        return {"error": "Division by zero"}
    except ValueError as exc:
        return {"error": str(exc)}
    except Exception as exc:
        return {"error": f"Evaluation error: {exc}"}

    # Return int when possible to keep output clean
    if result == int(result):
        return {"result": int(result)}
    return {"result": result}


# ---------------------------------------------------------------------------
# Trace printer
# ---------------------------------------------------------------------------

def _print_event(event: Any) -> None:
    """Print a human-readable representation of an ADK event."""
    from google.genai import types as gtypes

    author = getattr(event, "author", "?")
    content = getattr(event, "content", None)

    if content is None:
        return

    parts = getattr(content, "parts", None) or []

    for part in parts:
        # --- tool call (function call) ---
        fc = getattr(part, "function_call", None)
        if fc is not None:
            args_str = json.dumps(dict(fc.args), ensure_ascii=False, indent=2)
            print(f"\n[TOOL CALL]  {fc.name}")
            print(f"  arguments: {args_str}")
            continue

        # --- tool result (function response) ---
        fr = getattr(part, "function_response", None)
        if fr is not None:
            resp_str = json.dumps(dict(fr.response), ensure_ascii=False, indent=2)
            print(f"\n[TOOL RESULT]  {fr.name}")
            print(f"  response: {resp_str}")
            continue

        # --- plain text ---
        text = getattr(part, "text", None)
        if text and text.strip():
            if event.is_final_response():
                print(f"\n[FINAL ANSWER]\n{text.strip()}")
            else:
                print(f"\n[AGENT MESSAGE] ({author})\n{text.strip()}")


# ---------------------------------------------------------------------------
# Agent runner
# ---------------------------------------------------------------------------

async def run_agent(goal: str, label: str) -> None:
    """Create an ADK agent and run it for the given *goal*."""
    from google.adk.agents import Agent
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types as gtypes

    model_name = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")

    AGENT_INSTRUCTIONS = """
You are a helpful customer-service agent for an online electronics store.

Rules you must always follow:
1. To answer any question about an order, you MUST call lookup_order with the order ID.
   Never invent or guess order details.
2. To perform numeric arithmetic such as prices, quantities, and totals, you MUST call
   calculate with the expression (e.g. "1200 * 2"). Never compute numeric results in
   your head or guess the result.
   You may reason directly about calendar dates and warranty-date comparisons using the
   order data — the calculate tool only supports numeric arithmetic, not date strings.
3. If lookup_order returns an error (order not found), tell the user clearly and honestly
   that the order could not be found. Do NOT invent a price, item, or warranty.
4. Warranty expiry = purchase date + warranty_months (add the months to the date).
   Using the reference date 2026-06-28, reason directly whether the expiry date is
   before or after that date and clearly state whether the item is still under warranty.
5. Provide a concise but complete final answer:
   - item name, unit price, quantity (if asked), total cost (if asked)
   - purchase date, warranty expiry date, current warranty status
"""

    agent = Agent(
        name="order_support_agent",
        model=model_name,
        instruction=AGENT_INSTRUCTIONS,
        tools=[lookup_order, calculate],
    )

    session_service = InMemorySessionService()
    APP_NAME = "order_support_app"
    USER_ID = "student_user"
    SESSION_ID = "lab_session_001"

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

    user_message = gtypes.Content(
        role="user",
        parts=[gtypes.Part(text=goal)],
    )

    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"{'='*60}")
    print(f"\n[USER GOAL]\n{goal}\n")

    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=SESSION_ID,
        new_message=user_message,
    ):
        _print_event(event)

    print(f"\n{'='*60}\n")


# ---------------------------------------------------------------------------
# Offline unit tests
# ---------------------------------------------------------------------------

def run_offline_tests() -> None:
    """Run tool unit tests without any API key or network access."""

    PASS = "\033[92mPASS\033[0m"
    FAIL = "\033[91mFAIL\033[0m"

    results: list[tuple[str, bool, str]] = []

    def check(description: str, got: Any, condition: bool, detail: str = "") -> None:
        tag = PASS if condition else FAIL
        suffix = f"  → {detail}" if detail else f"  → got: {got}"
        print(f"  [{tag}] {description}{suffix}")
        results.append((description, condition, str(got)))

    print("\n" + "="*60)
    print("  OFFLINE TOOL TESTS")
    print("="*60 + "\n")

    # --- lookup_order tests ---
    print("── lookup_order ──")

    r = lookup_order("A1001")
    check("A1001 returns price 1200", r, r.get("price") == 1200)
    check("A1001 returns item 'laptop'", r, r.get("item") == "laptop")
    check("A1001 returns purchased '2026-05-20'", r, r.get("purchased") == "2026-05-20")
    check("A1001 returns warranty_months 12", r, r.get("warranty_months") == 12)

    r2 = lookup_order("A9999")
    check("A9999 returns error (not found)", r2, "error" in r2)

    print()

    # --- calculate tests ---
    print("── calculate ──")

    c = calculate("1200 * 2")
    check("1200 * 2 = 2400", c, c.get("result") == 2400)

    c2 = calculate("(10 + 5) / 3")
    check("(10 + 5) / 3 = 5.0", c2, c2.get("result") == 5.0)

    c3 = calculate("7 / 0")
    check("7 / 0 → division-by-zero error", c3, "error" in c3)

    c4 = calculate("__import__('os')")
    check("__import__('os') is rejected", c4, "error" in c4)

    c5 = calculate("open('test.txt')")
    check("open('test.txt') is rejected", c5, "error" in c5)

    c6 = calculate("(1).__class__")
    check("(1).__class__ is rejected", c6, "error" in c6)

    c7 = calculate("[a for a in range(10)]")
    check("[a for a in range(10)] is rejected", c7, "error" in c7)

    print()

    # Summary
    total = len(results)
    passed = sum(1 for _, ok, _ in results if ok)
    failed = total - passed

    print(f"{'='*60}")
    print(f"  Results: {passed}/{total} passed", end="")
    if failed:
        print(f"  ── {failed} FAILED ──")
    else:
        print("  ✓ All tests passed")
    print("="*60 + "\n")

    if failed:
        sys.exit(1)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    args = sys.argv[1:]

    # ── offline test mode ──
    if "--offline-test" in args:
        run_offline_tests()
        return

    # ── live agent mode: check API key ──
    api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not api_key:
        print(
            "\n[ERROR] GOOGLE_API_KEY is not set.\n"
            "\nSet it in your terminal before running:\n"
            "  Windows CMD :  set GOOGLE_API_KEY=YOUR_KEY\n"
            "  PowerShell  :  $env:GOOGLE_API_KEY=\"YOUR_KEY\"\n"
            "  Linux/macOS :  export GOOGLE_API_KEY=YOUR_KEY\n"
            "\nThen re-run:  python agent.py\n"
        )
        sys.exit(1)

    # ── choose goal ──
    if "--stretch" in args:
        goal = "Can you tell me the price and warranty status of order A9999?"
        label = "STRETCH RUN — invalid order A9999"
    else:
        goal = (
            "I'm thinking of buying two more of order A1001. "
            "What would those two cost, and is the original still under warranty?"
        )
        label = "MAIN RUN — multi-step goal for A1001"

    # ── choose transcript file: main run → transcript.txt, stretch → transcript_stretch.txt ──
    if "--stretch" in args:
        transcript_path = HERE / "transcript_stretch.txt"
    else:
        transcript_path = HERE / "transcript.txt"
    tee = _Tee(transcript_path)
    sys.stdout = tee  # type: ignore[assignment]

    try:
        asyncio.run(run_agent(goal, label))
    finally:
        sys.stdout = tee._terminal
        tee.close()

    print(f"\n[Trace saved to {transcript_path}]")


if __name__ == "__main__":
    main()
