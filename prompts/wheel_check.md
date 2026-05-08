# Wheel Check Prompt

Use this to review where each wheel position is in its cycle.

---

Check my wheel positions and tell me what to do next for each one.

1. Read `data/wheel_tracker.json`
2. For each position, tell me:
   - Where it is in the wheel cycle (waiting to sell a put / put is open / assigned and holding shares / covered call is open)
   - What the next action should be
   - If there's an open contract, when does it expire and what's the current P&L on it?

3. Is the overall wheel strategy working? How much total premium have I collected across all wheel positions?

4. Are there any positions that should exit the wheel? (e.g., stock moved too far against me, or I've changed my view)
