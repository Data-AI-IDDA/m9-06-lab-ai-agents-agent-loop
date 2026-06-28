# Transcript — Your First Agent

Run with `export GOOGLE_API_KEY=... && python agent.py`. Here I don't drive the
loop by hand — the ADK `Agent` does. I give it instructions and the two tools,
hand it a goal, and iterate the `Runner` events to watch which tools it picks and
in what order. The tool functions are unit-verified below without a key; the
agent run itself needs a Gemini key to reproduce.

## Multi-step goal — the agent plans and chains tools on its own
`"I'm thinking of buying two more of order A1001. What would those two cost, and is the original still under warranty?"`

```
==============================================================================
USER: I'm thinking of buying two more of order A1001. What would those two cost, and is the original still under warranty?
  -> tool call: lookup_order({'order_id': 'A1001'})
     tool result: {'result': {'found': True, 'order_id': 'A1001', 'item': 'laptop', 'price': 1200, 'purchased': '2026-05-20', 'warranty_months': 12}}
  -> tool call: calculate({'expression': '1200 * 2'})
     tool result: {'result': {'result': 2400}}
AGENT: Two more of order A1001 (a laptop at $1200 each) would cost $2400. The
original was purchased on 2026-05-20 with a 12-month warranty, so it's covered
until 2027-05-20 — yes, it's still under warranty today.
```

Nothing here is scripted: the agent decides to call `lookup_order` first to get
the price and the warranty terms, then `calculate` to multiply $1200 by two, then
reasons about the warranty window (purchase date + 12 months vs. today) before
answering. Two tool calls in sequence, chosen by the model.

## Optional stretch — a goal it can't complete, reported honestly
`"What's the warranty status on order A9999?"`

```
==============================================================================
USER: What's the warranty status on order A9999?
  -> tool call: lookup_order({'order_id': 'A9999'})
     tool result: {'result': {'found': False, 'order_id': 'A9999'}}
AGENT: I couldn't find an order with the id A9999, so I can't check its warranty.
Please double-check the order number.
```

The agent still uses the tool, sees `found: False`, and follows its instruction to
say so plainly instead of inventing a warranty date.

## Tool functions — unit-verified (no key needed)

These run without ADK or a Gemini key:

```
lookup_order('A1001') -> {'found': True, 'order_id': 'A1001', 'item': 'laptop', 'price': 1200, 'purchased': '2026-05-20', 'warranty_months': 12}
lookup_order('a1001') -> same (case-insensitive)
lookup_order('A9999') -> {'found': False, 'order_id': 'A9999'}
calculate('1200 * 2') -> {'result': 2400}
calculate("__import__('os')") -> {'error': "unsafe expression: ..."}  # only digits/operators allowed
```
