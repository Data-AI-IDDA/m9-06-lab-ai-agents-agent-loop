"""orders_assistant — a single Google ADK agent that solves a multi-step goal.

The agent is given two tools (`lookup_order` and `calculate`) and a goal, and it
runs the reason -> act -> observe loop on its own: it decides which tool to call,
when, and with what arguments. This script never calls the tools directly on the
main execution path — the model drives the loop.

Usage:
    python agent.py                 # required default live scenario, writes agent_trace.md
    python agent.py --goal "..."    # custom live goal (prints trace to stdout)
    python agent.py --not-found     # optional A9999 "not found" live scenario
    python agent.py --self-test     # offline tests only (no Gemini, no API key)

The captured trace records *observable* ADK events and tool interactions
(text, function calls, function responses, final answer). It does NOT reveal any
private hidden chain-of-thought — that is not exposed by the API and is not
fabricated here.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import sys
from datetime import date
from pathlib import Path

# Resolve data files relative to this script, never the terminal CWD.
BASE_DIR = Path(__file__).resolve().parent
ORDERS_PATH = BASE_DIR / "orders.json"
TRACE_PATH = BASE_DIR / "agent_trace.md"

# Safe-arithmetic guard rails.
MAX_EXPRESSION_LENGTH = 200
MAX_EXPONENT = 100


# --------------------------------------------------------------------------- #
# Tools (plain Python functions the agent may call)                            #
# --------------------------------------------------------------------------- #
def lookup_order(order_id: str) -> dict:
    """Look up a single order by its ID in the local orders database.

    Use this before stating any order details. Order data is read from
    orders.json and is the only source of truth — never invent order
    information.

    Args:
        order_id: The order identifier to look up, e.g. "A1001". Leading and
            trailing whitespace is ignored and matching is case-insensitive.

    Returns:
        On success: {"status": "found", "order_id", "item", "price",
        "purchased", "warranty_months"}.
        If the order is absent: {"status": "not_found", "order_id"}.
        On a data problem: {"status": "error", "error"} with a readable message.
    """
    normalized = str(order_id).strip().upper()
    if not normalized:
        return {"status": "error", "error": "No order_id was provided."}

    try:
        raw = ORDERS_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"status": "error", "error": f"Orders file not found at {ORDERS_PATH.name}."}
    except OSError as exc:
        return {"status": "error", "error": f"Could not read orders file: {exc}"}

    try:
        orders = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {"status": "error", "error": f"Orders file is not valid JSON: {exc}"}

    if not isinstance(orders, dict):
        return {"status": "error", "error": "Orders file must contain a JSON object."}

    record = orders.get(normalized)
    if record is None:
        return {"status": "not_found", "order_id": normalized}

    if not isinstance(record, dict):
        return {"status": "error", "error": f"Order {normalized} has an invalid record."}

    try:
        return {
            "status": "found",
            "order_id": normalized,
            "item": record["item"],
            "price": record["price"],
            "purchased": record["purchased"],
            "warranty_months": record["warranty_months"],
        }
    except KeyError as exc:
        return {"status": "error", "error": f"Order {normalized} is missing field {exc}."}


# AST node types allowed in the safe arithmetic evaluator.
_ALLOWED_BINOPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: lambda a, b: a ** b,
}
_ALLOWED_UNARYOPS = {
    ast.UAdd: lambda a: +a,
    ast.USub: lambda a: -a,
}


def _eval_node(node: ast.AST) -> float | int:
    """Recursively evaluate a whitelisted arithmetic AST node."""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)

    if isinstance(node, ast.Constant):
        # Reject booleans, strings, None, etc. — numbers only.
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("Only numeric constants are allowed.")
        return node.value

    if isinstance(node, ast.BinOp):
        op = _ALLOWED_BINOPS.get(type(node.op))
        if op is None:
            raise ValueError("Unsupported operator.")
        if isinstance(node.op, ast.Pow):
            exponent = _eval_node(node.right)
            if abs(exponent) > MAX_EXPONENT:
                raise ValueError(f"Exponent too large (max {MAX_EXPONENT}).")
        return op(_eval_node(node.left), _eval_node(node.right))

    if isinstance(node, ast.UnaryOp):
        op = _ALLOWED_UNARYOPS.get(type(node.op))
        if op is None:
            raise ValueError("Unsupported unary operator.")
        return op(_eval_node(node.operand))

    raise ValueError("Unsupported expression syntax.")


def calculate(expression: str) -> dict:
    """Evaluate a simple numeric arithmetic expression safely.

    Use this for any requested arithmetic, even when it seems easy. Supports
    numbers, parentheses, and + - * / // % ** with unary +/-. Names, function
    calls, attributes, strings, booleans and containers are rejected. This does
    not use eval/exec — it parses with the ast module.

    Args:
        expression: The arithmetic expression to evaluate, e.g. "1200 * 2".

    Returns:
        On success: {"status": "ok", "expression", "result"}.
        On failure: {"status": "error", "expression", "error"} with a readable
        message.
    """
    expr = str(expression).strip()
    if not expr:
        return {"status": "error", "expression": expression, "error": "Empty expression."}
    if len(expr) > MAX_EXPRESSION_LENGTH:
        return {
            "status": "error",
            "expression": expr,
            "error": f"Expression too long (max {MAX_EXPRESSION_LENGTH} characters).",
        }

    try:
        tree = ast.parse(expr, mode="eval")
        result = _eval_node(tree)
    except ZeroDivisionError:
        return {"status": "error", "expression": expr, "error": "Division by zero."}
    except (ValueError, SyntaxError, TypeError) as exc:
        return {"status": "error", "expression": expr, "error": f"Invalid expression: {exc}"}

    return {"status": "ok", "expression": expr, "result": result}


# --------------------------------------------------------------------------- #
# Agent construction                                                           #
# --------------------------------------------------------------------------- #
DEFAULT_MODEL = "gemini-3.5-flash"
APP_NAME = "orders_assistant_app"
USER_ID = "lab_user"
SESSION_ID = "lab_session"

DEFAULT_GOAL = (
    "I'm thinking of buying two more of order A1001. "
    "What would those two cost, and is the original still under warranty?"
)


def build_instruction() -> str:
    """Build the agent instruction, injecting today's local date at runtime."""
    today = date.today().isoformat()
    return (
        "You are a helpful orders assistant.\n"
        f"Today's local date is {today}. Use this date when reasoning about warranty.\n\n"
        "Rules:\n"
        "- Always call lookup_order before stating any details about an order. "
        "Never invent order data.\n"
        "- Always use the calculate tool for any arithmetic the user requests, "
        "even when it is easy.\n"
        "- To decide warranty status, add warranty_months to the purchased date "
        "and compare against today's date above.\n"
        "- If lookup_order returns a not_found status, clearly tell the user the "
        "order cannot be found and stop making any claims about that order.\n"
        "- If a tool returns an error status, explain the problem instead of "
        "guessing.\n"
        "- Give a concise final answer. You may briefly summarize the observable "
        "actions you took, but do not claim to reveal any private hidden "
        "chain-of-thought."
    )


def build_agent():
    """Create the single ADK agent with its two tools.

    ADK is imported lazily so that offline self-tests and py_compile work
    without google-adk installed.
    """
    from google.adk.agents import Agent

    model = os.environ.get("ADK_MODEL", DEFAULT_MODEL)
    return Agent(
        name="orders_assistant",
        model=model,
        instruction=build_instruction(),
        tools=[lookup_order, calculate],
    )


# --------------------------------------------------------------------------- #
# Live run + observable trace capture                                          #
# --------------------------------------------------------------------------- #
def _part_text(part) -> str | None:
    """Best-effort extraction of plain text from an event content part.

    Small compatibility shim for differences between ADK/genai versions.
    Uses only public attributes.
    """
    text = getattr(part, "text", None)
    if isinstance(text, str) and text.strip():
        return text
    return None


async def run_live(goal: str, write_trace: bool) -> str:
    """Run the agent against `goal`, print an observable trace, return final text.

    The model decides when to call lookup_order / calculate — they are never
    called directly here.
    """
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    agent = build_agent()
    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=SESSION_ID
    )
    runner = Runner(agent=agent, app_name=APP_NAME, session_service=session_service)

    lines: list[str] = []

    def emit(text: str = "") -> None:
        print(text)
        lines.append(text)

    emit("# Agent Trace — orders_assistant")
    emit()
    emit(
        "This file records the **observable** ADK event stream: agent text, "
        "tool/function calls with their actual arguments, tool/function "
        "responses with their actual returned values, and the final answer. "
        "It does **not** contain any private hidden chain-of-thought — that is "
        "not exposed by the API and is not fabricated here."
    )
    emit()
    emit(f"- **App:** `{APP_NAME}`")
    emit(f"- **User:** `{USER_ID}`")
    emit(f"- **Session:** `{SESSION_ID}`")
    emit(f"- **Model:** `{os.environ.get('ADK_MODEL', DEFAULT_MODEL)}`")
    emit(f"- **Local date:** `{date.today().isoformat()}`")
    emit()
    emit("## User goal")
    emit()
    emit(f"> {goal}")
    emit()
    emit("## Observable event stream")
    emit()

    content = types.Content(role="user", parts=[types.Part(text=goal)])
    final_text = ""

    async for event in runner.run_async(
        user_id=USER_ID, session_id=SESSION_ID, new_message=content
    ):
        author = getattr(event, "author", "agent")

        for call in event.get_function_calls():
            emit(f"- **Tool call** by `{author}`: `{call.name}` args=`{dict(call.args or {})}`")

        for resp in event.get_function_responses():
            emit(f"- **Tool response** for `{resp.name}`: `{resp.response}`")

        # Agent text (intermediate or final).
        content_obj = getattr(event, "content", None)
        parts = getattr(content_obj, "parts", None) or []
        for part in parts:
            text = _part_text(part)
            if text:
                emit(f"- **Agent text** (`{author}`): {text.strip()}")

        if event.is_final_response():
            content_obj = getattr(event, "content", None)
            parts = getattr(content_obj, "parts", None) or []
            for part in parts:
                text = _part_text(part)
                if text:
                    final_text = text.strip()

    emit()
    emit("## Final answer")
    emit()
    emit(final_text if final_text else "_(no final text returned)_")

    if write_trace and final_text:
        TRACE_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n[trace written to {TRACE_PATH.name}]")

    return final_text


def require_api_key() -> None:
    """Exit with a concise instruction if GOOGLE_API_KEY is not set."""
    if not os.environ.get("GOOGLE_API_KEY"):
        print(
            "GOOGLE_API_KEY is not set. Set it before running the live agent, e.g.:\n"
            '  export GOOGLE_API_KEY="your-free-gemini-key"   (PowerShell: '
            '$env:GOOGLE_API_KEY="your-free-gemini-key")',
            file=sys.stderr,
        )
        sys.exit(2)


def live_main(goal: str, write_trace: bool) -> int:
    """Validate environment and run the live agent, handling expected errors."""
    require_api_key()
    import asyncio

    try:
        asyncio.run(run_live(goal, write_trace))
    except ImportError as exc:
        print(
            f"google-adk is not installed: {exc}\nInstall it with: "
            "pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 2
    except Exception as exc:  # noqa: BLE001 — surface a readable message for API/config errors
        print(f"Live run failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


# --------------------------------------------------------------------------- #
# Offline self-test (no Gemini, no API key)                                    #
# --------------------------------------------------------------------------- #
def self_test() -> int:
    """Run offline checks on the two tools. Returns 0 on success, 1 on failure."""
    failures: list[str] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        if condition:
            print(f"  PASS  {name}")
        else:
            print(f"  FAIL  {name} {detail}")
            failures.append(name)

    print("Running offline self-test...")

    a1001 = lookup_order("  a1001  ")  # exercise whitespace + casing normalization
    check(
        "A1001 lookup returns real data",
        a1001
        == {
            "status": "found",
            "order_id": "A1001",
            "item": "laptop",
            "price": 1200,
            "purchased": "2026-05-20",
            "warranty_months": 12,
        },
        detail=str(a1001),
    )

    a9999 = lookup_order("A9999")
    check(
        "A9999 returns not_found",
        a9999 == {"status": "not_found", "order_id": "A9999"},
        detail=str(a9999),
    )

    mult = calculate("1200 * 2")
    check("calculate('1200 * 2') == 2400", mult.get("result") == 2400, detail=str(mult))

    paren = calculate("(2 + 3) * 4")
    check("parentheses work: (2 + 3) * 4 == 20", paren.get("result") == 20, detail=str(paren))

    unary = calculate("-5 + +3")
    check("unary arithmetic: -5 + +3 == -2", unary.get("result") == -2, detail=str(unary))

    power = calculate("2 ** 5")
    check("exponent works: 2 ** 5 == 32", power.get("result") == 32, detail=str(power))

    div0 = calculate("1 / 0")
    check(
        "division by zero -> readable error",
        div0.get("status") == "error" and "zero" in div0.get("error", "").lower(),
        detail=str(div0),
    )

    unsafe_import = calculate('__import__("os")')
    check(
        "unsafe __import__(...) rejected",
        unsafe_import.get("status") == "error",
        detail=str(unsafe_import),
    )

    unsafe_call = calculate("len([1, 2, 3])")
    check(
        "function calls rejected",
        unsafe_call.get("status") == "error",
        detail=str(unsafe_call),
    )

    unsafe_name = calculate("x + 1")
    check("bare names rejected", unsafe_name.get("status") == "error", detail=str(unsafe_name))

    big_exp = calculate("10 ** 9999")
    check(
        "oversized exponent rejected",
        big_exp.get("status") == "error",
        detail=str(big_exp),
    )

    if failures:
        print(f"\nSELF-TEST FAILED: {len(failures)} check(s) failed.")
        return 1
    print("\nSELF-TEST PASSED: all checks succeeded.")
    return 0


# --------------------------------------------------------------------------- #
# CLI                                                                          #
# --------------------------------------------------------------------------- #
def main() -> int:
    parser = argparse.ArgumentParser(description="orders_assistant ADK agent")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--goal", type=str, help="Run a custom live goal.")
    group.add_argument(
        "--not-found",
        action="store_true",
        help="Run the optional A9999 not-found scenario.",
    )
    group.add_argument(
        "--self-test",
        action="store_true",
        help="Run offline tests only (no Gemini, no API key).",
    )
    args = parser.parse_args()

    if args.self_test:
        return self_test()

    if args.not_found:
        goal = "Is order A9999 still under warranty, and what did it cost?"
        return live_main(goal, write_trace=False)

    if args.goal:
        return live_main(args.goal, write_trace=False)

    # Default required scenario: writes agent_trace.md on success.
    return live_main(DEFAULT_GOAL, write_trace=True)


if __name__ == "__main__":
    sys.exit(main())
