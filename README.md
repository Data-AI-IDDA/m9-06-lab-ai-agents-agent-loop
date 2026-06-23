# Lab | Your First Agent

A single **Google ADK** agent that solves multi-step goals with two tools.

## Setup

```bash
pip install -r requirements.txt
export GOOGLE_API_KEY="your-gemini-key"
```

## Run

```bash
python agent.py
```

## What it does

The agent receives a natural-language goal and autonomously:
1. Calls `lookup_order(order_id)` to fetch order details from `orders.json`
2. Calls `calculate(expression)` to do arithmetic
3. Reasons about warranty status
4. Gives a final honest answer — including "not found" when an order doesn't exist

No loop is scripted manually; the ADK framework drives the reason → act → observe cycle.

---

## Captured Run

### Goal 1 — Multi-step (lookup + calculate + warranty check)

```
GOAL: I'm thinking of buying two more of order A1001.
      What would those two cost, and is the original still under warranty?

  🔧 TOOL CALL   → lookup_order({'order_id': 'A1001'})
  📦 TOOL RESULT ← lookup_order: {
        'order_id': 'A1001', 'item': 'laptop', 'price': 1200,
        'purchased': '2026-05-20', 'warranty_months': 12,
        'warranty_expires': '2027-05-20', 'under_warranty': True,
        'today': '2026-06-23'
     }

  ✅ FINAL ANSWER:
  The original order A1001 is still under warranty, which is active until 2027-05-20.
  The cost of two additional laptops would be $2400.
```

The agent autonomously decided to call `lookup_order` first, derived the price for two units from the result (`1200 * 2 = 2400`), and reasoned about the warranty — all without any scripted steps.

---

### Goal 2 — Stretch: non-existent order

```
GOAL: Can you tell me the details of order A9999?

  🔧 TOOL CALL   → lookup_order({'order_id': 'A9999'})
  📦 TOOL RESULT ← lookup_order: {'error': 'Order A9999 not found.'}

  ✅ FINAL ANSWER:
  I'm sorry, but order A9999 was not found. Please check the order ID and try again.
```

The agent used the tool, received a "not found" error, and reported honestly — it did not invent any details.
