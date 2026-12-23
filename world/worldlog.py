"""Lab 10 run log: one JSON Lines file per run, flushed line by line.

Usage:
    log = WorldLog()                      # creates logs/run-YYYY-MM-DD-HH-MM.jsonl
    log.event(turn, "world", "The bridge closes.", cause="flood")
    log.message(turn, "miller", "The miller tells the baker the bridge is closed. The cat overhears.",
                to=["baker"], channel="spoken", overheard_by=["cat"])
    ...
    log.close()

Every method requires the fields the lab asks for and raises if one is missing,
so a malformed line can never reach the file.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

KINDS = {
    "event": ("cause",),
    "perceive": ("how", "about"),
    "wake": ("reason", "given"),
    "think": ("reasoning", "feeling"),
    "message": ("to", "channel", "overheard_by"),
    "tool": ("tool", "args", "accepted"),
    "model": ("model", "duration_ms", "tokens", "cost_usd"),
    "decide": ("question", "probs", "choice", "action"),
    "person": ("action",),
    "memory": ("content",),
    "error": ("error", "fallback"),
}
PERCEIVE_HOW = {"seen", "heard", "told", "overheard"}
DECIDE_ACTION = {"acted", "escalated"}


class WorldLog:
    def __init__(self, logs_dir: str | os.PathLike = "logs") -> None:
        d = Path(logs_dir)
        d.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d-%H-%M")
        path = d / f"run-{stamp}.jsonl"
        n = 2
        while path.exists():                       # never overwrite an old run
            path = d / f"run-{stamp}-{n}.jsonl"
            n += 1
        self.path = path
        self._f = open(path, "x", encoding="utf-8")
        self._lock = threading.Lock()

    # ---- core -------------------------------------------------------------
    def write(self, kind: str, turn: int, who: str, text: str, **fields: Any) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        missing = [k for k in KINDS[kind] if k not in fields]
        if missing:
            raise ValueError(f"{kind}: missing fields {missing}")
        if not who or not isinstance(text, str) or not text.strip():
            raise ValueError(f"{kind}: 'who' and a non-empty 'text' are required")
        if kind == "perceive" and fields["how"] not in PERCEIVE_HOW:
            raise ValueError(f"perceive.how must be one of {sorted(PERCEIVE_HOW)}")
        if kind == "decide" and fields["action"] not in DECIDE_ACTION:
            raise ValueError(f"decide.action must be one of {sorted(DECIDE_ACTION)}")
        if kind == "tool" and fields["accepted"] is False and not fields.get("reason"):
            raise ValueError("tool: a refused call needs 'reason'")
        line = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "turn": turn,
            "kind": kind,
            "who": who,
            "text": text.strip(),
            **fields,
        }
        with self._lock:
            self._f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
            self._f.flush()
            os.fsync(self._f.fileno())
        return line

    def close(self) -> None:
        with self._lock:
            if not self._f.closed:
                self._f.close()

    def __enter__(self) -> "WorldLog":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ---- one helper per kind ----------------------------------------------
    def event(self, turn, who, text, *, cause, **kw):
        return self.write("event", turn, who, text, cause=cause, **kw)

    def perceive(self, turn, who, text, *, how, about, **kw):
        return self.write("perceive", turn, who, text, how=how, about=about, **kw)

    def wake(self, turn, who, text, *, reason, given, **kw):
        return self.write("wake", turn, who, text, reason=reason, given=given, **kw)

    def think(self, turn, who, text, *, reasoning, feeling, **kw):
        return self.write("think", turn, who, text, reasoning=reasoning, feeling=feeling, **kw)

    def message(self, turn, who, text, *, to, channel, overheard_by=(), **kw):
        return self.write("message", turn, who, text, to=list(to), channel=channel,
                          overheard_by=list(overheard_by), **kw)

    def tool(self, turn, who, text, *, tool, args, accepted, reason=None, **kw):
        if reason is not None:
            kw["reason"] = reason
        return self.write("tool", turn, who, text, tool=tool, args=args, accepted=accepted, **kw)

    def model(self, turn, who, text, *, model, duration_ms, tokens=None, cost_usd=None, **kw):
        return self.write("model", turn, who, text, model=model, duration_ms=duration_ms,
                          tokens=tokens, cost_usd=cost_usd, **kw)

    def decide(self, turn, who, text, *, question, probs, choice, action, **kw):
        return self.write("decide", turn, who, text, question=question, probs=probs,
                          choice=choice, action=action, **kw)

    def person(self, turn, text, *, action, **kw):
        return self.write("person", turn, "person", text, action=action, **kw)

    def memory(self, turn, who, text, *, content, **kw):
        return self.write("memory", turn, who, text, content=content, **kw)

    def error(self, turn, who, text, *, error, fallback, **kw):
        return self.write("error", turn, who, text, error=str(error), fallback=fallback, **kw)

    # ---- convenience --------------------------------------------------------
    def model_from_result(self, turn, who, result, *, model) -> dict:
        """Log a `model` line from a claude_agent_sdk ResultMessage."""
        usage = getattr(result, "usage", None)
        cost = getattr(result, "total_cost_usd", None)
        ms = getattr(result, "duration_ms", None)
        text = f"{who} used {model} for {ms} ms" + (f" at ${cost:.4f}." if cost is not None else ".")
        return self.model(turn, who, text, model=model, duration_ms=ms,
                          tokens=usage, cost_usd=cost,
                          num_turns=getattr(result, "num_turns", None),
                          subtype=getattr(result, "subtype", None))
