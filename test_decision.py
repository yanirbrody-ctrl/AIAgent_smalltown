"""Small check that d3 can make a discrete choice for a simulated agent."""
import time

import ollama

MODEL = "d3:2b"

state = {
    "agent": "trader_1",
    "energy": 15,
    "food": 0,
    "coins": 12,
    "nearby": ["food market", "forest"],
}

questions = {
    "action": {
        "type": "choice",
        "instructions": "What should this agent do next to stay alive?",
        "criteria": {
            "buy_food": "Spend coins on food at the market",
            "explore": "Walk into the forest, which costs energy",
            "wait": "Do nothing this turn",
        },
    }
}

# The first call includes loading the model; the second shows normal speed.
for label in ("first call (includes loading)", "second call"):
    start = time.perf_counter()
    response = ollama.systemone(model=MODEL, state=state, questions=questions)
    elapsed = time.perf_counter() - start
    answer = response.answers["action"]
    print(f"{label}: {elapsed:.2f}s")
    print(f"  choice: {answer.choice}")
    print(f"  probabilities: {dict(answer.probabilities)}")
    print(f"  confidence: {answer.confidence:.3f}")
