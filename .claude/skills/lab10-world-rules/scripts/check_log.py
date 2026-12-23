"""Check a Lab 10 run log against the handout's log contract.

    python check_log.py logs/run-2026-12-01-14-10.jsonl
    python check_log.py logs/run-....jsonl --story          # print the run as a story
    python check_log.py logs/run-....jsonl --allow-missing wake,think,model,decide,memory
    python check_log.py --runs logs                          # Phase 1: >=2 runs, all pass
    python check_log.py logs/run-....jsonl --strict          # pairing problems fail too

Exit code 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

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
BASE = ("time", "turn", "kind", "who", "text")
NAME_RE = re.compile(r"^run-\d{4}-\d{2}-\d{2}-\d{2}-\d{2}(-\d+)?\.jsonl$")
TIME_RE = re.compile(r"^\d{2}:\d{2}:\d{2}")


def check_file(path: Path, allow_missing: set[str], strict: bool) -> tuple[list[str], list[str], list[dict]]:
    fails: list[str] = []
    warns: list[str] = []
    rows: list[dict] = []

    if not NAME_RE.match(path.name):
        fails.append(f"file name {path.name!r} is not run-YYYY-MM-DD-HH-MM.jsonl")
    if path.parent.name != "logs":
        warns.append(f"file is not inside a 'logs/' folder ({path.parent})")

    raw = path.read_text(encoding="utf-8").splitlines()
    if not raw:
        fails.append("log is empty")
        return fails, warns, rows

    for n, line in enumerate(raw, 1):
        if not line.strip():
            warns.append(f"line {n}: blank line")
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            fails.append(f"line {n}: not valid JSON ({e.msg})")
            continue
        if not isinstance(row, dict):
            fails.append(f"line {n}: not a JSON object")
            continue
        row["_n"] = n
        rows.append(row)

        for k in BASE:
            if k not in row:
                fails.append(f"line {n}: missing '{k}'")
        kind = row.get("kind")
        if kind not in KINDS:
            fails.append(f"line {n}: unknown kind {kind!r}")
            continue
        for k in KINDS[kind]:
            if k not in row:
                fails.append(f"line {n} ({kind}): missing '{k}'")
        if not isinstance(row.get("turn"), int):
            fails.append(f"line {n}: 'turn' must be an integer world clock")
        if not isinstance(row.get("time"), str) or not TIME_RE.match(row.get("time", "")):
            warns.append(f"line {n}: 'time' should look like HH:MM:SS")
        text = row.get("text")
        if not isinstance(text, str) or not text.strip():
            fails.append(f"line {n}: 'text' must be a non-empty sentence")
        elif len(text) > 240:
            warns.append(f"line {n}: 'text' is long; keep it one short readable sentence, details in fields")
        if not isinstance(row.get("who"), str) or not row.get("who"):
            fails.append(f"line {n}: 'who' must name an inhabitant, 'person' or 'world'")

        if kind == "perceive" and row.get("how") not in {"seen", "heard", "told", "overheard"}:
            fails.append(f"line {n}: perceive.how must be seen/heard/told/overheard")
        if kind == "decide":
            if row.get("action") not in {"acted", "escalated"}:
                fails.append(f"line {n}: decide.action must be acted/escalated")
            probs = row.get("probs")
            if not isinstance(probs, dict) or not probs:
                fails.append(f"line {n}: decide.probs must map every option to a probability")
            elif not 0.97 <= sum(float(v) for v in probs.values()) <= 1.03:
                warns.append(f"line {n}: decide.probs sum to {sum(float(v) for v in probs.values()):.2f}, not 1")
        if kind == "tool":
            if not isinstance(row.get("accepted"), bool):
                fails.append(f"line {n}: tool.accepted must be true/false")
            elif row["accepted"] is False and not row.get("reason"):
                fails.append(f"line {n}: refused tool call needs 'reason'")
        if kind == "message":
            for k in ("to", "overheard_by"):
                if not isinstance(row.get(k), list):
                    fails.append(f"line {n}: message.{k} must be a list")
        if kind == "person" and row.get("who") != "person":
            warns.append(f"line {n}: person line should have who='person'")

    # ---- coverage -----------------------------------------------------------
    seen = {r.get("kind") for r in rows}
    for k in KINDS:
        if k not in seen and k not in allow_missing:
            fails.append(f"kind '{k}' never appears in this run")
    if not any(r.get("kind") == "tool" and r.get("who") not in ("world", "person") for r in rows) \
            and "tool" not in allow_missing:
        fails.append("no inhabitant ever acted through a tool")

    turns = [r["turn"] for r in rows if isinstance(r.get("turn"), int)]
    back = sum(1 for a, b in zip(turns, turns[1:]) if b < a - 1)
    if back:
        warns.append(f"turn goes backwards {back} time(s); log results with the turn they apply to")

    # ---- pairing (story completeness) ----------------------------------------
    pair: list[str] = []
    for i, r in enumerate(rows):
        later = rows[i + 1:]
        k, who, n = r.get("kind"), r.get("who"), r["_n"]
        if k == "message":
            for ear in r.get("overheard_by") or []:
                if not any(x.get("kind") == "perceive" and x.get("who") == ear and x.get("how") == "overheard"
                           for x in later):
                    pair.append(f"line {n}: {ear} overheard but has no 'perceive' (how=overheard)")
            for dst in r.get("to") or []:
                if dst in ("all", "everyone", "board"):
                    continue
                if not any(x.get("kind") == "perceive" and x.get("who") == dst for x in later):
                    pair.append(f"line {n}: recipient {dst} has no 'perceive'")
        if k == "wake":
            if not any(x.get("kind") == "model" and x.get("who") == who for x in later):
                pair.append(f"line {n}: {who} woke but no 'model' line follows")
            if not any(x.get("kind") in ("think", "error") and x.get("who") == who for x in later):
                pair.append(f"line {n}: {who} woke but no 'think' or 'error' follows")
        if k == "decide" and r.get("action") == "escalated":
            if not any(x.get("kind") == "model" and x.get("who") == who for x in later):
                pair.append(f"line {n}: {who} escalated but no 'model' line for the escalation")
    (fails if strict else warns).extend(pair)
    return fails, warns, rows


def story(rows: list[dict]) -> None:
    for r in rows:
        print(f"[t{r.get('turn')}] {r.get('kind', '?'):8} {r.get('who', '?'):12} {r.get('text', '')}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", nargs="?", help="a run-*.jsonl file")
    ap.add_argument("--runs", help="a logs/ folder: require >=2 runs and check each")
    ap.add_argument("--allow-missing", default="", help="comma list of kinds allowed to be absent")
    ap.add_argument("--strict", action="store_true", help="pairing problems fail instead of warn")
    ap.add_argument("--story", action="store_true", help="print the run as a story")
    a = ap.parse_args()
    allow = {k.strip() for k in a.allow_missing.split(",") if k.strip()}

    files: list[Path]
    if a.runs:
        files = sorted(Path(a.runs).glob("run-*.jsonl"))
        if len(files) < 2:
            print(f"FAIL: {len(files)} run file(s) in {a.runs}; Phase 1 needs at least 2 kept runs")
            return 1
    elif a.log:
        files = [Path(a.log)]
    else:
        ap.error("give a log file or --runs <dir>")

    ok = True
    for f in files:
        fails, warns, rows = check_file(f, allow, a.strict)
        kinds = {}
        for r in rows:
            kinds[r.get("kind")] = kinds.get(r.get("kind"), 0) + 1
        print(f"== {f}  ({len(rows)} lines)")
        print("   kinds: " + ", ".join(f"{k}={kinds.get(k, 0)}" for k in KINDS))
        for w in warns:
            print("   WARN " + w)
        for x in fails:
            print("   FAIL " + x)
        print("   " + ("PASS" if not fails else f"FAIL ({len(fails)})"))
        if a.story:
            story(rows)
        ok = ok and not fails
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
