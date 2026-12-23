"""Run Smalltown and take part in it as the newcomer.

    python3 -m world                          # until you type quit
    python3 -m world --turns 48 --tick 1      # two days, one second per hour
    python3 -m world --storm-at 5             # force a dust storm at turn 5

The terminal shows only what the newcomer perceives. The whole town is in the log.
"""
from __future__ import annotations

import argparse
import asyncio
import random
import sys
import threading
from pathlib import Path

from .inhabitants import FARM, HALL, PERSON, PLACES, ROUTINES, SALOON, SQUARE, display
from .state import World, cap, short
from .worldlog import WorldLog

LOGS = Path(__file__).resolve().parent.parent / "logs"
PLACE_WORDS = {"square": SQUARE, "town square": SQUARE, "board": SQUARE, "saloon": SALOON,
               "farm": FARM, "market": FARM, "farm/market": FARM, "hall": HALL, "town hall": HALL}
HELP = """Commands:
  look                 see who is here (and the board, at the square)
  go PLACE             square, saloon, farm, hall
  say TEXT             speak to everyone here
  tell NAME TEXT       speak to one person; others here overhear
  post TEXT            pin a notice to the board (only at the square)
  help, quit"""


def handle(world: World, line: str) -> bool:
    """Carry out one line typed by the person. Returns False when they quit."""
    command, _, rest = line.strip().partition(" ")
    command, rest = command.lower(), rest.strip()
    refusal, run, target = None, None, None

    if command in ("look", "help", "quit"):
        if command == "look":
            run = lambda: world.look(PERSON)
        elif command == "help":
            run = lambda: print(HELP, flush=True)
    elif command == "go":
        words = [w for w in rest.lower().split() if w not in ("to", "the")]
        target = PLACE_WORDS.get(" ".join(words))
        if target is None:
            refusal = f"there is no such place; try one of: {', '.join(PLACES)}"
        else:
            refusal = world.move_refusal(PERSON, target)
            run = lambda: world.move(PERSON, target, cause="the person chose to go")
    elif command in ("say", "post") and rest:
        if command == "post" and world.people[PERSON].place != SQUARE:
            refusal = f"the notice board is at the {SQUARE}"
        run = lambda: (world.speak if command == "say" else world.post)(PERSON, rest)
    elif command == "tell":
        name, _, text = rest.partition(" ")
        target = next((n for n in ROUTINES if n.lower() == name.lower().rstrip(":,")), None)
        text = text.strip()
        if target is None:
            refusal = f"nobody here goes by that name; try one of: {', '.join(ROUTINES)}"
        elif not text:
            refusal = "there is nothing to say"
        elif target not in world.others_at(world.people[PERSON].place, PERSON):
            refusal = f"{display(target)} is not here"

        def run() -> None:
            world.speak(PERSON, text, to=target)
            world.answer(target, to=PERSON)
    else:
        refusal = "that is not a complete command; type help"

    extra = {"reason": refusal} if refusal else {}
    summary = f"The newcomer enters \"{short(line.strip())}\""
    world.log.person(world.turn, summary + (f", but {refusal}." if refusal else "."),
                     action=command, input=line.strip(), accepted=refusal is None, **extra)
    if refusal:
        print(f"  {cap(refusal)}.", flush=True)
    elif run:
        run()
    return command != "quit"


def read_stdin(loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
    """Runs in its own thread, so waiting for the person never stops the world."""
    def put(item: str | None) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:      # the world has already ended
            pass
    for line in sys.stdin:
        put(line)
    put(None)


async def live(world: World, *, tick_seconds: float, turns: int) -> str:
    """Tick on a fixed beat; between beats, act on input the moment it arrives."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    threading.Thread(target=read_stdin, args=(loop, queue), daemon=True).start()
    next_tick = loop.time() + tick_seconds
    while True:
        wait = next_tick - loop.time()
        if wait > 0:
            try:
                line = await asyncio.wait_for(queue.get(), wait)
            except asyncio.TimeoutError:
                continue
            if line is None:
                if not turns:
                    return "the person's input closed"
            elif line.strip():
                try:
                    if not handle(world, line):
                        return "the person quit"
                except Exception as e:
                    world.log.error(world.turn, PERSON, "The newcomer's action failed.",
                                    error=repr(e), fallback="the action is dropped and the world goes on")
                    print("  Something went wrong with that; the world goes on.", flush=True)
            continue
        if turns and world.turn >= turns:
            return f"{turns} turns are over"
        world.tick()
        print(f"[{world.clock}] {world.people[PERSON].place}"
              + (" (dust storm)" if world.storm_left else ""), flush=True)
        next_tick = max(next_tick + tick_seconds, loop.time())


def main() -> None:
    ap = argparse.ArgumentParser(prog="python3 -m world", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tick", type=float, default=4.0, help="real seconds per game hour (default 4)")
    ap.add_argument("--turns", type=int, default=0, help="stop after this many hours (default: until quit)")
    ap.add_argument("--seed", type=int, help="repeat a run's weather")
    ap.add_argument("--storm-at", type=int, help="force a dust storm at this turn")
    ap.add_argument("--storm-chance", type=float, default=0.04, help="chance of a storm each hour")
    a = ap.parse_args()
    if a.tick <= 0 or a.turns < 0:
        ap.error("--tick must be positive and --turns cannot be negative")
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8", errors="replace")

    seed = a.seed if a.seed is not None else random.randrange(1_000_000)
    with WorldLog(LOGS) as log:
        print(f"You are a newcomer in Smalltown. Log: {log.path}\n{HELP}\n", flush=True)
        world = World(log, seed=seed, storm_chance=a.storm_chance, storm_at=a.storm_at,
                      on_person_perceives=lambda text: print("  " + text, flush=True))
        ending = "the run was cut short by an error"
        try:
            world.look(PERSON)
            world.has_read[PERSON].update(n["id"] for n in world.board)
            ending = asyncio.run(live(world, tick_seconds=a.tick, turns=a.turns))
        except KeyboardInterrupt:
            ending = "the person pressed Ctrl-C"
        except Exception as e:
            log.error(world.turn, "world", "The world stopped working.", error=repr(e),
                      fallback="the run ends and the log is kept")
            raise
        finally:
            log.event(world.turn, "world", "The run ends.", cause=ending, state=world.snapshot())
            print(f"\nThe run ends: {ending}. Log: {log.path}", flush=True)


if __name__ == "__main__":
    main()
