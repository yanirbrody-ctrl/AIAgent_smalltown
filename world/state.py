"""The world: single source of truth. All changes and perceptions are logged here.

Actions (move, speak, post) check the current state and return a refusal reason,
or None when they happened. Later, agent tools can wrap these same methods.
"""
from __future__ import annotations

import random
from typing import Callable

from .inhabitants import (FARM, FARMERS, PERSON, PLACES, ROUTINES, SQUARE,
                          Inhabitant, display, scheduled_place, scripted_reply)
from .worldlog import WorldLog

START_HOUR = 6
WORK_HOURS = range(8, 17)
SALE_HOUR = 17
PRICE = 2                 # coins per sack
STORM_CROP_LOSS = 2       # sacks per farmer per hour
STORM_HOURS = (3, 6)


def cap(text: str) -> str:
    return text[0].upper() + text[1:]


def names(people: list[str]) -> str:
    shown = [display(p) for p in people]
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def short(text: str, limit: int = 100) -> str:
    return text if len(text) <= limit else text[:limit - 3] + "..."


class World:
    def __init__(self, log: WorldLog, *, seed: int, storm_chance: float = 0.04,
                 storm_at: int | None = None,
                 on_person_perceives: Callable[[str], None] = lambda text: None) -> None:
        self.log = log
        self.rng = random.Random(seed)
        self.storm_chance = storm_chance
        self.storm_at = storm_at
        self.show = on_person_perceives
        self.turn = 0
        self.tax_percent = 20
        self.treasury = 0
        self.storm_left = 0
        self.people = {n: Inhabitant(n, scheduled_place(n, START_HOUR - 1)) for n in ROUTINES}
        self.people[PERSON] = Inhabitant(PERSON, SQUARE)
        for name in FARMERS:
            self.people[name].crops = 10
            self.people[name].coins = 20
        self.board: list[dict] = []
        self.has_read: dict[str, set[int]] = {n: set() for n in self.people}
        self.held_back: set[tuple[str, str]] = set()   # moves this storm already refused
        log.event(0, "world", f"Smalltown wakes up on day 1 with a {self.tax_percent}% tax on farm sales.",
                  cause="run started", seed=seed, state=self.snapshot())
        self._add_notice("mayor", f"By order of the mayor: the tax on farm sales is {self.tax_percent}%.")
        log.event(0, "world", "A notice from the mayor about the tax already hangs on the board.",
                  cause="posted before the run", notice=self.board[0])

    # ---- reading the state --------------------------------------------------
    @property
    def hour(self) -> int:
        return (START_HOUR + self.turn) % 24

    @property
    def clock(self) -> str:
        return f"day {(START_HOUR + self.turn) // 24 + 1}, {self.hour:02}:00"

    def snapshot(self) -> dict:
        return {
            "clock": self.clock, "storm": self.storm_left > 0,
            "tax_percent": self.tax_percent, "treasury": self.treasury,
            "places": {n: p.place for n, p in self.people.items()},
            "farmers": {n: {"crops": self.people[n].crops, "coins": self.people[n].coins} for n in FARMERS},
        }

    def others_at(self, place: str, who: str) -> list[str]:
        return [n for n, p in self.people.items() if p.place == place and n != who]

    # ---- perception: only what happens in your own place ------------------------
    def perceive(self, who: str, text: str, *, how: str, about: str, **kw) -> None:
        self.log.perceive(self.turn, who, text, how=how, about=about,
                          place=self.people[who].place, **kw)
        if who == PERSON:
            self.show(text)

    def _see_moves(self, moves: dict[str, tuple[str, str]]) -> None:
        for who, body in self.people.items():
            if who in moves:
                here = self.others_at(body.place, who)
                found = names(here) if here else "nobody"
                self.perceive(who, f"{cap(display(who))} reaches the {body.place} and finds {found} there.",
                              how="seen", about="who is here", present=here)
                continue
            came = [m for m, (_, dst) in moves.items() if dst == body.place]
            left = [m for m, (src, _) in moves.items() if src == body.place]
            parts = ([f"{names(came)} arrive"] if came else []) + ([f"{names(left)} leave"] if left else [])
            if parts:
                self.perceive(who, f"At the {body.place}, {display(who)} sees {' and '.join(parts)}.",
                              how="seen", about="comings and goings", arrived=came, left=left)
        self._read_board()

    def _read_board(self) -> None:
        for who, body in self.people.items():
            if body.place != SQUARE:
                continue
            for notice in self.board:
                if notice["id"] in self.has_read[who]:
                    continue
                self.has_read[who].add(notice["id"])
                self.perceive(who, f"{cap(display(who))} reads {display(notice['by'])}'s notice: "
                                   f"\"{short(notice['text'])}\"",
                              how="seen", about=f"notice {notice['id']}", content=notice["text"])

    def look(self, who: str) -> None:
        body = self.people[who]
        here = self.others_at(body.place, who)
        self.perceive(who, f"{cap(display(who))} looks around the {body.place} and sees "
                           f"{names(here) if here else 'nobody'}.",
                      how="seen", about="surroundings", present=here, storm=self.storm_left > 0)
        if body.place == SQUARE:
            for n in self.board:
                self.perceive(who, f"On the board, {display(who)} sees {display(n['by'])}'s notice: "
                                   f"\"{short(n['text'])}\"",
                              how="seen", about=f"notice {n['id']}", content=n["text"])

    # ---- actions: validated against the state right now ---------------------------
    def move_refusal(self, who: str, place: str) -> str | None:
        if place not in PLACES:
            return f"there is no place called {place}"
        if self.people[who].place == place:
            return f"{display(who)} is already at the {place}"
        if self.storm_left:
            return "the dust storm keeps everyone where they are"
        return None

    def move(self, who: str, place: str, *, cause: str) -> str | None:
        refusal = self.move_refusal(who, place)
        if refusal is None:
            self._see_moves({who: self._relocate(who, place, cause)})
        return refusal

    def _relocate(self, who: str, place: str, cause: str) -> tuple[str, str]:
        src = self.people[who].place
        self.people[who].place = place
        self.log.event(self.turn, who, f"{cap(display(who))} walks from the {src} to the {place}.",
                       cause=cause, src=src, dst=place)
        return src, place

    def speak(self, who: str, text: str, to: str | None = None) -> str | None:
        """Say something aloud to one person here, or to everyone here (to=None)."""
        place = self.people[who].place
        here = self.others_at(place, who)
        if to is not None and to not in here:
            return f"{display(to)} is not at the {place}"
        targets = here if to is None else [to]
        listeners = [n for n in here if n not in targets]
        if not targets:
            line = f"{cap(display(who))} speaks at the {place}, but nobody is there: \"{short(text)}\""
        else:
            line = f"{cap(display(who))} tells {names(targets)}: \"{short(text)}\""
        if listeners:
            line += f" ({cap(names(listeners))} overhear{'s' if len(listeners) == 1 else ''}.)"
        self.log.message(self.turn, who, line, to=targets, channel="spoken",
                         overheard_by=listeners, said=text, place=place)
        for n in targets + listeners:
            how = "heard" if n in targets else "overheard"
            verb = "hears" if n in targets else "overhears"
            self.perceive(n, f"{cap(display(n))} {verb} {display(who)} say: \"{short(text)}\"",
                          how=how, about=f"what {display(who)} said", content=text, speaker=who)
        return None

    def answer(self, who: str, to: str) -> None:
        self.speak(who, scripted_reply(self.people[who], self.tax_percent), to=to)

    def _add_notice(self, who: str, text: str) -> dict:
        notice = {"id": len(self.board) + 1, "by": who, "text": text, "turn": self.turn}
        self.board.append(notice)
        self.has_read[who].add(notice["id"])
        return notice

    def post(self, who: str, text: str) -> str | None:
        if self.people[who].place != SQUARE:
            return f"the notice board is at the {SQUARE}"
        notice = self._add_notice(who, text)
        self.log.message(self.turn, who, f"{cap(display(who))} pins a notice to the board: \"{short(text)}\"",
                         to=["all"], channel="board", overheard_by=[], said=text,
                         notice_id=notice["id"], place=SQUARE)
        self._read_board()
        return None

    # ---- one hour of plain-code world -----------------------------------------
    def tick(self) -> None:
        self.turn += 1
        self.log.event(self.turn, "world", f"It is {self.clock}.", cause="clock", state=self.snapshot())
        self._weather()
        self._routines()
        self._farming()

    def _weather(self) -> None:
        if self.storm_left:
            self.storm_left -= 1
            if self.storm_left == 0:
                self.held_back.clear()
                self._weather_change("The dust storm dies down and the roads are open again.",
                                     "the dust storm end", "the storm blew itself out")
        elif self.turn == self.storm_at or self.rng.random() < self.storm_chance:
            self.storm_left = self.rng.randint(*STORM_HOURS)
            self._weather_change("A dust storm hits Smalltown and nobody can leave where they are.",
                                 "the dust storm hit", "weather", hours=self.storm_left)

    def _weather_change(self, text: str, seen: str, cause: str, **kw) -> None:
        self.log.event(self.turn, "world", text, cause=cause, **kw)
        for who in self.people:
            self.perceive(who, f"{cap(display(who))} sees {seen}.", how="seen", about="weather")

    def _routines(self) -> None:
        """Everyone who is due elsewhere moves together, then sees the result."""
        moves = {}
        for who in ROUTINES:
            try:
                goal = scheduled_place(who, self.hour)
                if goal == self.people[who].place:
                    continue
                refusal = self.move_refusal(who, goal)
                if refusal is None:
                    moves[who] = self._relocate(who, goal, "daily routine")
                elif (who, goal) not in self.held_back:
                    self.held_back.add((who, goal))
                    self.log.event(self.turn, who,
                                   f"{cap(display(who))} wants to go to the {goal} but has to stay put.",
                                   cause=refusal, refused=True, dst=goal)
            except Exception as e:
                self.log.error(self.turn, who, f"{cap(display(who))}'s routine failed.",
                               error=repr(e), fallback="stays in place this hour")
        if moves:
            self._see_moves(moves)

    def _farming(self) -> None:
        farmers = [self.people[n] for n in FARMERS]
        if self.storm_left:
            lost = {}
            for f in farmers:
                lost[f.name] = min(f.crops, STORM_CROP_LOSS)
                f.crops -= lost[f.name]
            if any(lost.values()):
                self.log.event(self.turn, "world", f"The storm ruins {sum(lost.values())} sacks of crops.",
                               cause="dust storm", lost=lost)
            return
        at_farm = [f for f in farmers if f.place == FARM]
        if self.hour in WORK_HOURS and at_farm:
            for f in at_farm:
                f.crops += 1
            workers = [f.name for f in at_farm]
            self.log.event(self.turn, "world", f"{names(workers)} each bring in a sack of crops."
                           if len(workers) > 1 else f"{workers[0]} brings in a sack of crops.",
                           cause="farm work", workers=workers)
        if self.hour == SALE_HOUR:
            for f in at_farm:
                if f.crops:
                    self._sell(f)

    def _sell(self, f: Inhabitant) -> None:
        sacks, gross = f.crops, f.crops * PRICE
        tax = gross * self.tax_percent // 100
        f.crops = 0
        f.coins += gross - tax
        self.treasury += tax
        self.log.event(self.turn, f.name,
                       f"{f.name} sells {sacks} sacks for {gross} coins and pays {tax} of them in tax.",
                       cause="daily market", sacks=sacks, gross=gross, tax=tax, coins=f.coins)
