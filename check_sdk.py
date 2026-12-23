"""Tool check: get one answer on Haiku from the Claude Agent SDK."""
import asyncio
import sys

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

MODEL = "claude-haiku-5-5"


async def main() -> int:
    options = ClaudeAgentOptions(model=MODEL, tools=[], setting_sources=[],
                                 max_turns=1, max_budget_usd=0.05)
    result = None
    async for message in query(prompt="In one short sentence, greet a newcomer to an Old West town.",
                               options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None or result.is_error or result.subtype != "success":
        print(f"FAILED: {result}")
        return 1
    print(f"answer: {result.result}")
    print(f"models used: {', '.join(result.model_usage or {}) or 'not reported'}")
    print(f"time: {result.duration_ms} ms, cost: ${result.total_cost_usd or 0:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(asyncio.wait_for(main(), timeout=60)))
