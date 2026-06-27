![logo_ironhack_blue 7](https://user-images.githubusercontent.com/23629340/40541063-a07a0a8a-601a-11e8-91b5-2f13e4e6b441.png)

# Lab | Your First Agent

## Overview

You've built the tool-call loop by hand. Now you hand the wheel to the model. In this lab you build a single **agent** with **Google ADK**: you give it instructions, a couple of tools, and a goal — and it runs the **reason → act → observe** loop *on its own*, deciding which tools to call and when it's done. Your job shifts from driving the loop to **designing** the agent and then watching it work.

The goal you set needs more than one step, so you'll see the agent plan and chain tool calls without you scripting them.

## Learning Goals

- Define an ADK agent with instructions, tools, and a session
- Hand the agent a multi-step goal and let it run the loop itself
- Read the agent's trace — its reasoning and tool calls — to see how it got there

## Setup

Fork, clone, branch. Reuse your Gemini key; ADK uses `GOOGLE_API_KEY`.

```bash
pip install -r requirements.txt
export GOOGLE_API_KEY="your-free-gemini-key"
```

> Keep tasks small — the free tier has rate limits, and an agent makes several model calls per run.

You're given `orders.json` again. (ADK is comfortable as a plain script, but a notebook works too.)

> **No starter code — you build it from scratch.** There's no template in this repo; create your own working file(s) and write the code yourself. This close to the end of the bootcamp, scaffolding your own project is part of the exercise.

## Your Task

**Build one ADK agent that solves a multi-step goal with its tools.**

1. Define **two tools** the agent can use:
   - `lookup_order(order_id)` — returns item, price, purchase date, warranty months from `orders.json`.
   - `calculate(expression)` — evaluates simple arithmetic.
2. Create a single ADK agent with:
   - **instructions** describing its job (a helpful orders assistant), when to use each tool, and an instruction to say so clearly if it can't find an order,
   - the **two tools**,
   - a **session** to hold the run.
3. Give it a goal that needs **multiple steps**, for example:
   > *"I'm thinking of buying two more of order A1001. What would those two cost, and is the original still under warranty?"*

   The agent should look up the order, calculate the cost of two, reason about the warranty, and answer — all on its own.
4. **Capture the trace**: show the agent's tool calls and reasoning steps, not just the final answer. The point is to *see the loop run itself*.

### Optional stretch

Give the agent a goal it **can't** complete (ask about order `A9999`). Confirm it uses the tool, gets "not found", and reports honestly rather than inventing an answer — your instructions should have prepared it for this.

## Submission

Commit your agent code and a captured run (trace + final answer) for the multi-step goal. Open a PR and paste the link.

## Quality Bar

- A single ADK agent with clear instructions, two tools, and a session
- The multi-step goal is solved by the agent's **own** tool choices, not a script you wrote
- The submitted run shows the agent's tool calls / reasoning, not just the answer
- No API key is committed

---

## Implementation

### What was implemented

A single file `agent.py` that:

- Defines `lookup_order(order_id)` — reads `orders.json` relative to the script, returns structured order data or a clear error dict.
- Defines `calculate(expression)` — safe AST-based evaluator; rejects function calls, attribute access, comprehensions, and dangerous constructs; handles division by zero.
- Creates one Google ADK `Agent` with both tools and clear instructions.
- Runs the agent asynchronously via `Runner` + `InMemorySessionService`.
- Prints a labelled trace: `[USER GOAL]`, `[TOOL CALL]`, `[TOOL RESULT]`, `[AGENT MESSAGE]`, `[FINAL ANSWER]`.
- Tees main run output to `transcript.txt`; stretch run output to `transcript_stretch.txt` — so the required trace is never overwritten.

### File descriptions

| File | Purpose |
|---|---|
| `agent.py` | Complete agent implementation |
| `orders.json` | Order data (provided, not modified) |
| `requirements.txt` | `google-adk` dependency |
| `transcript.txt` | Main agent run trace (generated on live run) |
| `transcript_stretch.txt` | Optional stretch run trace (generated with `--stretch`) |
| `.gitignore` | Excludes secrets, venvs, and caches |
| `README.md` | This file |

### Architecture

```
User goal (string)
  → ADK Runner  (manages the session and event loop)
    → Agent (Gemini model + instructions + tools)
      → model decides: call lookup_order("A1001")
        → tool result returned to session
      → model decides: call calculate("1200 * 2")
        → tool result returned to session
      → model reasons about warranty expiry
      → Final Answer emitted
```

### Workflow vs Agent

A **workflow** is a fixed sequence of Python calls scripted by the programmer.  
An **agent** receives a goal, instructions, and tools — then independently runs the  
**reason → act → observe** loop: it decides which tools to call, inspects results,  
and stops when it has a complete answer.

---

### Environment setup

#### Windows Command Prompt

```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
set GOOGLE_API_KEY=YOUR_KEY
python agent.py
```

#### PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:GOOGLE_API_KEY="YOUR_KEY"
python agent.py
```

#### Linux / macOS

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export GOOGLE_API_KEY=YOUR_KEY
python agent.py
```

---

### Offline verification (no API key needed)

```cmd
python agent.py --offline-test
```

Tests all tool edge cases (12 checks). No network or API key required.

### Optional stretch run

```cmd
python agent.py --stretch
```

The agent looks up A9999, gets a "not found" error from the tool, and honestly reports it cannot find the order.

### Use a different Gemini model

Default model: `gemini-3.5-flash`

**Windows CMD:**
```cmd
set GEMINI_MODEL=gemini-3.5-flash
python agent.py
```

**PowerShell:**
```powershell
$env:GEMINI_MODEL="gemini-3.5-flash"
python agent.py
```

---

### Remove the API key from the current terminal session

**Windows Command Prompt:**
```cmd
set GOOGLE_API_KEY=
```

**PowerShell:**
```powershell
Remove-Item Env:GOOGLE_API_KEY
```

These commands remove the variable from the **current terminal session only**. They do not affect other windows or permanent environment settings.
