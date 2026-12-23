"""Who lives in Smalltown, and the plain-code daily routine each one follows."""
from __future__ import annotations

from dataclasses import dataclass

SQUARE, SALOON, FARM, HALL = "Town Square", "Saloon", "Farm/Market", "Town Hall"
PLACES = (SQUARE, SALOON, FARM, HALL)
PERSON = "person"

# Hour -> place the inhabitant heads for from that hour on. The farm is also the
# farmers' home. Everyone passes the square at least every 12 hours, so a notice
# reaches the whole town within half a day unless a dust storm interferes.
ROUTINES = {
    "Abel": {7: SQUARE, 8: FARM, 19: SQUARE, 20: SALOON, 22: FARM},
    "Clara": {6: SQUARE, 7: FARM, 18: SQUARE, 19: SALOON, 21: FARM},
    "Jonas": {8: SQUARE, 9: FARM, 12: SALOON, 13: FARM, 20: SQUARE, 21: SALOON, 23: FARM},
    "mayor": {9: SQUARE, 10: HALL, 21: SQUARE, 22: HALL},
    "sheriff": {6: SQUARE, 7: FARM, 9: HALL, 10: SALOON, 12: SQUARE, 13: FARM,
                15: HALL, 17: SQUARE, 18: SALOON, 22: SQUARE, 23: HALL},
    "saloonkeeper": {10: SQUARE, 11: SALOON, 22: SQUARE, 23: SALOON},
}
FARMERS = ("Abel", "Clara", "Jonas")


@dataclass
class Inhabitant:
    name: str
    place: str
    crops: int = 0
    coins: int = 0


def scheduled_place(name: str, hour: int) -> str:
    """The most recent routine entry; before the first one, last night's still holds."""
    routine = ROUTINES[name]
    past = [h for h in routine if h <= hour]
    return routine[max(past) if past else max(routine)]


def display(name: str) -> str:
    if name == PERSON:
        return "the newcomer"
    return name if name in FARMERS else f"the {name}"


def scripted_reply(who: Inhabitant, tax_percent: int) -> str:
    if who.name in FARMERS:
        return (f"I have {who.crops} sacks of crops and {who.coins} coins, "
                f"and the town takes {tax_percent}% of every sale.")
    return {
        "mayor": f"The tax is {tax_percent}%, and it is posted on the board.",
        "sheriff": "Keep the peace and we will get along.",
        "saloonkeeper": "Sit down, stranger. Everybody talks in here sooner or later.",
    }[who.name]
