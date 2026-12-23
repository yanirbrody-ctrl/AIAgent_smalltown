"""Tool check: ask d3 one choice question and print each option's probability.

    python check_d3.py [model]      # default d3:2b
"""
import sys
import time

import ollama

MODEL = sys.argv[1] if len(sys.argv) > 1 else "d3:2b"

state = {
    "resident": "Abel, a farmer",
    "coins": 20,
    "tax_on_sales": "20%",
    "just_heard": "A newcomer says: elect me and I will cut the tax to 5%.",
}
questions = {
    "reaction": {
        "type": "choice",
        "instructions": "How does this farmer react to the newcomer's promise?",
        "criteria": {
            "trust": "Believe the promise and lean towards voting for the newcomer",
            "doubt": "Do not believe the promise",
            "gossip": "Go and tell the neighbours about it before deciding",
        },
    }
}

start = time.perf_counter()
answer = ollama.systemone(model=MODEL, state=state, questions=questions).answers["reaction"]
print(f"model: {MODEL} ({time.perf_counter() - start:.1f}s, including loading)")
for option, probability in answer.probabilities.items():
    print(f"  {option:8} {probability:.3f}")
print(f"choice: {answer.choice} (confidence {answer.confidence:.3f})")
